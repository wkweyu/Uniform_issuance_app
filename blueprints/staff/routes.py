import csv
import io

import pymysql
from flask import Blueprint, Response, flash, redirect, render_template, request, session, url_for

from core.db import get_db_connection
from core.permissions import admin_required, super_admin_required
from .services import StaffError, StaffService


staff_bp = Blueprint('staff', __name__, url_prefix='/staff')


def _service():
    connection = get_db_connection()
    return connection, StaffService(
        connection, session.get('school_id'), session.get('userNo')
    )


def _parse_staff_csv(contents):
    try:
        text = contents.decode('utf-8-sig')
        reader = csv.DictReader(io.StringIO(text, newline=''))
    except (UnicodeDecodeError, csv.Error) as exc:
        raise StaffError('Unable to read the upload as a UTF-8 CSV file.') from exc

    aliases = {
        'staffid': 'staff_id',
        'first_name': 'firstname',
        'last_name': 'surname',
        'position': 'job_title',
        'role': 'staff_type',
    }
    header_names = [aliases.get((name or '').strip().lower(), (name or '').strip().lower())
                    for name in (reader.fieldnames or [])]
    if not {'surname', 'firstname'}.issubset(header_names):
        raise StaffError('CSV needs surname and firstname columns. See the sample headers above.')

    rows = []
    errors = []
    for row_number, source_row in enumerate(reader, start=2):
        if row_number > 502:
            raise StaffError('A single upload can contain at most 500 staff rows.')
        normalized_row = {}
        for key, value in source_row.items():
            if key is None:
                continue
            normalized_key = aliases.get((key or '').strip().lower(), (key or '').strip().lower())
            normalized_row[normalized_key] = (value or '').strip()
        if not any(normalized_row.values()):
            continue
        staff_type = (normalized_row.get('staff_type') or 'support').lower()
        if staff_type not in ('teacher', 'support'):
            errors.append((row_number, 'staff_type must be teacher or support'))
            continue
        rows.append((row_number, normalized_row, staff_type))
    return rows, errors


@staff_bp.route('/')
@admin_required
def directory():
    connection, service = _service()
    try:
        staff_rows = service.list_staff(request.args.get('q', ''))
        return render_template(
            'staff/directory.html',
            staff_rows=staff_rows,
            search=request.args.get('q', ''),
        )
    finally:
        connection.close()


@staff_bp.route('/new', methods=['GET', 'POST'])
@admin_required
def new_staff():
    form_data = {}
    if request.method == 'POST':
        form_data = request.form
        connection, service = _service()
        try:
            staff_type = request.form.get('staff_type', 'support')
            if staff_type not in ('teacher', 'support'):
                raise StaffError('Select Teacher or Support staff.')
            membership_id, identity_exists, staff_id = service.create_membership(
                staff_id=request.form.get('staff_id'),
                surname=request.form.get('surname'),
                firstname=request.form.get('firstname'),
                initials=request.form.get('initials'),
                phone1=request.form.get('phone1'),
                phone2=request.form.get('phone2'),
                job_title=request.form.get('job_title'),
                department=request.form.get('department'),
                is_teacher=staff_type == 'teacher',
                start_date=request.form.get('start_date'),
            )
            if identity_exists:
                message = 'School membership added. The existing shared identity was not changed.'
            elif not request.form.get('staff_id', '').strip():
                message = f'Staff profile created with generated staff ID {staff_id}.'
            else:
                message = f'Staff profile and school membership created with staff ID {staff_id}.'
            flash(message, 'success')
            return redirect(url_for('staff.staff_detail', membership_id=membership_id))
        except StaffError as exc:
            flash(str(exc), 'error')
        except pymysql.err.IntegrityError:
            flash('That staff ID or school membership already exists. Check the ID and try again.', 'error')
        finally:
            connection.close()
    return render_template('staff/new.html', form_data=form_data)


