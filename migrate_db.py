import pymysql
import os
import glob
import argparse
import hashlib
import json
import ipaddress
import socket
import re
import sys
import config


class MigrationError(RuntimeError):
    """Raised when one or more database migration statements fail."""


SCHEMA_MIGRATION_NAME = 'schema.sql'
MIGRATION_LOCK_TIMEOUT_SECONDS = 15
MIGRATION_LOCK_PREFIX = 'uniform_issuance_migrations'
PRODUCTION_ENVIRONMENT_MARKERS = (
    'RENDER', 'RENDER_SERVICE_ID', 'RENDER_INSTANCE_ID', 'RENDER_EXTERNAL_URL',
    'DYNO', 'RAILWAY_ENVIRONMENT', 'RAILWAY_PROJECT_ID', 'RAILWAY_SERVICE_ID',
    'FLY_APP_NAME', 'K_SERVICE', 'KUBERNETES_SERVICE_HOST',
    'ECS_CONTAINER_METADATA_URI', 'ECS_CONTAINER_METADATA_URI_V4',
    'WEBSITE_INSTANCE_ID', 'WEBSITE_SITE_NAME', 'VERCEL', 'VERCEL_ENV',
    'AWS_EXECUTION_ENV', 'AWS_LAMBDA_FUNCTION_NAME', 'GAE_ENV',
    'GOOGLE_CLOUD_PROJECT', 'CF_PAGES', 'HEROKU_APP_NAME',
)


def _migration_target_config():
    """Fail closed unless a local or explicitly opted-in production DB is targeted."""
    env = os.environ
    hosted = any(marker in env for marker in PRODUCTION_ENVIRONMENT_MARKERS)
    production_environment = any(
        (env.get(name) or '').strip().lower() in {'production', 'prod', 'staging'}
        for name in ('APP_ENV', 'ENVIRONMENT', 'FLASK_ENV', 'NODE_ENV')
    )
    production_opt_in = (env.get('ALLOW_PRODUCTION_MIGRATIONS') or '').strip().lower() == 'true'

    if hosted or production_environment or production_opt_in:
        if not production_opt_in:
            if hosted:
                raise MigrationError('Database migrations are disabled in hosted environments.')
            raise MigrationError('Database migrations are disabled in production and staging.')

        try:
            host = (env.get('DB_HOST') or getattr(config, 'DB_HOST', '')).strip()
            port = int(env.get('DB_PORT') or getattr(config, 'DB_PORT', 3306))
            user = (env.get('DB_USER') or getattr(config, 'DB_USER', '')).strip()
            password = env.get('DB_PASSWORD') or env.get('DB_PASS') or getattr(config, 'DB_PASSWORD', '')
            database = (env.get('DB_NAME') or getattr(config, 'DB_NAME', '')).strip()
        except (TypeError, ValueError, AttributeError):
            raise MigrationError('Production migration target configuration is incomplete.') from None
        try:
            is_loopback = ipaddress.ip_address(host).is_loopback
        except ValueError:
            is_loopback = host.lower() in {'localhost', 'localhost.localdomain'}

        if (not host or not database or not user or not password
                or not 1 <= port <= 65535 or is_loopback):
            raise MigrationError(
                'Production migrations require explicit remote DB_HOST, DB_PORT, DB_NAME, '
                'DB_USER, and DB_PASSWORD settings.'
            )

        print(
            'PRODUCTION MIGRATION MODE ENABLED for {}/{}.'.format(host, database),
            file=sys.stderr,
        )
        return {
            'host': host, 'port': port, 'database': database,
            'mode': 'production',
        }

    if (env.get('ALLOW_LOCAL_MIGRATIONS') or '').strip().lower() != 'true':
        raise MigrationError('Set ALLOW_LOCAL_MIGRATIONS=true for an explicitly approved local database.')
    if (env.get('APP_ENV') or '').strip().lower() != 'development':
        raise MigrationError('APP_ENV must be explicitly set to development for local migrations.')

    try:
        configured_host = os.environ.get('DB_HOST', getattr(config, 'DB_HOST', 'localhost'))
        configured_port = int(os.environ.get('DB_PORT', getattr(config, 'DB_PORT', 3306)))
        configured_user = os.environ.get('DB_USER', getattr(config, 'DB_USER', ''))
        configured_database = os.environ.get('DB_NAME', getattr(config, 'DB_NAME', ''))
        approved_host = env['LOCAL_DB_HOST'].strip()
        approved_port = int(env['LOCAL_DB_PORT'])
        approved_user = env['LOCAL_DB_USER'].strip()
        approved_database = env['LOCAL_DB_NAME'].strip()
        approved_server_id = env['LOCAL_DB_SERVER_ID'].strip()
        approved_server_hostname = env['LOCAL_DB_SERVER_HOSTNAME'].strip().lower()
        target_ip = ipaddress.ip_address(configured_host)
        approved_ip = ipaddress.ip_address(approved_host)
        server_id = int(approved_server_id)
    except (KeyError, TypeError, ValueError):
        raise MigrationError(
            'Configure local DB host, port, database, user, LOCAL_DB_SERVER_ID, and '
            'LOCAL_DB_SERVER_HOSTNAME before running migrations.'
        ) from None

    if (not target_ip.is_loopback or not approved_ip.is_loopback or target_ip != approved_ip
            or configured_port != approved_port or not 1 <= approved_port <= 65535
            or configured_user != approved_user or configured_database != approved_database
            or not approved_server_hostname or server_id < 0):
        raise MigrationError('Configured database does not match the explicitly approved local target.')
    if not approved_database.lower().endswith(('_local', '_dev', '_test')):
        raise MigrationError('LOCAL_DB_NAME must end in _local, _dev, or _test.')
    return {
        'host': str(approved_ip), 'port': approved_port, 'database': approved_database,
        'server_id': server_id, 'server_hostname': approved_server_hostname,
    }


def _verify_connected_migration_target(connection, target):
    """Verify selected schema, MariaDB identity, and TCP peer before any DDL."""
    try:
        with connection.cursor() as cursor:
            cursor.execute(
                'SELECT DATABASE() AS database_name, @@hostname AS server_hostname, '
                '@@port AS server_port, @@server_id AS server_id, VERSION() AS server_version'
            )
            row = cursor.fetchone()
            values = (
                (row['database_name'], row['server_hostname'], row['server_port'],
                 row['server_id'], row['server_version'])
                if isinstance(row, dict) else row
            )
            database, hostname, port, server_id, version = values
    except Exception as exc:
        connection.close()
        raise MigrationError('Could not independently verify the connected MariaDB target.') from exc
    is_mariadb = 'mariadb' in str(version).lower()
    if target.get('mode') == 'production':
        try:
            peer = connection._sock.getpeername()
            peer_ip = ipaddress.ip_address(str(peer[0]).split('%', 1)[0])
            peer_port = int(peer[1])
            expected_ips = {
                ipaddress.ip_address(item[4][0].split('%', 1)[0])
                for item in socket.getaddrinfo(
                    target['host'], target['port'], type=socket.SOCK_STREAM
                )
            }
        except Exception as exc:
            connection.close()
            raise MigrationError(
                'Could not independently verify the production database network target.'
            ) from exc
        if (not is_mariadb or peer_ip not in expected_ips
                or peer_port != target['port'] or str(database) != target['database']):
            connection.close()
            raise MigrationError(
                'Connected database identity does not match the explicitly approved production target.'
            )
        print(
            'Verified production MariaDB target: {}/{} (server {}).'.format(
                target['host'], database, hostname
            ),
            file=sys.stderr,
        )
        return

    try:
        peer = connection._sock.getpeername()
        peer_ip = ipaddress.ip_address(str(peer[0]).split('%', 1)[0])
        peer_port = int(peer[1])
    except Exception as exc:
        connection.close()
        raise MigrationError('Could not independently verify the connected local MariaDB target.') from exc
    if (not is_mariadb or not peer_ip.is_loopback or str(peer_ip) != target['host']
            or peer_port != target['port'] or str(database) != target['database']
            or int(port) != target['port'] or str(hostname).strip().lower() != target['server_hostname']
            or int(server_id) != target['server_id']):
        connection.close()
        raise MigrationError('Connected database identity does not match the approved local MariaDB target.')


def _ensure_migration_journal(cursor):
    cursor.execute(
        '''
        CREATE TABLE IF NOT EXISTS schema_migrations (
            migration_name VARCHAR(255) NOT NULL PRIMARY KEY,
            applied_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        '''
    )
    cursor.execute(
        '''
        CREATE TABLE IF NOT EXISTS schema_migration_checksums (
            migration_name VARCHAR(255) NOT NULL PRIMARY KEY,
            checksum CHAR(64) NOT NULL,
            recorded_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (migration_name) REFERENCES schema_migrations(migration_name)
        )
        '''
    )


def _migration_is_applied(cursor, migration_name):
    return _get_applied_migration(cursor, migration_name) is not None


