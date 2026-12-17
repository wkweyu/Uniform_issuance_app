from pathlib import Path

import migrate_db


def test_student_status_history_migration_is_additive_and_ordered():
    migration_path = 'migrations/081_student_status_history.sql'
    migration_files = migrate_db._get_migration_files()
    sql = Path(migration_path).read_text(encoding='utf-8')

    assert migration_files.index('migrations/080_school_user_password_recovery.sql') < migration_files.index(
        migration_path
    )
    assert 'CREATE TABLE IF NOT EXISTS `student_status_history`' in sql
    for column in (
        '`school_id`', '`admno`', '`previous_status`', '`new_status`',
        '`reason`', '`changed_by`', '`effective_at`',
    ):
        assert column in sql
    assert 'idx_student_status_hist_school_student_date' in sql
    assert 'idx_student_status_hist_school_user_date' in sql
    assert not any(statement in sql.upper() for statement in ('ALTER TABLE', 'DROP TABLE', 'INSERT INTO'))
