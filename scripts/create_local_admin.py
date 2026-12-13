"""Create a school administrator only in an explicitly approved local MySQL DB."""
from __future__ import annotations

import getpass
import ipaddress
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping

from sqlalchemy import text
from sqlalchemy.engine import URL, make_url
from sqlalchemy.exc import ArgumentError, SQLAlchemyError
from sqlalchemy.orm import Session

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from config import Config  # noqa: E402


PRODUCTION_ENVIRONMENT_MARKERS = (
    'RENDER',
    'RENDER_SERVICE_ID',
    'RENDER_INSTANCE_ID',
    'RENDER_EXTERNAL_URL',
    'DYNO',
    'RAILWAY_ENVIRONMENT',
    'RAILWAY_PROJECT_ID',
    'RAILWAY_SERVICE_ID',
    'FLY_APP_NAME',
    'K_SERVICE',
    'KUBERNETES_SERVICE_HOST',
    'ECS_CONTAINER_METADATA_URI',
    'ECS_CONTAINER_METADATA_URI_V4',
    'WEBSITE_INSTANCE_ID',
    'WEBSITE_SITE_NAME',
    'VERCEL',
    'VERCEL_ENV',
    'AWS_EXECUTION_ENV',
    'AWS_LAMBDA_FUNCTION_NAME',
    'GAE_ENV',
    'GOOGLE_CLOUD_PROJECT',
    'CF_PAGES',
    'HEROKU_APP_NAME',
)


class BootstrapSafetyError(ValueError):
    """Raised when the selected database cannot be proven to be local."""


@dataclass(frozen=True)
class LocalDatabaseTarget:
    host: str
    port: int
    database: str
    username: str
    server_identity_kind: str
    server_identity: str
    server_hostname: str | None

    @property
    def confirmation(self) -> str:
        host = f'[{self.host}]' if ':' in self.host else self.host
        identity = f'{self.server_identity_kind}={self.server_identity}'
        if self.server_hostname:
            identity += f',hostname={self.server_hostname}'
        return f'{self.database}@{host}:{self.port} ({identity})'


def _environment_is_production(environ: Mapping[str, str]) -> bool:
    if any(name in environ for name in PRODUCTION_ENVIRONMENT_MARKERS):
        return True
    return any(
        (environ.get(name) or '').strip().lower() in {'production', 'prod', 'staging'}
        for name in ('APP_ENV', 'ENVIRONMENT', 'FLASK_ENV', 'NODE_ENV')
    )


