from datetime import timedelta
from hashlib import sha256

from werkzeug.security import check_password_hash, generate_password_hash

from extensions import db
from models import PasswordResetToken, School, User
from platform_bp.models import PlatformUser
from blueprints.auth.password_reset import _now
from blueprints.auth.services import AuthService


def _school(code):
    school = School(name=f'School {code}', code=code, is_active=True)
    db.session.add(school)
    db.session.flush()
    return school


def _token(raw, account_type, user_id, school_id=None, expires_at=None):
    token = PasswordResetToken(
        account_type=account_type,
        user_id=user_id,
        school_id=school_id,
        token_hash=sha256(raw.encode()).hexdigest(),
        expires_at=expires_at or (_now() + timedelta(minutes=45)),
    )
    db.session.add(token)
    db.session.commit()
    return token


def test_school_recovery_is_scoped_to_school_code(client, db_session):
    school_a = _school('ALPHA')
    school_b = _school('BETA')
    user_b = User(username='teacher', email='teacher@example.org', pwd=generate_password_hash('old-password'), access_flag=1, school_id=school_b.id)
    db.session.add(user_b)
    db.session.commit()

    response = client.post('/forgot-password', data={'account': 'school', 'school_code': 'ALPHA', 'email': 'teacher@example.org'})
    assert response.status_code == 200
    assert PasswordResetToken.query.count() == 0

    client.post('/forgot-password', data={'account': 'school', 'school_code': 'BETA', 'email': 'teacher@example.org'})
    reset = PasswordResetToken.query.one()
    assert reset.account_type == 'school'
    assert reset.school_id == school_b.id
    assert reset.user_id == user_b.userNo
    assert reset.token_hash != 'teacher@example.org'


def test_expired_school_token_is_rejected(client, db_session):
    school = _school('EXPIRE')
    user = User(username='operator', email='operator@example.org', pwd=generate_password_hash('old-password'), access_flag=1, school_id=school.id)
    db.session.add(user)
    db.session.flush()
    _token('expired-secret', 'school', user.userNo, school.id, _now() - timedelta(seconds=1))
    response = client.get('/reset-password/expired-secret')
    assert response.status_code == 200
    assert b'invalid or has expired' in response.data
    assert check_password_hash(user.pwd, 'old-password')


def test_school_token_updates_password_once(client, db_session):
    school = _school('RESET')
    user = User(username='admin', email='admin@example.org', pwd=generate_password_hash('old-password'), access_flag=1, school_id=school.id)
    db.session.add(user)
    db.session.flush()
    token = _token('one-time-secret', 'school', user.userNo, school.id)

    response = client.post('/reset-password/one-time-secret', data={'password': 'new-secure-password', 'confirm_password': 'new-secure-password'})
    assert response.status_code == 200
    db.session.refresh(user)
    db.session.refresh(token)
    assert check_password_hash(user.pwd, 'new-secure-password')
    assert token.used_at is not None
    assert client.get('/reset-password/one-time-secret').status_code == 200


def test_platform_token_resets_password_and_lockout(client, db_session):
    user = PlatformUser(email='operator@skooltrack.test', password_hash=generate_password_hash('old-password'), role='super_admin', is_active=True, failed_login_count=5)
    db.session.add(user)
    db.session.flush()
    _token('platform-secret', 'platform', user.id)

    response = client.post('/reset-password/platform-secret', data={'password': 'new-platform-password', 'confirm_password': 'new-platform-password'})
    assert response.status_code == 200
    db.session.refresh(user)
    assert check_password_hash(user.password_hash, 'new-platform-password')
    assert user.failed_login_count == 0


def test_school_and_platform_login_pages_expose_separate_entry_points(client, db_session):
    school_page = client.get('/login')
    platform_page = client.get('/platform/login')
    assert school_page.status_code == 200
    assert b'SaaS Administrator Login' in school_page.data
    assert b'Forgot password?' in school_page.data
    assert platform_page.status_code == 200
    assert b'School Login' in platform_page.data


def test_school_legacy_password_is_upgraded_after_successful_login(db_session, monkeypatch):
    from platform_bp.services import subscriptions

    monkeypatch.setattr(subscriptions, 'get_subscription_by_school', lambda _school_id: None)
    school = _school('LEGACY')
    user = User(username='legacy', pwd='legacy-password', access_flag=1, school_id=school.id)
    db.session.add(user)
    db.session.commit()

    authenticated, result = AuthService().authenticate('LEGACY', 'legacy', 'legacy-password')
    db.session.refresh(user)
    assert authenticated.userNo == user.userNo
    assert check_password_hash(user.pwd, 'legacy-password')
    assert user.pwd != 'legacy-password'


def test_school_login_temporarily_locks_after_five_bad_passwords(db_session, monkeypatch):
    from platform_bp.services import subscriptions

    monkeypatch.setattr(subscriptions, 'get_subscription_by_school', lambda _school_id: None)
    _school('LOCK')
    school = School.query.filter_by(code='LOCK').one()
    user = User(username='target', pwd=generate_password_hash('correct-password'), access_flag=1, school_id=school.id)
    db.session.add(user)
    db.session.commit()

    service = AuthService()
    for _ in range(5):
        assert service.authenticate('LOCK', 'target', 'wrong-password')[0] is None
    db.session.refresh(user)
    assert user.locked_until is not None
    assert service.authenticate('LOCK', 'target', 'correct-password')[0] is None


def test_school_login_accepts_email_only_inside_resolved_tenant(db_session, monkeypatch):
    from platform_bp.services import subscriptions

    monkeypatch.setattr(subscriptions, 'get_subscription_by_school', lambda _school_id: None)
    school_a = _school('TENANTA')
    school_b = _school('TENANTB')
    user = User(username='finance', email='finance@example.org', pwd=generate_password_hash('valid-password'), access_flag=1, school_id=school_a.id)
    db.session.add(user)
    db.session.commit()

    service = AuthService()
    authenticated, _ = service.authenticate('TENANTA', 'finance@example.org', 'valid-password')
    assert authenticated.userNo == user.userNo
    assert service.authenticate('TENANTB', 'finance@example.org', 'valid-password')[0] is None
