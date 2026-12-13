import pytest

from core.allocation_key_migration import apply_canonical_allocation_key_migration
from migrate_db import MigrationError


class AllocationMigrationCursor:
    def __init__(
        self,
        *,
        student=None,
        allocation=None,
        rows=(),
        indexes=(),
        foreign_keys=(),
        view=None,
        view_column=None,
        collision=False,
        fail_refresh_once=False,
    ):
        self.student = student
        self.allocation = allocation
        self.rows = list(rows)
        self.indexes = list(indexes)
        self.foreign_keys = list(foreign_keys)
        self.view = view
        self.view_column = view_column
        self.collision = collision
        self.fail_refresh_once = fail_refresh_once
        self.did_fail_refresh = False
        self.executed = []
        self.result = None
        self.results = []

    def execute(self, sql, params=None):
        self.executed.append((sql, params))
        normalized = ' '.join(sql.lower().split())
        if 'from information_schema.columns' in normalized and params:
            table, column = params
            self.result = (
                self.student if table == 'studentinfo'
                else self.allocation if table == 'class_allocation'
                else None
            ) if column in {'AdmNo', 'student_id'} else None
            return
        if 'from information_schema.views' in normalized:
            self.result = self.view
            return
        if "table_name = 'v_classallocation_legacy'" in normalized:
            self.result = self.view_column
            return
        if 'from information_schema.statistics' in normalized:
            self.results = list(self.indexes)
            return
        if 'from information_schema.key_column_usage' in normalized:
            self.results = list(self.foreign_keys)
            return
        if normalized.startswith('select `student_id` from `class_allocation`'):
            self.results = [{'student_id': value} for value in self.rows]
            return
        if 'char_length(cast(`student_id` as char))' in normalized:
            self.result = None
            return
        if 'binary convert(convert(`student_id` using' in normalized:
            self.result = None
            return
        if 'group by' in normalized and 'having count(*) > 1' in normalized:
            self.result = {'collision': 1} if self.collision else None
            return
        if normalized.startswith('alter table `class_allocation` modify column'):
            self.allocation = self.student
            self.executed[-1] = (sql, params)
            return
        if normalized.startswith('show create view'):
            self.result = {'View': 'v_classallocation_legacy', 'Create View': 'CREATE ALGORITHM=UNDEFINED VIEW `v_classallocation_legacy` AS select `ca`.`student_id` AS `AdmNo` from `class_allocation` `ca`'}
            return
        if normalized.startswith('create or replace'):
            if self.fail_refresh_once and not self.did_fail_refresh:
                self.did_fail_refresh = True
                raise RuntimeError('simulated view refresh failure')
            self.view_column = self.student
            return
        if normalized.startswith('select 1 from `class_allocation`'):
            self.result = None
            return
        raise AssertionError(f'Unexpected migration query: {sql}')

    def fetchone(self):
        return self.result

    def fetchall(self):
        return self.results


def _integer(data_type='int', unsigned=False, nullable='NO'):
    return {
        'data_type': data_type,
        'column_type': data_type + '(11)' + (' unsigned' if unsigned else ''),
        'character_maximum_length': None,
        'character_set_name': None,
        'collation_name': None,
        'is_nullable': nullable,
    }


def _string(data_type='varchar', length=20, charset='utf8mb4', collation='utf8mb4_unicode_ci', nullable='NO'):
    return {
        'data_type': data_type,
        'column_type': f'{data_type}({length})',
        'character_maximum_length': length,
        'character_set_name': charset,
        'collation_name': collation,
        'is_nullable': nullable,
    }


def _cursor(student, allocation, **kwargs):
    return AllocationMigrationCursor(student=student, allocation=allocation, **kwargs)


def test_integer_target_preserves_unique_index_and_converts_exact_values():
    target = _integer('smallint', unsigned=True)
    source = _string('varchar', 20)
    indexes = [
        {'index_name': 'uq_student_year', 'seq_in_index': 1, 'column_name': 'student_id', 'sub_part': None},
        {'index_name': 'uq_student_year', 'seq_in_index': 2, 'column_name': 'academic_year_id', 'sub_part': None},
    ]
    cursor = _cursor(target, source, rows=['1', '255'], indexes=indexes)

    apply_canonical_allocation_key_migration(cursor)

    alter = next(sql for sql, _ in cursor.executed if sql.lower().startswith('alter table'))
    assert alter.endswith('SMALLINT UNSIGNED NOT NULL')
    assert cursor.indexes == indexes


@pytest.mark.parametrize('bad_value', ['001', '-0', '+1', '1.0', 'abc', '65536', '-1'])
def test_integer_target_rejects_non_round_tripping_or_out_of_range_values(bad_value):
    cursor = _cursor(_integer('smallint', unsigned=True), _string(), rows=[bad_value])
    with pytest.raises(MigrationError):
        apply_canonical_allocation_key_migration(cursor)
    assert not any(sql.lower().startswith('alter table') for sql, _ in cursor.executed)