def validate_database_target(
    config: Mapping[str, object] | object,
    environ: Mapping[str, str] | None = None,
) -> LocalDatabaseTarget:
    """Validate opt-in, app URI, explicit local target, and development mode."""
    env = os.environ if environ is None else environ
    if (env.get('ALLOW_LOCAL_BOOTSTRAP') or '').strip().lower() != 'true':
        raise BootstrapSafetyError('Set ALLOW_LOCAL_BOOTSTRAP=true for local development only.')
    if (env.get('APP_ENV') or '').strip().lower() != 'development':
        raise BootstrapSafetyError('APP_ENV must be explicitly set to development.')
    if _environment_is_production(env):
        raise BootstrapSafetyError('Bootstrap is disabled in production, staging, and hosted environments.')

    try:
        get_config_value = config.get if isinstance(config, Mapping) else lambda key: getattr(config, key)
        uri_value = get_config_value('SQLALCHEMY_DATABASE_URI')
        if not isinstance(uri_value, str) or not uri_value:
            raise BootstrapSafetyError('The application database URI is not configured.')
        uri: URL = make_url(uri_value)
        uri_host = uri.host
        uri_port = uri.port
        uri_database = uri.database
        uri_username = uri.username
        config_host = get_config_value('DB_HOST')
        config_port = int(get_config_value('DB_PORT'))
        config_database = get_config_value('DB_NAME')
        config_username = get_config_value('DB_USER')
    except BootstrapSafetyError:
        raise
    except (ArgumentError, TypeError, ValueError, AttributeError):
        raise BootstrapSafetyError('The application database configuration is incomplete or invalid.') from None

    if uri.drivername != 'mysql+pymysql':
        raise BootstrapSafetyError('The bootstrap accepts only the configured MySQL/PyMySQL application database.')
    if not uri_host or uri_port is None or not uri_database or not uri_username:
        raise BootstrapSafetyError('The application database URI must include host, port, database, and username.')

    approved_host = (env.get('LOCAL_DB_HOST') or '').strip()
    approved_port_text = (env.get('LOCAL_DB_PORT') or '').strip()
    approved_database = (env.get('LOCAL_DB_NAME') or '').strip()
    approved_username = (env.get('LOCAL_DB_USER') or '').strip()
    approved_server_uuid = (env.get('LOCAL_DB_SERVER_UUID') or '').strip().lower()
    approved_server_id = (env.get('LOCAL_DB_SERVER_ID') or '').strip()
    approved_server_hostname = (env.get('LOCAL_DB_SERVER_HOSTNAME') or '').strip().lower()
    has_mysql_identity = bool(approved_server_uuid)
    has_mariadb_identity = bool(approved_server_id and approved_server_hostname)
    if not all((approved_host, approved_port_text, approved_database, approved_username)) or (
        has_mysql_identity == has_mariadb_identity
    ):
        raise BootstrapSafetyError(
            'Set local database host, port, name, and user, plus exactly one identity: '
            'LOCAL_DB_SERVER_UUID for MySQL, or LOCAL_DB_SERVER_ID and '
            'LOCAL_DB_SERVER_HOSTNAME for MariaDB.'
        )
    if approved_server_id and not approved_server_hostname:
        raise BootstrapSafetyError('LOCAL_DB_SERVER_ID requires LOCAL_DB_SERVER_HOSTNAME.')

    try:
        approved_ip = ipaddress.ip_address(approved_host)
        actual_ip = ipaddress.ip_address(uri_host)
        approved_port = int(approved_port_text)
        if approved_server_id:
            approved_server_id_value = int(approved_server_id)
        else:
            approved_server_id_value = None
    except ValueError:
        raise BootstrapSafetyError(
            'Approved and application database hosts must be literal loopback IP addresses; '
            'LOCAL_DB_SERVER_ID must be an integer.'
        ) from None

    if not approved_ip.is_loopback or not actual_ip.is_loopback or actual_ip != approved_ip:
        raise BootstrapSafetyError('The application URI host must exactly match the approved local loopback host.')
    if not 1 <= approved_port <= 65535:
        raise BootstrapSafetyError('LOCAL_DB_PORT must be a valid TCP port.')
    if uri_port != approved_port or config_port != approved_port:
        raise BootstrapSafetyError('The application database port does not match LOCAL_DB_PORT.')
    if str(uri_database) != approved_database or str(config_database) != approved_database:
        raise BootstrapSafetyError('The application database name does not match LOCAL_DB_NAME.')
    if str(config_host) != approved_host or str(config_username) != approved_username:
        raise BootstrapSafetyError('DB_HOST and DB_USER must match the explicitly approved local connection.')
    if str(uri_username) != approved_username:
        raise BootstrapSafetyError('The application database URI user does not match LOCAL_DB_USER.')
    if not re.search(r'_(local|dev|test)$', approved_database, re.IGNORECASE):
        raise BootstrapSafetyError('LOCAL_DB_NAME must end in _local, _dev, or _test.')

    return LocalDatabaseTarget(
        host=str(actual_ip),
        port=approved_port,
        database=approved_database,
        username=approved_username,
        server_identity_kind='server_id' if approved_server_id else 'server_uuid',
        server_identity=(
            str(approved_server_id_value)
            if approved_server_id_value is not None
            else approved_server_uuid
        ),
        server_hostname=approved_server_hostname or None,
    )


