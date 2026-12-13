"""Safely align modern allocation keys with the installed student key schema."""

import re

from migrate_db import MigrationError


_IDENTIFIER = re.compile(r'^[A-Za-z0-9_]+$')
_INTEGER_TYPES = {
    'tinyint': (-(2**7), 2**7 - 1),
    'smallint': (-(2**15), 2**15 - 1),
    'mediumint': (-(2**23), 2**23 - 1),
    'int': (-(2**31), 2**31 - 1),
    'bigint': (-(2**63), 2**63 - 1),
}
_UNSIGNED_MAX = {
    'tinyint': 2**8 - 1,
    'smallint': 2**16 - 1,
    'mediumint': 2**24 - 1,
    'int': 2**32 - 1,
    'bigint': 2**64 - 1,
}
_CANONICAL_INTEGER = re.compile(r'^(?:0|-[1-9][0-9]*|[1-9][0-9]*)$')


def _value(row, key, index):
    if isinstance(row, dict):
        return row.get(key)
    return row[index]


def _identifier(value, label):
    value = str(value or '')
    if not _IDENTIFIER.fullmatch(value):
        raise MigrationError(f'Cannot align allocation key: unsafe {label} metadata.')
    return f'`{value}`'


def _column(cursor, table, column):
    cursor.execute(
        '''
        SELECT data_type, column_type, character_maximum_length,
               character_set_name, collation_name, is_nullable
        FROM information_schema.columns
        WHERE table_schema = DATABASE() AND table_name = %s AND column_name = %s
        ''',
        (table, column),
    )
    return cursor.fetchone()


def _target_definition(row):
    data_type = str(_value(row, 'data_type', 0) or '').lower()
    column_type = str(_value(row, 'column_type', 1) or '').lower()
    if data_type in _INTEGER_TYPES:
        if 'zerofill' in column_type:
            raise MigrationError(
                'Cannot align allocation key: ZEROFILL canonical integer definitions '
                'are unsupported.'
            )
        unsigned = ' unsigned' if re.search(r'\bunsigned\b', column_type) else ''
        return {
            'kind': 'integer',
            'sql': data_type.upper() + unsigned.upper(),
            'data_type': data_type,
            'unsigned': bool(unsigned),
        }
    if data_type in {'char', 'varchar'}:
        length = _value(row, 'character_maximum_length', 2)
        charset = _value(row, 'character_set_name', 3)
        collation = _value(row, 'collation_name', 4)
        if not isinstance(length, int) or length <= 0:
            raise MigrationError(
                'Cannot align allocation key: canonical string length is unavailable.'
            )
        charset_sql = _identifier(charset, 'character set')
        collation_sql = _identifier(collation, 'collation')
        return {
            'kind': 'string',
            'sql': (
                f'{data_type.upper()}({length}) CHARACTER SET '
                f'{charset_sql} COLLATE {collation_sql}'
            ),
            'data_type': data_type,
            'length': length,
            'charset': str(charset),
            'collation': str(collation),
        }
    raise MigrationError(
        'Cannot align allocation key: unsupported studentinfo.AdmNo type '
        f'{column_type!r}.'
    )


def _integer_value(value, target):
    if value is None:
        raise MigrationError(
            'Cannot align allocation key: class_allocation.student_id contains NULL.'
        )
    text = value.decode('ascii') if isinstance(value, bytes) else str(value)
    if not _CANONICAL_INTEGER.fullmatch(text):
        raise MigrationError(
            'Cannot align allocation key: an allocation value is padded, nonnumeric, '
            'or not in canonical integer form.'
        )
    number = int(text)
    lower, upper = _INTEGER_TYPES[target['data_type']]
    if target['unsigned']:
        lower, upper = 0, _UNSIGNED_MAX[target['data_type']]
    if not lower <= number <= upper:
        raise MigrationError(
            'Cannot align allocation key: an allocation value is outside the '
            'canonical integer range.'
        )
    return number


def _allocation_rows(cursor):
    cursor.execute('SELECT `student_id` FROM `class_allocation`')
    return cursor.fetchall()


def _validate_integer_values(cursor, target):
    for row in _allocation_rows(cursor):
        _integer_value(_value(row, 'student_id', 0), target)