def _get_applied_migration(cursor, migration_name):
    cursor.execute(
        '''
        SELECT migrations.migration_name, checksums.checksum
        FROM schema_migrations AS migrations
        LEFT JOIN schema_migration_checksums AS checksums
          ON checksums.migration_name = migrations.migration_name
        WHERE migrations.migration_name IN (%s, %s)
        ''',
        (
            migration_name.replace('/', '\\'),
            migration_name.replace('\\', '/'),
        ),
    )
    applied_migration = cursor.fetchone()
    if applied_migration is None or isinstance(applied_migration, dict):
        if applied_migration is None:
            return None
        return {
            'migration_name': str(applied_migration['migration_name']).replace('\\', '/'),
            'checksum': applied_migration.get('checksum'),
        }
    return {
        'migration_name': str(applied_migration[0]).replace('\\', '/'),
        'checksum': applied_migration[1],
    }


def _record_migration(connection, cursor, migration_name, sql_script):
    try:
        connection.begin()
        cursor.execute(
            'INSERT INTO schema_migrations (migration_name) VALUES (%s)',
            (migration_name,),
        )
        cursor.execute(
            'INSERT INTO schema_migration_checksums (migration_name, checksum) VALUES (%s, %s)',
            (migration_name, _calculate_checksum(sql_script)),
        )
        connection.commit()
    except Exception:
        connection.rollback()
        raise


def _statement_without_line_comments(statement):
    return '\n'.join(
        line for line in statement.splitlines()
        if not line.lstrip().startswith('--')
    ).strip()


def _is_uniform_prices_item_reference_statement(statement):
    normalized = ' '.join(
        _statement_without_line_comments(statement).lower().split()
    )
    return normalized == (
        'alter table uniform_prices add column item_id int, '
        'add foreign key (item_id) references item_stock(item_id) '
        'on delete cascade'
    )


def _migration_row_value(row, key, position):
    if isinstance(row, dict):
        return row.get(key)
    return row[position]


def _table_indexes(cursor, table_name):
    cursor.execute(
        f'''
        SELECT index_name, non_unique,
               GROUP_CONCAT(column_name ORDER BY seq_in_index) AS columns_in_index
        FROM information_schema.statistics
        WHERE table_schema = DATABASE()
          AND table_name = '{table_name}'
        GROUP BY index_name, non_unique
        '''
    )
    return {
        str(_migration_row_value(row, 'index_name', 0)).lower(): (
            int(_migration_row_value(row, 'non_unique', 1)),
            tuple(
                column.strip().lower()
                for column in str(_migration_row_value(row, 'columns_in_index', 2)).split(',')
            ),
        )
        for row in cursor.fetchall()
    }


def _grading_scales_indexes(cursor):
    return _table_indexes(cursor, 'grading_scales')


def _named_foreign_key_definition(cursor, constraint_name):
    cursor.execute(
        '''
        SELECT k.table_name, k.column_name, k.referenced_table_name,
               k.referenced_column_name, k.ordinal_position,
               r.delete_rule, r.update_rule
        FROM information_schema.key_column_usage AS k
        JOIN information_schema.referential_constraints AS r
          ON r.constraint_schema = k.constraint_schema
         AND r.constraint_name = k.constraint_name
        WHERE k.constraint_schema = DATABASE()
          AND k.constraint_name = %s
          AND k.referenced_table_name IS NOT NULL
        ORDER BY k.ordinal_position
        ''',
        (constraint_name,),
    )
    return cursor.fetchall()


def _normalized_foreign_key_row(row):
    keys = (
        'table_name',
        'column_name',
        'referenced_table_name',
        'referenced_column_name',
        'ordinal_position',
        'delete_rule',
        'update_rule',
    )
    values = tuple(
        _migration_row_value(row, key, index)
        for index, key in enumerate(keys)
    )
    return tuple(
        str(value).lower() if index in {0, 1, 2, 3} else
        int(value) if index == 4 else
        str(value).upper()
        for index, value in enumerate(values)
    )


def _execute_resumable_grading_scales_statement(cursor, statement):
    """Resume migration 014's first section after MariaDB/MySQL DDL auto-commit."""
    normalized = ' '.join(
        _statement_without_line_comments(statement).lower().split()
    ).rstrip(';')

    if normalized == (
        'alter table `grading_scales` add column `school_id` int null after `is_default`'
    ):
        cursor.execute(
            "SELECT data_type FROM information_schema.columns "
            "WHERE table_schema = DATABASE() AND table_name = 'grading_scales' "
            "AND column_name = 'school_id'"
        )
        existing_column = cursor.fetchone()
        if existing_column is None:
            cursor.execute(statement)
        elif str(_migration_row_value(existing_column, 'data_type', 0)).lower() != 'int':
            raise MigrationError('grading_scales.school_id exists with an incompatible type.')
        return True

    if normalized == (
        'alter table `grading_scales` modify column `school_id` int not null default 1'
    ):
        existing = _column_definition(cursor, 'grading_scales', 'school_id')
        if existing is None or str(existing[0]).lower() != 'int':
            raise MigrationError(
                'grading_scales.school_id is missing or has an incompatible type.'
            )
        if str(existing[1]).upper() != 'NO' or str(existing[2]) != '1':
            cursor.execute(statement)
        return True

    if normalized == (
        'alter table `grading_scales` add key `idx_grading_scales_school_id` (`school_id`)'
    ):
        indexes = _grading_scales_indexes(cursor)
        existing = indexes.get('idx_grading_scales_school_id')
        if existing and existing != (1, ('school_id',)):
            raise MigrationError('idx_grading_scales_school_id exists with incompatible columns.')
        if not existing:
            cursor.execute(statement)
        return True

    if normalized == (
        'alter table `grading_scales` add constraint `fk_grading_scales_school_id` '
        'foreign key (`school_id`) references `schools` (`id`)'
    ):
        existing = _named_foreign_key_definition(
            cursor, 'fk_grading_scales_school_id'
        )
        if existing:
            expected = (
                'grading_scales', 'school_id', 'schools', 'id', 1,
                'RESTRICT', 'RESTRICT',
            )
            if len(existing) != 1 or _normalized_foreign_key_row(existing[0]) != expected:
                raise MigrationError(
                    'fk_grading_scales_school_id exists but does not match the expected tenant foreign key.'
                )
        else:
            cursor.execute(statement)
        return True

    if normalized == 'alter table `grading_scales` drop index `name`':
        indexes = _grading_scales_indexes(cursor)
        old_unique_indexes = [
            name for name, (non_unique, columns) in indexes.items()
            if non_unique == 0 and columns == ('name',)
        ]
        if len(old_unique_indexes) > 1:
            raise MigrationError('Multiple global grading scale name indexes exist; inspect the schema manually.')
        if old_unique_indexes:
            cursor.execute(
                f'ALTER TABLE `grading_scales` DROP INDEX `{old_unique_indexes[0]}`'
            )
        elif indexes.get('uq_grading_scales_school_name') != (
            0, ('school_id', 'name')
        ):
            raise MigrationError(
                'The global grading scale name index is missing and the school-scoped unique index is absent.'
            )
        return True

    if normalized == (
        'alter table `grading_scales` add unique key `uq_grading_scales_school_name` '
        '(`school_id`, `name`)'
    ):
        indexes = _grading_scales_indexes(cursor)
        existing = indexes.get('uq_grading_scales_school_name')
        if existing and existing != (0, ('school_id', 'name')):
            raise MigrationError('uq_grading_scales_school_name exists with incompatible columns.')
        if not existing:
            cursor.execute(statement)
        return True

    return False


