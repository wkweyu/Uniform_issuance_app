from types import SimpleNamespace

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from werkzeug.security import check_password_hash

from blueprints.auth.services import AuthService
from models import School, SchoolSettings, User
from scripts.create_local_admin import (
    BootstrapSafetyError,
    LocalDatabaseTarget,
    create_school_admin,
    require_target_confirmation,
    validate_database_target,
    verify_bootstrap_schema,
    verify_connected_database,
)
from scripts.reset_local_admin_password import reset_local_admin_password
from blueprints.auth.utils import hash_password


LOCAL_CONFIG = {
    'SQLALCHEMY_DATABASE_URI': 'mysql+pymysql://localuser:localpass@127.0.0.1:3306/schoolmngt_local',
    'DB_HOST': '127.0.0.1',
    'DB_PORT': 3306,
    'DB_NAME': 'schoolmngt_local',
    'DB_USER': 'localuser',
}
LOCAL_ENV = {
    'APP_ENV': 'development',
    'ALLOW_LOCAL_BOOTSTRAP': 'true',
    'LOCAL_DB_HOST': '127.0.0.1',
    'LOCAL_DB_PORT': '3306',
    'LOCAL_DB_NAME': 'schoolmngt_local',
    'LOCAL_DB_USER': 'localuser',
    'LOCAL_DB_SERVER_UUID': 'local-server-uuid',
}


def _create_module_access_table(db_session, check_constraint=''):
    db_session.execute(text('DROP TABLE IF EXISTS user_module_access'))
    db_session.execute(text(
        'CREATE TABLE user_module_access ('
        'id INTEGER PRIMARY KEY AUTOINCREMENT, '
        'user_id INTEGER NOT NULL, school_id INTEGER NOT NULL, '
        'module_code VARCHAR(50) NOT NULL, granted_by INTEGER, '
        f'{check_constraint}'
        'UNIQUE (user_id, school_id, module_code))'
    ))
    db_session.commit()


def test_validate_database_target_requires_explicit_development_opt_in():
    env = dict(LOCAL_ENV)
    env.pop('ALLOW_LOCAL_BOOTSTRAP')

    with pytest.raises(BootstrapSafetyError, match='ALLOW_LOCAL_BOOTSTRAP'):
        validate_database_target(LOCAL_CONFIG, env)

    env = dict(LOCAL_ENV, APP_ENV='production')
    with pytest.raises(BootstrapSafetyError, match='APP_ENV'):
        validate_database_target(LOCAL_CONFIG, env)


@pytest.mark.parametrize(
    'name,value',
    [
        ('RENDER_SERVICE_ID', 'srv-production'),
        ('DYNO', 'web.1'),
        ('RAILWAY_ENVIRONMENT', 'production'),
        ('FLY_APP_NAME', 'production-app'),
    ],
)
def test_validate_database_target_rejects_hosted_deployment_markers(name, value):
    with pytest.raises(BootstrapSafetyError, match='hosted environments'):
        validate_database_target(LOCAL_CONFIG, dict(LOCAL_ENV, **{name: value}))


def test_validate_database_target_rejects_remote_uri_even_if_legacy_values_look_local():
    config = dict(
        LOCAL_CONFIG,
        SQLALCHEMY_DATABASE_URI=(
            'mysql+pymysql://localuser:localpass@production.example.invalid:3306/schoolmngt_prod'
        ),
    )

    with pytest.raises(BootstrapSafetyError, match='loopback'):
        validate_database_target(config, LOCAL_ENV)


