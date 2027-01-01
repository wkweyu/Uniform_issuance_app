from flask import Blueprint, render_template, request, redirect, url_for, flash, session, g, jsonify, current_app, abort, send_file, make_response
from core import tenancy
from core.permissions import admin_required, login_required, tenant_required
from core.tenancy import require_current_school_id
from blueprints.students.services import (
    StudentService,
    STUDENT_DATA_QUALITY_ISSUES,
    build_profile_activity_timeline,
    display_student_status,
    format_admission_register_date,
    normalize_bulk_admission_row,
)
from blueprints.fees.services import FeesService
from blueprints.exams.services import ExamManagementService
from blueprints.exams.access import ExamAccessService
from blueprints.classes.services import ClassManagementService
from blueprints.attendance.services import AttendanceService
from datetime import date, datetime
import csv
import io
import os
from urllib.parse import urlsplit
from blueprints.students.documents import (
    DOCUMENT_PERMISSIONS, PHOTO_CATEGORY, StudentDocumentConsistencyError,
    StudentDocumentError, StudentDocumentService,
)
from blueprints.students.id_cards import (
    ID_CARD_PERMISSIONS, StudentIDCardError, StudentIDCardService,
)
from core.private_file_storage import PrivateStorageError
from pymysql.err import DatabaseError, ProgrammingError
from pathlib import Path
import base64

students_bp = Blueprint('students', __name__)

def get_db_connection():
    from core.db import get_db_connection
    return get_db_connection()


def _student_profile_has_module_access(module_code, school_id=None):
    """Honor existing module grants before loading linked profile data."""
    if session.get('is_super_admin', False):
        return True

    user_id = session.get('userNo')
    active_school_id = school_id or session.get('school_id')
    if not user_id or not active_school_id:
        return False

    allowed_modules = tenancy.get_user_allowed_modules(user_id, active_school_id) or set()
    return module_code in allowed_modules


def _student_document_service(connection, school_id=None):
    active_school_id = school_id or require_current_school_id()
    return StudentDocumentService(connection, active_school_id, config=current_app.config)


def _require_student_document_permission(service, permission):
    if permission not in DOCUMENT_PERMISSIONS:
        abort(403)
    if session.get('is_super_admin', False):
        return
    user_id = session.get('userNo')
    if not user_id or not _student_profile_has_module_access('students', service.school_id):
        abort(403)
    if permission not in service.permissions_for_user(user_id):
        abort(403)


def _student_id_card_service(connection, school_id=None):
    return StudentIDCardService(connection, school_id or require_current_school_id())


def _require_student_id_card_permission(service, permission):
    if permission not in ID_CARD_PERMISSIONS:
        abort(403)
    if session.get('is_super_admin', False) or session.get('is_admin', False):
        return
    user_id = session.get('userNo')
    if not user_id or not _student_profile_has_module_access('students', service.school_id):
        abort(403)
    if permission not in service.permissions_for_user(user_id):
        abort(403)


def _id_card_photo_data(admno, school_id):
    connection = get_db_connection()
    try:
        service = _student_document_service(connection, school_id)
        photo = service.current_photo(admno)
        if not photo:
            return None
        content = service.get_document_bytes(admno=admno, document_id=photo['id'])
        return f"data:{photo['content_type']};base64," + base64.b64encode(content).decode('ascii')
    finally:
        connection.close()


def _require_id_card_photo_available(admno, school_id):
    if not _id_card_photo_data(admno, school_id):
        raise StudentIDCardError('An accessible active passport photograph is required before issuing a card.')


def _id_card_qr_data(token):
    if not token:
        return None
    import qrcode
    from qrcode.image.svg import SvgPathImage
    target = _id_card_verification_url(token)
    output = io.BytesIO()
    qrcode.make(target, image_factory=SvgPathImage, box_size=4, border=2).save(output)
    return 'data:image/svg+xml;base64,' + base64.b64encode(output.getvalue()).decode('ascii')


def _id_card_verification_url(token):
    """Build a QR target from a trusted public origin, never an arbitrary Host header."""
    path = url_for('students.verify_student_id_card', card_token=token)
    configured_origin = (
        current_app.config.get('STUDENT_ID_CARD_PUBLIC_ORIGIN')
        or os.environ.get('STUDENT_ID_CARD_PUBLIC_ORIGIN')
        or os.environ.get('RENDER_EXTERNAL_URL')
    )
    production = bool(
        current_app.config.get('RENDER')
        or current_app.config.get('RENDER_SERVICE_ID')
        or str(current_app.config.get('APP_ENV', '')).lower() in {'production', 'prod', 'staging'}
        or str(current_app.config.get('ENVIRONMENT', '')).lower() in {'production', 'prod', 'staging'}
        or str(current_app.config.get('FLASK_ENV', '')).lower() == 'production'
    )
    if not configured_origin:
        if production:
            raise StudentIDCardError('A trusted public origin is required to generate student card QR codes.')
        return url_for('students.verify_student_id_card', card_token=token, _external=True)

    origin = str(configured_origin).strip().rstrip('/')
    try:
        parsed = urlsplit(origin)
        parsed.port  # Force urllib to validate any explicit port value.
    except ValueError as exc:
        raise StudentIDCardError('The configured student card public origin is invalid.') from exc
    if (parsed.scheme not in {'https', 'http'} or not parsed.hostname or parsed.username or parsed.password
            or parsed.path or parsed.query or parsed.fragment):
        raise StudentIDCardError('The configured student card public origin is invalid.')
    if production and parsed.scheme != 'https':
        raise StudentIDCardError('The student card public origin must use HTTPS in production.')
    return origin + path


def _id_card_logo_data(logo_path):
    if not logo_path:
        return None
    from werkzeug.utils import safe_join
    safe_path = safe_join(current_app.static_folder, str(logo_path))
    if not safe_path:
        return None
    try:
        resolved = Path(safe_path).resolve(strict=True)
        static_root = Path(current_app.static_folder).resolve(strict=True)
        if not resolved.is_relative_to(static_root) or not resolved.is_file() or resolved.stat().st_size > 2_000_000:
            return None
        suffix = resolved.suffix.lower()
        mime = {'.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.webp': 'image/webp'}.get(suffix)
        if not mime:
            return None
        return f'data:{mime};base64,' + base64.b64encode(resolved.read_bytes()).decode('ascii')
    except (OSError, RuntimeError, ValueError):
        return None


def _id_card_render_record(student, config, branding, card=None, *, photo_data=None):
    if isinstance(student.get('AdmNo'), bytes):
        student['AdmNo'] = student['AdmNo'].decode('utf-8', 'replace')
    student['full_name'] = ' '.join(
        str(student.get(key) or '').strip() for key in ('FName', 'MName', 'SName')
        if str(student.get(key) or '').strip()
    )
    card = dict(card or {})
    card['effective_status'] = card.get('effective_status') or card.get('card_status') or 'PREVIEW'
    card['qr_data'] = _id_card_qr_data(card.get('card_token'))
    student['photo_data'] = photo_data
    return {'student': student, 'card': card, 'config': config, 'branding': branding,
            'logo_data': _id_card_logo_data(branding.get('logo'))}


def _private_id_card_html(template, **context):
    """Return printable identity data without allowing shared/browser caching."""
    response = make_response(render_template(template, **context))
    response.headers['Cache-Control'] = 'private, no-store, max-age=0'
    response.headers['Pragma'] = 'no-cache'
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['Referrer-Policy'] = 'no-referrer'
    return response


def _private_response(payload, content_type, *, download_name=None, inline=False):
    response = make_response(send_file(
        io.BytesIO(payload), mimetype=content_type,
        as_attachment=not inline, download_name=download_name or 'student-record',
        conditional=False,
    ))
    response.headers['Cache-Control'] = 'private, no-store, max-age=0'
    response.headers['Pragma'] = 'no-cache'
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['X-Download-Options'] = 'noopen'
    response.headers['Referrer-Policy'] = 'no-referrer'
    response.headers['Content-Security-Policy'] = "sandbox; default-src 'none';"
    return response


def _read_student_upload(uploaded):
    try:
        max_bytes = max(1024, int(current_app.config.get('STUDENT_FILE_MAX_BYTES', 10 * 1024 * 1024)))
    except (TypeError, ValueError):
        max_bytes = 10 * 1024 * 1024
    payload = uploaded.stream.read(max_bytes + 1)
    if len(payload) > max_bytes:
        raise StudentDocumentError('The selected file exceeds the configured size limit.')
    return payload

def _required_int(value, field_name):
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        raise ValueError(f'{field_name} must be a valid integer.')

def _optional_int(value, field_name):
    if value in (None, ''):
        return None
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        raise ValueError(f'{field_name} must be a valid integer.')