def _validate_string_values(cursor, allocation_column, target):
    cursor.execute(
        '''
        SELECT 1 FROM `class_allocation`
        WHERE `student_id` IS NULL
           OR CHAR_LENGTH(CAST(`student_id` AS CHAR)) > %s
        LIMIT 1
        ''',
        (target['length'],),
    )
    if cursor.fetchone() is not None:
        raise MigrationError(
            'Cannot align allocation key: class_allocation.student_id contains a NULL '
            'or a value exceeding the canonical character length.'
        )
    source_charset = _value(allocation_column, 'character_set_name', 3)
    if source_charset:
        source_sql = _identifier(source_charset, 'allocation character set')
        target_sql = _identifier(target['charset'], 'canonical character set')
        cursor.execute(
            f'''
            SELECT 1 FROM `class_allocation`
            WHERE NOT (
              BINARY CONVERT(CONVERT(`student_id` USING {target_sql}) USING {source_sql})
              <=> BINARY `student_id`
            ) LIMIT 1
            '''
        )
        if cursor.fetchone() is not None:
            raise MigrationError(
                'Cannot align allocation key: character-set conversion would change '
                'an existing value.'
            )


def _unique_indexes(cursor):
    cursor.execute(
        '''
        SELECT index_name, seq_in_index, column_name, sub_part
        FROM information_schema.statistics
        WHERE table_schema = DATABASE() AND table_name = 'class_allocation'
          AND non_unique = 0
        ORDER BY index_name, seq_in_index
        '''
    )
    indexes = {}
    for row in cursor.fetchall():
        name = str(_value(row, 'index_name', 0))
        indexes.setdefault(name, []).append(
            (_value(row, 'column_name', 2), _value(row, 'sub_part', 3))
        )
    return indexes


def _validate_unique_indexes(cursor, target):
    indexes = _unique_indexes(cursor)
    for name, columns in indexes.items():
        if any(str(column or '').lower() == 'student_id' for column, _ in columns):
            expressions = []
            predicates = []
            for column, prefix_length in columns:
                column_sql = _identifier(column, f'index {name!r}')
                if str(column).lower() == 'student_id' and target['kind'] == 'string':
                    target_charset = _identifier(target['charset'], 'canonical character set')
                    target_collation = _identifier(target['collation'], 'canonical collation')
                    expression = (
                        f'CONVERT(`student_id` USING {target_charset}) '
                        f'COLLATE {target_collation}'
                    )
                else:
                    expression = column_sql
                if prefix_length is not None:
                    expression = f'LEFT({expression}, {int(prefix_length)})'
                expressions.append(expression)
                predicates.append(f'{column_sql} IS NOT NULL')
            group_by = ', '.join(expressions)
            where = ' AND '.join(predicates)
            cursor.execute(
                f'''SELECT 1 FROM `class_allocation` WHERE {where}
                    GROUP BY {group_by} HAVING COUNT(*) > 1 LIMIT 1'''
            )
            if cursor.fetchone() is not None:
                raise MigrationError(
                    'Cannot align allocation key: existing values collide under '
                    f'the target definition for unique index {name!r}.'
                )
    return indexes


def _foreign_key_columns(cursor):
    cursor.execute(
        '''
        SELECT constraint_name, column_name, referenced_table_name,
               referenced_column_name
        FROM information_schema.key_column_usage
        WHERE table_schema = DATABASE() AND table_name = 'class_allocation'
          AND column_name = 'student_id' AND referenced_table_name IS NOT NULL
        '''
    )
    return cursor.fetchall()


def _view_metadata(cursor, target):
    cursor.execute(
        '''
        SELECT view_definition
        FROM information_schema.views
        WHERE table_schema = DATABASE() AND table_name = 'v_classallocation_legacy'
        '''
    )
    view = cursor.fetchone()
    if view is None:
        return None
    definition = str(_value(view, 'view_definition', 0) or '').lower()
    normalized = re.sub(r'[\s`]', '', definition)
    if not re.search(r'(?:\w+\.)?student_idasadmno(?:,|from|$)', normalized):
        raise MigrationError(
            'Cannot safely refresh v_classallocation_legacy: its definition is not '
            'the expected direct student_id projection.'
        )
    return view


def _view_column(cursor):
    cursor.execute(
        '''
        SELECT data_type, column_type, character_maximum_length,
               character_set_name, collation_name
        FROM information_schema.columns
        WHERE table_schema = DATABASE()
          AND table_name = 'v_classallocation_legacy' AND column_name = 'AdmNo'
        '''
    )
    return cursor.fetchone()