@pytest.mark.parametrize(
    'config_update,env_update,expected_message',
    [
        ({'SQLALCHEMY_DATABASE_URI': 'mysql+pymysql://localuser:p@127.0.0.1:3307/schoolmngt_local'}, {}, 'port'),
        ({'SQLALCHEMY_DATABASE_URI': 'mysql+pymysql://localuser:p@127.0.0.1:3306/schoolmngt_dev'}, {}, 'database name'),
        ({'SQLALCHEMY_DATABASE_URI': 'mysql+pymysql://other:p@127.0.0.1:3306/schoolmngt_local'}, {}, 'DB_USER'),
        ({}, {'LOCAL_DB_SERVER_UUID': '', 'LOCAL_DB_SERVER_ID': '', 'LOCAL_DB_SERVER_HOSTNAME': ''}, 'exactly one identity'),
        (
            {
                'SQLALCHEMY_DATABASE_URI': 'mysql+pymysql://localuser:p@127.0.0.1:3306/schoolmngt',
                'DB_NAME': 'schoolmngt',
            },
            {'LOCAL_DB_NAME': 'schoolmngt'},
            'end in _local',
        ),
    ],
)
def test_validate_database_target_rejects_mismatched_approved_settings(
    config_update, env_update, expected_message
):
    config = dict(LOCAL_CONFIG, **config_update)
    env = dict(LOCAL_ENV, **env_update)

    with pytest.raises(BootstrapSafetyError, match=expected_message):
        validate_database_target(config, env)


class _FakeSocket:
    def __init__(self, peer):
        self.peer = peer

    def getpeername(self):
        return self.peer


class _FakeRawConnection:
    def __init__(self, peer):
        self._sock = _FakeSocket(peer)


class _FakeResult:
    def __init__(self, row=None):
        self.row = row or {
            'database_name': 'schoolmngt_local',
            'server_port': 3306,
            'server_hostname': 'local-mysql',
            'server_id': 1,
            'server_version': '8.0.36',
        }

    def mappings(self):
        return self

    def one(self):
        return self.row


class _FakeConnection:
    def __init__(self, peer=('127.0.0.1', 3306), row=None, server_uuid='local-server-uuid'):
        self.peer = peer
        self.row = row
        self.server_uuid = server_uuid

    @property
    def connection(self):
        return SimpleNamespace(driver_connection=_FakeRawConnection(self.peer))

    def execute(self, statement):
        if '@@server_uuid' in str(statement):
            return _FakeResult({'server_uuid': self.server_uuid})
        result = _FakeResult(self.row) if self.row is not None else _FakeResult()
        if self.row is not None:
            result.one = lambda: self.row
        return result


def _target(**overrides):
    values = {
        'host': '127.0.0.1',
        'port': 3306,
        'database': 'schoolmngt_local',
        'username': 'localuser',
        'server_identity_kind': 'server_uuid',
        'server_identity': 'local-server-uuid',
        'server_hostname': None,
    }
    values.update(overrides)
    return LocalDatabaseTarget(
        **values
    )


def test_verify_connected_database_checks_identity_and_tcp_peer():
    assert verify_connected_database(_FakeConnection(), _target()) == 'local-mysql'

    with pytest.raises(BootstrapSafetyError, match='TCP peer'):
        verify_connected_database(_FakeConnection(peer=('203.0.113.10', 3306)), _target())

    wrong_server = {
        'database_name': 'schoolmngt_local',
        'server_port': 3306,
        'server_hostname': 'remote-mysql',
        'server_id': 1,
        'server_version': '8.0.36',
    }
    with pytest.raises(BootstrapSafetyError, match='server UUID'):
        verify_connected_database(
            _FakeConnection(row=wrong_server, server_uuid='production-server-uuid'),
            _target(),
        )


def test_validate_database_target_supports_pinned_local_mariadb_identity():
    env = dict(
        LOCAL_ENV,
        LOCAL_DB_SERVER_UUID='',
        LOCAL_DB_SERVER_ID='1',
        LOCAL_DB_SERVER_HOSTNAME='localhost',
    )
    target = validate_database_target(LOCAL_CONFIG, env)

    assert target.server_identity_kind == 'server_id'
    assert target.server_identity == '1'
    assert target.server_hostname == 'localhost'


def test_verify_connected_database_supports_mariadb_identity():
    mariadb_row = {
        'database_name': 'schoolmngt_local',
        'server_port': 3306,
        'server_hostname': 'localhost',
        'server_id': 1,
        'server_version': '10.11.8-MariaDB',
    }
    target = _target(
        server_identity_kind='server_id',
        server_identity='1',
        server_hostname='localhost',
    )

    assert verify_connected_database(_FakeConnection(row=mariadb_row), target) == 'localhost'

    mariadb_row['server_id'] = 2
    with pytest.raises(BootstrapSafetyError, match='server ID'):
        verify_connected_database(_FakeConnection(row=mariadb_row), target)