def _parse_optional_attendance_period(start_value, end_value):
    start_value = (start_value or '').strip()
    end_value = (end_value or '').strip()
    if not start_value and not end_value:
        return None, None, None
    if not start_value or not end_value:
        return None, None, 'Choose both a start date and an end date.'
    try:
        start_date = datetime.strptime(start_value, '%Y-%m-%d').date()
        end_date = datetime.strptime(end_value, '%Y-%m-%d').date()
    except ValueError:
        return None, None, 'Enter valid attendance dates in YYYY-MM-DD format.'
    if start_date > end_date:
        return None, None, 'The attendance start date must be on or before the end date.'
    return start_date.isoformat(), end_date.isoformat(), None

def get_current_term_and_year():
    from core.helpers import get_current_term_and_year
    return get_current_term_and_year()

@students_bp.route('/admit', methods=['GET', 'POST'])
@admin_required
def admit_student():
    connection = get_db_connection()
    service = StudentService(connection)

    if request.method == 'POST':
        try:
            class_id = _required_int(request.form.get('class_id'), 'class_id')
            student_group_id = _optional_int(request.form.get('student_group_id'), 'student_group_id')
        except ValueError as exc:
            flash(str(exc), 'error')
            class_id = None
            student_group_id = None
        class_data = service.get_class_details(class_id) if class_id is not None else None

        student_data = {
            'admno': request.form.get('admno').strip(),
            'fname': request.form.get('fname').strip(),
            'mname': request.form.get('mname', '').strip(),
            'lname': request.form.get('lname').strip(),
            'gender': request.form.get('gender'),
            'dob': request.form.get('dob'),
            'birth_cert': request.form.get('birth_cert', '').strip(),
            'religion': request.form.get('religion', 'Christianity'),
            'category': request.form.get('category', 'Day'),
            'boarding': 'YES' if request.form.get('category') == 'Boarding' else 'NO',
            'student_group_id': student_group_id,
            'route_id': request.form.get('route_id') if request.form.get('category') == 'Transport' else None,
            'alt_contact': request.form.get('alt_contact', '').strip(),
            'stream': class_data['stream_code'] if class_data else '',
        }
        academic_year_id = class_data['academic_year_id'] if class_data else None

        parent_data = {
            'pName': request.form.get('parent_name', '').strip(),
            'phone1': request.form.get('parent_phone', '').strip(),
            'email': request.form.get('parent_email', '').strip(),
            'nationalID': request.form.get('parent_id_no', '').strip(),
            'address': request.form.get('home_address', '').strip(),
            'hometown': request.form.get('residency', '').strip(),
        }

        try:
            if class_id is not None:
                if service.check_admno_exists(student_data['admno']):
                    flash(f"Admission number {student_data['admno']} already exists!", "error")
                else:
                    created_admno = service.admit_student(
                        student_data, parent_data, class_id, academic_year_id
                    )
                    student_data['admno'] = created_admno

                    # Handling Fees invoicing if transport
                    if student_data['category'] == 'Transport' and student_data['route_id']:
                        route_data = service.get_transport_route_by_id(student_data['route_id'])
                        if route_data:
                            votehead_name = "Transport"
                            votehead_id = service.get_or_create_votehead(votehead_name, "Standard Transport Charges")
                            term_id = service.get_current_term_id()

                            if academic_year_id and term_id:
                                fees_service = FeesService(connection, school_id=service.school_id)
                                fees_service.invoice_student(
                                    admno=student_data['admno'],
                                    year_id=academic_year_id,
                                    term_id=term_id,
                                    structure_id=0,
                                    user_id=session.get('userNo'),
                                    custom_items=[{'votehead_id': votehead_id, 'votehead_name': votehead_name, 'amount': route_data['amount']}]
                                )

                    flash(f"Student admitted successfully. ID: {student_data['admno']}", "success")
                    return redirect(url_for('students.print_admission_form', admno=student_data['admno']))
        except Exception as e:
            flash(f"Error during admission: {str(e)}", "error")

    classes = service.get_classes()
    routes = service.get_transport_routes()
    fees_service = FeesService(connection, school_id=service.school_id)
    student_groups = fees_service.get_student_groups(active_only=True)
    connection.close()
    form_data = request.form if request.method == 'POST' else {}
    return render_template(
        'student.html', classes=classes, routes=routes,
        student_groups=student_groups, form_data=form_data,
    )

@students_bp.route('/admit/bulk', methods=['GET', 'POST'])
@admin_required
def bulk_admit_students():
    connection = get_db_connection()
    service = StudentService(connection)
    if request.method == 'POST':
        file = request.files.get('file') or request.files.get('csv_file')
        if not file:
            flash("No file uploaded", "error")
            return redirect(url_for('students.bulk_admit_students'))

        try:
            stream = io.StringIO(file.stream.read().decode("UTF-8"), newline=None)
            reader = csv.DictReader(stream)
            raw_students = [row for row in reader]
            classes = service.get_classes()
            routes = service.get_transport_routes()

            route_map = {r['name'].strip().lower(): r['id'] for r in routes if r.get('name')}
            class_map = {}
            for c in classes:
                if c.get('display_name'):
                    class_map[c['display_name'].strip().lower()] = c['classID']
                if c.get('class_name'):
                    class_map[c['class_name'].strip().lower()] = c['classID']

            processed_rows = []
            seen_admission_numbers = set()
            for source_row_number, row in enumerate(raw_students, start=2):
                admno = (row.get('admno') or row.get('AdmNo') or row.get('AdmissionNo') or '').strip()
                fname = (row.get('fname') or row.get('FName') or row.get('FirstName') or '').strip()
                mname = (row.get('mname') or row.get('MName') or row.get('MiddleName') or '').strip()
                lname = (row.get('lname') or row.get('LName') or row.get('LastName') or row.get('SName') or '').strip()
                gender = (row.get('gender') or row.get('Gender') or row.get('Sex') or '').strip()
                dob = (row.get('dob') or row.get('DoB') or row.get('DateOfBirth') or '').strip()
                category = (row.get('category') or row.get('Category') or '').strip()
                raw_class = (row.get('class_name') or row.get('class') or row.get('Class') or '').strip()
                raw_route = (row.get('transport_route') or row.get('route') or row.get('Route') or '').strip()

                p_name = (row.get('parent_name') or row.get('pName') or row.get('GuardianName') or '').strip()
                p_phone = (row.get('parent_phone') or row.get('phone1') or row.get('GuardianPhone') or '').strip()
                p_email = (row.get('parent_email') or row.get('email') or '').strip()
                p_id = (row.get('parent_id_no') or row.get('nationalID') or '').strip()
                p_address = (row.get('home_address') or row.get('address') or '').strip()
                p_town = (row.get('residency') or row.get('hometown') or '').strip()

                matched_class_id = class_map.get(raw_class.lower())
                if not matched_class_id and raw_class.isdigit():
                    candidate_class_id = int(raw_class)
                    if candidate_class_id in {c.get('classID') for c in classes}:
                        matched_class_id = candidate_class_id

                matched_route_id = route_map.get(raw_route.lower())
                if not matched_route_id and raw_route.isdigit():
                    candidate_route_id = int(raw_route)
                    if candidate_route_id in {r.get('id') for r in routes}:
                        matched_route_id = candidate_route_id

                row_values, validation_errors = normalize_bulk_admission_row({
                    'admno': admno,
                    'fname': fname,
                    'mname': mname,
                    'lname': lname,
                    'gender': gender,
                    'category': category,
                    'class_id': matched_class_id,
                    'route_id': matched_route_id,
                    'parent_phone': p_phone,
                })
                admno = row_values['admno']
                fname = row_values['fname']
                mname = row_values['mname']
                lname = row_values['lname']
                gender = row_values['gender']
                category = row_values['category']
                matched_class_id = row_values['class_id']
                matched_route_id = row_values['route_id']
                if admno:
                    admission_key = admno.casefold()
                    if admission_key in seen_admission_numbers:
                        validation_errors.append("Admission number is duplicated in this upload")
                    else:
                        seen_admission_numbers.add(admission_key)
                    if service.check_admno_exists(admno):
                        validation_errors.append("Admission number already exists")

                has_sibling = False
                if p_phone:
                    siblings, parent_info = service.get_parent_info_and_siblings_by_phone(p_phone)
                    if siblings:
                        has_sibling = True
                    if parent_info and not p_name:
                        p_name = parent_info.get('pName', '')

                processed_rows.append({
                    'admno': admno,
                    'fname': fname,
                    'mname': mname,
                    'lname': lname,
                    'gender': gender,
                    'dob': dob,
                    'category': category,
                    'class_id': matched_class_id,
                    'class_name': raw_class,
                    'route_id': matched_route_id,
                    'transport_route': raw_route,
                    'parent_name': p_name,
                    'parent_phone': p_phone,
                    'parent_email': p_email,
                    'parent_id_no': p_id,
                    'home_address': p_address,
                    'residency': p_town,
                    'source_row_number': source_row_number,
                    'is_valid': len(validation_errors) == 0,
                    'validation_errors': validation_errors,
                    'has_sibling': has_sibling
                })

            connection.close()
            return render_template('bulk_import_preview.html', data=processed_rows, available_classes=classes, routes=routes)
        except Exception as e:
            connection.close()
            flash(f"Error reading file: {str(e)}", "error")

    classes = service.get_classes()
    connection.close()
    return render_template('bulk_admit.html', classes=classes)