def _view_matches(view_column, target):
    if view_column is None:
        return False
    data_type = str(_value(view_column, 'data_type', 0) or '').lower()
    if data_type != target['data_type']:
        return False
    if target['kind'] == 'integer':
        column_type = str(_value(view_column, 'column_type', 1) or '').lower()
        return ('unsigned' in column_type) == target['unsigned']
    return (
        _value(view_column, 'character_maximum_length', 2) == target['length']
        and str(_value(view_column, 'character_set_name', 3) or '').lower()
        == target['charset'].lower()
        and str(_value(view_column, 'collation_name', 4) or '').lower()
        == target['collation'].lower()
    )


def _refresh_legacy_view(cursor):
    cursor.execute('SHOW CREATE VIEW `v_classallocation_legacy`')
    result = cursor.fetchone()
    if result is None:
        raise MigrationError('Cannot refresh v_classallocation_legacy: view definition missing.')
    if isinstance(result, dict):
        create_sql = next(
            (value for key, value in result.items() if str(key).lower() == 'create view'),
            None,
        )
    else:
        create_sql = result[1] if len(result) > 1 else None
    if not create_sql or not str(create_sql).lstrip().lower().startswith('create '):
        raise MigrationError('Cannot refresh v_classallocation_legacy: CREATE VIEW SQL unavailable.')
    create_sql = re.sub(
        r'^\s*CREATE\s+', 'CREATE OR REPLACE ', str(create_sql), count=1,
        flags=re.IGNORECASE,
    )
    cursor.execute(create_sql)


def apply_canonical_allocation_key_migration(cursor):
    """Align class_allocation.student_id with the installed studentinfo.AdmNo."""
    student_column = _column(cursor, 'studentinfo', 'AdmNo')
    allocation_column = _column(cursor, 'class_allocation', 'student_id')
    if student_column is None:
        raise MigrationError(
            'Cannot align allocation key: studentinfo.AdmNo is missing.'
        )
    if allocation_column is None:
        raise MigrationError(
            'Cannot align allocation key: class_allocation.student_id is missing.'
        )

    target = _target_definition(student_column)
    allocation_data_type = str(_value(allocation_column, 'data_type', 0) or '').lower()
    allocation_type = str(_value(allocation_column, 'column_type', 1) or '').lower()
    if allocation_data_type not in (set(_INTEGER_TYPES) | {'char', 'varchar'}):
        raise MigrationError(
            'Cannot align allocation key: unsupported current allocation type '
            f'{allocation_type!r}.'
        )
    if 'zerofill' in allocation_type:
        raise MigrationError(
            'Cannot align allocation key: current ZEROFILL allocation definitions '
            'are unsupported.'
        )

    view = _view_metadata(cursor, target)
    indexes = _validate_unique_indexes(cursor, target)
    foreign_keys = _foreign_key_columns(cursor)

    if target['kind'] == 'integer':
        _validate_integer_values(cursor, target)
        already_matches = (
            allocation_data_type == target['data_type']
            and ('unsigned' in allocation_type) == target['unsigned']
            and str(_value(allocation_column, 'is_nullable', 5) or '').upper() == 'NO'
        )
    else:
        _validate_string_values(cursor, allocation_column, target)
        already_matches = (
            allocation_data_type == target['data_type']
            and _value(allocation_column, 'character_maximum_length', 2) == target['length']
            and str(_value(allocation_column, 'character_set_name', 3) or '').lower()
            == target['charset'].lower()
            and str(_value(allocation_column, 'collation_name', 4) or '').lower()
            == target['collation'].lower()
            and str(_value(allocation_column, 'is_nullable', 5) or '').upper() == 'NO'
        )

    if foreign_keys and not already_matches:
        names = ', '.join(str(_value(row, 'constraint_name', 0)) for row in foreign_keys)
        raise MigrationError(
            'Cannot align allocation key while student_id has foreign key(s): '
            f'{names}. Confirm their referenced-column definitions before retrying.'
        )

    if not already_matches:
        cursor.execute(
            f'ALTER TABLE `class_allocation` MODIFY COLUMN `student_id` '
            f'{target["sql"]} NOT NULL'
        )

    if view is not None and not _view_matches(_view_column(cursor), target):
        _refresh_legacy_view(cursor)
        if not _view_matches(_view_column(cursor), target):
            raise MigrationError(
                'v_classallocation_legacy.AdmNo does not expose the canonical '
                'student key type after view refresh.'
            )

    # Keep this read explicit: it verifies that the preflighted student key unique
    # indexes still exist after a potentially auto-committing ALTER operation.
    if indexes and not _unique_indexes(cursor):
        raise MigrationError(
            'Allocation unique indexes are missing after key alignment; inspect the '
            'database before retrying migration 074.'
        )