def _execute_resumable_exam_classes_statement(cursor, statement):
    normalized = ' '.join(
        _statement_without_line_comments(statement).lower().split()
    ).rstrip(';')
    add_school_id = (
        normalized == 'alter table `exam_classes` add column `school_id` int null after `class_id`'
    )
    add_school_index = (
        normalized == 'alter table `exam_classes` add key `idx_exam_classes_school_id` (`school_id`)'
    )
    add_exam_index = (
        normalized == 'alter table `exam_classes` add key `idx_exam_classes_exam_id` (`exam_id`)'
    )
    add_school_scope_fk = normalized == (
        'alter table `exam_classes` add constraint `fk_exam_classes_school_scope` '
        'foreign key (`school_id`) references `schools` (`id`)'
    )
    add_scoped_unique = normalized == (
        'alter table `exam_classes` add unique key `uq_exam_classes_school_exam_class` '
        '(`school_id`, `exam_id`, `class_id`)'
    )
    if add_school_id:
        cursor.execute(
            "SELECT data_type FROM information_schema.columns "
            "WHERE table_schema = DATABASE() AND table_name = 'exam_classes' "
            "AND column_name = 'school_id'"
        )
        existing_column = cursor.fetchone()
        if existing_column is None:
            cursor.execute(statement)
        elif str(_migration_row_value(existing_column, 'data_type', 0)).lower() != 'int':
            raise MigrationError('exam_classes.school_id exists with an incompatible type.')
        return True

    if normalized == (
        'alter table `exam_classes` modify column `school_id` int not null default 1'
    ):
        existing = _column_definition(cursor, 'exam_classes', 'school_id')
        if existing is None or str(existing[0]).lower() != 'int':
            raise MigrationError(
                'exam_classes.school_id is missing or has an incompatible type.'
            )
        if str(existing[1]).upper() != 'NO' or str(existing[2]) != '1':
            cursor.execute(statement)
        return True

    if add_school_index or add_exam_index or add_scoped_unique:
        indexes = _table_indexes(cursor, 'exam_classes')
        expected = (
            (1, ('school_id',)) if add_school_index else
            (1, ('exam_id',)) if add_exam_index else
            (0, ('school_id', 'exam_id', 'class_id'))
        )
        index_name = (
            'idx_exam_classes_school_id' if add_school_index else
            'idx_exam_classes_exam_id' if add_exam_index else
            'uq_exam_classes_school_exam_class'
        )
        existing_index = indexes.get(index_name)
        if existing_index and existing_index != expected:
            raise MigrationError(f'{index_name} exists with incompatible columns or uniqueness.')
        if not existing_index:
            cursor.execute(statement)
        return True

    if add_school_scope_fk:
        existing = _named_foreign_key_definition(
            cursor, 'fk_exam_classes_school_scope'
        )
        if existing:
            expected_fk = (
                'exam_classes', 'school_id', 'schools', 'id', 1,
                'RESTRICT', 'RESTRICT',
            )
            if len(existing) != 1 or _normalized_foreign_key_row(existing[0]) != expected_fk:
                raise MigrationError('fk_exam_classes_school_scope exists with an incompatible definition.')
        else:
            cursor.execute(statement)
        return True

    if normalized != 'alter table `exam_classes` drop index `unique_exam_class`':
        return False

    indexes = _table_indexes(cursor, 'exam_classes')
    old_index = indexes.get('unique_exam_class')
    scoped_index = indexes.get('uq_exam_classes_school_exam_class')

    if old_index:
        if old_index != (0, ('exam_id', 'class_id')):
            raise MigrationError(
                'unique_exam_class exists with unexpected columns; inspect exam_classes manually.'
            )
        cursor.execute('ALTER TABLE `exam_classes` DROP INDEX `unique_exam_class`')
    elif scoped_index != (0, ('school_id', 'exam_id', 'class_id')):
        raise MigrationError(
            'Neither the legacy nor expected school-scoped exam_classes unique index exists.'
        )
    return True


def _column_definition(cursor, table_name, column_name):
    cursor.execute(
        '''
        SELECT data_type, is_nullable, column_default
        FROM information_schema.columns
        WHERE table_schema = DATABASE()
          AND table_name = %s
          AND column_name = %s
        ''',
        (table_name, column_name),
    )
    row = cursor.fetchone()
    if row is None:
        return None
    return tuple(
        _migration_row_value(row, key, index)
        for index, key in enumerate(('data_type', 'is_nullable', 'column_default'))
    )


def _execute_collation_safe_backfill(cursor, statement):
    normalized = ' '.join(
        _statement_without_line_comments(statement).lower().split()
    ).rstrip(';')

    collation_safe_updates = {
        (
            'update `exam_marks` em join `studentinfo` si '
            'on em.`student_id` = si.`admno` '
            'set em.`school_id` = si.`school_id` '
            'where em.`school_id` is null'
        ): '''
            UPDATE `exam_marks` em
            JOIN `studentinfo` si
              ON CONVERT(em.`student_id` USING utf8mb4) COLLATE utf8mb4_unicode_ci
               = CONVERT(si.`AdmNo` USING utf8mb4) COLLATE utf8mb4_unicode_ci
            SET em.`school_id` = si.`school_id`
            WHERE em.`school_id` IS NULL
        ''',
        (
            'update `fee_adjustments` fa join `studentinfo` si '
            'on fa.`admno` = si.`admno` '
            'set fa.`school_id` = si.`school_id` '
            'where fa.`school_id` is null'
        ): '''
            UPDATE `fee_adjustments` fa
            JOIN `studentinfo` si
              ON CONVERT(fa.`admno` USING utf8mb4) COLLATE utf8mb4_unicode_ci
               = CONVERT(si.`AdmNo` USING utf8mb4) COLLATE utf8mb4_unicode_ci
            SET fa.`school_id` = si.`school_id`
            WHERE fa.`school_id` IS NULL
        ''',
        (
            'update `fee_ledger` fl join `studentinfo` si '
            'on fl.`admno` = si.`admno` '
            'set fl.`school_id` = si.`school_id` '
            'where fl.`school_id` is null or fl.`school_id` = 1'
        ): '''
            UPDATE `fee_ledger` fl
            JOIN `studentinfo` si
              ON CONVERT(fl.`admno` USING utf8mb4) COLLATE utf8mb4_unicode_ci
               = CONVERT(si.`AdmNo` USING utf8mb4) COLLATE utf8mb4_unicode_ci
            SET fl.`school_id` = si.`school_id`
            WHERE fl.`school_id` IS NULL OR fl.`school_id` = 1
        ''',
    }
    collation_safe_statement = collation_safe_updates.get(normalized)
    if collation_safe_statement:
        cursor.execute(collation_safe_statement)
        return True
    return False


