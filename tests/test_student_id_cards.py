import pytest
import threading
import time
from flask import Flask, session
from werkzeug.exceptions import Forbidden

from blueprints.students.id_cards import (
    ID_CARD_PERMISSIONS, StudentIDCardError, StudentIDCardService, _valid_color,
)
from blueprints.students.routes import _id_card_verification_url
from app import app as flask_app


class FakeCursor:
    def __init__(self):
        self.calls = []
        self.row = None
        self.rows = []

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def execute(self, sql, params=()):
        self.calls.append((sql, params))

    def fetchone(self):
        return self.row

    def fetchall(self):
        return self.rows


class FakeConnection:
    def __init__(self):
        self.last_cursor = FakeCursor()
        self.committed = False
        self.rolled_back = False

    def cursor(self):
        return self.last_cursor

    def commit(self):
        self.committed = True

    def rollback(self):
        self.rolled_back = True


def test_id_card_permission_allowlist_and_tenant_query():
    connection = FakeConnection()
    service = StudentIDCardService(connection, 41)
    connection.last_cursor.rows = [{'permission_code': 'card_view'}, {'permission_code': 'card_issue'},
                                   {'permission_code': 'archive'}, {'permission_code': 'card_other'}]
    assert service.permissions_for_user(7) == {'card_view', 'card_issue'}
    query, params = connection.last_cursor.calls[-1]
    assert 'school_id = %s AND user_id = %s' in query
    assert params == (41, 7)
    assert set(ID_CARD_PERMISSIONS) >= {'card_view', 'card_issue', 'card_bulk', 'card_verify'}


@pytest.mark.parametrize('value,expected', [('#1E40AF', '#1e40af'), ('#000000', '#000000')])
def test_card_colors_are_normalized(value, expected):
    assert _valid_color(value) == expected


@pytest.mark.parametrize('value', ['blue', '#123', '#12345678', 'url(http://bad)'])
def test_card_colors_reject_invalid_values(value):
    with pytest.raises(StudentIDCardError, match='hexadecimal'):
        _valid_color(value)


def test_card_config_validates_orientation_expiry_and_footer():
    service = StudentIDCardService(FakeConnection(), 41)
    with pytest.raises(StudentIDCardError, match='orientation'):
        service.save_config(primary_color='#123456', secondary_color='#abcdef', orientation='square', actor_user_id=8)
    with pytest.raises(StudentIDCardError, match='between 1 and 120'):
        service.save_config(primary_color='#123456', secondary_color='#abcdef', orientation='portrait',
                            expiry_months=121, actor_user_id=8)
    with pytest.raises(StudentIDCardError, match='180 characters'):
        service.save_config(primary_color='#123456', secondary_color='#abcdef', orientation='portrait',
                            footer_text='x' * 181, actor_user_id=8)


def test_invalid_qr_tokens_are_rejected_without_database_lookup():
    connection = FakeConnection()
    service = StudentIDCardService(connection, 41)
    assert service.find_by_token('../../secret') is None
    assert connection.last_cursor.calls == []


def test_qr_verification_url_uses_configured_origin_instead_of_request_host(monkeypatch):
    monkeypatch.setitem(flask_app.config, 'STUDENT_ID_CARD_PUBLIC_ORIGIN', 'https://www.skooltrackpro.com/')
    with flask_app.test_request_context('/', base_url='https://attacker.invalid'):
        assert _id_card_verification_url('synthetic-token') == (
            'https://www.skooltrackpro.com/students/id-cards/verify/synthetic-token'
        )


@pytest.mark.parametrize('origin', [
    'javascript:alert(1)', 'https://user:pass@school.example',
    'https://school.example/path', 'https://school.example/?next=evil',
    'https://school.example:99999', 'https://[invalid-host',
])
def test_qr_verification_url_rejects_malformed_configured_origin(monkeypatch, origin):
    monkeypatch.setitem(flask_app.config, 'STUDENT_ID_CARD_PUBLIC_ORIGIN', origin)
    with flask_app.test_request_context('/', base_url='https://attacker.invalid'):
        with pytest.raises(StudentIDCardError, match='origin is invalid'):
            _id_card_verification_url('synthetic-token')


def test_production_qr_url_fails_closed_without_public_origin(monkeypatch):
    monkeypatch.setitem(flask_app.config, 'STUDENT_ID_CARD_PUBLIC_ORIGIN', None)
    monkeypatch.setitem(flask_app.config, 'RENDER_SERVICE_ID', 'synthetic-render-service')
    monkeypatch.delenv('STUDENT_ID_CARD_PUBLIC_ORIGIN', raising=False)
    monkeypatch.delenv('RENDER_EXTERNAL_URL', raising=False)
    with flask_app.test_request_context('/', base_url='https://attacker.invalid'):
        with pytest.raises(StudentIDCardError, match='trusted public origin'):
            _id_card_verification_url('synthetic-token')


def test_exact_bulk_student_lookup_is_school_scoped_and_not_limited_to_workspace_page():
    connection = FakeConnection()
    service = StudentIDCardService(connection, 41)
    connection.last_cursor.rows = [{'AdmNo': 901}, {'AdmNo': 1201}]
    rows = service.get_students_by_admnos(['901', '1201'])
    assert set(rows) == {'901', '1201'}
    query, params = connection.last_cursor.calls[-1]
    assert 'WHERE s.school_id=%s AND s.AdmNo IN (%s,%s)' in query
    assert 'LIMIT 200' not in query
    assert params == (41, '901', '1201')


@pytest.mark.parametrize('admnos', [[], ['1'] * 101, ['1', '1'], ['']])
def test_exact_bulk_student_lookup_rejects_invalid_selection(admnos):
    connection = FakeConnection()
    with pytest.raises(StudentIDCardError):
        StudentIDCardService(connection, 41).get_students_by_admnos(admnos)
    assert connection.last_cursor.calls == []


