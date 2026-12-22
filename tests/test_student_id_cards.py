import pytest
from flask import Flask, session
from werkzeug.exceptions import Forbidden

from blueprints.students.id_cards import (
    ID_CARD_PERMISSIONS, StudentIDCardError, StudentIDCardService, _valid_color,
)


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
