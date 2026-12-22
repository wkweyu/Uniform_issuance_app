from pathlib import Path

import hashlib
import re

import migrate_db


ROOT = Path(__file__).resolve().parents[1]
MIGRATION = ROOT / 'migrations' / '084_student_id_cards.sql'


def test_id_card_migration_follows_sm21_and_is_ordered():
    migrations = sorted(path.name for path in (ROOT / 'migrations').glob('*.sql'))
    index = migrations.index('084_student_id_cards.sql')
    assert migrations[index - 1] == '083_student_private_documents.sql'
    files = migrate_db._get_migration_files()
    assert files.index('migrations/084_student_id_cards.sql') == files.index('migrations/083_student_private_documents.sql') + 1


def test_id_card_migration_enforces_school_scoping_and_single_active_card():
    sql = MIGRATION.read_text(encoding='utf-8').upper()
    assert 'CREATE TABLE IF NOT EXISTS `STUDENT_ID_CARD_SETTINGS`' in sql
    assert 'CREATE TABLE IF NOT EXISTS `STUDENT_ID_CARDS`' in sql
    assert 'CREATE TABLE IF NOT EXISTS `STUDENT_ID_CARD_EVENTS`' in sql
    assert 'GENERATED ALWAYS AS (CASE WHEN `CARD_STATUS` = \'ACTIVE\' THEN `ADMNO` ELSE NULL END)' in sql
    assert 'UNIQUE KEY `UQ_STUDENT_ID_CARD_ACTIVE_STUDENT` (`SCHOOL_ID`, `ACTIVE_ADMNO`)' in sql
    assert 'UNIQUE KEY `UQ_STUDENT_ID_CARD_TOKEN` (`CARD_TOKEN`)' in sql
    assert 'FOREIGN KEY (`SCHOOL_ID`, `ADMNO`) REFERENCES `STUDENTINFO` (`SCHOOL_ID`, `ADMNO`)' in sql
    assert "'ACTIVE', 'EXPIRED', 'REVOKED', 'REPLACED'" in sql
    assert 'ON DELETE CASCADE' not in sql


def test_id_card_migration_is_non_destructive_and_checksum_matches_runner():
    sql = MIGRATION.read_text(encoding='utf-8')
    upper = sql.upper()
    assert 'DROP TABLE' not in upper
    assert 'TRUNCATE' not in upper
    assert not re.search(r'\bDELETE\s+FROM\s+(?!.*STUDENT_ID_CARD)', upper)
    assert migrate_db._calculate_checksum(sql) == hashlib.sha256(sql.encode('utf-8')).hexdigest()
