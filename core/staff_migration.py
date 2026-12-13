import re


class StaffMigrationError(RuntimeError):
    """Raised when an existing schema is unsafe for the staff directory migration."""


_STAFF_TEXT_COLUMNS = {
    'initials': 'VARCHAR(128) NULL',
    'surname': 'VARCHAR(128) NULL',
    'firstname': 'VARCHAR(128) NULL',
    'phone1': 'VARCHAR(16) NULL',
    'phone2': 'VARCHAR(16) NULL',
}
_STAFF_TEXT_LENGTHS = {
    'initials': 128,
    'surname': 128,
    'firstname': 128,
    'phone1': 16,
    'phone2': 16,
}
_SAFE_IDENTIFIER = re.compile(r'^[A-Za-z0-9_]+$')
_INTEGER_TYPE = re.compile(r'^(?:int|integer)(?:\(\d+\))?(?: unsigned)?$', re.I)
_STAFF_ID_TYPE = re.compile(r'^(?:varchar|char)\((\d+)\)$', re.I)


def _same_type(left, right):
    left = str(left).lower()
    right = str(right).lower()
    if _INTEGER_TYPE.fullmatch(left) and _INTEGER_TYPE.fullmatch(right):
        left = re.sub(r'\(\d+\)', '', left).replace('integer', 'int')
        right = re.sub(r'\(\d+\)', '', right).replace('integer', 'int')
        return left == right
    return left == right


def _one(cursor, query, params=()):
    cursor.execute(query, params)
    return _row_as_dict(cursor.fetchone(), cursor.description)


def _rows(cursor, query, params=()):
    cursor.execute(query, params)
    description = cursor.description
    return [_row_as_dict(row, description) for row in cursor.fetchall()]


def _row_as_dict(row, description):
    """Normalize PyMySQL tuple rows to named metadata fields; preserve DictCursor support."""
    if row is None or isinstance(row, dict):
        return row
    if not description:
        raise StaffMigrationError(
            'Database cursor returned positional rows without column metadata.'
        )
    column_names = [column[0] for column in description]
    return dict(zip(column_names, row))


def _table(cursor, name):
    return _one(
        cursor,
        "SELECT engine, table_type FROM information_schema.tables "
        "WHERE table_schema = DATABASE() AND table_name = %s",
        (name,),
    )


def _columns(cursor, table_name):
    return {
        row['column_name'].lower(): row
        for row in _rows(
            cursor,
            "SELECT column_name, data_type, column_type, is_nullable, "
            "column_default, character_maximum_length, character_set_name, "
            "collation_name, extra, column_comment "
            "FROM information_schema.columns "
            "WHERE table_schema = DATABASE() AND table_name = %s",
            (table_name,),
        )
    }


def _indexes(cursor, table_name):
    indexes = {}
    for row in _rows(
        cursor,
        "SELECT index_name, non_unique, seq_in_index, column_name, "
        "sub_part FROM information_schema.statistics "
        "WHERE table_schema = DATABASE() AND table_name = %s "
        "ORDER BY index_name, seq_in_index",
        (table_name,),
    ):
        index_name = row['index_name'].lower()
        index = indexes.setdefault(
            index_name,
            {'unique': not bool(row['non_unique']), 'columns': [], 'prefixes': []},
        )
        index['columns'].append(row['column_name'].lower())
        index['prefixes'].append(row['sub_part'])
    return indexes


def _foreign_keys(cursor, table_name):
    result = {}
    for row in _rows(
        cursor,
        "SELECT k.constraint_name, k.column_name, "
        "k.referenced_table_name, k.referenced_column_name, "
        "k.ordinal_position, r.delete_rule, r.update_rule "
        "FROM information_schema.key_column_usage k "
        "JOIN information_schema.referential_constraints r "
        "ON r.constraint_schema = k.constraint_schema "
        "AND r.constraint_name = k.constraint_name "
        "WHERE k.constraint_schema = DATABASE() "
        "AND k.table_name = %s AND k.referenced_table_name IS NOT NULL "
        "ORDER BY k.constraint_name, k.ordinal_position",
        (table_name,),
    ):
        key = row['constraint_name'].lower()
        fk = result.setdefault(
            key,
            {
                'columns': [],
                'references': [],
                'delete_rule': row['delete_rule'].upper(),
                'update_rule': row['update_rule'].upper(),
            },
        )
        fk['columns'].append(row['column_name'].lower())
        fk['references'].append(
            (row['referenced_table_name'].lower(), row['referenced_column_name'].lower())
        )
    return result