@students_bp.route('/admit/bulk/process', methods=['POST'])
@admin_required
def finalize_bulk_import():
    data = request.form.to_dict(flat=False)
    connection = get_db_connection()
    service = StudentService(connection)
    try:
        success_count, error_count = service.bulk_import_students(data, user_id=session.get('userNo'))
        flash(f"Success: {success_count} students admitted. {error_count} skipped/failed.", "success" if error_count == 0 else "warning")
        row_errors = getattr(service, 'bulk_import_row_errors', [])
        if row_errors:
            displayed_errors = []
            for row_error in row_errors[:8]:
                admission_number = str(row_error.get('admno') or '').strip()[:30]
                row_label = f"Row {row_error.get('row', '?')}"
                if admission_number:
                    row_label += f" ({admission_number})"
                reason = str(row_error.get('reason') or 'Record could not be processed.')[:180]
                displayed_errors.append(f"{row_label}: {reason}")
            omitted_count = len(row_errors) - len(displayed_errors)
            if omitted_count > 0:
                displayed_errors.append(f"and {omitted_count} more row(s)")
            flash("Import row details: " + "; ".join(displayed_errors), "warning")
    except Exception as e:
        flash(f"Major error during processing: {str(e)}", "error")
    finally:
        connection.close()
    return redirect(url_for('students.students_list'))

@students_bp.route('/api/check_admno')
@login_required
def check_admno():
    admno = request.args.get('admno', '').strip()
    if not admno:
        return jsonify({'exists': False})
    connection = get_db_connection()
    service = StudentService(connection)
    try:
        exists = service.check_admno_exists(admno)
        return jsonify({'exists': bool(exists)})
    finally:
        connection.close()

@students_bp.route('/api/search_students')
@login_required
def api_search_students():
    q = request.args.get('query', '').strip()
    if not q:
        return jsonify([])
    connection = get_db_connection()
    service = StudentService(connection)
    try:
        return jsonify(service.search_students(q))
    finally:
        connection.close()

@students_bp.route('/student/<admno>/edit', methods=['GET', 'POST'])
@admin_required
def edit_student(admno):
    connection = get_db_connection()
    service = StudentService(connection)

    if request.method == 'POST':
        class_id = request.form.get('class_id')
        class_data = service.get_class_details(class_id)
        student_data = {
            'fname': request.form.get('fname').strip(),
            'mname': request.form.get('mname', '').strip(),
            'lname': request.form.get('lname').strip(),
            'gender': request.form.get('gender'),
            'dob': request.form.get('dob'),
            'birth_cert': request.form.get('birth_cert', '').strip(),
            'religion': request.form.get('religion'),
            'category': request.form.get('category'),
            'boarding': 'YES' if request.form.get('category') == 'Boarding' else 'NO',
            'alt_contact': request.form.get('alt_contact', '').strip(),
            'email': request.form.get('email', '').strip(),
            'notes': request.form.get('notes', '').strip(),
            'stream': class_data['stream_code'] if class_data else '',
        }
        academic_year_id = class_data['academic_year_id'] if class_data else None

        parent_data = {
            'pName': request.form.get('parent_name', '').strip(),
            'phone1': request.form.get('parent_phone', '').strip(),
            'email': request.form.get('parent_email', '').strip(),
            'nationalID': request.form.get('parent_id_no', '').strip(),
            'address': request.form.get('home_address', '').strip(),
            'hometown': request.form.get('residency', '').strip(),
        }

        try:
            service.update_student(
                admno, student_data, parent_data, class_id, academic_year_id,
                changed_by=session.get('userNo'),
            )
            flash("Student profile updated successfully.", "success")
            return redirect(url_for('students.student_profile', admno=admno))
        except Exception as e:
            flash(f"Error updating profile: {str(e)}", "error")

    student = service.get_student_by_admno(admno)
    if not student:
        connection.close()
        flash("Student not found!", "error")
        return redirect(url_for('students.students_list'))

    class_info = service.get_student_class_info(admno)
    current_class_id = class_info['classID'] if class_info else None
    classes = service.get_classes()
    connection.close()
    form_data = request.form if request.method == 'POST' else {}
    return render_template(
        'edit_student.html', student=student, classes=classes,
        current_class_id=current_class_id, form_data=form_data,
    )

@students_bp.route('/students')
@login_required
def students_list():
    connection = get_db_connection()
    service = StudentService(connection)
    can_access_id_cards = bool(session.get('is_admin') or session.get('is_super_admin'))
    if not can_access_id_cards and session.get('userNo') and _student_profile_has_module_access('students', service.school_id):
        can_access_id_cards = 'card_view' in _student_id_card_service(connection, service.school_id).permissions_for_user(session['userNo'])
    term_cur, year_cur = get_current_term_and_year()
    q = request.args.get('q', '').strip()
    class_filter = request.args.get('class_filter', '').strip()
    status_filter = request.args.get('status', '').strip()
    route_filter = request.args.get('route_id', '').strip()
    requested_gender = request.args.get('gender', '').strip().upper()
    gender_filter = requested_gender if requested_gender in {'M', 'F'} else ''
    requested_category = request.args.get('category', '').strip().casefold()
    category_options = {'day': 'Day', 'boarding': 'Boarding', 'transport': 'Transport'}
    category_filter = category_options.get(requested_category, '')
    start_date = request.args.get('start_date', '').strip()
    end_date = request.args.get('end_date', '').strip()
    try:
        if start_date:
            start_date = datetime.strptime(start_date, '%Y-%m-%d').date().isoformat()
        if end_date:
            end_date = datetime.strptime(end_date, '%Y-%m-%d').date().isoformat()
        if start_date and end_date and start_date > end_date:
            raise ValueError('start date is after end date')
    except ValueError:
        flash('Enter a valid admission date range; the start date must be on or before the end date.', 'error')
        start_date = end_date = ''
    requested_academic_year = request.args.get('academic_year', '').strip()
    print_all = request.args.get('print_all') == '1'
    try:
        requested_page = max(1, int(request.args.get('page', '1')))
    except (TypeError, ValueError):
        requested_page = 1

    route_id_int = int(route_filter) if route_filter and route_filter.isdigit() else None
    try:
        academic_year_filter = int(requested_academic_year) if requested_academic_year else None
        if academic_year_filter is not None and academic_year_filter <= 0:
            academic_year_filter = None
    except (TypeError, ValueError):
        academic_year_filter = None

    directory_result = service.get_students_list(
        query=q if q else None,
        class_filter=class_filter if class_filter else None,
        status_filter=status_filter if status_filter else None,
        gender_filter=gender_filter or None,
        category_filter=category_filter or None,
        route_filter=route_id_int,
        start_date=start_date if start_date else None,
        end_date=end_date if end_date else None,
        academic_year_filter=academic_year_filter,
        year_cur=year_cur,
        page=None if print_all else requested_page,
        per_page=None if print_all else 50,
    )
    students = directory_result['students']
    classes = [] if print_all else service.get_classes(academic_year=academic_year_filter)
    routes = [] if print_all else service.get_transport_routes()
    academic_year_options = [] if print_all else service.get_academic_year_options()
    connection.close()
    return render_template(
        'student_list.html',
        students=students,
        classes=classes,
        routes=routes,
        q=q,
        selected_class=class_filter,
        status_filter=status_filter,
        gender_filter=gender_filter,
        category_filter=category_filter,
        selected_route_id=route_id_int,
        start_date=start_date,
        end_date=end_date,
        academic_year_filter=academic_year_filter,
        academic_year_options=academic_year_options,
        total_students=directory_result['total'],
        page=directory_result['page'] or 1,
        pages=directory_result['pages'],
        page_size=directory_result['per_page'] or 50,
        print_all=print_all,
        display_student_status=display_student_status,
        can_access_id_cards=can_access_id_cards,
    )

