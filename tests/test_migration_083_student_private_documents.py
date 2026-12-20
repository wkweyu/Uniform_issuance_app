from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_student_private_documents_migration_follows_student_history_migrations():
    migrations = sorted(path.name for path in (ROOT / 'migrations').glob('*.sql'))
    index = migrations.index('083_student_private_documents.sql')
    assert migrations[index - 2:index] == [
        '081_student_status_history.sql',
        '082_student_class_movement_history.sql',
    ]


def test_student_private_documents_migration_is_additive_and_tenant_scoped():
    sql = (ROOT / 'migrations' / '083_student_private_documents.sql').read_text(encoding='utf-8').upper()
    assert 'CREATE TABLE IF NOT EXISTS `STUDENT_DOCUMENT_CATEGORIES`' in sql
    assert 'CREATE TABLE IF NOT EXISTS `STUDENT_DOCUMENTS`' in sql
    assert 'CREATE TABLE IF NOT EXISTS `STUDENT_DOCUMENT_EVENTS`' in sql
    assert 'CREATE TABLE IF NOT EXISTS `STUDENT_DOCUMENT_PERMISSIONS`' in sql
    assert 'CREATE TABLE IF NOT EXISTS `STUDENT_DOCUMENT_PERMISSION_EVENTS`' in sql
    assert 'SCHOOL_ID' in sql
    assert 'SHA256_CHECKSUM' in sql
    assert 'DOCUMENT_SERIES_ID' in sql and 'VERSION_NO' in sql
    assert 'REPLACES_DOCUMENT_ID' in sql
    assert 'DROP TABLE' not in sql
    assert 'TRUNCATE' not in sql
    assert 'DELETE FROM' not in sql
    assert 'ALTER TABLE' not in sql
