"""Reset an administrator password only in an explicitly approved local MySQL DB."""
from __future__ import annotations

import getpass
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from config import Config  # noqa: E402
from scripts.create_local_admin import (  # noqa: E402
    BootstrapSafetyError,
    validate_database_target,
    verify_connected_database,
)


def reset_local_admin_password(session, *, school_code, username, password):
    """Atomically reset a local administrator password."""
    from blueprints.auth.utils import hash_password
    from models import School, User

    normalized_code = (school_code or '').strip().upper()
    normalized_username = (username or '').strip()

    if not re.fullmatch(r'[A-Z0-9_-]{1,20}', normalized_code):
        raise ValueError('School code must be 1-20 letters, numbers, underscores, or hyphens.')
    if not normalized_username or len(normalized_username) > 32:
        raise ValueError('Username is required and must be at most 32 characters.')
    if not isinstance(password, str) or len(password) < 8:
        raise ValueError('Password must be at least 8 characters.')

    with session.begin():
        school = session.query(School).filter_by(code=normalized_code).first()
        if school is None:
            raise ValueError(f'School code {normalized_code} was not found.')

        admin = session.query(User).filter_by(
            username=normalized_username,
            school_id=school.id,
        ).first()
        if admin is None:
            raise ValueError(
                f'User {normalized_username} was not found in school {normalized_code}.'
            )
        if admin.TA != 1:
            raise ValueError(
                f'User {normalized_username} is not an administrator for school {normalized_code}.'
            )

        admin.pwd = hash_password(password)
        admin.access_flag = 1

    return school.id, admin.userNo


def main():
    target = validate_database_target(Config)

    from app import app, db

    with app.app_context():
        app_target = validate_database_target(app.config)
        if app_target != target:
            raise SystemExit('The Flask application database target differs from the approved local target.')

        try:
            with db.engine.connect() as connection:
                server_hostname = verify_connected_database(connection, target)
                school_code = 'S01'
                username = 'Admin'

                print(f'Verified local database server: {server_hostname} (server_id)')
                print(f'Approved database target: {target.confirmation}')

                password = getpass.getpass('New local Admin password (minimum 8 characters): ')
                confirmation = getpass.getpass('Confirm password: ')
                if password != confirmation:
                    raise ValueError('Passwords do not match.')

                expected = (
                    f'RESET {school_code}/{username} IN {target.confirmation} '
                    f'ON {server_hostname}'
                )
                typed = input(
                    'To reset this local administrator password, type exactly:\n'
                    f'{expected}\n> '
                )
                if typed != expected:
                    raise BootstrapSafetyError(
                        'Confirmation did not match; no database changes were made.'
                    )

                from sqlalchemy.orm import Session

                with Session(bind=connection) as session:
                    try:
                        school_id, admin_id = reset_local_admin_password(
                            session,
                            school_code=school_code,
                            username=username,
                            password=password,
                        )
                    finally:
                        del password
                        del confirmation

                connection.commit()
        except BootstrapSafetyError as exc:
            raise SystemExit(f'Safety check failed: {exc}') from None
        except ValueError as exc:
            raise SystemExit(str(exc)) from None

    print(
        f'Reset administrator {username} for school {school_code} '
        f'(school ID {school_id}, user ID {admin_id}).'
    )


if __name__ == '__main__':
    main()