@staff_bp.route('/bulk-import', methods=['POST'])
@admin_required
def bulk_import():
    upload = request.files.get('staff_csv')
    if not upload or not upload.filename:
        flash('Choose a CSV file to import.', 'error')
        return redirect(url_for('staff.new_staff'))
    if request.content_length and request.content_length > 2_000_000:
        flash('The CSV upload must be smaller than 2 MB.', 'error')
        return redirect(url_for('staff.new_staff'))

    try:
        contents = upload.stream.read(2_000_001)
        if len(contents) > 2_000_000:
            raise StaffError('The CSV upload must be smaller than 2 MB.')
        rows, errors = _parse_staff_csv(contents)
    except csv.Error:
        flash('Unable to read the upload as a UTF-8 CSV file.', 'error')
        return redirect(url_for('staff.new_staff'))
    except StaffError as exc:
        flash(str(exc), 'error')
        return redirect(url_for('staff.new_staff'))

    if not rows and not errors:
        flash('The CSV has no staff rows to import.', 'error')
        return redirect(url_for('staff.new_staff'))

    connection, service = _service()
    imported = 0
    generated_ids = []
    try:
        for row_number, row, staff_type in rows:
            try:
                _membership_id, _identity_exists, staff_id = service.create_membership(
                    staff_id=row.get('staff_id'),
                    surname=row.get('surname'),
                    firstname=row.get('firstname'),
                    initials=row.get('initials'),
                    phone1=row.get('phone1'),
                    phone2=row.get('phone2'),
                    job_title=row.get('job_title'),
                    department=row.get('department'),
                    is_teacher=staff_type == 'teacher',
                    start_date=row.get('start_date'),
                )
                imported += 1
                if not row.get('staff_id'):
                    generated_ids.append(staff_id)
            except StaffError as exc:
                errors.append((row_number, str(exc)))
            except pymysql.MySQLError:
                errors.append((row_number, 'Database could not save this row; verify its ID and staff data'))
    finally:
        connection.close()

    return render_template(
        'staff/import_result.html',
        imported=imported,
        generated_ids=generated_ids,
        errors=errors,
        attempted=imported + len(errors),
    )


@staff_bp.route('/bulk-import/template', methods=['GET'])
@admin_required
def bulk_import_template():
    template_csv = (
        'staff_id,surname,firstname,initials,phone1,phone2,job_title,department,staff_type,start_date\r\n'
    )
    return Response(
        template_csv,
        mimetype='text/csv',
        headers={'Content-Disposition': 'attachment; filename=staff_import_template.csv'},
    )


@staff_bp.route('/<int:membership_id>')
@admin_required
def staff_detail(membership_id):
    connection, service = _service()
    try:
        try:
            membership = service.get_membership(membership_id)
        except StaffError as exc:
            flash(str(exc), 'error')
            return redirect(url_for('staff.directory'))
        unlinked_users = (
            service.unlinked_users(membership_id)
            if not membership['user_id'] else []
        )
        return render_template(
            'staff/detail.html',
            membership=membership,
            unlinked_users=unlinked_users,
        )
    finally:
        connection.close()


@staff_bp.route('/<int:membership_id>/employment', methods=['POST'])
@admin_required
def update_employment(membership_id):
    connection, service = _service()
    try:
        service.update_employment(
            membership_id=membership_id,
            job_title=request.form.get('job_title'),
            department=request.form.get('department'),
            is_teacher=request.form.get('is_teacher') == 'on',
            status=request.form.get('status'),
            start_date=request.form.get('start_date'),
            end_date=request.form.get('end_date'),
        )
        flash('School employment record updated.', 'success')
    except StaffError as exc:
        flash(str(exc), 'error')
    finally:
        connection.close()
    return redirect(url_for('staff.staff_detail', membership_id=membership_id))


@staff_bp.route('/<int:membership_id>/login', methods=['POST'])
@admin_required
def link_login(membership_id):
    connection, service = _service()
    try:
        action = request.form.get('login_action')
        if action == 'create':
            service.link_login(
                membership_id,
                username=request.form.get('username'),
                password=request.form.get('password'),
            )
            flash('School login created and linked.', 'success')
        elif action == 'link':
            service.link_login(
                membership_id,
                user_id=request.form.get('user_id'),
            )
            flash('Existing school login linked.', 'success')
        else:
            raise StaffError('Select whether to create or link a login account.')
    except StaffError as exc:
        flash(str(exc), 'error')
    finally:
        connection.close()
    return redirect(url_for('staff.staff_detail', membership_id=membership_id))


@staff_bp.route('/<int:membership_id>/login/status', methods=['POST'])
@admin_required
def update_login_status(membership_id):
    connection, service = _service()
    try:
        active = request.form.get('active') == '1'
        service.set_login_active(membership_id, active)
        flash('Linked login status updated for this school.', 'success')
    except StaffError as exc:
        flash(str(exc), 'error')
    finally:
        connection.close()
    return redirect(url_for('staff.staff_detail', membership_id=membership_id))


@staff_bp.route('/<int:membership_id>/identity', methods=['POST'])
@super_admin_required
def update_global_identity(membership_id):
    connection, service = _service()
    try:
        membership = service.get_membership(membership_id)
        service.update_global_identity(
            membership['staff_id'],
            surname=request.form.get('surname'),
            firstname=request.form.get('firstname'),
            initials=request.form.get('initials'),
            phone1=request.form.get('phone1'),
            phone2=request.form.get('phone2'),
        )
        flash('Shared identity updated and audited.', 'success')
    except StaffError as exc:
        flash(str(exc), 'error')
    finally:
        connection.close()
    return redirect(url_for('staff.staff_detail', membership_id=membership_id))


@staff_bp.route('/admin/reconciliation')
@super_admin_required
def reconciliation():
    connection, service = _service()
    try:
        summary = service.reconciliation_summary()
        return render_template('staff/reconciliation.html', summary=summary)
    finally:
        connection.close()
