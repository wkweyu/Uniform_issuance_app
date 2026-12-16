from pathlib import Path

import migrate_db


def test_student_class_movement_migration_is_additive_and_ordered():
    migration_path = 'migrations/082_student_class_movement_history.sql'
    migration_files = migrate_db._get_migration_files()
    sql = Path(migration_path).read_text(encoding='utf-8')

    assert migration_files.index('migrations/081_student_status_history.sql') < migration_files.index(
        migration_path
    )
    assert 'CREATE TABLE IF NOT EXISTS `student_class_movement_history`' in sql
    for column in (
        '`school_id`', '`student_id`', '`academic_year_id`', '`from_class_id`',
        '`to_class_id`', '`movement_source`', '`reason`', '`changed_by`', '`changed_at`',
    ):
        assert column in sql
    assert 'idx_student_class_move_student_year_date' in sql
    assert 'idx_student_class_move_classes' in sql
    assert 'forward-only' in sql
    assert not any(statement in sql.upper() for statement in ('ALTER TABLE', 'DROP TABLE', 'INSERT INTO'))