@students_bp.route('/students/data-quality')
@admin_required
def student_data_quality():
    connection = get_db_connection()
    service = StudentService(connection)
    query = (request.args.get('q') or '').strip()
    requested_issue = (request.args.get('issue') or '').strip()
    valid_issues = {key for key, _label, _flag in STUDENT_DATA_QUALITY_ISSUES}
    issue_filter = requested_issue if requested_issue in valid_issues else ''
    try:
        requested_page = max(1, int(request.args.get('page', '1')))
    except (TypeError, ValueError):
        requested_page = 1

    try:
        result = service.get_student_data_quality(
            query=query or None,
            issue_filter=issue_filter or None,
            page=requested_page,
            per_page=50,
        )
    finally:
        connection.close()

    return render_template(
        'student_data_quality.html',
        students=result['students'],
        total_students=result['total'],
        page=result['page'],
        pages=result['pages'],
        query=query,
        issue_filter=result['issue_filter'],
        issue_options=STUDENT_DATA_QUALITY_ISSUES,
        display_student_status=display_student_status,
    )

@students_bp.route('/students/admission-book')
@login_required
def admission_book():
    connection = get_db_connection()
    service = StudentService(connection)
    q = request.args.get('q', '').strip()
    class_filter = request.args.get('class_filter', '').strip()
    status_filter = request.args.get('status', '').strip().upper()
    start_date = request.args.get('start_date', '').strip()
    end_date = request.args.get('end_date', '').strip()
    print_all = request.args.get('print_all') == '1'
    page = request.args.get('page', '1')
    page_sizes = [25, 50, 100, 200]
    try:
        per_page = int(request.args.get('per_page', '50'))
    except (TypeError, ValueError):
        per_page = 50
    if per_page not in page_sizes:
        per_page = 50
    valid_statuses = {'', 'ACTIVE', 'BLOCKED'}
    if status_filter not in valid_statuses:
        status_filter = ''

    try:
        if start_date:
            start_date = date.fromisoformat(start_date).isoformat()
        if end_date:
            end_date = date.fromisoformat(end_date).isoformat()
        if start_date and end_date and start_date > end_date:
            flash('Admission date range is invalid: the start date is after the end date.', 'error')
            start_date = end_date = ''
        classes = service.get_admission_register_classes()
        result = service.get_admission_register_page(
            query=q or None,
            class_filter=class_filter or None,
            status_filter=status_filter or None,
            start_date=start_date or None,
            end_date=end_date or None,
            page=page,
            per_page=per_page,
            print_all=print_all,
        )
    except ValueError:
        flash('Enter valid admission dates to filter the register.', 'error')
        start_date = end_date = ''
        classes = service.get_admission_register_classes()
        result = service.get_admission_register_page(
            query=q or None,
            class_filter=class_filter or None,
            status_filter=status_filter or None,
            page=page,
            per_page=per_page,
            print_all=print_all,
        )
    finally:
        connection.close()

    return render_template(
        'admission_book.html',
        students=result['students'],
        total_records=result['total'],
        page=result['page'] or 1,
        pages=result['pages'],
        page_size=result['per_page'] or 50,
        print_all=print_all,
        classes=classes,
        q=q,
        class_filter=class_filter,
        status_filter=status_filter,
        start_date=start_date,
        end_date=end_date,
        page_sizes=page_sizes,
        now=datetime.now(),
        display_student_status=display_student_status,
        format_admission_register_date=format_admission_register_date,
    )

@students_bp.route('/students/parents')
@login_required
def parents_list():
    connection = get_db_connection()
    try:
        service = StudentService(connection)
        q = request.args.get('q', '').strip()
        start_date = request.args.get('start_date', '').strip()
        end_date = request.args.get('end_date', '').strip()
        print_all = request.args.get('print_all') == '1'
        try:
            page = max(1, int(request.args.get('page', '1')))
        except (TypeError, ValueError):
            page = 1

        try:
            start_date = date.fromisoformat(start_date).isoformat() if start_date else ''
            end_date = date.fromisoformat(end_date).isoformat() if end_date else ''
            if start_date and end_date and start_date > end_date:
                raise ValueError('start date is after end date')
        except ValueError:
            flash('Enter a valid registration date range for the Parents Register.', 'error')
            start_date = end_date = ''

        result = service.get_parents_register(
            query=q or None,
            start_date=start_date or None,
            end_date=end_date or None,
            page=None if print_all else page,
            per_page=None if print_all else 50,
        )
    finally:
        connection.close()
    return render_template(
        'parents_register.html',
        parents=result['parents'],
        total_records=result['total'],
        page=result['page'] or 1,
        pages=result['pages'],
        page_size=result['per_page'] or 50,
        print_all=print_all,
        q=q,
        start_date=start_date,
        end_date=end_date,
        now=datetime.now(),
    )

@students_bp.route('/student/<admno>/documents/photo', methods=['GET'])
@login_required
def student_document_photo(admno):
    connection = get_db_connection()
    try:
        service = _student_document_service(connection)
        _require_student_document_permission(service, 'view')
        payload = service.get_photo_bytes(admno=admno)
        return _private_response(payload, 'image/jpeg', inline=True)
    except StudentDocumentError:
        abort(404)
    except PrivateStorageError:
        abort(503)
    finally:
        connection.close()


@students_bp.route('/student/<admno>/documents/<int:document_id>/download', methods=['GET'])
@login_required
def download_student_document(admno, document_id):
    connection = get_db_connection()
    try:
        service = _student_document_service(connection)
        _require_student_document_permission(service, 'download')
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT original_filename, content_type FROM student_documents "
                "WHERE id = %s AND school_id = %s AND admno = %s",
                (document_id, service.school_id, str(admno)),
            )
            metadata = cursor.fetchone()
        if not metadata:
            abort(404)
        payload = service.get_document_bytes(admno=admno, document_id=document_id)
        return _private_response(payload, metadata['content_type'], download_name=metadata['original_filename'])
    except StudentDocumentError:
        abort(404)
    except PrivateStorageError:
        abort(503)
    finally:
        connection.close()


@students_bp.route('/student/<admno>/documents/<int:document_id>/view', methods=['GET'])
@login_required
def view_student_document(admno, document_id):
    connection = get_db_connection()
    try:
        service = _student_document_service(connection)
        _require_student_document_permission(service, 'view')
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT original_filename, content_type FROM student_documents "
                "WHERE id = %s AND school_id = %s AND admno = %s",
                (document_id, service.school_id, str(admno)),
            )
            metadata = cursor.fetchone()
        if not metadata:
            abort(404)
        content_type = metadata['content_type']
        if content_type not in {'application/pdf', 'image/jpeg'}:
            abort(415)
        payload = service.get_document_bytes(admno=admno, document_id=document_id)
        # Only normalized JPEG photographs are rendered inline. PDFs and all other
        # documents are forced to download with nosniff and sandbox response policy.
        return _private_response(
            payload, content_type, download_name=metadata['original_filename'],
            inline=content_type == 'image/jpeg',
        )
    except StudentDocumentError:
        abort(404)
    except PrivateStorageError:
        abort(503)
    finally:
        connection.close()


@students_bp.route('/student/<admno>/documents/upload', methods=['POST'])
@login_required
def upload_student_document(admno):
    connection = get_db_connection()
    try:
        service = _student_document_service(connection)
        uploaded = request.files.get('file')
        if not uploaded:
            raise StudentDocumentError('Choose a file to upload.')
        category_code = request.form.get('category_code')
        permission = 'upload'
        if str(category_code or '').strip().upper() == PHOTO_CATEGORY and service.current_photo(admno):
            permission = 'replace'
        _require_student_document_permission(service, permission)
        document_id = service.upload(
            admno=admno, category_code=category_code,
            title=request.form.get('title'), reference=request.form.get('reference'),
            filename=uploaded.filename, payload=_read_student_upload(uploaded), actor_user_id=session.get('userNo'),
            ip_address=request.remote_addr,
        )
        flash('Student document uploaded.', 'success')
    except StudentDocumentError as exc:
        flash(str(exc), 'error')
    except StudentDocumentConsistencyError as exc:
        current_app.logger.error('Student document upload left a storage consistency issue.')
        flash(str(exc), 'error')
    except PrivateStorageError:
        flash('Secure student file storage is unavailable. No document was saved.', 'error')
    finally:
        connection.close()
    return redirect(url_for('students.student_profile', admno=admno, profile_tab='documents'))


