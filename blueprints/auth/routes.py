from flask import Blueprint, render_template, request, redirect, url_for, flash, session, current_app
from core.permissions import login_required, admin_required, super_admin_required
from datetime import datetime, timedelta
from .services import AuthService
import os

auth_bp = Blueprint('auth', __name__)

@auth_bp.route('/login', methods=['GET', 'POST'])
def login():
    if 'userNo' in session:
        return redirect(url_for('index'))

    next_url = request.args.get('next')
    # Only allow relative paths for next_url
    if next_url and not next_url.startswith('/'):
        next_url = None

    if request.method == 'POST':
        service = AuthService()
        school_code = request.form.get('school_code')
        username = request.form.get('username')
        password = request.form.get('password')

        user, school_or_error = service.authenticate(school_code, username, password)

        if user:
            school = school_or_error
            # A browser session must never carry school and platform identities
            # at the same time.
            session.clear()
            session['userNo'] = user.userNo
            session['username'] = user.username
            session['staff_id'] = user.StaffID
            session['is_admin'] = bool(user.TA)
            session['is_super_admin'] = bool(user.TA == 2)
            session['school_id'] = school.id
            session['school_code'] = school.code
            session['school_name'] = school.name
            session['logged_in'] = True
            session.permanent = True
            current_app.permanent_session_lifetime = timedelta(hours=8)
            flash(f"Welcome {user.username}", "success")
            return redirect(next_url or url_for('index'))
        else:
            flash(school_or_error, "error")
            return redirect(url_for('auth.login', next=next_url))

    return render_template('login.html')

@auth_bp.route('/logout')
def logout():
    session.clear()
    flash("Logged out successfully.", "success")
    return redirect(url_for('auth.login'))

@auth_bp.route('/admin_settings')
@login_required
@admin_required
def admin_settings():
    """School-level admin settings hub page."""
    return render_template('admin_settings.html')


@auth_bp.route('/school_profile', methods=['GET', 'POST'])
@login_required
@admin_required
def school_profile():
    """Edit school name, logo, contact details."""
    from core.db import get_db_connection
    import pymysql
    school_id = session.get('school_id')
    connection = get_db_connection()
    try:
        with connection.cursor(pymysql.cursors.DictCursor) as cursor:
            # Ensure school_settings row exists
            cursor.execute("SELECT * FROM school_settings WHERE school_id = %s", (school_id,))
            settings = cursor.fetchone()
            if not settings:
                cursor.execute(
                    "INSERT INTO school_settings (school_id, school_name) "
                    "SELECT id, name FROM schools WHERE id = %s", (school_id,))
                connection.commit()
                cursor.execute("SELECT * FROM school_settings WHERE school_id = %s", (school_id,))
                settings = cursor.fetchone()

            if request.method == 'POST':
                school_name = request.form.get('school_name', '').strip()
                address = request.form.get('address', '').strip()
                phone = request.form.get('phone', '').strip()
                email = request.form.get('email', '').strip()
                website = request.form.get('website', '').strip()
                motto = request.form.get('motto', '').strip()
                currency = request.form.get('currency', 'KES').strip()
                payment_details = {
                    'bank_name': request.form.get('bank_name', '').strip(),
                    'bank_branch': request.form.get('bank_branch', '').strip(),
                    'bank_account_name': request.form.get('bank_account_name', '').strip(),
                    'bank_account_number': request.form.get('bank_account_number', '').strip(),
                    'paybill_number': request.form.get('paybill_number', '').strip(),
                    'paybill_account': request.form.get('paybill_account', '').strip(),
                    'payment_instructions': request.form.get('payment_instructions', '').strip(),
                }
                payment_field_limits = {
                    'bank_name': 100,
                    'bank_branch': 100,
                    'bank_account_name': 150,
                    'bank_account_number': 50,
                    'paybill_number': 50,
                    'paybill_account': 100,
                    'payment_instructions': 4000,
                }
                too_long_field = next(
                    (
                        field for field, value in payment_details.items()
                        if len(value) > payment_field_limits[field]
                    ),
                    None,
                )
                if too_long_field:
                    flash(
                        f"{too_long_field.replace('_', ' ').capitalize()} is too long.",
                        'error',
                    )
                    return redirect(url_for('auth.school_profile'))

                logo_path = settings.get('logo') or ''

                # Handle logo upload
                logo_file = request.files.get('logo')
                if logo_file and logo_file.filename:
                    allowed = {'png', 'jpg', 'jpeg', 'gif', 'webp', 'svg'}
                    ext = logo_file.filename.rsplit('.', 1)[-1].lower() if '.' in logo_file.filename else ''
                    if ext not in allowed:
                        flash('Invalid image format. Use PNG, JPG, GIF, WebP, or SVG.', 'error')
                        return redirect(url_for('auth.school_profile'))
                    # Limit to 2MB
                    logo_file.seek(0, 2)
                    size = logo_file.tell()
                    logo_file.seek(0)
                    if size > 2 * 1024 * 1024:
                        flash('Logo must be under 2 MB.', 'error')
                        return redirect(url_for('auth.school_profile'))

                    filename = f"school_{school_id}_logo.{ext}"
                    upload_dir = os.path.join(current_app.static_folder, 'uploads', 'logos')
                    os.makedirs(upload_dir, exist_ok=True)
                    save_path = os.path.join(upload_dir, filename)
                    logo_file.save(save_path)
                    logo_path = f"uploads/logos/{filename}"

                cursor.execute(
                    "UPDATE school_settings SET school_name=%s, address=%s, phone=%s, "
                    "email=%s, website=%s, logo=%s, currency=%s, bank_name=%s, "
                    "bank_branch=%s, bank_account_name=%s, bank_account_number=%s, "
                    "paybill_number=%s, paybill_account=%s, payment_instructions=%s "
                    "WHERE school_id=%s",
                    (
                        school_name, address, phone, email, website, logo_path, currency,
                        payment_details['bank_name'], payment_details['bank_branch'],
                        payment_details['bank_account_name'], payment_details['bank_account_number'],
                        payment_details['paybill_number'], payment_details['paybill_account'],
                        payment_details['payment_instructions'], school_id,
                    ),
                )
                # Also update schools.name for session consistency
                cursor.execute("UPDATE schools SET name=%s WHERE id=%s", (school_name, school_id))
                connection.commit()

                # Update session cache
                session['school_name'] = school_name
                session.pop('_school_settings', None)  # clear cached settings

                flash('School profile updated.', 'success')
                return redirect(url_for('auth.school_profile'))

        return render_template('school_profile.html', settings=settings)
    finally:
        connection.close()