def _require_table(cursor, table_name):
    table = _table(cursor, table_name)
    if not table:
        raise StaffMigrationError(f'Required table {table_name!r} does not exist.')
    if str(table['table_type']).lower() != 'base table':
        raise StaffMigrationError(f'{table_name!r} exists but is not a base table.')
    if str(table['engine']).lower() != 'innodb':
        raise StaffMigrationError(f'Table {table_name!r} must use InnoDB for staff relationships.')


def _is_full_unique_index(indexes, columns):
    return any(
        index['unique']
        and index['columns'] == columns
        and all(prefix is None for prefix in index['prefixes'])
        for index in indexes.values()
    )


def _is_primary_key(indexes, columns):
    primary = indexes.get('primary')
    return bool(
        primary
        and primary['unique']
        and primary['columns'] == columns
        and all(prefix is None for prefix in primary['prefixes'])
    )


def _validate_staff_identity(cursor):
    staff_columns = _columns(cursor, 'staff')
    staff_id = staff_columns.get('staffid')
    if not staff_id:
        raise StaffMigrationError('staff.staffID is missing.')
    match = _STAFF_ID_TYPE.fullmatch(str(staff_id['column_type']).lower())
    if not match or int(match.group(1)) > 12:
        raise StaffMigrationError(
            'staff.staffID must be CHAR/VARCHAR(1..12); migration stopped without changing it.'
        )
    if str(staff_id['is_nullable']).upper() != 'NO':
        raise StaffMigrationError('staff.staffID must be NOT NULL before it can be a canonical key.')
    if not _is_full_unique_index(_indexes(cursor, 'staff'), ['staffid']):
        raise StaffMigrationError(
            'staff.staffID needs a full unique index before staff memberships can reference it.'
        )
    if not staff_id['character_set_name'] or not staff_id['collation_name']:
        raise StaffMigrationError('staff.staffID must use a supported character set and collation.')
    for value in (staff_id['character_set_name'], staff_id['collation_name']):
        if not _SAFE_IDENTIFIER.fullmatch(value):
            raise StaffMigrationError('staff.staffID has an unsupported character definition.')
    for column_name, minimum_length in _STAFF_TEXT_LENGTHS.items():
        column = staff_columns.get(column_name)
        if not column:
            continue
        if (
            str(column['data_type']).lower() not in ('char', 'varchar')
            or int(column['character_maximum_length'] or 0) < minimum_length
        ):
            raise StaffMigrationError(
                f'staff.{column_name} must be CHAR/VARCHAR({minimum_length}) or wider.'
            )
    return staff_columns, staff_id


def _validate_core_keys(cursor):
    users = _columns(cursor, 'users')
    schools = _columns(cursor, 'schools')
    for table_name, cols, key in (
        ('users', users, 'userno'),
        ('users', users, 'school_id'),
        ('schools', schools, 'id'),
    ):
        if key not in cols:
            raise StaffMigrationError(f'{table_name}.{key} is required by staff directory.')
        if not _INTEGER_TYPE.fullmatch(str(cols[key]['column_type']).lower()):
            raise StaffMigrationError(
                f'{table_name}.{key} has incompatible type {cols[key]["column_type"]!r}.'
            )
    school_key = schools['id']['column_type'].lower()
    user_school_key = users['school_id']['column_type'].lower()
    if not _same_type(school_key, user_school_key):
        raise StaffMigrationError(
            'users.school_id and schools.id have incompatible definitions; migration stopped.'
        )
    if not _is_full_unique_index(_indexes(cursor, 'users'), ['userno']):
        raise StaffMigrationError('users.userNo must be uniquely indexed.')
    if not _is_full_unique_index(_indexes(cursor, 'schools'), ['id']):
        raise StaffMigrationError('schools.id must be uniquely indexed.')
    return users, schools


def _validate_payroll_identity(cursor, school_type):
    table = _table(cursor, 'payroll_employees')
    if not table:
        raise StaffMigrationError('payroll_employees is required for staff integration.')
    _require_table(cursor, 'payroll_employees')
    columns = _columns(cursor, 'payroll_employees')
    staff_id = columns.get('staff_id')
    school_id = columns.get('school_id')
    if (
        not staff_id
        or str(staff_id['data_type']).lower() not in ('char', 'varchar')
        or int(staff_id['character_maximum_length'] or 0) < 12
    ):
        raise StaffMigrationError(
            'payroll_employees.staff_id must be CHAR/VARCHAR(12) or wider.'
        )
    if not school_id or not _same_type(school_id['column_type'], school_type):
        raise StaffMigrationError(
            'payroll_employees.school_id must match schools.id for tenant isolation.'
        )
    if not _is_full_unique_index(
        _indexes(cursor, 'payroll_employees'), ['school_id', 'staff_id']
    ):
        raise StaffMigrationError(
            'payroll_employees requires a full unique (school_id, staff_id) key.'
        )