class _FakeSchemaRows:
    def __init__(self, rows):
        self.rows = rows

    def mappings(self):
        return self

    def all(self):
        return self.rows

    def first(self):
        return self.rows[0] if self.rows else None


class _FakeSchemaConnection:
    def __init__(self, pwd_length=255, omit_table=None, omit_unique_index=None):
        self.rows = []
        self.omit_unique_index = omit_unique_index
        columns = {
            'schools': {'id', 'name', 'code', 'is_active', 'subscription_status'},
            'users': {'userNo', 'username', 'pwd', 'StaffID', 'access_flag', 'TA', 'school_id'},
            'school_settings': {'school_id', 'school_name', 'timezone', 'email', 'phone', 'address'},
            'user_module_access': {'user_id', 'school_id', 'module_code', 'granted_by'},
        }
        for table, names in columns.items():
            if table == omit_table:
                continue
            for name in names:
                length = pwd_length if table == 'users' and name == 'pwd' else None
                self.rows.append({
                    'table_name': table,
                    'column_name': name,
                    'character_maximum_length': length,
                })

    def execute(self, _statement, params=None):
        if 'information_schema.statistics' in str(_statement):
            requested = params['table_name'], params['column_name']
            if requested == self.omit_unique_index:
                return _FakeSchemaRows([])
            return _FakeSchemaRows([{'index_name': f'uq_{requested[0]}_{requested[1]}'}])
        return _FakeSchemaRows(self.rows)


def test_verify_bootstrap_schema_requires_auth_tenant_tables_and_hash_capacity():
    verify_bootstrap_schema(_FakeSchemaConnection())

    with pytest.raises(BootstrapSafetyError, match='migrations'):
        verify_bootstrap_schema(_FakeSchemaConnection(omit_table='user_module_access'))

    with pytest.raises(BootstrapSafetyError, match='pwd is too short'):
        verify_bootstrap_schema(_FakeSchemaConnection(pwd_length=len(hash_password('schema check')) - 1))

    with pytest.raises(BootstrapSafetyError, match='unique database index'):
        verify_bootstrap_schema(
            _FakeSchemaConnection(omit_unique_index=('users', 'username'))
        )


def test_require_target_confirmation_requires_exact_target():
    with pytest.raises(BootstrapSafetyError, match='no database changes'):
        require_target_confirmation(_target(), 'LOCAL01', 'local-mysql', lambda _prompt: 'yes')

    expected = (
        'CREATE LOCAL01 IN schoolmngt_local@127.0.0.1:3306 '
        '(server_uuid=local-server-uuid) ON local-mysql'
    )
    require_target_confirmation(_target(), 'LOCAL01', 'local-mysql', lambda _prompt: expected)


def test_create_school_admin_creates_login_settings_and_tenant_scoped_grants(db_session):
    _create_module_access_table(db_session)

    school_id, admin_id = create_school_admin(
        db_session,
        school_name='Local Test School',
        school_code='local01',
        username='localadmin',
        password='a-secure-local-password',
        module_codes=['students', 'classes'],
    )

    school = db_session.get(School, school_id)
    admin = db_session.get(User, admin_id)
    settings = SchoolSettings.query.filter_by(school_id=school_id).one()
    grants = db_session.execute(
        text('SELECT user_id, school_id, module_code FROM user_module_access ORDER BY module_code')
    ).mappings().all()

    assert school.code == 'LOCAL01'
    assert school.is_active is True
    assert admin.school_id == school.id
    assert admin.access_flag == 1
    assert admin.TA == 1
    assert admin.pwd != 'a-secure-local-password'
    assert check_password_hash(admin.pwd, 'a-secure-local-password')
    assert settings.school_name == school.name
    assert {(grant['user_id'], grant['school_id'], grant['module_code']) for grant in grants} == {
        (admin.userNo, school.id, 'classes'),
        (admin.userNo, school.id, 'students'),
    }

    authenticated_user, authenticated_school = AuthService().authenticate(
        'LOCAL01', 'localadmin', 'a-secure-local-password'
    )
    assert authenticated_user.userNo == admin.userNo
    assert authenticated_school.id == school.id


