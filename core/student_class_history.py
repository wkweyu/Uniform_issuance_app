"""Shared write helper for the forward-only student class movement audit."""


def record_student_class_movement(
    cursor,
    *,
    school_id,
    student_id,
    academic_year_id,
    from_class_id,
    to_class_id,
    movement_source,
    changed_by=None,
    reason=None,
):
    """Insert an actual same-year class change inside the caller's transaction.

    The caller owns transaction boundaries and must validate the student,
    academic year, and classes against its active school before recording.
    No row is created for a no-op assignment.
    """
    if from_class_id is None or to_class_id is None or from_class_id == to_class_id:
        return False

    normalized_reason = (reason or "").strip()[:500] or None
    cursor.execute(
        """
        INSERT INTO student_class_movement_history
            (school_id, student_id, academic_year_id, from_class_id, to_class_id,
             movement_source, reason, changed_by)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        """,
        (
            school_id,
            str(student_id),
            academic_year_id,
            from_class_id,
            to_class_id,
            movement_source,
            normalized_reason,
            changed_by,
        ),
    )
    return True
