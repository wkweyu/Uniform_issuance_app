import pytest

from core.staff_migration import (
    StaffMigrationError,
    _require_table,
    _row_as_dict,
    _validate_existing_school_staff,
)
from blueprints.staff.services import StaffError, _next_generated_staff_id


class TupleCursor:
    """Small PyMySQL-compatible tuple cursor for metadata-reader regression tests."""

    def __init__(self, *, table=None):
        self.table = table
        self.description = None
        self._rows = []

    def execute(self, query, params=()):
        if 'information_schema.tables' in query:
            self.description = (('engine',), ('table_type',))
            self._rows = [self.table] if self.table else []
        elif 'information_schema.columns' in query:
            self.description = tuple(
                (name,) for name in (
                    'column_name', 'data_type', 'column_type', 'is_nullable',
                    'column_default', 'character_maximum_length',
                    'character_set_name', 'collation_name', 'extra', 'column_comment',
                )
            )
            self._rows = _school_staff_columns()
        elif 'information_schema.statistics' in query:
            self.description = tuple(
                (name,) for name in (
                    'index_name', 'non_unique', 'seq_in_index', 'column_name', 'sub_part',
                )
            )
            self._rows = [
                ('PRIMARY', 0, 1, 'id', None),
                ('uq_school_staff_school_staff', 0, 1, 'school_id', None),
                ('uq_school_staff_school_staff', 0, 2, 'staff_id', None),
                ('uq_school_staff_user_id', 0, 1, 'user_id', None),
            ]
        elif 'information_schema.key_column_usage' in query:
            self.description = tuple(
                (name,) for name in (
                    'constraint_name', 'column_name', 'referenced_table_name',
                    'referenced_column_name', 'ordinal_position', 'delete_rule', 'update_rule',
                )
            )
            self._rows = [
                ('fk_school_staff_school', 'school_id', 'schools', 'id', 1, 'RESTRICT', 'RESTRICT'),
                ('fk_school_staff_identity', 'staff_id', 'staff', 'staffID', 1, 'RESTRICT', 'RESTRICT'),
                ('fk_school_staff_user_school', 'user_id', 'users', 'userNo', 1, 'RESTRICT', 'RESTRICT'),
                ('fk_school_staff_user_school', 'school_id', 'users', 'school_id', 2, 'RESTRICT', 'RESTRICT'),
            ]
        else:
            raise AssertionError(f'Unexpected metadata query: {query}')

    def fetchone(self):
        return self._rows[0] if self._rows else None

    def fetchall(self):
        return self._rows


def _school_staff_columns():
    specs = [
        ('id', 'int', 'int(11)', 'NO', None, None, None, None, 'auto_increment'),
        ('school_id', 'int', 'int(11)', 'NO', None, None, None, None, ''),
        ('staff_id', 'varchar', 'varchar(12)', 'NO', 12, 'utf8mb4', 'utf8mb4_unicode_ci', None, ''),
        ('user_id', 'int', 'int(11)', 'YES', None, None, None, None, ''),
        ('status', 'varchar', 'varchar(20)', 'NO', 20, 'utf8mb4', 'utf8mb4_general_ci', None, ''),
        ('job_title', 'varchar', 'varchar(128)', 'YES', 128, 'utf8mb4', 'utf8mb4_general_ci', None, ''),
        ('is_teacher', 'tinyint', 'tinyint(1)', 'NO', None, None, None, None, ''),
        ('start_date', 'date', 'date', 'YES', None, None, None, None, ''),
        ('end_date', 'date', 'date', 'YES', None, None, None, None, ''),
        ('created_by', 'int', 'int(11)', 'YES', None, None, None, None, ''),
        ('updated_by', 'int', 'int(11)', 'YES', None, None, None, None, ''),
        ('created_at', 'timestamp', 'timestamp', 'NO', None, None, None, None, ''),
        ('updated_at', 'timestamp', 'timestamp', 'NO', None, None, None, None, ''),
    ]
    return [
        (name, data_type, column_type, nullable, None, length, charset, collation, extra, '')
        for name, data_type, column_type, nullable, length, charset, collation, _, extra in specs
    ]


def test_tuple_cursor_table_metadata_and_missing_table_detection():
    existing = TupleCursor(table=('InnoDB', 'BASE TABLE'))
    _require_table(existing, 'schools')

    missing = TupleCursor()
    with pytest.raises(StaffMigrationError, match='does not exist'):
        _require_table(missing, 'not_a_real_table')


def test_row_normalizer_preserves_dict_cursor_compatibility():
    assert _row_as_dict(('InnoDB', 'BASE TABLE'), (('engine',), ('table_type',))) == {
        'engine': 'InnoDB',
        'table_type': 'BASE TABLE',
    }
    row = {'engine': 'InnoDB'}
    assert _row_as_dict(row, None) is row


def test_existing_school_staff_schema_accepts_tuple_metadata_rows():
    _validate_existing_school_staff(
        TupleCursor(),
        {
            'column_type': 'varchar(12)',
            'character_set_name': 'utf8mb4',
            'collation_name': 'utf8mb4_unicode_ci',
        },
        'int(11)',
        'int(11)',
    )


def test_existing_school_staff_schema_rejects_incompatible_staff_id_width():
    cursor = TupleCursor()
    original_execute = cursor.execute

    def execute_with_incompatible_width(query, params=()):
        original_execute(query, params)
        if 'information_schema.columns' in query:
            cursor._rows = [
                tuple('varchar(6)' if i == 2 and row[0] == 'staff_id' else value
                      for i, value in enumerate(row))
                for row in cursor._rows
            ]

    cursor.execute = execute_with_incompatible_width
    with pytest.raises(StaffMigrationError, match=r'school_staff\.staff_id is incompatible'):
        _validate_existing_school_staff(
            cursor,
            {
                'column_type': 'varchar(12)',
                'character_set_name': 'utf8mb4',
                'collation_name': 'utf8mb4_unicode_ci',
            },
            'int(11)',
            'int(11)',
        )


def test_generated_staff_ids_continue_after_existing_generated_ids():
    assert _next_generated_staff_id([]) == 'STF000000001'
    assert _next_generated_staff_id(['LEG-01', 'STF000000004', 'stf000000009']) == 'STF000000010'


def test_generated_staff_id_reports_exhausted_range():
    with pytest.raises(StaffError, match='range is exhausted'):
        _next_generated_staff_id(['STF999999999'])