@students_bp.route('/student/<admno>/documents/<int:document_id>/replace', methods=['POST'])
@login_required
def replace_student_document(admno, document_id):
    connection = get_db_connection()
    try:
        service = _student_document_service(connection)
        _require_student_document_permission(service, 'replace')
        uploaded = request.files.get('file')
        if not uploaded:
            raise StudentDocumentError('Choose a replacement file.')
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT category_code, title FROM student_documents "
                "WHERE id = %s AND school_id = %s AND admno = %s AND document_status = 'ACTIVE'",
                (document_id, service.school_id, str(admno)),
            )
            old = cursor.fetchone()
        if not old:
            raise StudentDocumentError('Active student document not found.')
        service.upload(
            admno=admno, category_code=old['category_code'], title=old['title'],
            reference=request.form.get('reference'), filename=uploaded.filename,
            payload=_read_student_upload(uploaded), actor_user_id=session.get('userNo'),
            ip_address=request.remote_addr, replace_document_id=document_id,
        )
        flash('Student document replaced. The previous version remains in the record history.', 'success')
    except StudentDocumentError as exc:
        flash(str(exc), 'error')
    except StudentDocumentConsistencyError as exc:
        current_app.logger.error('Student document replacement left a storage consistency issue.')
        flash(str(exc), 'error')
    except PrivateStorageError:
        flash('Secure student file storage is unavailable. The existing document was preserved.', 'error')
    finally:
        connection.close()
    return redirect(url_for('students.student_profile', admno=admno, profile_tab='documents'))


@students_bp.route('/student/<admno>/documents/<int:document_id>/verify', methods=['POST'])
@login_required
def verify_student_document(admno, document_id):
    connection = get_db_connection()
    try:
        service = _student_document_service(connection)
        _require_student_document_permission(service, 'verify')
        decision = (request.form.get('decision') or '').strip().lower()
        if decision not in {'verified', 'rejected'}:
            raise StudentDocumentError('Select a valid review decision.')
        service.verify(
            admno=admno, document_id=document_id,
            verified=decision == 'verified', actor_user_id=session.get('userNo'),
            reason=request.form.get('reason'), ip_address=request.remote_addr,
        )
        flash('Document review recorded.', 'success')
    except StudentDocumentError as exc:
        flash(str(exc), 'error')
    finally:
        connection.close()
    return redirect(url_for('students.student_profile', admno=admno, profile_tab='documents'))


@students_bp.route('/student/<admno>/documents/<int:document_id>/archive', methods=['POST'])
@login_required
def archive_student_document(admno, document_id):
    connection = get_db_connection()
    try:
        service = _student_document_service(connection)
        _require_student_document_permission(service, 'archive')
        service.archive(
            admno=admno, document_id=document_id, actor_user_id=session.get('userNo'),
            reason=request.form.get('reason'), ip_address=request.remote_addr,
        )
        flash('Document archived; its file remains preserved in secure storage.', 'success')
    except StudentDocumentError as exc:
        flash(str(exc), 'error')
    finally:
        connection.close()
    return redirect(url_for('students.student_profile', admno=admno, profile_tab='documents'))


@students_bp.route('/students/id-cards', methods=['GET'])
@tenant_required
def student_id_cards_workspace():
    connection = get_db_connection()
    try:
        service = _student_id_card_service(connection)
        _require_student_id_card_permission(service, 'card_view')
        facets = service.get_facets()
        students = service.get_workspace_students(
            search=request.args.get('q', ''), class_name=request.args.get('class_name', ''),
            stream=request.args.get('stream', ''), card_status=request.args.get('card_status', ''),
        )
        config = service.get_config()
        branding = service.get_school_branding()
        permissions = set(ID_CARD_PERMISSIONS) if (session.get('is_admin') or session.get('is_super_admin')) else service.permissions_for_user(session.get('userNo'))
        return render_template('student_id_cards.html', students=students, facets=facets,
                               config=config, branding=branding,
                               card_permissions=permissions, filters=request.args)
    finally:
        connection.close()


@students_bp.route('/students/id-cards/config', methods=['GET', 'POST'])
@tenant_required
def student_id_card_config():
    connection = get_db_connection()
    try:
        service = _student_id_card_service(connection)
        _require_student_id_card_permission(service, 'card_configure')
        if request.method == 'POST':
            try:
                config = service.save_config(
                    primary_color=request.form.get('primary_color'),
                    secondary_color=request.form.get('secondary_color'),
                    orientation=request.form.get('orientation'),
                    expiry_months=request.form.get('expiry_months'),
                    footer_text=request.form.get('footer_text'),
                    actor_user_id=session['userNo'],
                )
                flash('Student ID card design settings saved.', 'success')
                return redirect(url_for('students.student_id_card_config'))
            except StudentIDCardError as exc:
                flash(str(exc), 'error')
                config = service.get_config()
        else:
            config = service.get_config()
        branding = service.get_school_branding()
        return render_template('student_id_card_config.html', config=config, branding=branding)
    finally:
        connection.close()


@students_bp.route('/students/id-cards/<admno>/preview', methods=['GET'])
@tenant_required
def student_id_card_preview(admno):
    connection = get_db_connection()
    try:
        service = _student_id_card_service(connection)
        _require_student_id_card_permission(service, 'card_view')
        student_service = StudentService(connection, school_id=service.school_id)
        student = student_service.get_student_by_admno(admno)
        if not student:
            abort(404)
        student.update(student_service.get_student_class_info(admno) or {})
        cards = service.list_student_cards(admno)
        active_card_summary = next((card for card in cards if card['effective_status'] == 'ACTIVE'), None)
        active_card = (service.get_card(admno, active_card_summary['id'])
                       if active_card_summary else None)
        try:
            photo_data = _id_card_photo_data(admno, service.school_id)
        except PrivateStorageError:
            flash('The private student photograph could not be loaded.', 'error')
            photo_data = None
        context = _id_card_render_record(student, service.get_config(), service.get_school_branding(),
                                         active_card, photo_data=photo_data)
        permissions = set(ID_CARD_PERMISSIONS) if (session.get('is_admin') or session.get('is_super_admin')) else service.permissions_for_user(session['userNo'])
        context.update({'single_card': True, 'card_permissions': permissions, 'student_id_cards': cards})
        return _private_id_card_html('student_id_card_print.html', **context)
    finally:
        connection.close()


@students_bp.route('/students/id-cards/<admno>/issue', methods=['POST'])
@tenant_required
def issue_student_id_card(admno):
    connection = get_db_connection()
    try:
        service = _student_id_card_service(connection)
        _require_student_id_card_permission(service, 'card_issue')
        _require_id_card_photo_available(admno, service.school_id)
        card = service.issue(admno=admno, actor_user_id=session['userNo'],
                             expires_at=request.form.get('expires_at'), ip_address=request.remote_addr)
        flash(f"Card {card['card_serial']} issued.", 'success')
        return redirect(url_for('students.student_id_card_preview', admno=admno))
    except (StudentIDCardError, PrivateStorageError) as exc:
        flash(str(exc), 'error')
        return redirect(url_for('students.student_id_card_preview', admno=admno))
    finally:
        connection.close()


@students_bp.route('/students/id-cards/<admno>/<int:card_id>/replace', methods=['POST'])
@tenant_required
def replace_student_id_card(admno, card_id):
    connection = get_db_connection()
    try:
        service = _student_id_card_service(connection)
        _require_student_id_card_permission(service, 'card_replace')
        _require_id_card_photo_available(admno, service.school_id)
        card = service.issue(admno=admno, actor_user_id=session['userNo'],
                             expires_at=request.form.get('expires_at'), replace_card_id=card_id,
                             ip_address=request.remote_addr)
        flash(f"Card replaced. New card {card['card_serial']} is active.", 'success')
    except (StudentIDCardError, PrivateStorageError) as exc:
        flash(str(exc), 'error')
    finally:
        connection.close()
    return redirect(url_for('students.student_id_card_preview', admno=admno))


@students_bp.route('/students/id-cards/<admno>/<int:card_id>/revoke', methods=['POST'])
@tenant_required
def revoke_student_id_card(admno, card_id):
    connection = get_db_connection()
    try:
        service = _student_id_card_service(connection)
        _require_student_id_card_permission(service, 'card_revoke')
        service.revoke(admno=admno, card_id=card_id, actor_user_id=session['userNo'],
                       reason=request.form.get('reason'), ip_address=request.remote_addr)
        flash('Student card revoked.', 'success')
    except StudentIDCardError as exc:
        flash(str(exc), 'error')
    finally:
        connection.close()
    return redirect(url_for('students.student_id_card_preview', admno=admno))


