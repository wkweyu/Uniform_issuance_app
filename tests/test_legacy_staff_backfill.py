import pytest

from core.legacy_staff_backfill import apply_legacy_staff_membership_backfill


class MetadataCursor:
    def __init__(self, available_columns):
        self.available_columns = available_columns
        self.description = (('table_name',), ('column_name',))
        self.executed = []

    def execute(self, query, params=None):
        self.executed.append(query)

    def fetchall(self):
        return list(self.available_columns)


def _legacy_columns():
    return [
        ('staff', 'staffid'),
        ('staff', 'deptid'),
        ('staff', 'transfered'),
        ('staffdepts', 'deptid'),
        ('staffdepts', 'dept'),
        ('staffdepts', 'school_id'),
        ('school_staff', 'school_id'),
        ('school_staff', 'staff_id'),
        ('school_staff', 'user_id'),
        ('school_staff', 'status'),
        ('school_staff', 'job_title'),
        ('school_staff', 'department'),
        ('school_staff', 'is_teacher'),
        ('school_staff', 'start_date'),
        ('school_staff', 'created_by'),
        ('school_staff', 'updated_by'),
    ]


def test_backfill_skips_cleanly_when_fresh_staff_table_has_no_legacy_fields():
    cursor = MetadataCursor([('staff', 'staffid')])

    handled = apply_legacy_staff_membership_backfill(cursor, 'INSERT INTO `school_staff` ...')

    assert handled is True
    assert len(cursor.executed) == 1


def test_backfill_executes_only_when_legacy_source_columns_exist():
    cursor = MetadataCursor(_legacy_columns())
    statement = 'INSERT INTO `school_staff` SELECT ...'

    handled = apply_legacy_staff_membership_backfill(cursor, statement)

    assert handled is True
    assert cursor.executed == [
        "SELECT table_name, column_name "
        "FROM information_schema.columns "
        "WHERE table_schema = DATABASE() AND ("
        "(table_name = 'staff' AND column_name IN ('staffid', 'deptid', 'transfered')) "
        "OR (table_name = 'staffdepts' AND column_name IN ('deptid', 'dept', 'school_id')) "
        "OR (table_name = 'school_staff' AND column_name IN "
        "('school_id', 'staff_id', 'user_id', 'status', 'job_title', 'department', "
        "'is_teacher', 'start_date', 'created_by', 'updated_by'))"
        ")",
        statement,
    ]


def test_backfill_fails_closed_when_staff_directory_columns_are_incomplete():
    columns = [row for row in _legacy_columns() if row != ('school_staff', 'department')]
    cursor = MetadataCursor(columns)

    with pytest.raises(RuntimeError, match='verify migration 072'):
        apply_legacy_staff_membership_backfill(cursor, 'INSERT INTO `school_staff` ...')

    assert len(cursor.executed) == 1