def _execute_resumable_exam_fee_statement(cursor, statement):
    """Resume migration 014's remaining DDL after MariaDB/MySQL auto-commits."""
    if _execute_collation_safe_backfill(cursor, statement):
        return True
    normalized = ' '.join(
        _statement_without_line_comments(statement).lower().split()
    ).rstrip(';')

    add_columns = {
        'alter table `grading_details` add column `school_id` int null after `principal_remarks`':
            'grading_details',
        'alter table `exam_series` add column `school_id` int null after `created_by`':
            'exam_series',
        'alter table `exam_marks` add column `school_id` int null after `p_remarks`':
            'exam_marks',
        'alter table `fee_adjustments` add column `school_id` int null after `approved_by`':
            'fee_adjustments',
    }
    if normalized in add_columns:
        table_name = add_columns[normalized]
        existing = _column_definition(cursor, table_name, 'school_id')
        if existing is None:
            cursor.execute(statement)
        elif str(existing[0]).lower() != 'int':
            raise MigrationError(
                f'{table_name}.school_id exists with an incompatible type.'
            )
        return True

    modify_columns = {
        f'alter table `{table_name}` modify column `school_id` int not null default 1':
            table_name
        for table_name in (
            'grading_details',
            'exam_series',
            'exam_marks',
            'fee_adjustments',
        )
    }
    if normalized in modify_columns:
        table_name = modify_columns[normalized]
        existing = _column_definition(cursor, table_name, 'school_id')
        if existing is None or str(existing[0]).lower() != 'int':
            raise MigrationError(
                f'{table_name}.school_id is missing or has an incompatible type.'
            )
        if str(existing[1]).upper() != 'NO' or str(existing[2]) != '1':
            cursor.execute(statement)
        return True

    add_indexes = {
        'alter table `grading_details` add key `idx_grading_details_school_id` (`school_id`)':
            ('grading_details', 'idx_grading_details_school_id', (1, ('school_id',))),
        'alter table `grading_details` add key `idx_grading_details_school_scale` (`school_id`, `scale_id`)':
            ('grading_details', 'idx_grading_details_school_scale', (1, ('school_id', 'scale_id'))),
        'alter table `grading_details` add unique key `uq_grading_details_school_scale_grade` (`school_id`, `scale_id`, `grade`)':
            ('grading_details', 'uq_grading_details_school_scale_grade', (0, ('school_id', 'scale_id', 'grade'))),
        'alter table `exam_series` add key `idx_exam_series_school_id` (`school_id`)':
            ('exam_series', 'idx_exam_series_school_id', (1, ('school_id',))),
        'alter table `exam_marks` add key `idx_exam_marks_school_id` (`school_id`)':
            ('exam_marks', 'idx_exam_marks_school_id', (1, ('school_id',))),
        'alter table `exam_marks` add key `idx_exam_marks_school_exam` (`school_id`, `exam_id`)':
            ('exam_marks', 'idx_exam_marks_school_exam', (1, ('school_id', 'exam_id'))),
        'alter table `fee_structures` add key `idx_fee_structures_academic_year_id` (`academic_year_id`)':
            ('fee_structures', 'idx_fee_structures_academic_year_id', (1, ('academic_year_id',))),
        'alter table `fee_adjustments` add key `idx_fee_adjustments_school_id` (`school_id`)':
            ('fee_adjustments', 'idx_fee_adjustments_school_id', (1, ('school_id',))),
        'alter table `fee_adjustments` add key `idx_fee_adjustments_school_admno` (`school_id`, `admno`)':
            ('fee_adjustments', 'idx_fee_adjustments_school_admno', (1, ('school_id', 'admno'))),
    }
    compound_indexes = {
        (
            'alter table `grading_details` add key `idx_grading_details_school_id` (`school_id`), '
            'add key `idx_grading_details_school_scale` (`school_id`, `scale_id`)'
        ): (
            'grading_details',
            (
                ('idx_grading_details_school_id', (1, ('school_id',))),
                ('idx_grading_details_school_scale', (1, ('school_id', 'scale_id'))),
            ),
        ),
        (
            'alter table `exam_marks` add key `idx_exam_marks_school_id` (`school_id`), '
            'add key `idx_exam_marks_school_exam` (`school_id`, `exam_id`)'
        ): (
            'exam_marks',
            (
                ('idx_exam_marks_school_id', (1, ('school_id',))),
                ('idx_exam_marks_school_exam', (1, ('school_id', 'exam_id'))),
            ),
        ),
        (
            'alter table `fee_adjustments` add key `idx_fee_adjustments_school_id` (`school_id`), '
            'add key `idx_fee_adjustments_school_admno` (`school_id`, `admno`)'
        ): (
            'fee_adjustments',
            (
                ('idx_fee_adjustments_school_id', (1, ('school_id',))),
                ('idx_fee_adjustments_school_admno', (1, ('school_id', 'admno'))),
            ),
        ),
    }
    compound_definition = compound_indexes.get(normalized)
    if compound_definition:
        table_name, definitions = compound_definition
        existing_indexes = _table_indexes(cursor, table_name)
        missing_clauses = []
        for index_name, expected in definitions:
            existing = existing_indexes.get(index_name)
            if existing and existing != expected:
                raise MigrationError(
                    f'{index_name} exists with incompatible columns or uniqueness.'
                )
            if not existing:
                columns = ', '.join(f'`{column}`' for column in expected[1])
                missing_clauses.append(f'ADD KEY `{index_name}` ({columns})')
        if missing_clauses:
            cursor.execute(
                f'ALTER TABLE `{table_name}` ' + ', '.join(missing_clauses)
            )
        return True

    index_definition = add_indexes.get(normalized)
    if index_definition:
        table_name, index_name, expected = index_definition
        existing = _table_indexes(cursor, table_name).get(index_name)
        if existing and existing != expected:
            raise MigrationError(
                f'{index_name} exists with incompatible columns or uniqueness.'
            )
        if not existing:
            cursor.execute(statement)
        return True

    add_foreign_keys = {
        'alter table `grading_details` add constraint `fk_grading_details_school_id` foreign key (`school_id`) references `schools` (`id`)':
            ('fk_grading_details_school_id', ('grading_details', 'school_id', 'schools', 'id', 1, 'RESTRICT', 'RESTRICT')),
        'alter table `exam_series` add constraint `fk_exam_series_school_id` foreign key (`school_id`) references `schools` (`id`)':
            ('fk_exam_series_school_id', ('exam_series', 'school_id', 'schools', 'id', 1, 'RESTRICT', 'RESTRICT')),
        'alter table `exam_marks` add constraint `fk_exam_marks_school_id` foreign key (`school_id`) references `schools` (`id`)':
            ('fk_exam_marks_school_id', ('exam_marks', 'school_id', 'schools', 'id', 1, 'RESTRICT', 'RESTRICT')),
        'alter table `fee_adjustments` add constraint `fk_fee_adjustments_school_id` foreign key (`school_id`) references `schools` (`id`)':
            ('fk_fee_adjustments_school_id', ('fee_adjustments', 'school_id', 'schools', 'id', 1, 'RESTRICT', 'RESTRICT')),
    }
    foreign_key_definition = add_foreign_keys.get(normalized)
    if foreign_key_definition:
        constraint_name, expected = foreign_key_definition
        existing = _named_foreign_key_definition(cursor, constraint_name)
        if existing:
            if (
                len(existing) != 1
                or _normalized_foreign_key_row(existing[0]) != expected
            ):
                raise MigrationError(
                    f'{constraint_name} exists with an incompatible definition.'
                )
        else:
            cursor.execute(statement)
        return True

    if normalized == 'alter table `fee_structures` drop index `unique_structure_scope`':
        indexes = _table_indexes(cursor, 'fee_structures')
        old_index = indexes.get('unique_structure_scope')
        expected_old = (0, (
            'academic_year_id',
            'term_id',
            'class_group_code',
            'student_category',
            'class_id',
        ))
        expected_new = (0, (
            'school_id',
            'academic_year_id',
            'term_id',
            'class_group_code',
            'student_category',
            'class_id',
        ))
        if old_index == expected_old:
            cursor.execute(statement)
        elif old_index != expected_new:
            raise MigrationError(
                'unique_structure_scope is missing or has an unexpected definition.'
            )
        return True

    if normalized == (
        'alter table `fee_structures` add unique key `unique_structure_scope` '
        '(`school_id`, `academic_year_id`, `term_id`, `class_group_code`, '
        '`student_category`, `class_id`)'
    ):
        expected = (0, (
            'school_id',
            'academic_year_id',
            'term_id',
            'class_group_code',
            'student_category',
            'class_id',
        ))
        existing = _table_indexes(cursor, 'fee_structures').get(
            'unique_structure_scope'
        )
        if existing and existing != expected:
            raise MigrationError(
                'unique_structure_scope exists with incompatible columns or uniqueness.'
            )
        if not existing:
            cursor.execute(statement)
        return True

    return False


def _execute_resumable_multi_tenant_statement(cursor, statement):
    """Make migration 012 safe when the baseline schema already has tenant DDL."""
    normalized = ' '.join(
        _statement_without_line_comments(statement).lower().split()
    ).rstrip(';')

    column_additions = {
        f'alter table `{table}` add column `school_id` int not null default 1':
            (table, 'school_id', 'int', 'NO', '1')
        for table in (
            'buses',
            'fuel_vouchers',
            'fuel_invoices',
            'oil_records',
            'item_stock',
            'stock_movements',
            'uniform_receipts',
            'fodebit',
        )
    }
    column_additions.update({
        'alter table `buses` add column `school_id` int not null default 1 after `current_mileage`':
            ('buses', 'school_id', 'int', 'NO', '1'),
        'alter table `buses` add column `active` tinyint(1) default 1':
            ('buses', 'active', 'tinyint', 'YES', '1'),
        'alter table `fuel_vouchers` add column `school_id` int not null default 1':
            ('fuel_vouchers', 'school_id', 'int', 'NO', '1'),
        'alter table `fuel_invoices` add column `school_id` int not null default 1':
            ('fuel_invoices', 'school_id', 'int', 'NO', '1'),
        'alter table `oil_records` add column `school_id` int not null default 1':
            ('oil_records', 'school_id', 'int', 'NO', '1'),
        'alter table `item_stock` add column `school_id` int not null default 1':
            ('item_stock', 'school_id', 'int', 'NO', '1'),
        'alter table `stock_movements` add column `school_id` int not null default 1':
            ('stock_movements', 'school_id', 'int', 'NO', '1'),
        'alter table `uniform_receipts` add column `school_id` int not null default 1':
            ('uniform_receipts', 'school_id', 'int', 'NO', '1'),
        'alter table `uniform_prices` add column if not exists `school_id` int not null default 1':
            ('uniform_prices', 'school_id', 'int', 'NO', '1'),
        'alter table `academic_years` add column if not exists `school_id` int not null default 1':
            ('academic_years', 'school_id', 'int', 'NO', '1'),
        'alter table `fee_ledger` add column if not exists `school_id` int not null default 1':
            ('fee_ledger', 'school_id', 'int', 'NO', '1'),
    })
    column_definition = column_additions.get(normalized)
    if column_definition:
        table_name, column_name, expected_type, expected_nullable, expected_default = column_definition
        existing = _column_definition(cursor, table_name, column_name)
        if existing is None:
            cursor.execute(statement)
        elif (
            str(existing[0]).lower() != expected_type
            or str(existing[1]).upper() != expected_nullable
            or str(existing[2]) != expected_default
        ):
            raise MigrationError(
                f'{table_name}.{column_name} exists with an incompatible definition.'
            )
        return True

    index_additions = {}
    for table_name in (
        'buses',
        'fuel_vouchers',
        'fuel_invoices',
        'oil_records',
        'stock_movements',
        'uniform_receipts',
        'uniform_prices',
        'academic_years',
        'fee_ledger',
        'fodebit',
    ):
        index_name = f'idx_{table_name}_school_id'
        index_additions[
            f'alter table `{table_name}` add key `{index_name}` (`school_id`)'
        ] = (table_name, index_name, (1, ('school_id',)))
        index_additions[
            f'alter table `{table_name}` add key if not exists `{index_name}` (`school_id`)'
        ] = (table_name, index_name, (1, ('school_id',)))

    index_additions.update({
        'alter table `item_stock` add key `idx_item_stock_school_id` (`school_id`)':
            ('item_stock', 'idx_item_stock_school_id', (1, ('school_id',))),
        'alter table `item_stock` add unique key `idx_item_stock_name_school` (`item_name`, `school_id`)':
            ('item_stock', 'idx_item_stock_name_school', (0, ('item_name', 'school_id'))),
    })
    index_definition = index_additions.get(normalized)
    if index_definition:
        table_name, index_name, expected = index_definition
        existing = _table_indexes(cursor, table_name).get(index_name)
        if existing and existing != expected:
            raise MigrationError(
                f'{index_name} exists with incompatible columns or uniqueness.'
            )
        if not existing:
            cursor.execute(statement)
        return True

    foreign_keys = {
        f'alter table `{table}` add constraint `fk_{table}_school_id` '
        'foreign key (`school_id`) references `schools` (`id`)':
            (f'fk_{table}_school_id', (
                table, 'school_id', 'schools', 'id', 1, 'RESTRICT', 'RESTRICT',
            ))
        for table in (
            'buses',
            'fuel_vouchers',
            'fuel_invoices',
            'oil_records',
            'item_stock',
            'stock_movements',
            'uniform_receipts',
            'fodebit',
        )
    }
    foreign_key = foreign_keys.get(normalized)
    if foreign_key:
        constraint_name, expected = foreign_key
        existing = _named_foreign_key_definition(cursor, constraint_name)
        if existing:
            if (
                len(existing) != 1
                or _normalized_foreign_key_row(existing[0]) != expected
            ):
                raise MigrationError(
                    f'{constraint_name} exists with an incompatible definition.'
                )
        else:
            cursor.execute(statement)
        return True

    if normalized == 'alter table `item_stock` drop index `item_name`':
        indexes = _table_indexes(cursor, 'item_stock')
        old_index = indexes.get('item_name')
        scoped_index = indexes.get('idx_item_stock_name_school')
        if old_index:
            if old_index != (0, ('item_name',)):
                raise MigrationError(
                    'item_stock.item_name index has an unexpected definition.'
                )
            cursor.execute(statement)
        elif scoped_index and scoped_index != (0, ('item_name', 'school_id')):
            raise MigrationError(
                'idx_item_stock_name_school exists with an incompatible definition.'
            )
        return True

    return False