def _staff_id_widening_sql(column):
    current_type = str(column['column_type']).lower()
    match = _STAFF_ID_TYPE.fullmatch(current_type)
    if not match:
        raise StaffMigrationError(
            'users.StaffID must be CHAR/VARCHAR before it can be widened safely.'
        )
    if int(match.group(1)) > 12:
        raise StaffMigrationError(
            'users.StaffID is wider than the verified payroll ID limit; migration stopped.'
        )
    if int(match.group(1)) >= 12:
        return None
    nullable = 'NULL' if str(column['is_nullable']).upper() == 'YES' else 'NOT NULL'
    charset = column['character_set_name']
    collation = column['collation_name']
    if not charset or not collation:
        raise StaffMigrationError('users.StaffID has no character set/collation metadata.')
    if not _SAFE_IDENTIFIER.fullmatch(charset) or not _SAFE_IDENTIFIER.fullmatch(collation):
        raise StaffMigrationError('users.StaffID has an unsupported character definition.')
    default = column['column_default']
    default_sql = ''
    if default is not None:
        escaped = str(default).replace('\\', '\\\\').replace("'", "''")
        default_sql = f" DEFAULT '{escaped}'"
    comment = str(column.get('column_comment') or '')
    comment_sql = ''
    if comment:
        escaped_comment = comment.replace('\\', '\\\\').replace("'", "''")
        comment_sql = f" COMMENT '{escaped_comment}'"
    if 'generated' in str(column.get('extra') or '').lower():
        raise StaffMigrationError('users.StaffID is generated and cannot be widened safely.')
    if 'invisible' in str(column.get('extra') or '').lower():
        raise StaffMigrationError('users.StaffID is invisible and cannot be widened safely.')
    return (
        "ALTER TABLE `users` MODIFY COLUMN `StaffID` VARCHAR(12) "
        f"CHARACTER SET `{charset}` COLLATE `{collation}` {nullable}"
        f"{default_sql}{comment_sql}"
    )


def _has_staff_unique_conflict(indexes):
    return any(
        index['unique'] and 'staffid' in index['columns']
        for index in indexes.values()
    )


def _validate_existing_school_staff(cursor, staff_id, user_type, school_type):
    columns = _columns(cursor, 'school_staff')
    required = {
        'id': ('int', 'NO'),
        'school_id': (school_type, 'NO'),
        'staff_id': (str(staff_id['column_type']).lower(), 'NO'),
        'user_id': (user_type, 'YES'),
        'status': ('varchar(20)', 'NO'),
        'job_title': ('varchar(128)', 'YES'),
        'is_teacher': ('tinyint(1)', 'NO'),
        'start_date': ('date', 'YES'),
        'end_date': ('date', 'YES'),
        'created_by': (user_type, 'YES'),
        'updated_by': (user_type, 'YES'),
        'created_at': ('timestamp', 'NO'),
        'updated_at': ('timestamp', 'NO'),
    }
    for name, (column_type, nullable) in required.items():
        current = columns.get(name)
        if (
            not current
            or not _same_type(current['column_type'], column_type)
            or str(current['is_nullable']).upper() != nullable
        ):
            raise StaffMigrationError(f'Existing school_staff.{name} is incompatible.')

    indexes = _indexes(cursor, 'school_staff')
    if not _is_primary_key(indexes, ['id']):
        raise StaffMigrationError('Existing school_staff.id is not the primary key.')
    if 'auto_increment' not in str(columns['id'].get('extra') or '').lower():
        raise StaffMigrationError('Existing school_staff.id must use AUTO_INCREMENT.')
    staff_column = columns['staff_id']
    if (
        staff_column.get('character_set_name') != staff_id.get('character_set_name')
        or staff_column.get('collation_name') != staff_id.get('collation_name')
    ):
        raise StaffMigrationError(
            'Existing school_staff.staff_id has incompatible character metadata.'
        )
    if not _is_full_unique_index(indexes, ['school_id', 'staff_id']):
        raise StaffMigrationError('Existing school_staff lacks unique (school_id, staff_id).')
    if not _is_full_unique_index(indexes, ['user_id']):
        raise StaffMigrationError('Existing school_staff lacks unique user_id.')

    expected_foreign_keys = {
        (('school_id',), (('schools', 'id'),)),
        (('staff_id',), (('staff', 'staffid'),)),
        (('user_id', 'school_id'), (('users', 'userno'), ('users', 'school_id'))),
    }
    actual_foreign_keys = {
        (tuple(fk['columns']), tuple(fk['references']))
        for fk in _foreign_keys(cursor, 'school_staff').values()
    }
    if not expected_foreign_keys.issubset(actual_foreign_keys):
        raise StaffMigrationError('Existing school_staff has missing or incompatible foreign keys.')