@students_bp.route('/students/id-cards/<admno>/<int:card_id>/reprint', methods=['POST'])
@tenant_required
def reprint_student_id_card(admno, card_id):
    connection = get_db_connection()
    try:
        service = _student_id_card_service(connection)
        _require_student_id_card_permission(service, 'card_generate')
        card = service.get_card(admno, card_id)
        if not card:
            raise StudentIDCardError('Card not found for the active school.')
        if card['effective_status'] != 'ACTIVE':
            raise StudentIDCardError('Only a currently active card can be reprinted.')
        student_service = StudentService(connection, school_id=service.school_id)
        student = student_service.get_student_by_admno(admno)
        if not student:
            abort(404)
        student.update(student_service.get_student_class_info(admno) or {})
        photo_data = _id_card_photo_data(admno, service.school_id)
        if not photo_data:
            raise StudentIDCardError('The active passport photograph is unavailable; this card was not reprinted.')
        context = _id_card_render_record(student, service.get_config(), service.get_school_branding(),
                                         card, photo_data=photo_data)
        permissions = set(ID_CARD_PERMISSIONS) if (session.get('is_admin') or session.get('is_super_admin')) else service.permissions_for_user(session['userNo'])
        context.update({'single_card': True, 'card_permissions': permissions,
                        'student_id_cards': service.list_student_cards(admno)})
        response = _private_id_card_html('student_id_card_print.html', **context)
        service.reprint(admno=admno, card_id=card_id, actor_user_id=session['userNo'],
                        ip_address=request.remote_addr)
        flash('Existing card reprinted; card serial and identity are unchanged.', 'success')
        return response
    except (StudentIDCardError, PrivateStorageError) as exc:
        flash(str(exc), 'error')
        return redirect(url_for('students.student_id_card_preview', admno=admno))
    finally:
        connection.close()


@students_bp.route('/students/id-cards/verify/<card_token>', methods=['GET'])
@tenant_required
def verify_student_id_card(card_token):
    connection = get_db_connection()
    try:
        service = _student_id_card_service(connection)
        _require_student_id_card_permission(service, 'card_verify')
        card = service.find_by_token(card_token)
        if not card:
            response = make_response(render_template('student_id_card_verification.html', card=None,
                                                     verification_status='UNKNOWN'))
        else:
            response = make_response(render_template('student_id_card_verification.html', card=card,
                                                     verification_status=card['effective_status']))
        response.headers.update({'Cache-Control': 'private, no-store, max-age=0',
                                 'Pragma': 'no-cache', 'X-Content-Type-Options': 'nosniff',
                                 'Referrer-Policy': 'no-referrer', 'X-Frame-Options': 'DENY'})
        return response
    finally:
        connection.close()


@students_bp.route('/students/id-cards/print', methods=['POST'])
@tenant_required
def print_student_id_cards():
    connection = get_db_connection()
    try:
        service = _student_id_card_service(connection)
        _require_student_id_card_permission(service, 'card_generate')
        selected = list(dict.fromkeys(str(value).strip() for value in request.form.getlist('admno') if str(value).strip()))
        if not selected:
            flash('Select at least one student.', 'error')
            return redirect(url_for('students.student_id_cards_workspace'))
        if len(selected) > 100:
            flash('Select no more than 100 students for one print batch.', 'error')
            return redirect(url_for('students.student_id_cards_workspace'))
        try:
            allowed_students = service.get_students_by_admnos(selected)
        except StudentIDCardError:
            abort(404)
        config = service.get_config()
        branding = service.get_school_branding()
        records = []
        for admno in selected:
            student = allowed_students[admno]
            card_summary = next((item for item in service.list_student_cards(admno)
                                 if item['effective_status'] == 'ACTIVE'), None)
            card = service.get_card(admno, card_summary['id']) if card_summary else None
            try:
                photo_data = _id_card_photo_data(admno, service.school_id)
            except PrivateStorageError:
                if card:
                    flash('A private student photograph could not be loaded; issued cards were not printed.', 'error')
                    return redirect(url_for('students.student_id_cards_workspace'))
                photo_data = None
            if card and not photo_data:
                flash('An issued card has no accessible passport photograph; the batch was not printed.', 'error')
                return redirect(url_for('students.student_id_cards_workspace'))
            records.append(_id_card_render_record(student, config, branding, card, photo_data=photo_data))
        response = _private_id_card_html('student_id_card_print.html', card_records=records,
                                         config=config, branding=branding,
                                         logo_data=_id_card_logo_data(branding.get('logo')),
                                         single_card=False, card_permissions=set())
        html = response.get_data(as_text=True)
        if request.form.get('format') == 'pdf':
            from weasyprint import HTML
            pdf = HTML(string=html, base_url=current_app.root_path).write_pdf()
            response = make_response(pdf)
            response.headers['Content-Type'] = 'application/pdf'
            response.headers['Content-Disposition'] = 'attachment; filename="student-id-cards.pdf"'
            response.headers['Cache-Control'] = 'private, no-store, max-age=0'
            response.headers['Pragma'] = 'no-cache'
            response.headers['X-Content-Type-Options'] = 'nosniff'
            response.headers['X-Download-Options'] = 'noopen'
            response.headers['Referrer-Policy'] = 'no-referrer'
            return response
        return response
    finally:
        connection.close()


@students_bp.route('/students/id-cards/bulk-issue', methods=['POST'])
@tenant_required
def bulk_issue_student_id_cards():
    connection = get_db_connection()
    successes, errors = [], []
    try:
        service = _student_id_card_service(connection)
        _require_student_id_card_permission(service, 'card_bulk')
        selected = list(dict.fromkeys(str(value).strip() for value in request.form.getlist('admno') if str(value).strip()))
        if not selected or len(selected) > 100:
            flash('Select between 1 and 100 students for bulk issuance.', 'error')
            return redirect(url_for('students.student_id_cards_workspace'))
        try:
            service.get_students_by_admnos(selected)
        except StudentIDCardError:
            abort(404)
        for admno in selected:
            try:
                _require_id_card_photo_available(admno, service.school_id)
                service.issue(admno=admno, actor_user_id=session['userNo'],
                              expires_at=request.form.get('expires_at'), ip_address=request.remote_addr)
                successes.append(admno)
            except (StudentIDCardError, PrivateStorageError) as exc:
                errors.append(f'{admno}: {exc}')
        if successes:
            flash(f'Issued {len(successes)} student card(s).', 'success')
        if errors:
            flash('Some cards were not issued: ' + '; '.join(errors[:8]), 'error')
        return redirect(url_for('students.student_id_cards_workspace'))
    finally:
        connection.close()


@students_bp.route('/students/id-cards/reconcile-expired', methods=['POST'])
@tenant_required
def reconcile_expired_student_id_cards():
    connection = get_db_connection()
    try:
        service = _student_id_card_service(connection)
        _require_student_id_card_permission(service, 'card_configure')
        try:
            limit = int(request.form.get('limit', '100'))
            count = service.expire_due_cards(actor_user_id=session['userNo'], limit=limit)
            flash(f'Reconciled {count} expired student card(s).', 'success')
        except (StudentIDCardError, ValueError) as exc:
            flash(str(exc) or 'Enter a valid reconciliation limit.', 'error')
        return redirect(url_for('students.student_id_cards_workspace'))
    finally:
        connection.close()