def test_login_normalizes_school_code_and_username_case(db_session):
    school = School(
        name='Case Local School',
        code='CASE01',
        is_active=True,
        subscription_status='trial',
    )
    db_session.add(school)
    db_session.flush()
    admin = User(
        username='LocalAdmin',
        pwd=hash_password('case-local-password'),
        StaffID='LOCAL',
        access_flag=1,
        TA=1,
        school_id=school.id,
    )
    db_session.add(admin)
    db_session.commit()

    authenticated_user, authenticated_school = AuthService().authenticate(
        '  case01  ',
        '  localadmin  ',
        'case-local-password',
    )

    assert authenticated_user.userNo == admin.userNo
    assert authenticated_school.id == school.id


def test_reset_local_admin_password_updates_only_verified_school_admin(db_session):
    school = School(
        name='Reset Local School',
        code='RESET01',
        is_active=True,
        subscription_status='trial',
    )
    db_session.add(school)
    db_session.flush()
    admin = User(
        username='Admin',
        pwd=hash_password('old-password'),
        StaffID='LOCAL',
        access_flag=0,
        TA=1,
        school_id=school.id,
    )
    db_session.add(admin)
    db_session.commit()

    school_id, admin_id = reset_local_admin_password(
        db_session,
        school_code='reset01',
        username=' Admin ',
        password='new-secure-password',
    )

    db_session.refresh(admin)
    assert school_id == school.id
    assert admin_id == admin.userNo
    assert admin.access_flag == 1
    assert admin.pwd != 'new-secure-password'
    assert check_password_hash(admin.pwd, 'new-secure-password')
    assert AuthService().authenticate(
        'RESET01',
        'Admin',
        'new-secure-password',
    )[0].userNo == admin.userNo


def test_reset_local_admin_password_rejects_missing_or_non_admin_user(db_session):
    school = School(
        name='Reset Reject School',
        code='REJECT01',
        is_active=True,
        subscription_status='trial',
    )
    db_session.add(school)
    db_session.flush()
    regular_user = User(
        username='Teacher',
        pwd=hash_password('old-password'),
        StaffID='LOCAL',
        access_flag=1,
        TA=0,
        school_id=school.id,
    )
    db_session.add(regular_user)
    db_session.commit()

    with pytest.raises(ValueError, match='not an administrator'):
        reset_local_admin_password(
            db_session,
            school_code='REJECT01',
            username='Teacher',
            password='new-secure-password',
        )


def test_create_school_admin_rolls_back_school_user_settings_and_partial_grants(db_session):
    _create_module_access_table(
        db_session,
        "CHECK (module_code != 'fail') ,",
    )

    with pytest.raises(IntegrityError):
        create_school_admin(
            db_session,
            school_name='Must Roll Back',
            school_code='ROLLBACK',
            username='rollbackadmin',
            password='a-secure-local-password',
            module_codes=['students', 'fail'],
        )

    assert School.query.filter_by(code='ROLLBACK').first() is None
    assert User.query.filter_by(username='rollbackadmin').first() is None
    assert SchoolSettings.query.filter_by(school_name='Must Roll Back').first() is None
    assert db_session.execute(text('SELECT COUNT(*) FROM user_module_access')).scalar_one() == 0


def test_create_school_admin_rejects_duplicates(db_session):
    _create_module_access_table(db_session)
    create_school_admin(
        db_session,
        school_name='Existing School',
        school_code='EXIST01',
        username='existingadmin',
        password='a-secure-local-password',
        module_codes=['students'],
    )
    db_session.commit()

    with pytest.raises(ValueError, match='School code'):
        create_school_admin(
            db_session,
            school_name='Duplicate School',
            school_code='EXIST01',
            username='anotheradmin',
            password='a-secure-local-password',
            module_codes=['students'],
        )
    with pytest.raises(ValueError, match='Username'):
        create_school_admin(
            db_session,
            school_name='Another School',
            school_code='EXIST02',
            username='existingadmin',
            password='a-secure-local-password',
            module_codes=['students'],
        )