def _validate_identity_audit(cursor, staff_id, user_type, school_type):
    columns = _columns(cursor, 'staff_identity_audit')
    required = {
        'id': ('int', 'NO'),
        'staff_id': (str(staff_id['column_type']).lower(), 'NO'),
        'actor_user_id': (user_type, 'NO'),
        'actor_school_id': (school_type, 'NO'),
        'action': ('varchar(32)', 'NO'),
        'changed_fields': ('text', 'NO'),
    }
    for name, (column_type, nullable) in required.items():
        current = columns.get(name)
        if (
            not current
            or not _same_type(current['column_type'], column_type)
            or str(current['is_nullable']).upper() != nullable
        ):
            raise StaffMigrationError(f'Existing staff_identity_audit.{name} is incompatible.')
    indexes = _indexes(cursor, 'staff_identity_audit')
    if not _is_primary_key(indexes, ['id']):
        raise StaffMigrationError('Existing staff_identity_audit.id is not the primary key.')
    if 'auto_increment' not in str(columns['id'].get('extra') or '').lower():
        raise StaffMigrationError('Existing staff_identity_audit.id must use AUTO_INCREMENT.')
    audit_staff_id = columns['staff_id']
    if (
        audit_staff_id.get('character_set_name') != staff_id.get('character_set_name')
        or audit_staff_id.get('collation_name') != staff_id.get('collation_name')
    ):
        raise StaffMigrationError(
            'Existing staff_identity_audit.staff_id has incompatible character metadata.'
        )