@pytest.mark.parametrize('data_type', ['char', 'varchar'])
def test_character_target_matches_full_type_charset_and_collation(data_type):
    target = _string(data_type, 32, 'latin1', 'latin1_swedish_ci')
    cursor = _cursor(target, _integer(), rows=[123])

    apply_canonical_allocation_key_migration(cursor)

    alter = next(sql for sql, _ in cursor.executed if sql.lower().startswith('alter table'))
    assert f'{data_type.upper()}(32)' in alter
    assert 'CHARACTER SET `latin1` COLLATE `latin1_swedish_ci`' in alter


def test_character_target_rejects_too_long_existing_value():
    cursor = _cursor(_string(length=3), _string(length=20))
    # A result from the SQL length preflight is sufficient to stop before DDL.
    original = cursor.execute
    def too_long(sql, params=None):
        if 'char_length(cast(`student_id` as char))' in ' '.join(sql.lower().split()):
            cursor.result = {'bad_value': 1}
            cursor.executed.append((sql, params))
        else:
            original(sql, params)
    cursor.execute = too_long
    with pytest.raises(MigrationError, match='exceeding the canonical character length'):
        apply_canonical_allocation_key_migration(cursor)
    assert not any(sql.lower().startswith('alter table') for sql, _ in cursor.executed)


def test_target_collation_collision_stops_before_column_change():
    unique_index = {
        'index_name': 'uq_student_year', 'seq_in_index': 1,
        'column_name': 'student_id', 'sub_part': None,
    }
    cursor = _cursor(
        _string(collation='utf8mb4_unicode_ci'), _string(collation='utf8mb4_general_ci'),
        collision=True, indexes=[unique_index],
    )
    with pytest.raises(MigrationError, match='collide under the target definition'):
        apply_canonical_allocation_key_migration(cursor)
    assert not any(sql.lower().startswith('alter table') for sql, _ in cursor.executed)


@pytest.mark.parametrize('student,allocation,match', [
    (None, _integer(), 'studentinfo.AdmNo is missing'),
    ({'data_type': 'decimal', 'column_type': 'decimal(10,0)'}, _integer(), 'unsupported studentinfo.AdmNo type'),
])
def test_missing_or_unsupported_canonical_key_fails_safely(student, allocation, match):
    cursor = _cursor(student, allocation)
    with pytest.raises(MigrationError, match=match):
        apply_canonical_allocation_key_migration(cursor)


def test_student_id_foreign_key_blocks_only_a_required_type_change():
    fk = {'constraint_name': 'fk_allocation_student', 'column_name': 'student_id'}
    cursor = _cursor(_integer(), _string(), rows=['1'], foreign_keys=[fk])
    with pytest.raises(MigrationError, match='has foreign key'):
        apply_canonical_allocation_key_migration(cursor)
    assert not any(sql.lower().startswith('alter table') for sql, _ in cursor.executed)


def test_already_matching_schema_is_idempotent():
    cursor = _cursor(_integer('int', unsigned=True), _integer('int', unsigned=True), rows=[1])
    apply_canonical_allocation_key_migration(cursor)
    apply_canonical_allocation_key_migration(cursor)
    assert not any(sql.lower().startswith('alter table') for sql, _ in cursor.executed)


def test_partial_view_refresh_failure_is_safe_to_rerun():
    target = _integer()
    old_view = _string()
    cursor = _cursor(
        target,
        _string(),
        rows=['1'],
        view={'view_definition': 'select ca.student_id AS AdmNo from class_allocation ca'},
        view_column=old_view,
        fail_refresh_once=True,
    )
    with pytest.raises(RuntimeError, match='simulated view refresh failure'):
        apply_canonical_allocation_key_migration(cursor)
    assert cursor.allocation is target

    apply_canonical_allocation_key_migration(cursor)

    assert cursor.view_column is target
    assert sum(sql.lower().startswith('alter table') for sql, _ in cursor.executed) == 1


def test_legacy_view_must_be_a_direct_student_id_projection():
    cursor = _cursor(
        _integer(), _string(), rows=['1'],
        view={'view_definition': 'select cast(ca.student_id as char) AS AdmNo from class_allocation ca'},
    )
    with pytest.raises(MigrationError, match='not the expected direct student_id projection'):
        apply_canonical_allocation_key_migration(cursor)
    assert not any(sql.lower().startswith('alter table') for sql, _ in cursor.executed)


def test_migration_074_is_ordered_after_073_and_keeps_legacy_migrations_unchanged():
    files = __import__('migrate_db')._get_migration_files()
    migration_path = 'migrations/074_align_class_allocation_student_id_with_canonical_admission_key.sql'
    assert files.index('migrations/073_backfill_unambiguous_legacy_staff_memberships.sql') < files.index(migration_path)
    with open(migration_path, encoding='utf-8') as migration:
        assert migration.read().strip() == """-- Align the modern allocation key with the installed canonical student key.
-- The runner handles this marker with a metadata-driven, fail-closed routine.
SELECT 'migration-074-canonical-allocation-key-v1';"""