def _ensure_uniform_prices_item_reference(cursor):
    cursor.execute(
        '''
        SELECT DATA_TYPE
        FROM information_schema.columns
        WHERE table_schema = DATABASE()
          AND table_name = 'uniform_prices'
          AND column_name = 'item_id'
        '''
    )
    item_column = cursor.fetchone()
    if item_column:
        data_type = (
            item_column.get('DATA_TYPE')
            if isinstance(item_column, dict)
            else item_column[0]
        )
        if str(data_type).lower() != 'int':
            raise MigrationError(
                'uniform_prices.item_id exists but is not an INT column; '
                'review the live schema before continuing.'
            )
    else:
        cursor.execute(
            'ALTER TABLE uniform_prices ADD COLUMN item_id INT'
        )

    cursor.execute(
        '''
        SELECT DATA_TYPE
        FROM information_schema.columns
        WHERE table_schema = DATABASE()
          AND table_name = 'item_stock'
          AND column_name = 'item_id'
        '''
    )
    stock_column = cursor.fetchone()
    if not stock_column:
        raise MigrationError(
            'item_stock.item_id is missing; cannot add the uniform_prices '
            'foreign key.'
        )
    stock_data_type = (
        stock_column.get('DATA_TYPE')
        if isinstance(stock_column, dict)
        else stock_column[0]
    )
    if str(stock_data_type).lower() != 'int':
        raise MigrationError(
            'item_stock.item_id is not an INT column; review the live schema '
            'before continuing.'
        )

    cursor.execute(
        '''
        SELECT referenced_table_name, referenced_column_name
        FROM information_schema.key_column_usage
        WHERE table_schema = DATABASE()
          AND table_name = 'uniform_prices'
          AND column_name = 'item_id'
          AND referenced_table_name IS NOT NULL
        '''
    )
    references = cursor.fetchall()
    expected_reference = ('item_stock', 'item_id')
    if references:
        actual_references = {
            (
                row.get('referenced_table_name'),
                row.get('referenced_column_name'),
            )
            if isinstance(row, dict)
            else tuple(row)
            for row in references
        }
        if actual_references != {expected_reference}:
            raise MigrationError(
                'uniform_prices.item_id has an unexpected foreign key; '
                'review the live schema before continuing.'
            )
        return

    cursor.execute(
        '''
        ALTER TABLE uniform_prices
        ADD CONSTRAINT fk_uniform_prices_item_stock
        FOREIGN KEY (item_id) REFERENCES item_stock(item_id)
        ON DELETE CASCADE
        '''
    )


def _calculate_checksum(sql_script):
    return hashlib.sha256(sql_script.encode('utf-8')).hexdigest()


def _split_sql_statements(sql_script):
    statements = []
    current = []
    quote = None
    index = 0

    while index < len(sql_script):
        char = sql_script[index]

        if quote:
            current.append(char)
            if char == '\\' and index + 1 < len(sql_script):
                index += 1
                current.append(sql_script[index])
            elif char == quote:
                if index + 1 < len(sql_script) and sql_script[index + 1] == quote:
                    index += 1
                    current.append(sql_script[index])
                else:
                    quote = None
            index += 1
            continue

        if char in ("'", '"', '`'):
            quote = char
            current.append(char)
            index += 1
            continue

        if sql_script.startswith('--', index) and (
            index + 2 == len(sql_script) or sql_script[index + 2].isspace()
        ):
            newline = sql_script.find('\n', index)
            if newline == -1:
                break
            current.append('\n')
            index = newline + 1
            continue

        if char == '#':
            newline = sql_script.find('\n', index)
            if newline == -1:
                break
            current.append('\n')
            index = newline + 1
            continue

        if sql_script.startswith('/*', index):
            comment_end = sql_script.find('*/', index + 2)
            if comment_end == -1:
                raise MigrationError('Unterminated block comment in SQL script.')
            current.append(sql_script[index:comment_end + 2])
            index = comment_end + 2
            continue

        if char == ';':
            statement = ''.join(current).strip()
            if statement:
                statements.append(statement)
            current = []
            index += 1
            continue

        current.append(char)
        index += 1

    statement = ''.join(current).strip()
    if statement:
        statements.append(statement)
    return statements


def _database_has_application_tables(cursor):
    cursor.execute(
        '''
        SELECT 1
        FROM information_schema.tables
        WHERE table_schema = DATABASE()
          AND table_type = 'BASE TABLE'
          AND table_name NOT IN (
              'schema_migrations',
              'schema_migration_checksums'
          )
        LIMIT 1
        '''
    )
    return cursor.fetchone() is not None


def _count_non_system_tables(cursor):
    cursor.execute(
        '''
        SELECT COUNT(*) AS table_count
        FROM information_schema.tables
        WHERE table_schema = DATABASE()
          AND table_type = 'BASE TABLE'
          AND table_name NOT IN (
              'schema_migrations',
              'schema_migration_checksums'
          )
        '''
    )
    result = cursor.fetchone()
    if result is None:
        return 0
    return result.get('table_count', 0) if isinstance(result, dict) else result[0]


def _get_migration_files():
    migration_files = sorted(
        path.replace('\\', '/') for path in glob.glob('migrations/*.sql')
    )
    if os.path.exists(SCHEMA_MIGRATION_NAME):
        return [SCHEMA_MIGRATION_NAME, *migration_files]
    return migration_files


def _migration_journal_state(cursor):
    cursor.execute(
        '''
        SELECT table_name
        FROM information_schema.tables
        WHERE table_schema = DATABASE()
          AND table_name IN ('schema_migrations', 'schema_migration_checksums')
        '''
    )
    rows = cursor.fetchall()
    names = {
        str(row.get('table_name') if isinstance(row, dict) else row[0]).lower()
        for row in rows
    }
    return names


def _read_migration_journal(cursor):
    names = _migration_journal_state(cursor)
    if not names:
        return {}
    required = {'schema_migrations', 'schema_migration_checksums'}
    if names != required:
        raise MigrationError(
            'Migration journal is incomplete: expected both schema_migrations and '
            'schema_migration_checksums. Inspect the database before reconciliation.'
        )

    cursor.execute(
        '''
        SELECT migrations.migration_name, checksums.checksum
        FROM schema_migrations AS migrations
        LEFT JOIN schema_migration_checksums AS checksums
          ON checksums.migration_name = migrations.migration_name
        '''
    )
    rows = cursor.fetchall()
    journal = {}
    for row in rows:
        if isinstance(row, dict):
            name, checksum = row['migration_name'], row.get('checksum')
        else:
            name, checksum = row[0], row[1]
        normalized_name = str(name).replace('\\', '/')
        if normalized_name in journal and journal[normalized_name] != checksum:
            raise MigrationError(
                f'Migration journal contains conflicting path entries for {normalized_name}.'
            )
        journal[normalized_name] = checksum
    return journal


def _validate_migration_history(cursor, migration_files):
    journal = _read_migration_journal(cursor)
    available = set(migration_files)
    missing_files = sorted(set(journal) - available)
    if missing_files:
        raise MigrationError(
            'Applied migration files are missing from this checkout: '
            + ', '.join(missing_files)
            + '. Restore the exact historical files before upgrading.'
        )

    for migration_name, recorded_checksum in journal.items():
        if not recorded_checksum:
            raise MigrationError(
                f'{migration_name} is recorded as applied without a checksum. '
                'It is unverified legacy history, not proof of integrity. '
                'Generate a read-only inspection report and reconcile explicitly.'
            )
        with open(migration_name, 'r', encoding='utf-8') as migration_file:
            current_checksum = _calculate_checksum(migration_file.read())
        if recorded_checksum != current_checksum:
            raise MigrationError(
                f'Applied migration checksum differs from the current file: {migration_name}. '
                'Historical migration files are immutable; restore the recorded version '
                'or add a new forward migration.'
            )
    return journal