def verify_connected_database(connection, target: LocalDatabaseTarget) -> str:
    """Verify MySQL identity and the actual TCP peer before permitting writes."""
    try:
        row = connection.execute(
            text(
                'SELECT DATABASE() AS database_name, @@port AS server_port, '
                '@@hostname AS server_hostname, @@server_id AS server_id, VERSION() AS server_version'
            )
        ).mappings().one()
        raw_connection = connection.connection.driver_connection
        socket = getattr(raw_connection, '_sock', None)
        if socket is None:
            raise BootstrapSafetyError('Cannot verify the database TCP peer; refusing to continue.')
        peer = socket.getpeername()
        peer_ip = ipaddress.ip_address(peer[0].split('%', 1)[0])
        peer_port = int(peer[1])
    except BootstrapSafetyError:
        raise
    except (SQLAlchemyError, AttributeError, IndexError, TypeError, ValueError, OSError):
        raise BootstrapSafetyError('Could not verify the connected local MySQL server; refusing to continue.') from None

    if not peer_ip.is_loopback or peer_ip != ipaddress.ip_address(target.host) or peer_port != target.port:
        raise BootstrapSafetyError('The connected TCP peer does not match the approved local database endpoint.')
    if str(row['database_name']) != target.database:
        raise BootstrapSafetyError('The connected MySQL database does not match the approved local database.')
    if int(row['server_port']) != target.port:
        raise BootstrapSafetyError('The connected MySQL server port does not match the approved local port.')
    is_mariadb = 'mariadb' in str(row['server_version']).lower()
    if target.server_identity_kind == 'server_id':
        if not is_mariadb:
            raise BootstrapSafetyError('MariaDB identity settings were provided for a non-MariaDB server.')
        if str(row['server_id']) != target.server_identity:
            raise BootstrapSafetyError('The MariaDB server ID does not match LOCAL_DB_SERVER_ID.')
        if str(row['server_hostname']).strip().lower() != target.server_hostname:
            raise BootstrapSafetyError('The MariaDB hostname does not match LOCAL_DB_SERVER_HOSTNAME.')
    else:
        if is_mariadb:
            raise BootstrapSafetyError(
                'MariaDB does not provide MySQL @@server_uuid; configure LOCAL_DB_SERVER_ID '
                'and LOCAL_DB_SERVER_HOSTNAME instead.'
            )
        try:
            server_uuid = connection.execute(
                text('SELECT @@server_uuid AS server_uuid')
            ).mappings().one()['server_uuid']
        except (SQLAlchemyError, KeyError):
            raise BootstrapSafetyError('Could not verify the MySQL server UUID; refusing to continue.') from None
        if str(server_uuid).strip().lower() != target.server_identity:
            raise BootstrapSafetyError('The connected MySQL server UUID does not match LOCAL_DB_SERVER_UUID.')

    return str(row['server_hostname'])


def verify_bootstrap_schema(connection) -> None:
    """Fail before prompting if the required tenant/auth migrations are absent."""
    rows = connection.execute(
        text(
            'SELECT table_name, column_name, character_maximum_length '
            'FROM information_schema.columns '
            'WHERE table_schema = DATABASE() AND table_name IN '
            "('schools', 'users', 'school_settings', 'user_module_access')"
        )
    ).mappings().all()
    schema = {}
    for row in rows:
        schema.setdefault(row['table_name'], {})[row['column_name']] = row[
            'character_maximum_length'
        ]

    required_columns = {
        'schools': {'id', 'name', 'code', 'is_active', 'subscription_status'},
        'users': {'userNo', 'username', 'pwd', 'StaffID', 'access_flag', 'TA', 'school_id'},
        'school_settings': {'school_id', 'school_name', 'timezone', 'email', 'phone', 'address'},
        'user_module_access': {'user_id', 'school_id', 'module_code', 'granted_by'},
    }
    for table, columns in required_columns.items():
        if not columns.issubset(schema.get(table, {})):
            raise BootstrapSafetyError(
                f'Table {table} is missing required columns; apply the local database migrations first.'
            )

    for table, column in (('schools', 'code'), ('users', 'username')):
        unique_index = connection.execute(
            text(
                'SELECT index_name FROM information_schema.statistics '
                'WHERE table_schema = DATABASE() AND table_name = :table_name '
                'AND non_unique = 0 GROUP BY index_name '
                'HAVING COUNT(*) = 1 AND MAX(column_name = :column_name) = 1'
            ),
            {'table_name': table, 'column_name': column},
        ).first()
        if unique_index is None:
            raise BootstrapSafetyError(
                f'{table}.{column} must have a unique database index before bootstrapping.'
            )

    from blueprints.auth.utils import hash_password

    password_hash_length = len(hash_password('local schema compatibility check'))
    password_column_length = schema['users']['pwd']
    if password_column_length is None or password_column_length < password_hash_length:
        raise BootstrapSafetyError(
            'users.pwd is too short for the application password hash; update the local schema before bootstrapping.'
        )