def test_exact_bulk_student_lookup_rejects_missing_or_cross_school_rows():
    connection = FakeConnection()
    connection.last_cursor.rows = [{'AdmNo': 901}]
    with pytest.raises(StudentIDCardError, match='not available for the active school'):
        StudentIDCardService(connection, 41).get_students_by_admnos(['901', '902'])
    assert connection.last_cursor.calls[-1][1] == (41, '901', '902')


def test_expiry_reconciliation_is_explicitly_bounded():
    service = StudentIDCardService(FakeConnection(), 41)
    for limit in (0, 501, 'not-a-number'):
        with pytest.raises(StudentIDCardError):
            service.expire_due_cards(limit=limit)


def test_reprint_checks_locked_card_and_records_event_in_same_transaction():
    connection = FakeConnection()
    service = StudentIDCardService(connection, 41)
    connection.last_cursor.row = {'id': 9, 'effective_status': 'ACTIVE'}
    card = service.reprint(admno='901', card_id=9, actor_user_id=7)
    assert card['effective_status'] == 'ACTIVE'
    assert 'FOR UPDATE' in connection.last_cursor.calls[0][0]
    assert connection.last_cursor.calls[1][0].lstrip().startswith('INSERT INTO student_id_card_events')
    assert connection.committed


@pytest.mark.parametrize('status', ['REVOKED', 'REPLACED', 'EXPIRED'])
def test_reprint_rejects_non_active_card_without_audit_event(status):
    connection = FakeConnection()
    service = StudentIDCardService(connection, 41)
    connection.last_cursor.row = {'id': 9, 'effective_status': status}
    with pytest.raises(StudentIDCardError, match='currently active'):
        service.reprint(admno='901', card_id=9, actor_user_id=7)
    assert len(connection.last_cursor.calls) == 1
    assert connection.rolled_back


def test_reprint_serializes_with_replacement_and_cannot_audit_stale_success():
    class LockedCursor(FakeCursor):
        def __init__(self, connection):
            super().__init__()
            self.connection = connection
            self.row_for_fetch = None

        def execute(self, sql, params=()):
            super().execute(sql, params)
            if 'FOR UPDATE' in sql:
                self.connection.row_lock.acquire()
                self.connection.lock_held = True
                self.row_for_fetch = {'id': 9, 'effective_status': self.connection.status}
            elif 'INSERT INTO student_id_card_events' in sql:
                self.connection.reprint_events += 1
            elif 'FROM student_id_cards' in sql:
                self.row_for_fetch = {'id': 9, 'effective_status': self.connection.status}

        def fetchone(self):
            return self.row_for_fetch

    class LockedConnection(FakeConnection):
        def __init__(self):
            super().__init__()
            self.row_lock = threading.Lock()
            self.lock_held = False
            self.status = 'ACTIVE'
            self.reprint_events = 0

        def cursor(self):
            return LockedCursor(self)

        def commit(self):
            self.committed = True
            if self.lock_held:
                self.lock_held = False
                self.row_lock.release()

        def rollback(self):
            self.rolled_back = True
            if self.lock_held:
                self.lock_held = False
                self.row_lock.release()

    connection = LockedConnection()
    replacement_holds_lock = threading.Event()
    allow_replacement_commit = threading.Event()
    result = []

    def replace_card():
        with connection.row_lock:
            connection.status = 'REPLACED'
            replacement_holds_lock.set()
            assert allow_replacement_commit.wait(2)

    def reprint_card():
        try:
            StudentIDCardService(connection, 41).reprint(admno='901', card_id=9, actor_user_id=7)
        except StudentIDCardError as exc:
            result.append(str(exc))

    replacement = threading.Thread(target=replace_card)
    replacement.start()
    assert replacement_holds_lock.wait(2)
    reprint = threading.Thread(target=reprint_card)
    reprint.start()
    time.sleep(0.05)
    assert reprint.is_alive()
    allow_replacement_commit.set()
    replacement.join(2)
    reprint.join(2)
    assert not replacement.is_alive() and not reprint.is_alive()
    assert result == ['Only a currently active card can be reprinted.']
    assert connection.reprint_events == 0


@pytest.mark.parametrize('permission', ID_CARD_PERMISSIONS)
def test_each_card_action_requires_its_own_school_grant(monkeypatch, permission):
    import blueprints.students.routes as routes

    class GrantService:
        school_id = 41

        def permissions_for_user(self, user_id):
            return {permission}

    monkeypatch.setattr(routes, '_student_profile_has_module_access', lambda *a, **k: True)
    app = Flask(__name__)
    app.secret_key = 'test-key'
    with app.test_request_context('/'):
        session['userNo'] = 8
        session['school_id'] = 41
        routes._require_student_id_card_permission(GrantService(), permission)
        denied_permission = next(item for item in ID_CARD_PERMISSIONS if item != permission)
        with pytest.raises(Forbidden):
            routes._require_student_id_card_permission(GrantService(), denied_permission)


def test_card_permission_requires_student_module_access(monkeypatch):
    import blueprints.students.routes as routes

    class GrantService:
        school_id = 41

        def permissions_for_user(self, user_id):
            return {'card_view'}

    monkeypatch.setattr(routes, '_student_profile_has_module_access', lambda *a, **k: False)
    app = Flask(__name__)
    app.secret_key = 'test-key'
    with app.test_request_context('/'):
        session['userNo'] = 8
        session['school_id'] = 41
        with pytest.raises(Forbidden):
            routes._require_student_id_card_permission(GrantService(), 'card_view')
