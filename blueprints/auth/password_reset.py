"""Shared, tenant-aware password recovery for school and platform accounts."""
from datetime import UTC, datetime, timedelta
from hashlib import sha256
import os
import secrets

from flask import Blueprint, current_app, render_template, request, url_for
from sqlalchemy import func
from werkzeug.security import generate_password_hash

from extensions import db
from models import PasswordResetToken, School, User

password_reset_bp = Blueprint('password_reset', __name__)
RESET_LIFETIME = timedelta(minutes=45)
RESET_RATE_WINDOW = timedelta(hours=1)
RESET_RATE_LIMIT = 3


@password_reset_bp.after_request
def secure_reset_response(response):
    response.headers['Cache-Control'] = 'no-store'
    response.headers['Referrer-Policy'] = 'no-referrer'
    return response


def _now():
    return datetime.now(UTC).replace(tzinfo=None)


def _is_development():
    if current_app.testing:
        return True
    env = (current_app.config.get('APP_ENV') or os.environ.get('APP_ENV') or os.environ.get('FLASK_ENV') or '').strip().lower()
    hosted = any(os.environ.get(name) for name in ('RENDER', 'DYNO', 'K_SERVICE'))
    if hosted or env in {'prod', 'production', 'staging'}:
        return False
    return env in {'dev', 'development', 'test'} or current_app.debug


def _issue(account_type, user, school_id=None):
    now = _now()
    PasswordResetToken.query.filter(PasswordResetToken.created_at < now - timedelta(days=1)).delete(synchronize_session=False)
    recent = PasswordResetToken.query.filter_by(
        account_type=account_type, user_id=user.id if account_type == 'platform' else user.userNo,
        school_id=school_id,
    ).filter(PasswordResetToken.created_at >= now - RESET_RATE_WINDOW).count()
    if recent >= RESET_RATE_LIMIT:
        return
    identity = user.id if account_type == 'platform' else user.userNo
    PasswordResetToken.query.filter_by(
        account_type=account_type, user_id=identity, school_id=school_id, used_at=None,
    ).update({'used_at': now}, synchronize_session=False)
    raw_token = secrets.token_urlsafe(32)
    db.session.add(PasswordResetToken(
        account_type=account_type, user_id=identity, school_id=school_id,
        token_hash=sha256(raw_token.encode('utf-8')).hexdigest(),
        expires_at=now + RESET_LIFETIME, created_at=now,
    ))
    db.session.commit()
    link = url_for('password_reset.reset_password', token=raw_token, _external=True)
    email = user.email
    try:
        from platform_bp.services.notifications import send_email_alert
        result = send_email_alert(
            email, 'SkoolTrack Pro password reset',
            f'Use this link within 45 minutes to reset your password:\n\n{link}\n\nIf you did not request this, ignore this email.',
        )
        if not result.get('ok'):
            if _is_development():
                current_app.logger.info('Password reset link for %s: %s', email, link)
            else:
                current_app.logger.warning('Password reset email delivery is unavailable.')
    except Exception:
        # Keep exception details out of production logs: mail transports can
        # include message content (and therefore the reset URL) in exceptions.
        if _is_development():
            current_app.logger.exception('Password reset email delivery failed.')
        else:
            current_app.logger.warning('Password reset email delivery failed.')
        if _is_development():
            current_app.logger.info('Password reset link for %s: %s', email, link)


@password_reset_bp.route('/forgot-password', methods=['GET', 'POST'])
def forgot_password():
    account = 'platform' if request.values.get('account') == 'platform' else 'school'
    if request.method == 'POST':
        email = (request.form.get('email') or '').strip().lower()
        if account == 'school':
            code = (request.form.get('school_code') or '').strip().upper()
            school = School.query.filter(func.upper(School.code) == code).first() if code else None
            matches = User.query.filter(
                User.school_id == school.id if school else User.school_id == -1,
                func.lower(User.email) == email,
                User.access_flag == 1,
            ).limit(2).all() if email else []
            user = matches[0] if len(matches) == 1 else None
            if school and school.is_active and user:
                _issue('school', user, school.id)
        else:
            from platform_bp.models import PlatformUser
            user = PlatformUser.query.filter(func.lower(PlatformUser.email) == email, PlatformUser.is_active.is_(True)).first() if email else None
            if user:
                _issue('platform', user)
        # Same response regardless of whether the address exists.
        return render_template('forgot_password_sent.html', account=account)
    return render_template('forgot_password.html', account=account)


@password_reset_bp.route('/reset-password/<token>', methods=['GET', 'POST'])
def reset_password(token):
    digest = sha256(token.encode('utf-8')).hexdigest()
    reset = PasswordResetToken.query.filter_by(token_hash=digest, used_at=None).first()
    valid = bool(reset and reset.expires_at > _now())
    account = reset.account_type if reset and reset.account_type in {'school', 'platform'} else 'school'
    if request.method == 'POST' and valid:
        password = request.form.get('password') or ''
        confirm = request.form.get('confirm_password') or ''
        if len(password) < 8:
            error = 'Use a password with at least 8 characters.'
        elif password != confirm:
            error = 'The passwords do not match.'
        else:
            try:
                locked = PasswordResetToken.query.filter_by(id=reset.id, token_hash=digest, used_at=None).with_for_update().first()
                if not locked or locked.expires_at <= _now():
                    raise ValueError('This reset link is invalid or has expired.')
                if locked.account_type == 'school':
                    user = User.query.filter_by(userNo=locked.user_id, school_id=locked.school_id, access_flag=1).first()
                    if user:
                        user.pwd = generate_password_hash(password)
                elif locked.account_type == 'platform':
                    from platform_bp.models import PlatformUser
                    user = PlatformUser.query.filter_by(id=locked.user_id, is_active=True).first()
                    if user:
                        user.password_hash = generate_password_hash(password)
                        user.failed_login_count = 0
                        user.last_failed_login_at = None
                        user.locked_until = None
                else:
                    user = None
                if not user:
                    raise ValueError('This reset link is invalid or has expired.')
                locked.used_at = _now()
                PasswordResetToken.query.filter(
                    PasswordResetToken.id != locked.id,
                    PasswordResetToken.account_type == locked.account_type,
                    PasswordResetToken.user_id == locked.user_id,
                    PasswordResetToken.school_id == locked.school_id,
                    PasswordResetToken.used_at.is_(None),
                ).update({'used_at': locked.used_at}, synchronize_session=False)
                db.session.commit()
                return render_template('reset_password_done.html')
            except ValueError as exc:
                db.session.rollback()
                valid = False
                error = str(exc)
            except Exception:
                db.session.rollback()
                current_app.logger.exception('Password reset could not be completed.')
                valid = False
                error = 'This reset link is invalid or has expired.'
        return render_template('reset_password.html', valid=valid, error=error, account=account)
    return render_template('reset_password.html', valid=valid, error=None, account=account)
