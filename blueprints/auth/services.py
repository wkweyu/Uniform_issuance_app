from flask import session, current_app, flash
from datetime import UTC, datetime, timedelta
from werkzeug.security import check_password_hash
from sqlalchemy import func, or_
from models import User, School
from .utils import verify_legacy_password
from platform_bp.services.subscriptions import get_subscription_by_school

class AuthService:
    def authenticate(self, school_code, username, password):
        normalized_school_code = (school_code or '').strip().upper()
        normalized_username = (username or '').strip()
        if not normalized_school_code:
            return None, "School code is required."

        school = School.query.filter(
            func.upper(School.code) == normalized_school_code
        ).first()
        if not school:
            return None, "Invalid school code."

        today = datetime.now(UTC).date()
        subscription = get_subscription_by_school(school.id)
        effective_status = subscription.effective_status if subscription else None

        if not school.is_active:
            return None, "School is inactive or subscription has expired."

        if subscription and not subscription.allows_login:
            return None, f"School subscription is {effective_status.replace('_', ' ')}. Please contact support."

        if not subscription and school.subscription_end and school.subscription_end < today:
            return None, "School is inactive or subscription has expired."

        matches = User.query.filter(
            User.school_id == school.id,
            or_(
                func.lower(User.username) == normalized_username.lower(),
                func.lower(User.email) == normalized_username.lower(),
            ),
        ).limit(2).all()
        # Do not authenticate an ambiguous identifier when one account's email
        # matches another account's username.
        user = matches[0] if len(matches) == 1 else None

        if not user or user.access_flag != 1:
            return None, "Invalid username or password."

        now = datetime.now(UTC).replace(tzinfo=None)
        if user.locked_until and user.locked_until > now:
            return None, "Invalid username or password."

        if not verify_legacy_password(password, user.pwd, user.userNo):
            user.failed_login_count = (user.failed_login_count or 0) + 1
            if user.failed_login_count >= 5:
                user.failed_login_count = 0
                user.locked_until = now + timedelta(minutes=15)
            from extensions import db
            db.session.commit()
            return None, "Invalid username or password."

        # Preserve compatibility with old plaintext/MD5 accounts, but upgrade
        # the stored value immediately after a successful legacy sign-in.
        try:
            modern_hash_valid = check_password_hash(user.pwd or '', password)
        except (TypeError, ValueError):
            modern_hash_valid = False
        if not modern_hash_valid:
            from .utils import hash_password
            user.pwd = hash_password(password)
        user.failed_login_count = 0
        user.locked_until = None
        from extensions import db
        db.session.commit()

        return user, school

    def get_users(self, school_id):
        from models import User
        return User.query.filter_by(school_id=school_id).all()

    def create_user(self, school_id, username, password, staff_id, access_flag=1, is_admin=False, email=None):
        from models import User, db
        from .utils import hash_password

        if staff_id:
            raise ValueError("Create or link staff logins from the Staff Directory.")

        if User.query.filter_by(username=username, school_id=school_id).first():
            raise Exception("Username already exists in this school.")

        normalized_email = (email or '').strip().lower()
        if normalized_email and User.query.filter(
            User.school_id == school_id,
            func.lower(User.email) == normalized_email,
        ).first():
            raise Exception("Email address is already assigned to a user in this school.")

        user = User(
            username=username,
            email=normalized_email or None,
            pwd=hash_password(password),
            access_flag=access_flag,
            TA=1 if is_admin else 0,
            StaffID=None,
            school_id=school_id
        )
        db.session.add(user)
        db.session.commit()
        return user

    def delete_user(self, user_id, school_id):
        from models import User, db
        user = User.query.filter_by(userNo=user_id, school_id=school_id).first()
        if user:
            db.session.delete(user)
            db.session.commit()
            return True
        return False