@auth_bp.route('/manage_users', methods=['GET', 'POST'])
@login_required
@admin_required
def manage_users():
    service = AuthService()
    school_id = session.get('school_id')
    
    if request.method == 'POST':
        action = request.form.get('action')
        try:
            if action == 'create':
                service.create_user(
                    school_id=school_id,
                    username=request.form.get('username'),
                    password=request.form.get('password'),
                    staff_id=None,
                    is_admin=bool(request.form.get('is_admin')),
                    email=request.form.get('email'),
                )
                flash("User created successfully.", "success")
            elif action == 'set_email':
                from models import User, db
                email = (request.form.get('email') or '').strip().lower() or None
                user_id = request.form.get('user_id', type=int)
                target = User.query.filter_by(userNo=user_id, school_id=school_id).first()
                if not target:
                    raise ValueError('User not found in this school.')
                if email and User.query.filter(
                    User.school_id == school_id,
                    User.userNo != target.userNo,
                    db.func.lower(User.email) == email,
                ).first():
                    raise ValueError('Email address is already assigned to another user in this school.')
                target.email = email
                db.session.commit()
                flash('Recovery email updated.', 'success')
            elif action == 'delete':
                user_id = request.form.get('user_id')
                service.delete_user(user_id, school_id)
                flash("User deleted successfully.", "success")
        except Exception as e:
            flash(str(e), "error")
            
    users = service.get_users(school_id)
    return render_template('manage_users.html', users=users)


