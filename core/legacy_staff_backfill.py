"""Guarded execution for the additive legacy staff membership backfill."""


def apply_legacy_staff_membership_backfill(cursor, statement):
    """Run the backfill only when the legacy source has all required fields.

    Fresh installations get the minimal canonical ``staff`` table from
    migration 069. They do not have legacy department or transfer columns, so
    there is no safely attributable data to backfill. Treat that as a clean
    no-op while still allowing migration 073 to be journaled.
    """
    cursor.execute(
        "SELECT table_name, column_name "
        "FROM information_schema.columns "
        "WHERE table_schema = DATABASE() AND ("
        "(table_name = 'staff' AND column_name IN ('staffid', 'deptid', 'transfered')) "
        "OR (table_name = 'staffdepts' AND column_name IN ('deptid', 'dept', 'school_id')) "
        "OR (table_name = 'school_staff' AND column_name IN "
        "('school_id', 'staff_id', 'user_id', 'status', 'job_title', 'department', "
        "'is_teacher', 'start_date', 'created_by', 'updated_by'))"
        ")"
    )
    description = cursor.description
    rows = cursor.fetchall()
    if rows and isinstance(rows[0], dict):
        available = {
            (str(row['table_name']).lower(), str(row['column_name']).lower())
            for row in rows
        }
    else:
        names = [column[0].lower() for column in (description or ())]
        if not names or len(names) < 2:
            raise RuntimeError(
                'Could not inspect legacy staff columns before membership backfill.'
            )
        available = {
            (str(row[0]).lower(), str(row[1]).lower())
            for row in rows
        }

    legacy_required = {
        ('staff', 'staffid'),
        ('staff', 'deptid'),
        ('staff', 'transfered'),
        ('staffdepts', 'deptid'),
        ('staffdepts', 'dept'),
        ('staffdepts', 'school_id'),
    }
    if not legacy_required.issubset(available):
        return True

    directory_required = {
        ('school_staff', column)
        for column in (
            'school_id', 'staff_id', 'user_id', 'status', 'job_title',
            'department', 'is_teacher', 'start_date', 'created_by', 'updated_by',
        )
    }
    if not directory_required.issubset(available):
        raise RuntimeError(
            'school_staff is missing columns required by migration 073; '
            'verify migration 072 before continuing.'
        )

    cursor.execute(statement)
    return True