@students_bp.route('/student/<admno>')
@login_required
def student_profile(admno):
    connection = get_db_connection()
    service = StudentService(connection)
    student = service.get_student_by_admno(admno)

    if not student:
        connection.close()
        flash("Student not found", "error")
        return redirect(url_for('students.students_list'))

    class_info = service.get_student_class_info(admno)
    if class_info:
        student.update(class_info)

    # Derived Age calculation
    dob = student.get('DoB') or student.get('dob')
    if dob:
        try:
            if isinstance(dob, (datetime, date)):
                dob_dt = dob
            else:
                dob_dt = datetime.strptime(str(dob).split(' ')[0], '%Y-%m-%d').date()
            today = date.today()
            student['age'] = today.year - dob_dt.year - ((today.month, today.day) < (dob_dt.month, dob_dt.day))
        except Exception:
            student['age'] = None
    else:
        student['age'] = None

    # Transport Route Info
    if student.get('route_id'):
        route_data = service.get_transport_route_by_id(student['route_id'])
        if route_data:
            student['transport_info'] = route_data.get('name')

    academic_history = service.get_student_academic_history(admno)
    can_view_uniforms = _student_profile_has_module_access(
        'inventory_uniform', school_id=service.school_id
    )
    issuance_history = service.get_uniform_history(admno) if can_view_uniforms else []
    subjects = service.get_enrolled_subjects(admno)
    siblings = service.get_siblings(student.get('parent_phone'), admno) if student.get('parent_phone') else []

    can_view_fees = _student_profile_has_module_access('fees', school_id=service.school_id)
    ledger_summary = service.get_fee_summary(admno) if can_view_fees else None
    total_billed = (ledger_summary['total_billed'] if ledger_summary else 0) or 0
    total_paid = (ledger_summary['total_paid'] if ledger_summary else 0) or 0
    outstanding_balance = (ledger_summary['current_balance'] if ledger_summary else 0) or 0
    fee_history = service.get_payment_history(admno) if can_view_fees else []

    # Aggregated termly fee statement
    if can_view_fees:
        fees_service = FeesService(connection, school_id=service.school_id)
        termly_fee_statement = fees_service.get_student_statement_summary(admno)
    else:
        termly_fee_statement = []

    exam_summaries = service.get_exam_summaries(admno)
    exam_service = ExamManagementService(connection, service.school_id)
    exam_ids = [summary.get('exam_id') for summary in exam_summaries]
    reportable_exam_ids = set()
    if session.get('is_admin') or session.get('is_super_admin'):
        reportable_exam_ids = {
            int(exam_id) for exam_id in exam_ids
            if exam_id is not None
        }
    elif exam_ids and session.get('userNo') is not None:
        reportable_exam_ids = ExamAccessService(
            connection,
            int(service.school_id),
            int(session['userNo']),
        ).get_student_report_exam_ids(admno, exam_ids)

    for summary in exam_summaries:
        scale_id = exam_service.get_class_grading_scale_id(student.get('classID'))
        grade_rec = exam_service.get_grade_for_mark(summary['mean_mark'], scale_id)
        summary['mean_grade'] = grade_rec['grade'] if grade_rec else '-'
        exam_id = summary.get('exam_id')
        summary['report_url'] = (
            url_for(
                'exams.student_report_card',
                exam_id=int(exam_id),
                student_id=admno,
            )
            if exam_id is not None and int(exam_id) in reportable_exam_ids
            else None
        )

    attendance_data = {'counts': {}, 'total_records': 0, 'records': []}
    can_view_attendance = bool(session.get('is_admin', False))
    can_edit_student = bool(session.get('is_admin', False))
    can_manage_student_status = bool(session.get('is_admin', False))
    status_history = (
        service.get_student_status_history(admno, limit=10)
        if can_manage_student_status else []
    )
    attendance_start_input = ''
    attendance_end_input = ''
    attendance_filter_error = None
    if can_view_attendance:
        attendance_start_input = (request.args.get('attendance_start_date') or '').strip()
        attendance_end_input = (request.args.get('attendance_end_date') or '').strip()
        attendance_start_date, attendance_end_date, attendance_filter_error = _parse_optional_attendance_period(
            attendance_start_input, attendance_end_input
        )
        if not attendance_filter_error:
            attendance_data = AttendanceService(
                connection, school_id=service.school_id
            ).get_student_attendance(
                student.get('AdmNo'),
                start_date=attendance_start_date,
                end_date=attendance_end_date,
                limit=30,
            )

    activity_timeline = build_profile_activity_timeline(
        admission_date=student.get('Date_Adm'),
        academic_history=academic_history,
        payment_history=fee_history,
        uniform_history=issuance_history,
        subjects=subjects,
        attendance_records=attendance_data.get('records'),
        status_history=status_history,
        include_attendance=can_view_attendance,
        include_status_history=can_manage_student_status,
        limit=50,
    )

    profile_tabs = {'overview', 'activity', 'academic', 'subjects', 'exams'}
    id_card_service = _student_id_card_service(connection, service.school_id)
    id_card_permissions = set()
    student_id_cards = []
    student_id_card_histories = {}
    id_card_workspace_error = None
    try:
        if session.get('is_admin') or session.get('is_super_admin'):
            id_card_permissions = set(ID_CARD_PERMISSIONS)
        elif session.get('userNo') and _student_profile_has_module_access('students', service.school_id):
            id_card_permissions = id_card_service.permissions_for_user(session.get('userNo'))
        if 'card_view' in id_card_permissions:
            profile_tabs.add('id-cards')
            student_id_cards = id_card_service.list_student_cards(admno)
            student_id_card_histories = {
                int(card['id']): id_card_service.history(admno, card['id'])
                for card in student_id_cards
            }
    except DatabaseError as exc:
        id_card_permissions = set()
        id_card_workspace_error = (
            'Student ID card setup is incomplete. Contact an administrator to apply the required database migration.'
            if isinstance(exc, ProgrammingError) and exc.args and exc.args[0] == 1146
            else 'Student ID card records are temporarily unavailable. Contact an administrator.'
        )
        current_app.logger.error('Student ID card database operation failed (error code %s).',
                                 exc.args[0] if exc.args else 'unknown')
    document_permissions = set()
    student_documents = []
    document_categories = []
    has_student_photo = False
    document_workspace_error = None
    try:
        document_service = _student_document_service(connection, service.school_id)
        document_permissions = (
            document_service.permissions_for_user(session.get('userNo'))
            if session.get('userNo') and _student_profile_has_module_access('students', service.school_id)
            else set()
        )
        if session.get('is_super_admin', False):
            document_permissions = set(DOCUMENT_PERMISSIONS)
        if document_permissions & {'view', 'upload', 'replace', 'verify', 'archive', 'download'}:
            has_student_photo = document_service.current_photo(admno) is not None
            profile_tabs.add('documents')
            if 'view' in document_permissions:
                student_documents = document_service.list_documents(admno)
                document_categories = [category for category in document_service.get_categories()
                                       if category['category_code'] != PHOTO_CATEGORY]
    except PrivateStorageError:
        document_workspace_error = 'Secure student document storage is currently unavailable. Other profile information remains available.'
        current_app.logger.warning('Student document storage is unavailable for the active school.')
    except DatabaseError as exc:
        document_workspace_error = (
            'Student document setup is incomplete. Contact an administrator to apply the required database migration.'
            if isinstance(exc, ProgrammingError) and exc.args and exc.args[0] == 1146
            else 'Student document records are temporarily unavailable. Contact an administrator.'
        )
        current_app.logger.error('Student document database operation failed (error code %s).',
                                 exc.args[0] if exc.args else 'unknown')
    if can_view_fees:
        profile_tabs.add('fees')
    if can_view_uniforms:
        profile_tabs.add('uniform')
    if can_view_attendance:
        profile_tabs.add('attendance')
    active_profile_tab = request.args.get('profile_tab', 'overview')
    if active_profile_tab not in profile_tabs:
        active_profile_tab = 'overview'

    connection.close()
    return render_template('student_profile.html',
                         student=student, academic_history=academic_history, issuance_history=issuance_history,
                         subjects=subjects, siblings=siblings, fee_history=fee_history, exam_summaries=exam_summaries,
                         total_paid=total_paid, total_billed=total_billed, outstanding_balance=outstanding_balance,
                          termly_fee_statement=termly_fee_statement, attendance_data=attendance_data,
                          attendance_start_date=attendance_start_input, attendance_end_date=attendance_end_input,
                          attendance_filter_error=attendance_filter_error, active_profile_tab=active_profile_tab,
                          activity_timeline=activity_timeline,
                          can_view_fees=can_view_fees,
                          can_view_uniforms=can_view_uniforms,
                          can_edit_student=can_edit_student,
                          can_view_attendance=can_view_attendance,
                          can_manage_student_status=can_manage_student_status,
                          status_history=status_history,
                          document_permissions=document_permissions,
                          student_documents=student_documents,
                          document_categories=document_categories,
                          id_card_permissions=id_card_permissions,
                          student_id_cards=student_id_cards,
                          student_id_card_histories=student_id_card_histories,
                          id_card_workspace_error=id_card_workspace_error,
                          has_student_photo=has_student_photo,
                          document_workspace_error=document_workspace_error,
                          format_profile_date=format_admission_register_date,
                          display_student_status=display_student_status,
                          now=datetime.now())

@students_bp.route('/api/detect-siblings')
@login_required
def detect_siblings():
    phone = request.args.get('phone', '').strip()
    if not phone:
        return jsonify({'siblings': [], 'parent': None})
    connection = get_db_connection()
    service = StudentService(connection)
    try:
        siblings, parent = service.get_parent_info_and_siblings_by_phone(phone)
        return jsonify({'siblings': siblings, 'parent': parent})
    finally:
        connection.close()

@students_bp.route('/api/search_parents')
@login_required
def search_parents():
    q = request.args.get('q', '').strip()
    if not q:
        return jsonify([])
    connection = get_db_connection()
    service = StudentService(connection)
    try:
        return jsonify(service.search_parents(q))
    finally:
        connection.close()