@auth_bp.route('/manage_users/<int:user_id>/modules', methods=['GET', 'POST'])
@login_required
@admin_required
def manage_user_modules(user_id):
    """Assign module-level access to a school user."""
    from core.db import get_db_connection
    from platform_bp.config.modules import MODULE_CATALOG

    school_id = session.get('school_id')
    service = AuthService()

    # Verify user belongs to this school
    from models import User
    target_user = User.query.filter_by(userNo=user_id, school_id=school_id).first()
    if not target_user:
        flash("User not found.", "error")
        return redirect(url_for('auth.manage_users'))

    if request.method == 'POST':
        selected_modules = request.form.getlist('modules')
        selected_document_permissions = request.form.getlist('student_document_permissions')
        allowed_document_permissions = {'view', 'upload', 'replace', 'verify', 'archive', 'download'}
        selected_document_permissions = sorted(set(selected_document_permissions) & allowed_document_permissions)
        selected_id_card_permissions = request.form.getlist('student_id_card_permissions')
        allowed_id_card_permissions = {
            'card_view', 'card_generate', 'card_issue', 'card_bulk', 'card_replace',
            'card_revoke', 'card_configure', 'card_verify',
        }
        selected_id_card_permissions = sorted(set(selected_id_card_permissions) & allowed_id_card_permissions)
        connection = get_db_connection()
        try:
            with connection.cursor() as cursor:
                # Clear existing grants
                cursor.execute(
                    "DELETE FROM user_module_access WHERE user_id = %s AND school_id = %s",
                    (user_id, school_id),
                )
                # Insert new grants
                for code in selected_modules:
                    cursor.execute(
                        "INSERT INTO user_module_access (user_id, school_id, module_code, granted_by) "
                        "VALUES (%s, %s, %s, %s)",
                        (user_id, school_id, code, session.get('userNo')),
                    )
                # Sensitive student records are default-deny and separately granted per action.
                cursor.execute(
                    "SELECT permission_code FROM student_document_permissions "
                    "WHERE user_id = %s AND school_id = %s FOR UPDATE",
                    (user_id, school_id),
                )
                current_document_permissions = {row['permission_code'] for row in cursor.fetchall()}
                next_document_permissions = (
                    (set(selected_document_permissions) | set(selected_id_card_permissions))
                    if 'students' in selected_modules else set()
                )
                actor_id = session.get('userNo')
                for permission_code in sorted(current_document_permissions - next_document_permissions):
                    cursor.execute(
                        "INSERT INTO student_document_permission_events "
                        "(school_id, user_id, permission_code, event_type, changed_by) "
                        "VALUES (%s, %s, %s, 'REVOKED', %s)",
                        (school_id, user_id, permission_code, actor_id),
                    )
                for permission_code in sorted(next_document_permissions - current_document_permissions):
                    cursor.execute(
                        "INSERT INTO student_document_permission_events "
                        "(school_id, user_id, permission_code, event_type, changed_by) "
                        "VALUES (%s, %s, %s, 'GRANTED', %s)",
                        (school_id, user_id, permission_code, actor_id),
                    )
                cursor.execute(
                    "DELETE FROM student_document_permissions WHERE user_id = %s AND school_id = %s",
                    (user_id, school_id),
                )
                if 'students' in selected_modules:
                    for permission_code in sorted(next_document_permissions):
                        cursor.execute(
                            "INSERT INTO student_document_permissions "
                            "(user_id, school_id, permission_code, granted_by) VALUES (%s, %s, %s, %s)",
                            (user_id, school_id, permission_code, session.get('userNo')),
                        )
            connection.commit()
            flash(f"Module access updated for {target_user.username}.", "success")
        except Exception as e:
            connection.rollback()
            flash(f"Error updating module access: {e}", "error")
        finally:
            connection.close()
        return redirect(url_for('auth.manage_user_modules', user_id=user_id))

    # GET: load current grants
    connection = get_db_connection()
    document_permissions = set()
    try:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT module_code FROM user_module_access WHERE user_id = %s AND school_id = %s",
                (user_id, school_id),
            )
            granted = {r['module_code'] for r in cursor.fetchall()}
            cursor.execute(
                "SELECT permission_code FROM student_document_permissions "
                "WHERE user_id = %s AND school_id = %s",
                (user_id, school_id),
            )
            document_permissions = {r['permission_code'] for r in cursor.fetchall()}
    finally:
        connection.close()

    modules = [
        {**m, 'granted': m['code'] in granted}
        for m in MODULE_CATALOG
    ]

    return render_template(
        'manage_user_modules.html',
        target_user=target_user,
        modules=modules,
        granted_count=len(granted),
        student_document_permissions=document_permissions,
        student_id_card_permissions={code for code in document_permissions if code.startswith('card_')},
    )