def _require_matching_checksum(cursor, migration_name, sql_script):
    applied_migration = _get_applied_migration(cursor, migration_name)
    if applied_migration is None:
        return False
    current_checksum = _calculate_checksum(sql_script)
    if not applied_migration.get('checksum'):
        raise MigrationError(
            f'{migration_name} is recorded as applied without a checksum. '
            'The file cannot be verified automatically; generate an inspection '
            'report and reconcile this legacy history explicitly.'
        )
    if applied_migration['checksum'] != current_checksum:
        raise MigrationError(
            f'Applied migration checksum differs from the current file: {migration_name}. '
            'Historical migration files are immutable; restore the recorded version '
            'or add a new forward migration.'
        )
    return True


def _migration_lock_name(database_name):
    digest = hashlib.sha256(database_name.encode('utf-8')).hexdigest()[:32]
    return f'{MIGRATION_LOCK_PREFIX}:{digest}'


def _acquire_migration_lock(cursor):
    cursor.execute('SELECT DATABASE() AS database_name')
    row = cursor.fetchone()
    database_name = (
        row.get('database_name')
        if isinstance(row, dict)
        else row[0] if row else None
    )
    if not database_name:
        raise MigrationError('Cannot acquire migration lock: no database is selected.')

    lock_name = _migration_lock_name(str(database_name))
    cursor.execute(
        'SELECT GET_LOCK(%s, %s) AS lock_acquired',
        (lock_name, MIGRATION_LOCK_TIMEOUT_SECONDS),
    )
    result = cursor.fetchone()
    acquired = (
        result.get('lock_acquired')
        if isinstance(result, dict)
        else result[0] if result else None
    )
    if acquired != 1:
        raise MigrationError(
            f'Another migration process is running for database {database_name}, '
            f'or the migration lock timed out after {MIGRATION_LOCK_TIMEOUT_SECONDS} seconds.'
        )
    return lock_name


def _release_migration_lock(cursor, lock_name):
    cursor.execute('SELECT RELEASE_LOCK(%s) AS lock_released', (lock_name,))
    result = cursor.fetchone()
    released = (
        result.get('lock_released')
        if isinstance(result, dict)
        else result[0] if result else None
    )
    if released != 1:
        raise MigrationError(
            'Migration lock release could not be confirmed; check the MariaDB connection.'
        )


def _get_database_connection():
    target = _migration_target_config()
    ssl_config = None
    ca_path = os.environ.get('DB_SSL_CA', getattr(config, 'DB_SSL_CA', None))
    if ca_path:
        if not os.path.isfile(ca_path):
            raise MigrationError(
                f'DB_SSL_CA does not point to a file: {ca_path}'
            )
        ssl_config = {'ca': ca_path, 'check_hostname': False}

    print("Connecting to configured database...", file=sys.stderr)
    DB_HOST = target['host']
    DB_PORT = target['port']
    DB_USER = os.environ.get('DB_USER', getattr(config, 'DB_USER', 'root'))
    DB_PASSWORD = os.environ.get('DB_PASSWORD') or os.environ.get('DB_PASS', getattr(config, 'DB_PASSWORD', ''))
    DB_NAME = target['database']

    connection = pymysql.connect(
        host=DB_HOST,
        user=DB_USER,
        password=DB_PASSWORD,
        database=DB_NAME,
        port=DB_PORT,
        ssl=ssl_config,
        autocommit=True
    )
    _verify_connected_migration_target(connection, target)
    return connection


def get_migration_status():
    connection = _get_database_connection()
    try:
        with connection.cursor() as cursor:
            migration_files = _get_migration_files()
            journal = _read_migration_journal(cursor)
            available = set(migration_files)
            status = []
            for migration_name, checksum in journal.items():
                if migration_name not in available:
                    state = 'MISSING_FILE'
                elif not checksum:
                    state = 'UNVERIFIED'
                else:
                    with open(migration_name, 'r', encoding='utf-8') as migration_file:
                        sql_script = migration_file.read()
                    state = (
                        'APPLIED'
                        if checksum == _calculate_checksum(sql_script)
                        else 'DRIFTED'
                    )
                status.append({
                    'migration_name': migration_name,
                    'state': state,
                })

            for migration_name in migration_files:
                if migration_name not in journal:
                    state = 'PENDING'
                    status.append({'migration_name': migration_name, 'state': state})
            return status
    finally:
        connection.close()


def inspect_database_schema():
    """Return a read-only schema and migration-history snapshot."""
    connection = _get_database_connection()
    try:
        with connection.cursor() as cursor:
            cursor.execute(
                '''
                SELECT DATABASE() AS database_name, @@hostname AS server_hostname,
                       @@port AS server_port, @@server_id AS server_id,
                       VERSION() AS server_version
                '''
            )
            identity = cursor.fetchone()
            if not isinstance(identity, dict):
                identity = {
                    'database_name': identity[0],
                    'server_hostname': identity[1],
                    'server_port': identity[2],
                    'server_id': identity[3],
                    'server_version': identity[4],
                }

            schema_name = identity['database_name']
            cursor.execute(
                '''
                SELECT table_name, table_type, engine, table_collation, create_options
                FROM information_schema.tables
                WHERE table_schema = DATABASE()
                ORDER BY table_name
                '''
            )
            tables = cursor.fetchall()

            cursor.execute(
                '''
                SELECT table_name, column_name, ordinal_position, data_type,
                       column_type, character_set_name, collation_name,
                       is_nullable, column_default, extra, column_comment,
                       generation_expression
                FROM information_schema.columns
                WHERE table_schema = DATABASE()
                ORDER BY table_name, ordinal_position
                '''
            )
            columns = cursor.fetchall()

            cursor.execute(
                '''
                SELECT table_name, index_name, non_unique, seq_in_index,
                       column_name, sub_part, collation, index_type, nullable
                FROM information_schema.statistics
                WHERE table_schema = DATABASE()
                ORDER BY table_name, index_name, seq_in_index
                '''
            )
            indexes = cursor.fetchall()

            cursor.execute(
                '''
                SELECT k.table_name, k.constraint_name, k.column_name,
                       k.referenced_table_name, k.referenced_column_name,
                       k.ordinal_position, r.delete_rule, r.update_rule,
                       k.position_in_unique_constraint
                FROM information_schema.key_column_usage AS k
                JOIN information_schema.referential_constraints AS r
                  ON r.constraint_schema = k.constraint_schema
                 AND r.constraint_name = k.constraint_name
                WHERE k.constraint_schema = DATABASE()
                  AND k.referenced_table_name IS NOT NULL
                ORDER BY k.table_name, k.constraint_name, k.ordinal_position
                '''
            )
            foreign_keys = cursor.fetchall()

            migration_files = _get_migration_files()
            journal = _read_migration_journal(cursor)
            available = set(migration_files)
            migration_history = []
            for name in sorted(set(migration_files) | set(journal)):
                checksum = journal.get(name)
                if name not in available:
                    state = 'MISSING_FILE'
                elif name not in journal:
                    state = 'PENDING'
                elif not checksum:
                    state = 'UNVERIFIED'
                else:
                    with open(name, 'r', encoding='utf-8') as migration_file:
                        state = (
                            'APPLIED'
                            if checksum == _calculate_checksum(migration_file.read())
                            else 'DRIFTED'
                        )
                migration_history.append({
                    'migration_name': name,
                    'state': state,
                    'checksum': checksum,
                })

            return {
                'database': {
                    'name': schema_name,
                    'server_hostname': identity['server_hostname'],
                    'server_port': identity['server_port'],
                    'server_id': identity['server_id'],
                    'server_version': identity['server_version'],
                },
                'tables': tables,
                'columns': columns,
                'indexes': indexes,
                'foreign_keys': foreign_keys,
                'migration_history': migration_history,
                'adoption_assessment': {
                    'status': (
                        'NO_VERIFIED_HISTORY'
                        if not journal and any(
                            (row.get('table_type') if isinstance(row, dict) else row[1]) == 'BASE TABLE'
                            and (row.get('table_name') if isinstance(row, dict) else row[0])
                            not in {'schema_migrations', 'schema_migration_checksums'}
                            for row in tables
                        )
                        else 'REQUIRES_STRUCTURAL_COMPARISON'
                    ),
                    'note': (
                        'This report inventories actual objects and journal state. '
                        'It does not automatically adopt a schema or assert baseline convergence.'
                    ),
                },
            }
    finally:
        connection.close()


def compare_schema_snapshots(reference, candidate):
    """Compare two read-only inspect_database_schema() reports structurally."""
    components = ('tables', 'columns', 'indexes', 'foreign_keys')
    differences = {}
    for component in components:
        if component not in reference or component not in candidate:
            raise MigrationError(f'Schema snapshot is missing {component!r}.')

        def normalized_rows(rows):
            return {
                tuple(row.values()) if isinstance(row, dict) else tuple(row)
                for row in rows
            }

        expected = normalized_rows(reference[component])
        actual = normalized_rows(candidate[component])
        differences[component] = {
            'missing_from_candidate': sorted(expected - actual, key=repr),
            'unexpected_in_candidate': sorted(actual - expected, key=repr),
        }
    return {
        'reference_database': reference.get('database'),
        'candidate_database': candidate.get('database'),
        'matches': all(
            not differences[part]['missing_from_candidate']
            and not differences[part]['unexpected_in_candidate']
            for part in components
        ),
        'differences': differences,
    }