@students_bp.route('/student/<admno>/toggle_status', methods=['POST'])
@admin_required
def toggle_student_status(admno):
    reason = (request.form.get('reason') or '').strip()
    if not reason:
        flash("Enter a reason before changing the student status.", "error")
        return redirect(url_for('students.student_profile', admno=admno))
    if len(reason) > 500:
        flash("The status change reason must be 500 characters or fewer.", "error")
        return redirect(url_for('students.student_profile', admno=admno))

    connection = get_db_connection()
    service = StudentService(connection)
    try:
        new_status = service.toggle_status(
            admno,
            reason=reason,
            changed_by=session.get('userNo'),
        )
        if new_status is None:
            flash("Student not found", "error")
            return redirect(url_for('students.students_list'))
        flash(f"Student {'blocked' if new_status == 'YES' else 'unblocked'} successfully.", "success")
    except Exception as e:
        flash(f"Error updating status: {str(e)}", "error")
    finally:
        connection.close()
    return redirect(url_for('students.student_profile', admno=admno))

@students_bp.route('/student/<admno>/statement')
@login_required
def student_fee_statement(admno):
    if not _student_profile_has_module_access('fees'):
        flash('You do not have access to the Fees module.', 'error')
        return redirect(url_for('students.student_profile', admno=admno))
    return redirect(url_for('fees.student_statement', admno=admno))

@students_bp.route('/api/search_students_fees')
@login_required
def search_students_fees():
    q = request.args.get('q', '').strip()
    if not q:
        return jsonify([])
    connection = get_db_connection()
    service = StudentService(connection)
    try:
        return jsonify(service.search_students(q))
    except Exception:
        current_app.logger.exception('Bursar student lookup failed')
        return jsonify({
            'success': False,
            'message': 'Unable to search students. Please try again later.',
        }), 500
    finally:
        connection.close()

@students_bp.route('/admin/student_subjects_select', methods=['GET'])
@login_required
@admin_required
def student_subjects_select():
    connection = get_db_connection()
    service = StudentService(connection)
    try:
        students = service.get_students_for_subject_enrollment()
        return render_template('student_subjects_select.html', students=students)
    finally:
        connection.close()

@students_bp.route('/admin/student/subjects/select', methods=['GET'])
@login_required
@admin_required
def select_student_for_subjects():
    q = request.args.get('q', '').strip()
    if not q:
        return render_template('enroll_student_subjects_select.html', students=[], q=q)
    connection = get_db_connection()
    service = StudentService(connection)
    try:
        students = service.search_students_for_subjects(q)
        return render_template('enroll_student_subjects_select.html', students=students, q=q)
    finally:
        connection.close()

@students_bp.route('/admin/student/<int:student_id>/subjects', methods=['GET', 'POST'])
@login_required
@admin_required
def enroll_student_subjects(student_id):
    connection = get_db_connection()
    service = StudentService(connection)
    class_service = ClassManagementService(connection, school_id=service.school_id)

    if request.method == 'POST':
        try:
            class_allocation_id = _required_int(request.form.get('class_allocation_id'), 'class_allocation_id')
            subject_ids = [_required_int(sid, 'subject_id') for sid in request.form.getlist('subject_ids')]
            class_service.enroll_student_in_subjects(class_allocation_id=class_allocation_id, subject_ids=subject_ids)
            flash('Student enrolled in subjects', 'success')
            return redirect(url_for('classes.manage_classes'))
        except ValueError as e:
            flash(f'Error enrolling student: {str(e)}', 'error')
        except Exception as e:
            flash(f'Error enrolling student: {str(e)}', 'error')
        finally:
            connection.close()
        return redirect(url_for('students.students_list'))

    # GET
    try:
        allocation = service.get_current_allocation(student_id)
        if not allocation:
            flash('No current class allocation found', 'error')
            return redirect(url_for('students.students_list'))

        available_subjects = service.get_available_subjects_for_class(allocation['class_id'])
        enrolled_subject_ids = service.get_enrolled_subject_ids(allocation['id'])

        return render_template('enroll_student_subjects.html',
                             student_id=student_id,
                             allocation=allocation,
                             available_subjects=available_subjects,
                             enrolled_subject_ids=enrolled_subject_ids)
    finally:
        connection.close()

@students_bp.route('/api/class/<int:class_id>/add-students', methods=['POST'])
@login_required
@admin_required
def api_add_students(class_id):
    data = request.get_json(silent=True) or {}
    student_ids = data.get('student_ids')
    if not isinstance(student_ids, list) or not student_ids:
        return jsonify({'success': False, 'message': 'student_ids must be a non-empty list.'}), 400
    connection = get_db_connection()
    class_service = ClassManagementService(connection)
    try:
        count = class_service.allocate_students_to_class(
            class_id,
            [int(sid) for sid in student_ids],
            changed_by=session.get('userNo'),
        )
        return jsonify({'success': True, 'message': f'Successfully added {count} students'})
    except ValueError as e:
        return jsonify({'success': False, 'message': str(e)}), 400
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)}), 500
    finally:
        connection.close()

@students_bp.route('/api/student/<int:allocation_id>/subjects', methods=['GET'])
@login_required
@admin_required
def api_get_student_subjects(allocation_id):
    connection = get_db_connection()
    service = StudentService(connection)
    try:
        enrolled = service.get_enrolled_subject_ids(allocation_id)
        return jsonify({'success': True, 'enrolled_subject_ids': enrolled})
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)}), 500
    finally:
        connection.close()

@students_bp.route('/api/student/subjects/update', methods=['POST'])
@login_required
@admin_required
def api_update_student_subjects():
    data = request.get_json(silent=True) or {}
    if 'allocation_id' not in data:
        return jsonify({'success': False, 'message': 'allocation_id is required.'}), 400
    subject_ids = data.get('subject_ids')
    if not isinstance(subject_ids, list):
        return jsonify({'success': False, 'message': 'subject_ids must be a list.'}), 400
    connection = get_db_connection()
    class_service = ClassManagementService(connection)
    try:
        allocation_id = _required_int(data.get('allocation_id'), 'allocation_id')
        class_service.replace_student_subject_enrollments(allocation_id, [_required_int(sid, 'subject_id') for sid in subject_ids])
        return jsonify({'success': True, 'message': 'Student subjects updated successfully'})
    except (TypeError, ValueError) as e:
        return jsonify({'success': False, 'message': str(e)}), 400
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)}), 500
    finally:
        connection.close()

@students_bp.route('/api/class/remove-student/<int:allocation_id>', methods=['POST'])
@login_required
@admin_required
def api_remove_student(allocation_id):
    connection = get_db_connection()
    class_service = ClassManagementService(connection)
    try:
        class_service.remove_student_from_class(allocation_id)
        return jsonify({'success': True, 'message': 'Student removed from class'})
    except ValueError as e:
        return jsonify({'success': False, 'message': str(e)}), 400
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)}), 500
    finally:
        connection.close()
@students_bp.route('/print_admission_form/<admno>')
@login_required
def print_admission_form(admno):
    """Generate printable admission form."""
    connection = get_db_connection()
    service = StudentService(connection)

    try:
        # 1. Fetch student and basic info
        student_res = service.get_admission_form_profile(admno)

        if not student_res:
            flash("Student not found", "error")
            return redirect(url_for('index'))

        # Helper for date conversion
        def to_date(date_val):
            if not date_val: return None
            if isinstance(date_val, (datetime, date)): return date_val
            try:
                return datetime.strptime(str(date_val), '%Y-%m-%d')
            except:
                try:
                    return datetime.strptime(str(date_val).split(' ')[0], '%Y-%m-%d')
                except:
                    return None

        # Map to template expectations
        student = {
            'admno': student_res['AdmNo'],
            'Fullname': student_res['Fullname'].strip().replace('  ', ' ') if student_res['Fullname'] else "Unnamed Student",
            'Sex': student_res['Sex'],
            'DOB': to_date(student_res['DoB']),
            'AdmissionDate': to_date(student_res['Date_Adm']),
            'CurrentClass': student_res['class_name'] or 'Not Assigned',
            'Stream': student_res['stream'],
            'Category': student_res['category'],
            'Nationality': student_res.get('Nationality', 'Kenyan')
        }

        # 2. Parent Info
        parent = service.get_parent_contact_for_student(admno, student_res['parentID'])

        # 3. Route Info
        route = None
        if student_res['route_name']:
            route = {
                'name': student_res['route_name'],
                'amount': student_res['route_amount']
            }

        # 4. Siblings
        siblings = []
        if student_res['parentID'] and str(student_res['parentID']) != '0':
            sib_res = service.get_sibling_profiles(student_res['parentID'], admno)
            for sib in sib_res:
                siblings.append({
                    'Fullname': sib['Fullname'].strip().replace('  ', ' ') if sib['Fullname'] else "Sibling",
                    'CurrentClass': sib['class_name'] or 'N/A'
                })

        current_year = datetime.now().year

        return render_template('print_admission_form.html',
                            student=student,
                            parent=parent or {},
                            route=route,
                            siblings=siblings,
                            current_year=current_year)
    finally:
        connection.close()