def apply_staff_directory_migration(cursor):
    for table_name in ('users', 'schools'):
        _require_table(cursor, table_name)
    users, schools = _validate_core_keys(cursor)

    user_staff_id = users.get('staffid')
    if not user_staff_id:
        raise StaffMigrationError('users.StaffID is required as a legacy compatibility reference.')
    user_staff_indexes = _indexes(cursor, 'users')
    if _has_staff_unique_conflict(user_staff_indexes):
        raise StaffMigrationError(
            'users has a unique index containing StaffID; remove/reconcile it before enabling multi-school staff.'
        )
    widening_sql = _staff_id_widening_sql(user_staff_id)

    if not _INTEGER_TYPE.fullmatch(str(users['userno']['column_type']).lower()):
        raise StaffMigrationError('users.userNo has an incompatible type.')
    if not _INTEGER_TYPE.fullmatch(str(users['school_id']['column_type']).lower()):
        raise StaffMigrationError('users.school_id has an incompatible type.')
    school_id_type = str(schools['id']['column_type']).lower()
    user_id_type = str(users['userno']['column_type']).lower()
    if not _same_type(users['school_id']['column_type'], school_id_type):
        raise StaffMigrationError('users.school_id and schools.id must have identical integer types.')
    _validate_payroll_identity(cursor, school_id_type)

    staff_exists = bool(_table(cursor, 'staff'))
    if staff_exists:
        _require_table(cursor, 'staff')
        staff_columns, staff_id = _validate_staff_identity(cursor)
    else:
        staff_columns = {}
        staff_id = {
            'column_type': 'varchar(12)',
            'is_nullable': 'NO',
            'character_set_name': 'utf8mb4',
            'collation_name': 'utf8mb4_unicode_ci',
        }

    if _table(cursor, 'school_staff'):
        _require_table(cursor, 'school_staff')
        _validate_existing_school_staff(
            cursor, staff_id, user_id_type, school_id_type
        )
    if _table(cursor, 'staff_identity_audit'):
        _require_table(cursor, 'staff_identity_audit')
        _validate_identity_audit(cursor, staff_id, user_id_type, school_id_type)

    user_membership_index = _indexes(cursor, 'users').get(
        'uq_users_userno_school_id'
    )
    if user_membership_index and (
        not user_membership_index['unique']
        or user_membership_index['columns'] != ['userno', 'school_id']
        or any(part is not None for part in user_membership_index['prefixes'])
    ):
        raise StaffMigrationError(
            'Index uq_users_userNo_school_id exists with an incompatible definition.'
        )

    if not staff_exists:
        cursor.execute(
            "CREATE TABLE `staff` ("
            "`staffID` VARCHAR(12) NOT NULL, "
            "`initials` VARCHAR(128) NULL, "
            "`surname` VARCHAR(128) NULL, "
            "`firstname` VARCHAR(128) NULL, "
            "`phone1` VARCHAR(16) NULL, "
            "`phone2` VARCHAR(16) NULL, "
            "PRIMARY KEY (`staffID`) "
            ") ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci"
        )
        # The fresh table already includes these fields; keep the subsequent
        # additive-column pass from attempting to add them a second time.
        staff_columns = {name: None for name in _STAFF_TEXT_COLUMNS}

    if widening_sql:
        cursor.execute(widening_sql)

    for name, definition in _STAFF_TEXT_COLUMNS.items():
        if name not in staff_columns:
            cursor.execute(f"ALTER TABLE `staff` ADD COLUMN `{name}` {definition}")

    if not _is_full_unique_index(_indexes(cursor, 'users'), ['userno', 'school_id']):
        cursor.execute(
            "ALTER TABLE `users` ADD UNIQUE KEY `uq_users_userNo_school_id` "
            "(`userNo`, `school_id`)"
        )

    if not _table(cursor, 'school_staff'):
        staff_type = str(staff_id['column_type']).lower()
        staff_charset = staff_id['character_set_name']
        staff_collation = staff_id['collation_name']
        if not _SAFE_IDENTIFIER.fullmatch(staff_charset) or not _SAFE_IDENTIFIER.fullmatch(staff_collation):
            raise StaffMigrationError('staff.staffID uses an unsupported character definition.')
        cursor.execute(
            "CREATE TABLE `school_staff` ("
            "`id` INT NOT NULL AUTO_INCREMENT, "
            f"`school_id` {school_id_type} NOT NULL, "
            f"`staff_id` {staff_type} CHARACTER SET `{staff_charset}` "
            f"COLLATE `{staff_collation}` NOT NULL, "
            f"`user_id` {user_id_type} NULL, "
            "`status` VARCHAR(20) NOT NULL DEFAULT 'active', "
            "`job_title` VARCHAR(128) NULL, "
            "`is_teacher` TINYINT(1) NOT NULL DEFAULT 0, "
            "`start_date` DATE NULL, "
            "`end_date` DATE NULL, "
            f"`created_by` {user_id_type} NULL, "
            f"`updated_by` {user_id_type} NULL, "
            "`created_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP, "
            "`updated_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP "
            "ON UPDATE CURRENT_TIMESTAMP, "
            "PRIMARY KEY (`id`), "
            "UNIQUE KEY `uq_school_staff_school_staff` (`school_id`, `staff_id`), "
            "UNIQUE KEY `uq_school_staff_user_id` (`user_id`), "
            "CONSTRAINT `fk_school_staff_school` FOREIGN KEY (`school_id`) "
            "REFERENCES `schools` (`id`) ON DELETE RESTRICT, "
            "CONSTRAINT `fk_school_staff_identity` FOREIGN KEY (`staff_id`) "
            "REFERENCES `staff` (`staffID`) ON DELETE RESTRICT, "
            "CONSTRAINT `fk_school_staff_user_school` FOREIGN KEY (`user_id`, `school_id`) "
            "REFERENCES `users` (`userNo`, `school_id`) ON DELETE RESTRICT"
            ") ENGINE=InnoDB DEFAULT CHARSET=utf8mb4"
        )

    if not _table(cursor, 'staff_identity_audit'):
        staff_type = str(staff_id['column_type']).lower()
        staff_charset = staff_id['character_set_name']
        staff_collation = staff_id['collation_name']
        cursor.execute(
            "CREATE TABLE `staff_identity_audit` ("
            "`id` INT NOT NULL AUTO_INCREMENT, "
            f"`staff_id` {staff_type} CHARACTER SET `{staff_charset}` "
            f"COLLATE `{staff_collation}` NOT NULL, "
            f"`actor_user_id` {user_id_type} NOT NULL, "
            f"`actor_school_id` {school_id_type} NOT NULL, "
            "`action` VARCHAR(32) NOT NULL, "
            "`changed_fields` TEXT NOT NULL, "
            "`created_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP, "
            "PRIMARY KEY (`id`), "
            "KEY `idx_staff_identity_audit_staff` (`staff_id`, `created_at`)"
            ") ENGINE=InnoDB DEFAULT CHARSET=utf8mb4"
        )