def backfill_migration_checksums():
    raise MigrationError(
        'Automatic checksum backfill is disabled: a current file cannot prove the '
        'integrity of an unverified legacy migration. Generate an inspection report '
        'and reconcile the database history explicitly.'
    )


def baseline_existing():
    raise MigrationError(
        'Automatic baseline adoption is disabled because table count alone cannot '
        'prove schema compatibility. Run the read-only migration inspection and '
        'reconcile known migration history explicitly.'
    )


def _metadata_value(row, key, index):
    return row.get(key) if isinstance(row, dict) else row[index]


def _adapt_attendance_student_key(cursor, migration_name, statement):
    """Match attendance student_id to the referenced legacy AdmNo type.

    Migration 015 is historical and checksum-verified. Keep its file unchanged,
    but make its CREATE statements work with both the legacy integer AdmNo and
    newer character admission numbers.
    """
    if migration_name.replace('\\', '/') != 'migrations/015_create_attendance_module.sql':
        return statement

    normalized = ' '.join(statement.lower().split())
    if not (
        normalized.startswith('create table if not exists `student_attendance`')
        or normalized.startswith('create table if not exists `student_attendance_logs`')
    ):
        return statement
    if 'references `studentinfo` (`admno`)' not in normalized:
        return statement

    cursor.execute(
        '''
        SELECT column_type, data_type, character_set_name, collation_name
        FROM information_schema.columns
        WHERE table_schema = DATABASE()
          AND table_name = 'studentinfo'
          AND column_name = 'AdmNo'
        '''
    )
    row = cursor.fetchone()
    if row is None:
        raise MigrationError(
            'Cannot create attendance tables: studentinfo.AdmNo is missing.'
        )
    column_type = str(_metadata_value(row, 'column_type', 0)).strip().lower()
    data_type = str(_metadata_value(row, 'data_type', 1)).strip().lower()
    charset = _metadata_value(row, 'character_set_name', 2)
    collation = _metadata_value(row, 'collation_name', 3)

    if data_type in {'char', 'varchar'}:
        if not re.fullmatch(r'(?:var)?char\(\d+\)', column_type):
            raise MigrationError(
                'Cannot safely adapt attendance student_id to '
                f'studentinfo.AdmNo type {column_type!r}.'
            )
        if not all(
            value and re.fullmatch(r'[A-Za-z0-9_]+', str(value))
            for value in (charset, collation)
        ):
            raise MigrationError(
                'Cannot safely adapt attendance student_id: unsupported '
                'studentinfo.AdmNo character metadata.'
            )
        target_type = (
            f'{column_type.upper()} CHARACTER SET {charset} '
            f'COLLATE {collation}'
        )
    elif data_type in {
        'tinyint', 'smallint', 'mediumint', 'int', 'integer', 'bigint'
    }:
        if not re.fullmatch(
            r'(?:tinyint|smallint|mediumint|int|integer|bigint)'
            r'(?:\(\d+\))?(?: unsigned)?(?: zerofill)?',
            column_type,
        ):
            raise MigrationError(
                'Cannot safely adapt attendance student_id to '
                f'studentinfo.AdmNo type {column_type!r}.'
            )
        target_type = column_type.upper()
    else:
        raise MigrationError(
            'Cannot safely adapt attendance student_id to '
            f'studentinfo.AdmNo type {column_type!r}.'
        )

    adapted, replacements = re.subn(
        r'(`student_id`\s+)INT(\s+NOT\s+NULL)',
        lambda match: f'{match.group(1)}{target_type}{match.group(2)}',
        statement,
        flags=re.IGNORECASE,
    )
    if replacements != 1:
        raise MigrationError(
            'Attendance migration statement does not contain the expected '
            'single student_id definition.'
        )
    return adapted


def _ensure_finance_ledger_supplier_column(cursor, migration_name, statement):
    """Preserve the historical 016 checksum while supporting older ledger schemas."""
    if migration_name.replace('\\', '/') != 'migrations/016_harden_procurement_tenancy.sql':
        return
    normalized = ' '.join(statement.lower().split())
    if 'idx_finance_ledger_entries_school_supplier' not in normalized:
        return

    cursor.execute(
        '''
        SELECT data_type
        FROM information_schema.columns
        WHERE table_schema = DATABASE()
          AND table_name = 'finance_ledger_entries'
          AND column_name = 'supplier_id'
        '''
    )
    row = cursor.fetchone()
    if row is None:
        cursor.execute(
            'ALTER TABLE `finance_ledger_entries` '
            'ADD COLUMN `supplier_id` INT NULL AFTER `account_id`'
        )
        return

    data_type = str(_metadata_value(row, 'data_type', 0)).strip().lower()
    if data_type not in {'tinyint', 'smallint', 'mediumint', 'int', 'integer', 'bigint'}:
        raise MigrationError(
            'Existing finance_ledger_entries.supplier_id has an incompatible type.'
        )


def _validate_teacher_allocation_history_indexes(cursor, migration_name):
    if migration_name.replace('\\', '/') != 'migrations/071_preserve_teacher_allocation_history.sql':
        return

    cursor.execute(
        '''
        SELECT index_name, non_unique, seq_in_index, column_name
        FROM information_schema.statistics
        WHERE table_schema = DATABASE()
          AND table_name = 'teacher_allocations'
          AND index_name IN (
              'unique_teacher_class_subject',
              'unique_school_class_subject_year'
          )
        ORDER BY index_name, seq_in_index
        '''
    )
    definitions = {}
    for row in cursor.fetchall():
        name = str(_metadata_value(row, 'index_name', 0)).lower()
        index = definitions.setdefault(name, {'unique': True, 'columns': []})
        index['unique'] = index['unique'] and not bool(
            int(_metadata_value(row, 'non_unique', 1))
        )
        index['columns'].append(
            str(_metadata_value(row, 'column_name', 3)).lower()
        )

    allowed = {
        'unique_teacher_class_subject': {
            ('teacher_id', 'class_id', 'subject_id', 'academic_year_id'),
            ('school_id', 'teacher_id', 'class_id', 'subject_id', 'academic_year_id'),
        },
        'unique_school_class_subject_year': {
            ('school_id', 'class_id', 'subject_id', 'academic_year_id'),
        },
    }
    for name, index in definitions.items():
        if not index['unique'] or tuple(index['columns']) not in allowed[name]:
            raise MigrationError(
                f'Existing teacher_allocations index {name!r} has an unexpected definition; '
                'migration stopped before changing schema.'
            )

    cursor.execute(
        'SELECT COUNT(*) FROM teacher_allocations WHERE school_id IS NULL'
    )
    if int(cursor.fetchone()[0]) != 0:
        raise MigrationError(
            'teacher_allocations contains rows without school ownership; '
            'migration stopped before changing schema.'
        )

    cursor.execute(
        '''
        SELECT COUNT(*)
        FROM (
            SELECT school_id, teacher_id, class_id, subject_id, academic_year_id
            FROM teacher_allocations
            GROUP BY school_id, teacher_id, class_id, subject_id, academic_year_id
            HAVING COUNT(*) > 1
        ) AS duplicate_allocations
        '''
    )
    if int(cursor.fetchone()[0]) != 0:
        raise MigrationError(
            'teacher_allocations contains duplicate teacher history keys; '
            'migration stopped before changing schema.'
        )


def _execute_existing_payroll_votehead_fk_statement(cursor, statement):
    normalized = ' '.join(
        _statement_without_line_comments(statement).lower().split()
    ).rstrip(';')
    expected = (
        'alter table finance_ledger_entries add constraint '
        'fk_ledger_payroll_votehead foreign key (votehead_id) '
        'references payroll_voteheads(id) on delete set null'
    )
    if normalized != expected:
        return False

    cursor.execute(
        '''
        SELECT k.column_name, k.referenced_table_name,
               k.referenced_column_name, r.delete_rule,
               k.ordinal_position
        FROM information_schema.key_column_usage AS k
        JOIN information_schema.referential_constraints AS r
          ON r.constraint_schema = k.constraint_schema
         AND r.constraint_name = k.constraint_name
        WHERE k.constraint_schema = DATABASE()
          AND k.table_name = 'finance_ledger_entries'
          AND k.constraint_name = 'fk_ledger_payroll_votehead'
          AND k.referenced_table_name IS NOT NULL
        ORDER BY k.ordinal_position
        '''
    )
    rows = cursor.fetchall()
    if not rows:
        return False
    if len(rows) != 1:
        raise MigrationError(
            'Existing fk_ledger_payroll_votehead has an incompatible definition.'
        )
    row = rows[0]
    values = (
        _metadata_value(row, 'column_name', 0),
        _metadata_value(row, 'referenced_table_name', 1),
        _metadata_value(row, 'referenced_column_name', 2),
        _metadata_value(row, 'delete_rule', 3),
        _metadata_value(row, 'ordinal_position', 4),
    )
    if tuple(str(value).lower() for value in values[:4]) != (
        'votehead_id', 'payroll_voteheads', 'id', 'set null'
    ) or int(values[4]) != 1:
        raise MigrationError(
            'Existing fk_ledger_payroll_votehead has an incompatible definition.'
        )
    return True