def create_school_admin(session, *, school_name, school_code, username, password, module_codes):
    """Atomically create the school, its settings, admin, and module grants."""
    from blueprints.auth.utils import hash_password
    from models import School, SchoolSettings, User

    normalized_code = school_code.strip().upper()
    normalized_username = username.strip()

    with session.begin():
        if session.query(School.id).filter_by(code=normalized_code).first():
            raise ValueError(f'School code {normalized_code} already exists.')
        if session.query(User.userNo).filter_by(username=normalized_username).first():
            raise ValueError(f'Username {normalized_username} already exists.')

        school = School(
            name=school_name.strip(),
            code=normalized_code,
            is_active=True,
            subscription_status='trial',
        )
        session.add(school)
        session.flush()

        admin = User(
            username=normalized_username,
            pwd=hash_password(password),
            StaffID='LOCAL',
            access_flag=1,
            TA=1,
            school_id=school.id,
        )
        settings = SchoolSettings(
            school_id=school.id,
            school_name=school.name,
            timezone='UTC',
            email=school.email,
            phone=school.phone,
            address=school.address,
        )
        session.add_all((admin, settings))
        session.flush()

        for module_code in module_codes:
            session.execute(
                text(
                    'INSERT INTO user_module_access '
                    '(user_id, school_id, module_code, granted_by) '
                    'VALUES (:user_id, :school_id, :module_code, :granted_by)'
                ),
                {
                    'user_id': admin.userNo,
                    'school_id': school.id,
                    'module_code': module_code,
                    'granted_by': admin.userNo,
                },
            )
        school_id = school.id
        admin_id = admin.userNo

    return school_id, admin_id


def require_target_confirmation(target, school_code, server_hostname, input_fn=input):
    confirmation = f'CREATE {school_code} IN {target.confirmation} ON {server_hostname}'
    typed_confirmation = input_fn(
        f'To create school {school_code} and its admin in this database, '
        f'type exactly:\n{confirmation}\n> '
    )
    if typed_confirmation != confirmation:
        raise BootstrapSafetyError('Confirmation did not match; no database changes were made.')


def _prompt_for_details():
    school_name = input('School name: ').strip()
    school_code = input('School code (e.g. LOCAL01): ').strip().upper()
    username = input('Admin username: ').strip()
    password = getpass.getpass('Admin password (minimum 8 characters): ')
    password_confirmation = getpass.getpass('Confirm password: ')

    if not school_name or len(school_name) > 255:
        raise ValueError('School name is required and must be at most 255 characters.')
    if not re.fullmatch(r'[A-Z0-9_-]{1,20}', school_code):
        raise ValueError('School code must be 1-20 letters, numbers, underscores, or hyphens.')
    if not username or len(username) > 32:
        raise ValueError('Username is required and must be at most 32 characters.')
    if len(password) < 8:
        raise ValueError('Password must be at least 8 characters.')
    if password != password_confirmation:
        raise ValueError('Passwords do not match.')

    return school_name, school_code, username, password


def main():
    target = validate_database_target(Config)

    from app import app, db
    from platform_bp.config.modules import MODULE_CATALOG

    with app.app_context():
        app_target = validate_database_target(app.config)
        if app_target != target:
            raise SystemExit('The Flask application database target differs from the approved local target.')

        try:
            with db.engine.connect() as connection:
                server_hostname = verify_connected_database(connection, target)
                verify_bootstrap_schema(connection)
                connection.commit()

                print(f'Verified local database server: {server_hostname} ({target.server_identity_kind})')
                print(f'Approved database target: {target.confirmation}')
                try:
                    school_name, school_code, username, password = _prompt_for_details()
                except ValueError as exc:
                    raise SystemExit(str(exc)) from None

                require_target_confirmation(target, school_code, server_hostname)

                with Session(bind=connection) as session:
                    try:
                        school_id, admin_id = create_school_admin(
                            session,
                            school_name=school_name,
                            school_code=school_code,
                            username=username,
                            password=password,
                            module_codes=(module['code'] for module in MODULE_CATALOG),
                        )
                    except ValueError as exc:
                        raise SystemExit(str(exc)) from None
        except BootstrapSafetyError as exc:
            raise SystemExit(f'Safety check failed: {exc}') from None
        except SQLAlchemyError:
            raise SystemExit(
                'Database operation failed and was rolled back. Verify migrations and local database permissions.'
            ) from None
        finally:
            if 'password' in locals():
                del password

    print(f'Created school {school_code} and administrator {username} (school ID {school_id}, user ID {admin_id}).')
    print('Use the school code, username, and password you entered on the login page.')


if __name__ == '__main__':
    main()