def _migration_statement_is_handled(cursor, migration_name, statement):
    normalized_migration = migration_name.replace('\\', '/')
    if normalized_migration == 'migrations/074_align_class_allocation_student_id_with_canonical_admission_key.sql':
        normalized_statement = ' '.join(
            _statement_without_line_comments(statement).lower().split()
        ).rstrip(';')
        if normalized_statement != "select 'migration-074-canonical-allocation-key-v1'":
            return False
        from core.allocation_key_migration import apply_canonical_allocation_key_migration
        apply_canonical_allocation_key_migration(cursor)
        return True
    if normalized_migration == 'migrations/026_fix_votehead_table_clash.sql':
        return _execute_existing_payroll_votehead_fk_statement(cursor, statement)
    if normalized_migration == 'migrations/069_staff_directory.sql':
        normalized_statement = ' '.join(
            _statement_without_line_comments(statement).lower().split()
        ).rstrip(';')
        if normalized_statement != "select 'staff-directory-schema-v1'":
            return False
        from core.staff_migration import apply_staff_directory_migration
        apply_staff_directory_migration(cursor)
        return True
    if normalized_migration == 'migrations/073_backfill_unambiguous_legacy_staff_memberships.sql':
        normalized_statement = ' '.join(
            _statement_without_line_comments(statement).lower().split()
        ).rstrip(';')
        if not normalized_statement.startswith('insert into `school_staff`'):
            return False
        from core.legacy_staff_backfill import apply_legacy_staff_membership_backfill
        return apply_legacy_staff_membership_backfill(cursor, statement)
    if normalized_migration == 'migrations/054_repair_exam_import_batches.sql':
        normalized_statement = ' '.join(
            _statement_without_line_comments(statement).lower().split()
        ).rstrip(';')
        if not normalized_statement.startswith(
            'create table `exam_import_batches` ('
        ):
            return False

        with open(
            'migrations/051_exam_import_batches.sql',
            'r',
            encoding='utf-8',
        ) as prior_migration_file:
            prior_statements = _split_sql_statements(
                prior_migration_file.read()
            )
        prior_create = next(
            (
                ' '.join(
                    _statement_without_line_comments(prior_statement)
                    .lower()
                    .split()
                ).rstrip(';')
                for prior_statement in prior_statements
                if prior_statement.lstrip().lower().startswith(
                    'create table `exam_import_batches`'
                )
            ),
            None,
        )
        if normalized_statement != prior_create:
            return False

        if _get_applied_migration(
            cursor, 'migrations/051_exam_import_batches.sql'
        ) is None:
            return False

        cursor.execute(
            '''
            SELECT 1
            FROM information_schema.tables
            WHERE table_schema = DATABASE()
              AND table_name = 'exam_import_batches'
              AND table_type = 'BASE TABLE'
            '''
        )
        return cursor.fetchone() is not None
    if normalized_migration == 'migrations/012_multi_tenant_missing_tables.sql':
        return _execute_resumable_multi_tenant_statement(cursor, statement)
    if normalized_migration == 'migrations/014_harden_exam_and_fee_tenancy.sql':
        return (
            _execute_resumable_grading_scales_statement(cursor, statement)
            or _execute_resumable_exam_classes_statement(cursor, statement)
            or _execute_resumable_exam_fee_statement(cursor, statement)
        )
    if normalized_migration == 'migrations/031_harden_fee_payment_tenancy.sql':
        return _execute_collation_safe_backfill(cursor, statement)
    return False


def _execute_migration_script(cursor, migration_name, sql_script):
    _validate_teacher_allocation_history_indexes(cursor, migration_name)
    for statement in _split_sql_statements(sql_script):
        statement = statement.strip()
        if not statement:
            continue
        try:
            if _migration_statement_is_handled(cursor, migration_name, statement):
                continue
            _ensure_finance_ledger_supplier_column(
                cursor, migration_name, statement
            )
            cursor.execute(
                _adapt_attendance_student_key(
                    cursor, migration_name, statement
                )
            )
        except Exception as exc:
            preview = ' '.join(statement.split())
            if len(preview) > 240:
                preview = preview[:237] + '...'
            raise MigrationError(
                f'Migration {migration_name} failed at statement {preview!r}: {exc}'
            ) from exc


def migrate_db(continue_on_error=False):
    if continue_on_error:
        raise MigrationError(
            '--continue-on-error is disabled because later migrations may depend '
            'on a failed migration. Resolve the first failed migration and rerun.'
        )

    connection = _get_database_connection()
    lock_name = None
    lock_cursor = None
    try:
        lock_cursor = connection.cursor()
        lock_name = _acquire_migration_lock(lock_cursor)
        with connection.cursor() as cursor:
            journal_tables = _migration_journal_state(cursor)
            expected_journal_tables = {
                'schema_migrations',
                'schema_migration_checksums',
            }
            if journal_tables and journal_tables != expected_journal_tables:
                raise MigrationError(
                    'Migration journal is incomplete: expected both schema_migrations '
                    'and schema_migration_checksums. Inspect the database before reconciliation.'
                )
            if not journal_tables and _database_has_application_tables(cursor):
                raise MigrationError(
                    'Existing database has application tables but no verified migration '
                    'history. Run the read-only migration inspection and reconcile its '
                    'migration history explicitly; automatic baseline adoption is disabled.'
                )
            _ensure_migration_journal(cursor)
            migration_files = _get_migration_files()
            journal = _validate_migration_history(cursor, migration_files)

            if (
                SCHEMA_MIGRATION_NAME in migration_files
                and SCHEMA_MIGRATION_NAME not in journal
                and journal
            ):
                raise MigrationError(
                    'Existing database has application tables but no verified schema.sql '
                    'history. Run the read-only migration inspection and reconcile its '
                    'migration history explicitly; automatic baseline adoption is disabled.'
                )

            for migration_name in migration_files:
                if migration_name in journal:
                    print(f'Skipping applied migration: {migration_name}')
                    continue

                with open(migration_name, 'r', encoding='utf-8') as migration_file:
                    sql_script = migration_file.read()

                print(f'Running migration: {migration_name}...')
                if migration_name == SCHEMA_MIGRATION_NAME:
                    for statement in _split_sql_statements(sql_script):
                        if not statement.strip():
                            continue
                        if _is_uniform_prices_item_reference_statement(statement):
                            try:
                                _ensure_uniform_prices_item_reference(cursor)
                            except Exception as exc:
                                preview = ' '.join(statement.split())
                                raise MigrationError(
                                    f'Migration {migration_name} failed at statement '
                                    f'{preview!r}: {exc}'
                                ) from exc
                        else:
                            _execute_migration_script(
                                cursor,
                                migration_name,
                                statement + ';',
                            )
                else:
                    _execute_migration_script(cursor, migration_name, sql_script)

                _record_migration(
                    connection,
                    cursor,
                    migration_name,
                    sql_script,
                )
                journal[migration_name] = _calculate_checksum(sql_script)
                print(f'OK: Finished and journaled {migration_name}')

        print('\nAll database migrations completed.')
    finally:
        try:
            if lock_name and lock_cursor is not None:
                _release_migration_lock(lock_cursor, lock_name)
        finally:
            if lock_cursor is not None:
                lock_cursor.close()
            connection.close()

def main(argv=None):
    parser = argparse.ArgumentParser(description='Run ordered database migrations.')
    action_group = parser.add_mutually_exclusive_group()
    action_group.add_argument(
        '--continue-on-error', action='store_true',
        help='Disabled: migrations stop at the first failure to preserve dependency ordering.',
    )
    action_group.add_argument(
        '--status', action='store_true',
        help='List applied and pending schema files without executing migrations.',
    )
    action_group.add_argument(
        '--inspect', action='store_true',
        help='Print a read-only database identity, schema, index, FK, and migration report.',
    )
    action_group.add_argument(
        '--compare-snapshot', metavar='PATH',
        help='Compare the current read-only schema with a saved --inspect JSON report.',
    )
    action_group.add_argument(
        '--backfill-checksums', action='store_true',
        help='Disabled: unverified migration history requires explicit reviewed reconciliation.',
    )
    action_group.add_argument(
        '--baseline-existing', action='store_true',
        help='Disabled: existing schemas are never adopted based on table count alone.',
    )
    args = parser.parse_args(argv)
    if args.status:
        for migration in get_migration_status():
            print(f"{migration['state']:10} {migration['migration_name']}")
    elif args.inspect:
        print(json.dumps(inspect_database_schema(), indent=2, default=str))
    elif args.compare_snapshot:
        with open(args.compare_snapshot, 'r', encoding='utf-8') as snapshot_file:
            reference = json.load(snapshot_file)
        comparison = compare_schema_snapshots(reference, inspect_database_schema())
        print(json.dumps(comparison, indent=2, default=str))
    elif args.backfill_checksums:
        for migration_name in backfill_migration_checksums():
            print(f"BACKFILLED {migration_name}")
    elif args.baseline_existing:
        for migration_name in baseline_existing():
            print(f"BASELINED {migration_name}")
    else:
        migrate_db(continue_on_error=args.continue_on_error)


if __name__ == "__main__":
    main()
