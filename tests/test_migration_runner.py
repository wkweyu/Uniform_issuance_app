import io

import pymysql
import pytest

import migrate_db


class MigrationCursor:
    def __init__(
        self,
        failing_statements=None,
        applied_migrations=None,
        checksums=None,
        database_has_tables=False,
        database_table_count=0,
        journal_rows_as_tuples=False,
    ):
        self.executed = []
        self.failing_statements = set(failing_statements or [])
        self.applied_migrations = set(applied_migrations or [])
        self.checksums = dict(checksums or {})
        self.database_has_tables = database_has_tables
        self.database_table_count = database_table_count
        self.journal_rows_as_tuples = journal_rows_as_tuples
        self._last_result = None
        self._rows = []
        self.journal_tables = (
            {'schema_migrations', 'schema_migration_checksums'}
            if self.applied_migrations else set()
        )

    def execute(self, statement, params=None):
        self.executed.append((statement, params))
        normalized = ' '.join(statement.lower().split())
        if statement in self.failing_statements:
            raise pymysql.err.OperationalError(1064, 'synthetic migration syntax error')
        if 'select database() as database_name, @@hostname' in normalized:
            self._last_result = {
                'database_name': 'schoolmngt_test',
                'server_hostname': 'localhost',
                'server_port': 3306,
                'server_id': 1,
                'server_version': '10.11.0-MariaDB',
            }
        elif 'select database() as database_name' in normalized:
            self._last_result = {'database_name': 'schoolmngt_test'}
        elif 'get_lock(' in normalized:
            self._last_result = {'lock_acquired': 1}
        elif 'release_lock(' in normalized:
            self._last_result = {'lock_released': 1}
        elif 'from information_schema.tables' in normalized:
            if normalized.startswith('select table_name') and 'order by table_name' in normalized:
                self._rows = []
            elif 'table_name in' in normalized:
                self._rows = [{'table_name': name} for name in self.journal_tables]
            elif 'count(*)' in normalized:
                self._last_result = (self.database_table_count,)
            else:
                self._last_result = (1,) if self.database_has_tables else None
        elif 'from information_schema.columns' in normalized:
            self._rows = []
        elif 'from information_schema.statistics' in normalized:
            self._rows = []
        elif 'from information_schema.key_column_usage as k' in normalized:
            self._rows = []
        elif normalized.startswith('create table if not exists schema_migrations'):
            self.journal_tables.add('schema_migrations')
        elif normalized.startswith('create table if not exists schema_migration_checksums'):
            self.journal_tables.add('schema_migration_checksums')
        elif 'select migrations.migration_name, checksums.checksum' in normalized:
            self._rows = [
                {
                    'migration_name': name,
                    'checksum': self.checksums.get(name),
                }
                for name in sorted(self.applied_migrations)
            ]
        elif 'select migrations.migration_name' in normalized:
            migration_name = params[0]
            if migration_name in self.applied_migrations:
                self._last_result = {
                    'migration_name': migration_name,
                    'checksum': self.checksums.get(migration_name),
                }
                if self.journal_rows_as_tuples:
                    self._last_result = tuple(self._last_result.values())
            else:
                self._last_result = None
        elif normalized.startswith('insert into schema_migrations'):
            self.applied_migrations.add(params[0])
        elif normalized.startswith('insert into schema_migration_checksums'):
            self.checksums[params[0]] = params[1]
        elif 'from information_schema.tables' in statement:
            if 'COUNT(*)' in statement:
                self._last_result = (self.database_table_count,)
            else:
                self._last_result = (1,) if self.database_has_tables else None

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return False

    def fetchone(self):
        return self._last_result

    def fetchall(self):
        return self._rows

    def close(self):
        pass


class MigrationConnection:
    def __init__(
        self,
        failing_statements=None,
        applied_migrations=None,
        checksums=None,
        database_has_tables=False,
        database_table_count=0,
        journal_rows_as_tuples=False,
    ):
        self.cursor_obj = MigrationCursor(
            failing_statements,
            applied_migrations,
            checksums,
            database_has_tables,
            database_table_count,
            journal_rows_as_tuples,
        )
        self.closed = False

    def cursor(self):
        return self.cursor_obj

    def close(self):
        self.closed = True

    def begin(self):
        self.transaction_started = True

    def commit(self):
        self.transaction_started = False

    def rollback(self):
        self.transaction_started = False


class UniformPriceSchemaCursor:
    def __init__(self, *, price_item_type='int', foreign_key=None):
        self.price_item_type = price_item_type
        self.foreign_key = foreign_key
        self.executed = []
        self._result = None
        self._results = []

    def execute(self, statement, params=None):
        self.executed.append((statement, params))
        normalized = ' '.join(statement.lower().split())
        if 'from information_schema.columns' in normalized:
            if "table_name = 'uniform_prices'" in normalized:
                self._result = (
                    (self.price_item_type,)
                    if self.price_item_type is not None else None
                )
            else:
                self._result = ('int',)
        elif 'from information_schema.key_column_usage' in normalized:
            self._results = [self.foreign_key] if self.foreign_key else []
        elif normalized == 'alter table uniform_prices add column item_id int':
            self.price_item_type = 'int'
        elif 'add constraint fk_uniform_prices_item_stock' in normalized:
            self.foreign_key = ('item_stock', 'item_id')

    def fetchone(self):
        return self._result

    def fetchall(self):
        return self._results


class GradingScalesRecoveryCursor:
    def __init__(self):
        self.executed = []
        self.row = None
        self.rows = []
        self.indexes = {
            'primary': (0, ('id',)),
            'idx_grading_scales_school_id': (1, ('school_id',)),
            'uq_grading_scales_name': (0, ('name',)),
        }
        self.foreign_keys = [
            {
                'table_name': 'grading_scales',
                'column_name': 'school_id',
                'referenced_table_name': 'schools',
                'referenced_column_name': 'id',
                'ordinal_position': 1,
                'delete_rule': 'RESTRICT',
                'update_rule': 'RESTRICT',
            }
        ]

    def execute(self, statement, params=None):
        self.executed.append((statement, params))
        normalized = ' '.join(statement.lower().split())
        if 'information_schema.columns' in normalized:
            self.row = {'data_type': 'int'}
        elif 'information_schema.statistics' in normalized:
            self.rows = [
                {
                    'index_name': name,
                    'non_unique': non_unique,
                    'columns_in_index': ','.join(columns),
                }
                for name, (non_unique, columns) in self.indexes.items()
            ]
        elif 'information_schema.key_column_usage' in normalized:
            self.rows = self.foreign_keys
        elif normalized == 'alter table `grading_scales` drop index `uq_grading_scales_name`':
            self.indexes.pop('uq_grading_scales_name')
        elif normalized.startswith('alter table `grading_scales` add unique key'):
            self.indexes['uq_grading_scales_school_name'] = (0, ('school_id', 'name'))

    def fetchone(self):
        return self.row

    def fetchall(self):
        return self.rows


class ExamClassesRecoveryCursor:
    def __init__(self, indexes):
        self.indexes = indexes
        self.executed = []
        self.rows = []

    def execute(self, statement, params=None):
        self.executed.append((statement, params))
        if 'information_schema.statistics' in statement:
            self.rows = [
                {
                    'index_name': name,
                    'non_unique': non_unique,
                    'columns_in_index': ','.join(columns),
                }
                for name, (non_unique, columns) in self.indexes.items()
            ]
        elif statement == 'ALTER TABLE `exam_classes` DROP INDEX `unique_exam_class`':
            self.indexes.pop('unique_exam_class')

    def fetchall(self):
        return self.rows


class ExamClassesResumeCursor:
    def __init__(self):
        self.executed = []
        self.indexes = {
            'primary': (0, ('id',)),
            'idx_exam_classes_school_id': (1, ('school_id',)),
            'idx_exam_classes_exam_id': (1, ('exam_id',)),
            'uq_exam_classes_school_exam_class': (
                0, ('school_id', 'exam_id', 'class_id')
            ),
        }
        self.column = {'data_type': 'int'}
        self.foreign_keys = [{
            'table_name': 'exam_classes',
            'column_name': 'school_id',
            'referenced_table_name': 'schools',
            'referenced_column_name': 'id',
            'ordinal_position': 1,
            'delete_rule': 'RESTRICT',
            'update_rule': 'RESTRICT',
        }]
        self.rows = []
        self.row = None

    def execute(self, statement, params=None):
        self.executed.append((statement, params))
        normalized = ' '.join(statement.lower().split())
        if 'information_schema.columns' in normalized:
            self.row = self.column
        elif 'information_schema.statistics' in normalized:
            self.rows = [
                {
                    'index_name': name,
                    'non_unique': non_unique,
                    'columns_in_index': ','.join(columns),
                }
                for name, (non_unique, columns) in self.indexes.items()
            ]
        elif 'information_schema.key_column_usage' in normalized:
            self.rows = self.foreign_keys

    def fetchone(self):
        return self.row

    def fetchall(self):
        return self.rows


def _configure_migration(
    monkeypatch,
    failing_statements=None,
    applied_migrations=None,
    checksums=None,
    schema_exists=False,
    database_has_tables=False,
    database_table_count=0,
    journal_rows_as_tuples=False,
):
    connection = MigrationConnection(
        failing_statements,
        applied_migrations,
        checksums,
        database_has_tables,
        database_table_count,
        journal_rows_as_tuples,
    )
    monkeypatch.setattr(migrate_db.pymysql, 'connect', lambda **_kwargs: connection)
    monkeypatch.setattr(
        migrate_db, '_migration_target_config',
        lambda: {
            'host': '127.0.0.1', 'port': 3306,
            'database': 'schoolmngt_test', 'server_id': 1,
            'server_hostname': 'localhost',
        },
    )
    monkeypatch.setattr(migrate_db, '_verify_connected_migration_target', lambda *_args: None)
    monkeypatch.setattr(migrate_db.os.path, 'exists', lambda _path: schema_exists)
    monkeypatch.setattr(migrate_db.glob, 'glob', lambda _pattern: ['migrations/999_broken.sql'])
    monkeypatch.setattr('builtins.open', lambda *_args, **_kwargs: io.StringIO('BROKEN SQL;'))
    return connection


def test_schema_item_reference_statement_matches_with_comment_prefix():
    statement = """
    -- Update uniform_prices to reference item_stock
    ALTER TABLE uniform_prices
    ADD COLUMN item_id INT,
    ADD FOREIGN KEY (item_id)
    REFERENCES item_stock(item_id) ON DELETE CASCADE
    """

    assert migrate_db._is_uniform_prices_item_reference_statement(statement)


def test_sql_splitter_ignores_semicolons_inside_comments_and_strings():
    sql_script = """-- comment; still a comment
    SELECT 'value; remains one statement';
    /* block; comment */ SELECT 2;
    """

    assert migrate_db._split_sql_statements(sql_script) == [
        "SELECT 'value; remains one statement'",
        '/* block; comment */ SELECT 2',
    ]


def test_core_migration_dependencies_run_before_class_teacher_migration():
    migration_files = migrate_db._get_migration_files()

    assert migration_files.index(
        'migrations/000_create_core_migration_dependencies.sql'
    ) < migration_files.index('migrations/001_add_class_teachers.sql')

    bootstrap_sql = open(
        'migrations/000_create_core_migration_dependencies.sql',
        encoding='utf-8',
    ).read()
    assert 'CREATE TABLE IF NOT EXISTS `users`' in bootstrap_sql
    assert 'CREATE TABLE IF NOT EXISTS `academic_years`' in bootstrap_sql
    assert 'CREATE TABLE IF NOT EXISTS `grading_scales`' in bootstrap_sql


def test_exam_fee_prerequisites_run_before_tenant_hardening():
    prerequisites = (
        'migrations/013z_create_exam_fee_tenant_prerequisites.sql'
    )
    tenant_hardening = 'migrations/014_harden_exam_and_fee_tenancy.sql'
    sql_script = open(prerequisites, encoding='utf-8').read()

    assert sorted([prerequisites, tenant_hardening]) == [
        prerequisites,
        tenant_hardening,
    ]
    assert 'ADD COLUMN IF NOT EXISTS `principal_remarks`' in sql_script
    for table in ('exam_series', 'exam_marks', 'fee_structures', 'fee_adjustments'):
        assert f'CREATE TABLE IF NOT EXISTS `{table}`' in sql_script
    assert '`unique_structure_scope`' in sql_script


def test_procurement_fee_and_transport_prerequisites_are_ordered():
    migration_files = migrate_db._get_migration_files()
    ordered_prerequisites = {
        'migrations/015z_create_procurement_finance_prerequisites.sql':
            'migrations/016_harden_procurement_tenancy.sql',
        'migrations/030z_create_fee_payment_prerequisites.sql':
            'migrations/031_harden_fee_payment_tenancy.sql',
        'migrations/054z_create_transport_route_prerequisites.sql':
            'migrations/055_add_transport_routes_fields.sql',
    }

    for prerequisites, dependent_migration in ordered_prerequisites.items():
        assert migration_files.index(prerequisites) < migration_files.index(
            dependent_migration
        )

    procurement_sql = open(
        'migrations/015z_create_procurement_finance_prerequisites.sql',
        encoding='utf-8',
    ).read()
    for table in (
        'suppliers', 'staffdepts', 'purchase_orders', 'purchase_order_items',
        'procurement_requisitions', 'procurement_requisition_items',
        'procurement_quotations', 'procurement_grns', 'procurement_grn_items',
        'assets_registry', 'procurement_budgets', 'finance_accounts',
        'finance_transactions', 'finance_ledger_entries',
    ):
        assert f'CREATE TABLE IF NOT EXISTS `{table}`' in procurement_sql

    fee_sql = open(
        'migrations/030z_create_fee_payment_prerequisites.sql',
        encoding='utf-8',
    ).read()
    for table in (
        'fee_voteheads', 'fee_structure_items', 'fee_payments', 'fee_receipts',
        'fee_payment_allocations', 'fee_reallocation_log',
        'fee_waiver_categories', 'student_waivers',
    ):
        assert f'CREATE TABLE IF NOT EXISTS `{table}`' in fee_sql

    transport_sql = open(
        'migrations/054z_create_transport_route_prerequisites.sql',
        encoding='utf-8',
    ).read()
    assert 'CREATE TABLE IF NOT EXISTS `transport_routes`' in transport_sql


def test_class_group_tenancy_migration_precedes_fee_structure_seed():
    migration_files = migrate_db._get_migration_files()
    scope_migration = 'migrations/047z_scope_class_group_settings.sql'
    item_scope_migration = 'migrations/047zz_scope_fee_structure_items.sql'
    votehead_scope_migration = 'migrations/047zzz_scope_fee_voteheads.sql'
    fee_seed_migration = 'migrations/048_fee_structures_initial_seed.sql'

    assert migration_files.index(scope_migration) < migration_files.index(
        item_scope_migration
    )
    assert migration_files.index(item_scope_migration) < migration_files.index(
        votehead_scope_migration
    )
    assert migration_files.index(votehead_scope_migration) < migration_files.index(
        fee_seed_migration
    )

    sql_script = open(scope_migration, encoding='utf-8').read().lower()
    assert 'add column if not exists `school_id` int null default 1' in sql_script
    assert 'drop index if exists `uq_class_group_settings_code`' in sql_script
    assert 'drop index if exists `code`' in sql_script
    assert 'drop index if exists `unique_code`' in sql_script
    assert '`school_id`, `code`' in sql_script
    assert 'default_groups.`school_id` = 1' in sql_script
    assert 'existing.`school_id` = schools.`id`' in sql_script

    item_scope_sql = open(item_scope_migration, encoding='utf-8').read().lower()
    assert 'add column if not exists `school_id` int null default 1' in item_scope_sql
    assert 'structures.`id` = items.`fee_structure_id`' in item_scope_sql
    assert 'set items.`school_id` = structures.`school_id`' in item_scope_sql
    assert 'modify column `school_id` int not null default 1' in item_scope_sql
    assert 'idx_fee_structure_items_school_id' in item_scope_sql

    votehead_sql = open(votehead_scope_migration, encoding='utf-8').read().lower()
    assert 'add column if not exists `school_id` int null default 1' in votehead_sql
    assert 'drop index if exists `uq_fee_voteheads_name`' in votehead_sql
    assert 'drop index if exists `name`' in votehead_sql
    assert 'default_voteheads.`school_id` = 1' in votehead_sql
    assert 'existing.`school_id` = schools.`id`' in votehead_sql
    assert '`uq_fee_voteheads_school_name` (`school_id`, `name`)' in votehead_sql


def test_uniform_term_number_repair_follows_current_migrations_and_preserves_legacy_values():
    migration_files = migrate_db._get_migration_files()
    migration = 'migrations/062_repair_uniform_term_number.sql'

    assert migration in migration_files
    assert migration_files.index(
        'migrations/061_cashier_shift_pos_extension.sql'
    ) < migration_files.index(migration)

    with open(migration, encoding='utf-8') as migration_file:
        sql = migration_file.read()

    assert "column_name = 'term_number'" in sql
    assert 'ADD COLUMN `term_number` INT NULL' in sql
    assert "column_name = 'term'" in sql
    assert 'SET `term_number` = `term` WHERE `term_number` IS NULL' in sql


def test_legacy_term_column_is_made_optional_for_term_number_inserts():
    migration_files = migrate_db._get_migration_files()
    migration = 'migrations/063_allow_term_number_writes.sql'

    assert migration in migration_files
    assert migration_files.index(
        'migrations/062_repair_uniform_term_number.sql'
    ) < migration_files.index(migration)

    with open(migration, encoding='utf-8') as migration_file:
        sql = migration_file.read()

    assert "column_name = 'term'" in sql
    assert "is_nullable = 'NO'" in sql
    assert 'MODIFY COLUMN `term` INT NULL' in sql


def test_student_admission_schema_repair_covers_fresh_install_dependencies():
    migration_files = migrate_db._get_migration_files()
    migration = 'migrations/064_repair_student_admission_schema.sql'

    assert migration in migration_files
    assert migration_files.index(
        'migrations/063_allow_term_number_writes.sql'
    ) < migration_files.index(migration)

    with open(migration, encoding='utf-8') as migration_file:
        sql = migration_file.read()

    for column in (
        'parentID', 'MName', 'SName', 'Sex', 'DoB', 'birth', 'Religion',
        'boarding', 'category', 'route_id', 'alt_contact', 'stream',
        'blocked', 'Date_Adm', 'email', 'notes',
    ):
        assert f'ADD COLUMN IF NOT EXISTS `{column}`' in sql
    for column in (
        'class_group', 'academic_year_id', 'class_group_code', 'stream_code',
        'display_name', 'is_active',
    ):
        assert f'ADD COLUMN IF NOT EXISTS `{column}`' in sql
    assert 'GENERATED ALWAYS AS (`id`) VIRTUAL' in sql
    assert 'MODIFY COLUMN `student_id` VARCHAR(20) NOT NULL' in sql
    assert 'CREATE TABLE IF NOT EXISTS `student_groups`' in sql
    assert 'UNIQUE KEY `uq_student_groups_school_name` (`school_id`, `name`)' in sql


def test_student_allocation_key_collation_is_aligned_to_canonical_admission_number():
    migration_files = migrate_db._get_migration_files()
    migration = 'migrations/065_align_student_allocation_key_collation.sql'

    assert migration in migration_files
    assert migration_files.index(
        'migrations/064_repair_student_admission_schema.sql'
    ) < migration_files.index(migration)

    with open(migration, encoding='utf-8') as migration_file:
        sql = migration_file.read()

    assert 'allocation_column.collation_name <> student_column.collation_name' in sql
    assert 'allocation_column.character_set_name <> student_column.character_set_name' in sql
    assert 'student_column.character_set_name' in sql
    assert 'student_column.collation_name' in sql


def test_parent_admission_number_collation_is_aligned_to_student_key():
    migration_files = migrate_db._get_migration_files()
    migration = 'migrations/066_align_parent_admission_number_collation.sql'

    assert migration in migration_files
    assert migration_files.index(
        'migrations/065_align_student_allocation_key_collation.sql'
    ) < migration_files.index(migration)

    with open(migration, encoding='utf-8') as migration_file:
        sql = migration_file.read()

    assert 'parent_column.collation_name <> student_column.collation_name' in sql
    assert 'parent_column.character_set_name <> student_column.character_set_name' in sql
    assert 'student_column.character_set_name' in sql
    assert 'student_column.collation_name' in sql


def test_legacy_school_scoping_migration_preserves_admission_numbers():
    migration_path = 'migrations/005_add_school_id_to_studentinfo.sql'
    assert migration_path in migrate_db._get_migration_files()

    with open(migration_path, encoding='utf-8') as migration_file:
        sql = migration_file.read().lower()

    assert 'add column `school_id`' in sql
    assert 'update `studentinfo`' not in sql
    assert 'admno' not in sql


def test_student_subject_enrollments_are_created_with_tenant_scope():
    migration_files = migrate_db._get_migration_files()
    migration = 'migrations/067_create_student_subject_enrollments.sql'

    assert migration in migration_files
    assert migration_files.index(
        'migrations/066_align_parent_admission_number_collation.sql'
    ) < migration_files.index(migration)

    with open(migration, encoding='utf-8') as migration_file:
        sql = migration_file.read()

    assert 'CREATE TABLE IF NOT EXISTS `student_subjects`' in sql
    assert '`class_allocation_id` INT NOT NULL' in sql
    assert '`subject_id` INT NOT NULL' in sql
    assert '`enrollment_date` DATE NULL' in sql
    assert '`school_id` INT NOT NULL DEFAULT 1' in sql
    assert 'UNIQUE KEY `unique_student_subject` (`class_allocation_id`, `subject_id`)' in sql
    assert 'SET enrollments.school_id = allocations.school_id' in sql


def test_subject_name_migration_preserves_legacy_subject_names():
    migration_files = migrate_db._get_migration_files()
    migration = 'migrations/068_normalize_subject_display_name.sql'

    assert migration in migration_files
    assert migration_files.index(
        'migrations/067_create_student_subject_enrollments.sql'
    ) < migration_files.index(migration)

    with open(migration, encoding='utf-8') as migration_file:
        sql = migration_file.read()

    assert 'ADD COLUMN IF NOT EXISTS `subjectName` VARCHAR(100) NULL' in sql
    assert "column_name = 'subjName'" in sql
    assert '`subjectName` = `subjName`' in sql


def test_fee_votehead_group_columns_repair_follows_current_migration_chain():
    migration_files = migrate_db._get_migration_files()
    migration = 'migrations/075_repair_fee_votehead_group_columns.sql'

    assert migration in migration_files
    assert migration_files.index(
        'migrations/074_align_class_allocation_student_id_with_canonical_admission_key.sql'
    ) < migration_files.index(migration)

    with open(migration, encoding='utf-8') as migration_file:
        sql = migration_file.read()

    assert 'ADD COLUMN IF NOT EXISTS `priority` INT NOT NULL DEFAULT 99' in sql
    assert 'ADD COLUMN IF NOT EXISTS `is_mandatory` TINYINT(1) NOT NULL DEFAULT 1' in sql
    assert 'ADD COLUMN IF NOT EXISTS `applicable_student_group_id` INT NULL DEFAULT NULL' in sql


def test_finance_payment_vouchers_migration_follows_fee_votehead_repair():
    migration_files = migrate_db._get_migration_files()
    migration = 'migrations/076_create_finance_payment_vouchers.sql'

    assert migration in migration_files
    assert migration_files.index(
        'migrations/075_repair_fee_votehead_group_columns.sql'
    ) < migration_files.index(migration)

    with open(migration, encoding='utf-8') as migration_file:
        sql = migration_file.read()

    assert 'CREATE TABLE IF NOT EXISTS `finance_payment_vouchers`' in sql
    for column in (
        '`school_id`',
        '`voucher_no`',
        '`gross_amount`',
        '`vat_amount`',
        '`withholding_tax`',
        '`account_id`',
        '`supplier_id`',
        '`po_id`',
        '`verified_by`',
        '`authorized_by`',
    ):
        assert column in sql
    assert "'PENDING_VERIFICATION'" in sql
    assert "'PENDING_PAYMENT'" in sql


def test_exam_import_repair_skips_only_duplicate_create_after_original_applied():
    class ExistingExamImportBatchCursor:
        def __init__(self, *, prior_applied=True, table_exists=True):
            self.prior_applied = prior_applied
            self.table_exists = table_exists
            self.executed = []
            self.row = None

        def execute(self, statement, params=None):
            self.executed.append((statement, params))
            normalized = ' '.join(statement.lower().split())
            if 'select migrations.migration_name, checksums.checksum' in normalized:
                self.row = (
                    {
                        'migration_name': 'migrations/051_exam_import_batches.sql',
                        'checksum': 'recorded-checksum',
                    }
                    if self.prior_applied else None
                )
            elif 'from information_schema.tables' in normalized:
                self.row = {'exists': 1} if self.table_exists else None

        def fetchone(self):
            return self.row

    migration_051 = open(
        'migrations/051_exam_import_batches.sql',
        encoding='utf-8',
    ).read()
    migration_054 = open(
        'migrations/054_repair_exam_import_batches.sql',
        encoding='utf-8',
    ).read()
    assert migration_051 == migration_054

    create_statement = migrate_db._split_sql_statements(migration_054)[0]
    cursor = ExistingExamImportBatchCursor()
    assert migrate_db._migration_statement_is_handled(
        cursor,
        'migrations/054_repair_exam_import_batches.sql',
        create_statement,
    )
    assert len(cursor.executed) == 2
    assert 'information_schema.tables' in cursor.executed[1][0]

    cursor_without_prior = ExistingExamImportBatchCursor(prior_applied=False)
    assert not migrate_db._migration_statement_is_handled(
        cursor_without_prior,
        'migrations/054_repair_exam_import_batches.sql',
        create_statement,
    )
    assert len(cursor_without_prior.executed) == 1

    cursor_without_table = ExistingExamImportBatchCursor(table_exists=False)
    assert not migrate_db._migration_statement_is_handled(
        cursor_without_table,
        'migrations/054_repair_exam_import_batches.sql',
        create_statement,
    )


def test_exam_classes_resume_drops_legacy_unique_index():
    cursor = ExamClassesRecoveryCursor({
        'unique_exam_class': (0, ('exam_id', 'class_id')),
        'primary': (0, ('id',)),
    })

    handled = migrate_db._execute_resumable_exam_classes_statement(
        cursor,
        'ALTER TABLE `exam_classes` DROP INDEX `unique_exam_class`',
    )

    assert handled is True
    assert 'unique_exam_class' not in cursor.indexes


@pytest.mark.parametrize(
    'statement',
    [
        'ALTER TABLE `exam_classes` ADD COLUMN `school_id` INT NULL AFTER `class_id`',
        'ALTER TABLE `exam_classes` ADD KEY `idx_exam_classes_school_id` (`school_id`)',
        'ALTER TABLE `exam_classes` ADD KEY `idx_exam_classes_exam_id` (`exam_id`)',
        (
            'ALTER TABLE `exam_classes` ADD CONSTRAINT `fk_exam_classes_school_scope` '
            'FOREIGN KEY (`school_id`) REFERENCES `schools` (`id`)'
        ),
        (
            'ALTER TABLE `exam_classes` ADD UNIQUE KEY '
            '`uq_exam_classes_school_exam_class` (`school_id`, `exam_id`, `class_id`)'
        ),
    ],
)
def test_exam_classes_resume_verifies_existing_scope_objects(statement):
    cursor = ExamClassesResumeCursor()

    assert migrate_db._execute_resumable_exam_classes_statement(cursor, statement)
    assert not any(sql == statement for sql, _ in cursor.executed)


def test_exam_classes_resume_rejects_incompatible_school_id_type():
    cursor = ExamClassesResumeCursor()
    cursor.column = {'data_type': 'varchar'}

    with pytest.raises(migrate_db.MigrationError, match='incompatible type'):
        migrate_db._execute_resumable_exam_classes_statement(
            cursor,
            'ALTER TABLE `exam_classes` ADD COLUMN `school_id` INT NULL AFTER `class_id`',
        )


def test_exam_classes_resume_skips_missing_legacy_index_when_scoped_index_exists():
    cursor = ExamClassesRecoveryCursor({
        'uq_exam_classes_school_exam_class': (
            0,
            ('school_id', 'exam_id', 'class_id'),
        ),
    })

    handled = migrate_db._execute_resumable_exam_classes_statement(
        cursor,
        'ALTER TABLE `exam_classes` DROP INDEX `unique_exam_class`',
    )

    assert handled is True
    assert not any(
        statement.startswith('ALTER TABLE')
        for statement, _ in cursor.executed
    )


def test_exam_classes_resume_rejects_unexpected_unique_index():
    cursor = ExamClassesRecoveryCursor({
        'unique_exam_class': (0, ('class_id', 'exam_id')),
    })

    with pytest.raises(migrate_db.MigrationError, match='unexpected columns'):
        migrate_db._execute_resumable_exam_classes_statement(
            cursor,
            'ALTER TABLE `exam_classes` DROP INDEX `unique_exam_class`',
        )


def test_schema_item_reference_adds_missing_foreign_key_when_column_exists():
    cursor = UniformPriceSchemaCursor(price_item_type='int')

    migrate_db._ensure_uniform_prices_item_reference(cursor)

    statements = [statement.lower() for statement, _ in cursor.executed]
    assert not any('add column item_id' in statement for statement in statements)
    assert any(
        'add constraint fk_uniform_prices_item_stock' in statement
        for statement in statements
    )


def test_schema_item_reference_skips_existing_matching_foreign_key():
    cursor = UniformPriceSchemaCursor(
        price_item_type='int',
        foreign_key=('item_stock', 'item_id'),
    )

    migrate_db._ensure_uniform_prices_item_reference(cursor)

    assert not any(
        'alter table uniform_prices' in statement.lower()
        for statement, _ in cursor.executed
    )


def test_schema_item_reference_adds_column_and_foreign_key_when_missing():
    cursor = UniformPriceSchemaCursor(price_item_type=None)

    migrate_db._ensure_uniform_prices_item_reference(cursor)

    statements = [statement.lower() for statement, _ in cursor.executed]
    assert 'alter table uniform_prices add column item_id int' in statements
    assert any(
        'add constraint fk_uniform_prices_item_stock' in statement
        for statement in statements
    )


def test_schema_item_reference_rejects_unexpected_existing_foreign_key():
    cursor = UniformPriceSchemaCursor(
        price_item_type='int',
        foreign_key=('other_table', 'id'),
    )

    with pytest.raises(migrate_db.MigrationError, match='unexpected foreign key'):
        migrate_db._ensure_uniform_prices_item_reference(cursor)


def test_migration_connection_does_not_force_tls_without_configured_ca(monkeypatch):
    captured = {}
    monkeypatch.delenv('DB_SSL_CA', raising=False)
    monkeypatch.setattr(migrate_db.config, 'DB_SSL_CA', None, raising=False)
    monkeypatch.setattr(
        migrate_db, '_migration_target_config',
        lambda: {'host': '127.0.0.1', 'port': 3306, 'database': 'schoolmngt_test',
                 'server_id': 1, 'server_hostname': 'localhost'},
    )
    monkeypatch.setattr(migrate_db, '_verify_connected_migration_target', lambda *_args: None)
    monkeypatch.setattr(
        migrate_db.pymysql,
        'connect',
        lambda **kwargs: captured.update(kwargs) or object(),
    )

    migrate_db._get_database_connection()

    assert captured['ssl'] is None


def test_migration_connection_uses_configured_ca(monkeypatch):
    captured = {}
    monkeypatch.setenv('DB_SSL_CA', 'C:/certificates/render-ca.pem')
    monkeypatch.setattr(
        migrate_db, '_migration_target_config',
        lambda: {'host': '127.0.0.1', 'port': 3306, 'database': 'schoolmngt_test',
                 'server_id': 1, 'server_hostname': 'localhost'},
    )
    monkeypatch.setattr(migrate_db, '_verify_connected_migration_target', lambda *_args: None)
    monkeypatch.setattr(
        migrate_db.os.path,
        'isfile',
        lambda path: path == 'C:/certificates/render-ca.pem',
    )
    monkeypatch.setattr(
        migrate_db.pymysql,
        'connect',
        lambda **kwargs: captured.update(kwargs) or object(),
    )

    migrate_db._get_database_connection()

    assert captured['ssl'] == {
        'ca': 'C:/certificates/render-ca.pem',
        'check_hostname': False,
    }


def test_migration_connection_rejects_missing_configured_ca(monkeypatch):
    monkeypatch.setenv('DB_SSL_CA', 'C:/certificates/missing-ca.pem')
    monkeypatch.setattr(
        migrate_db, '_migration_target_config',
        lambda: {'host': '127.0.0.1', 'port': 3306, 'database': 'schoolmngt_test',
                 'server_id': 1, 'server_hostname': 'localhost'},
    )
    monkeypatch.setattr(migrate_db.os.path, 'isfile', lambda _path: False)

    with pytest.raises(migrate_db.MigrationError, match='DB_SSL_CA'):
        migrate_db._get_database_connection()


def test_migration_runner_fails_closed_on_unexpected_statement_error(monkeypatch):
    connection = _configure_migration(monkeypatch, failing_statements={'BROKEN SQL'})

    with pytest.raises(migrate_db.MigrationError, match='failed at statement'):
        migrate_db.migrate_db()

    assert ('BROKEN SQL', None) in connection.cursor_obj.executed
    assert 'migrations/999_broken.sql' not in connection.cursor_obj.applied_migrations
    assert any('RELEASE_LOCK' in statement for statement, _params in connection.cursor_obj.executed)
    assert connection.closed is True


def test_migration_runner_diagnostic_mode_still_exits_failed(monkeypatch):
    connection = _configure_migration(monkeypatch, failing_statements={'BROKEN SQL'})

    with pytest.raises(migrate_db.MigrationError, match='--continue-on-error is disabled'):
        migrate_db.migrate_db(continue_on_error=True)

    assert ('BROKEN SQL', None) not in connection.cursor_obj.executed
    assert 'migrations/999_broken.sql' not in connection.cursor_obj.applied_migrations
    assert connection.closed is False


def test_migration_runner_records_successful_migration(monkeypatch):
    connection = _configure_migration(monkeypatch)

    migrate_db.migrate_db()

    assert ('BROKEN SQL', None) in connection.cursor_obj.executed
    assert connection.cursor_obj.applied_migrations == {'migrations/999_broken.sql'}


def test_migration_runner_skips_previously_applied_migration(monkeypatch):
    connection = _configure_migration(
        monkeypatch,
        applied_migrations={'migrations/999_broken.sql'},
        checksums={
            'migrations/999_broken.sql': migrate_db._calculate_checksum('BROKEN SQL;'),
        },
    )

    migrate_db.migrate_db()

    assert ('BROKEN SQL', None) not in connection.cursor_obj.executed
    assert connection.cursor_obj.applied_migrations == {'migrations/999_broken.sql'}


def test_migration_runner_records_and_skips_successful_schema(monkeypatch):
    connection = _configure_migration(monkeypatch, schema_exists=True)

    migrate_db.migrate_db()

    assert connection.cursor_obj.applied_migrations == {
        'schema.sql',
        'migrations/999_broken.sql',
    }

    executed_count = len(connection.cursor_obj.executed)
    migrate_db.migrate_db()

    assert len(connection.cursor_obj.executed) == executed_count + 8


def test_migration_runner_refuses_untracked_existing_database(monkeypatch):
    connection = _configure_migration(
        monkeypatch,
        schema_exists=True,
        database_has_tables=True,
    )

    with pytest.raises(migrate_db.MigrationError, match='no verified migration history'):
        migrate_db.migrate_db()

    assert not connection.cursor_obj.applied_migrations
    assert not connection.cursor_obj.journal_tables
    assert not any(
        statement.startswith('CREATE TABLE IF NOT EXISTS schema_migrations')
        for statement, _ in connection.cursor_obj.executed
    )
    assert not any(
        statement == 'BROKEN SQL'
        for statement, _ in connection.cursor_obj.executed
    )


def test_migration_runner_does_not_complete_partial_journal_automatically(monkeypatch):
    connection = _configure_migration(
        monkeypatch,
        database_has_tables=True,
    )
    connection.cursor_obj.journal_tables = {'schema_migrations'}

    with pytest.raises(migrate_db.MigrationError, match='Migration journal is incomplete'):
        migrate_db.migrate_db()

    assert connection.cursor_obj.journal_tables == {'schema_migrations'}
    assert not any(
        statement.startswith('CREATE TABLE IF NOT EXISTS schema_migration_checksums')
        for statement, _ in connection.cursor_obj.executed
    )


def test_inspection_is_read_only_and_reports_database_identity(monkeypatch):
    connection = _configure_migration(monkeypatch, schema_exists=True)

    report = migrate_db.inspect_database_schema()

    assert report['database'] == {
        'name': 'schoolmngt_test',
        'server_hostname': 'localhost',
        'server_port': 3306,
        'server_id': 1,
        'server_version': '10.11.0-MariaDB',
    }
    assert report['migration_history'][0]['state'] == 'PENDING'
    assert report['adoption_assessment']['status'] == 'REQUIRES_STRUCTURAL_COMPARISON'
    assert not any(
        statement.lower().startswith('create table')
        for statement, _ in connection.cursor_obj.executed
    )
    assert connection.closed is True


def test_schema_snapshot_comparison_reports_missing_and_unexpected_objects():
    reference = {
        'database': {'name': 'fresh_test'},
        'tables': [('students', 'BASE TABLE', 'InnoDB', 'utf8mb4_unicode_ci', '')],
        'columns': [('students', 'id', 1, 'int', 'int(11)', None, None, 'NO', None, 'auto_increment', '', '')],
        'indexes': [('students', 'PRIMARY', 0, 1, 'id', None, 'A', 'BTREE', '')],
        'foreign_keys': [],
    }
    candidate = {
        'database': {'name': 'upgrade_test'},
        'tables': [('students', 'BASE TABLE', 'InnoDB', 'utf8mb4_unicode_ci', '')],
        'columns': [],
        'indexes': [('students', 'legacy_idx', 1, 1, 'name', None, 'A', 'BTREE', 'YES')],
        'foreign_keys': [],
    }

    comparison = migrate_db.compare_schema_snapshots(reference, candidate)

    assert comparison['matches'] is False
    assert len(comparison['differences']['columns']['missing_from_candidate']) == 1
    assert len(comparison['differences']['indexes']['missing_from_candidate']) == 1
    assert len(comparison['differences']['indexes']['unexpected_in_candidate']) == 1


def test_local_migration_target_requires_explicit_opt_in_and_identity(monkeypatch):
    for name in (
        'ALLOW_LOCAL_MIGRATIONS', 'APP_ENV', 'LOCAL_DB_HOST', 'LOCAL_DB_PORT',
        'LOCAL_DB_NAME', 'LOCAL_DB_USER', 'LOCAL_DB_SERVER_ID',
        'LOCAL_DB_SERVER_HOSTNAME',
    ):
        monkeypatch.delenv(name, raising=False)
    with pytest.raises(migrate_db.MigrationError, match='ALLOW_LOCAL_MIGRATIONS'):
        migrate_db._migration_target_config()


def test_local_migration_target_rejects_production_before_connect(monkeypatch):
    monkeypatch.setenv('RENDER', 'true')
    monkeypatch.setattr(
        migrate_db.pymysql, 'connect',
        lambda **_kwargs: pytest.fail('production rejection must happen before connect'),
    )
    with pytest.raises(migrate_db.MigrationError, match='hosted environments'):
        migrate_db._get_database_connection()


def test_production_migration_target_requires_explicit_opt_in(monkeypatch):
    monkeypatch.setenv('RENDER', 'true')
    monkeypatch.delenv('ALLOW_PRODUCTION_MIGRATIONS', raising=False)

    with pytest.raises(migrate_db.MigrationError, match='hosted environments'):
        migrate_db._migration_target_config()


def test_production_migration_target_requires_remote_database_and_logs_opt_in(monkeypatch, capsys):
    values = {
        'RENDER': 'true',
        'ALLOW_PRODUCTION_MIGRATIONS': 'true',
        'DB_HOST': 'db.production.example',
        'DB_PORT': '3306',
        'DB_NAME': 'schoolmngt_production',
        'DB_USER': 'migration_operator',
        'DB_PASSWORD': 'sensitive-test-value',
    }
    for name, value in values.items():
        monkeypatch.setenv(name, value)

    target = migrate_db._migration_target_config()

    assert target == {
        'host': 'db.production.example', 'port': 3306,
        'database': 'schoolmngt_production', 'mode': 'production',
    }
    logged = capsys.readouterr().err
    assert 'PRODUCTION MIGRATION MODE ENABLED' in logged
    assert 'sensitive-test-value' not in logged


def test_production_migration_target_rejects_loopback_even_with_opt_in(monkeypatch):
    values = {
        'RENDER': 'true',
        'ALLOW_PRODUCTION_MIGRATIONS': 'true',
        'DB_HOST': '127.0.0.1',
        'DB_PORT': '3306',
        'DB_NAME': 'schoolmngt_production',
        'DB_USER': 'migration_operator',
        'DB_PASSWORD': 'sensitive-test-value',
    }
    for name, value in values.items():
        monkeypatch.setenv(name, value)

    with pytest.raises(migrate_db.MigrationError, match='remote DB_HOST'):
        migrate_db._migration_target_config()


def test_local_migration_target_requires_loopback_and_test_suffix(monkeypatch):
    values = {
        'ALLOW_LOCAL_MIGRATIONS': 'true', 'APP_ENV': 'development',
        'DB_HOST': '10.0.0.1', 'DB_PORT': '3306', 'DB_NAME': 'schoolmngt_test',
        'DB_USER': 'test_user', 'LOCAL_DB_HOST': '10.0.0.1',
        'LOCAL_DB_PORT': '3306', 'LOCAL_DB_NAME': 'schoolmngt_test',
        'LOCAL_DB_USER': 'test_user', 'LOCAL_DB_SERVER_ID': '1',
        'LOCAL_DB_SERVER_HOSTNAME': 'mariadb-local',
    }
    for name, value in values.items():
        monkeypatch.setenv(name, value)
    with pytest.raises(migrate_db.MigrationError, match='approved local target'):
        migrate_db._migration_target_config()


class VerifiedLocalSocket:
    def getpeername(self):
        return ('127.0.0.1', 3306)


class VerifiedLocalConnection:
    _sock = VerifiedLocalSocket()

    def __init__(self, server_id=1):
        self.server_id = server_id
        self.closed = False

    def cursor(self):
        return self

    def execute(self, _sql):
        pass

    def fetchone(self):
        return ('schoolmngt_test', 'localhost', 3306, self.server_id, '10.11.8-MariaDB')

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def close(self):
        self.closed = True


def test_connected_migration_target_checks_actual_peer_and_server_identity():
    target = {
        'host': '127.0.0.1', 'port': 3306, 'database': 'schoolmngt_test',
        'server_id': 1, 'server_hostname': 'localhost',
    }
    migrate_db._verify_connected_migration_target(VerifiedLocalConnection(), target)

    wrong_server = VerifiedLocalConnection(server_id=2)
    with pytest.raises(migrate_db.MigrationError, match='does not match'):
        migrate_db._verify_connected_migration_target(wrong_server, target)
    assert wrong_server.closed is True


class VerifiedProductionSocket:
    def getpeername(self):
        return ('203.0.113.10', 3306)


class VerifiedProductionConnection(VerifiedLocalConnection):
    _sock = VerifiedProductionSocket()

    def fetchone(self):
        return ('schoolmngt_production', 'mariadb-prod', 3306, 4, '10.11.8-MariaDB')


def test_connected_production_target_checks_resolved_peer_and_database(monkeypatch):
    monkeypatch.setattr(
        migrate_db.socket, 'getaddrinfo',
        lambda *_args, **_kwargs: [(None, None, None, None, ('203.0.113.10', 3306))],
    )
    target = {
        'host': 'db.production.example', 'port': 3306,
        'database': 'schoolmngt_production', 'mode': 'production',
    }

    migrate_db._verify_connected_migration_target(VerifiedProductionConnection(), target)


def test_connected_production_target_rejects_unexpected_peer(monkeypatch):
    monkeypatch.setattr(
        migrate_db.socket, 'getaddrinfo',
        lambda *_args, **_kwargs: [(None, None, None, None, ('203.0.113.11', 3306))],
    )
    connection = VerifiedProductionConnection()
    target = {
        'host': 'db.production.example', 'port': 3306,
        'database': 'schoolmngt_production', 'mode': 'production',
    }

    with pytest.raises(migrate_db.MigrationError, match='explicitly approved production target'):
        migrate_db._verify_connected_migration_target(connection, target)
    assert connection.closed is True


def test_migration_runner_executes_schema_for_empty_database(monkeypatch):
    connection = _configure_migration(monkeypatch, schema_exists=True)

    migrate_db.migrate_db()

    assert [
        statement for statement, _ in connection.cursor_obj.executed
        if statement == 'BROKEN SQL'
    ] == ['BROKEN SQL', 'BROKEN SQL']
    assert connection.cursor_obj.checksums['schema.sql'] == (
        migrate_db._calculate_checksum('BROKEN SQL;')
    )


def test_baseline_existing_refuses_unverified_automatic_adoption():
    with pytest.raises(migrate_db.MigrationError, match='table count alone cannot prove'):
        migrate_db.baseline_existing()


def test_baseline_cli_is_disabled(monkeypatch):
    monkeypatch.setattr(
        'builtins.input',
        lambda *_args, **_kwargs: pytest.fail('disabled baseline must not prompt'),
    )
    with pytest.raises(migrate_db.MigrationError, match='table count alone cannot prove'):
        migrate_db.main(['--baseline-existing'])


def test_checksum_backfill_cli_is_disabled():
    with pytest.raises(migrate_db.MigrationError, match='Automatic checksum backfill is disabled'):
        migrate_db.main(['--backfill-checksums'])


def test_migration_status_lists_applied_and_pending_files(monkeypatch):
    connection = _configure_migration(
        monkeypatch,
        applied_migrations={'schema.sql'},
        checksums={'schema.sql': migrate_db._calculate_checksum('BROKEN SQL;')},
        schema_exists=True,
    )

    status = migrate_db.get_migration_status()

    assert status == [
        {'migration_name': 'schema.sql', 'state': 'APPLIED'},
        {'migration_name': 'migrations/999_broken.sql', 'state': 'PENDING'},
    ]
    assert ('BROKEN SQL', None) not in connection.cursor_obj.executed
    assert connection.closed is True


def test_migration_runner_rejects_changed_applied_migration(monkeypatch):
    connection = _configure_migration(
        monkeypatch,
        applied_migrations={'migrations/999_broken.sql'},
        checksums={'migrations/999_broken.sql': '0' * 64},
    )

    with pytest.raises(migrate_db.MigrationError, match='checksum differs'):
        migrate_db.migrate_db()

    assert ('BROKEN SQL', None) not in connection.cursor_obj.executed


def test_migration_status_marks_legacy_entry_as_unverified(monkeypatch):
    _configure_migration(
        monkeypatch,
        applied_migrations={'migrations/999_broken.sql'},
    )

    status = migrate_db.get_migration_status()

    assert status == [
        {'migration_name': 'migrations/999_broken.sql', 'state': 'UNVERIFIED'},
    ]


def test_migration_status_normalizes_windows_journal_paths(monkeypatch):
    connection = _configure_migration(
        monkeypatch,
        applied_migrations={'migrations\\999_broken.sql'},
        checksums={
            'migrations\\999_broken.sql': migrate_db._calculate_checksum('BROKEN SQL;'),
        },
    )

    status = migrate_db.get_migration_status()

    assert status == [
        {'migration_name': 'migrations/999_broken.sql', 'state': 'APPLIED'},
    ]


def test_grading_scales_migration_resumes_after_partial_mariadb_ddl():
    cursor = GradingScalesRecoveryCursor()
    statements = [
        'ALTER TABLE `grading_scales` ADD COLUMN `school_id` INT NULL AFTER `is_default`;',
        'ALTER TABLE `grading_scales` ADD KEY `idx_grading_scales_school_id` (`school_id`);',
        (
            'ALTER TABLE `grading_scales` ADD CONSTRAINT `fk_grading_scales_school_id` '
            'FOREIGN KEY (`school_id`) REFERENCES `schools` (`id`);'
        ),
        'ALTER TABLE `grading_scales` DROP INDEX `name`;',
        (
            'ALTER TABLE `grading_scales` ADD UNIQUE KEY '
            '`uq_grading_scales_school_name` (`school_id`, `name`);'
        ),
    ]

    for statement in statements:
        assert migrate_db._execute_resumable_grading_scales_statement(cursor, statement)

    executed_ddl = [
        statement for statement, _params in cursor.executed
        if statement.lower().startswith('alter table')
    ]
    assert executed_ddl == [
        'ALTER TABLE `grading_scales` DROP INDEX `uq_grading_scales_name`',
        statements[-1],
    ]
    assert cursor.indexes['uq_grading_scales_school_name'] == (0, ('school_id', 'name'))


def test_grading_scales_migration_does_not_hide_conflicting_foreign_key_name():
    cursor = GradingScalesRecoveryCursor()
    cursor.foreign_keys = [
        {
            'table_name': 'another_table',
            'column_name': 'school_id',
            'referenced_table_name': 'schools',
            'referenced_column_name': 'id',
            'ordinal_position': 1,
            'delete_rule': 'RESTRICT',
            'update_rule': 'RESTRICT',
        }
    ]

    with pytest.raises(migrate_db.MigrationError, match='does not match'):
        migrate_db._execute_resumable_grading_scales_statement(
            cursor,
            (
                'ALTER TABLE `grading_scales` ADD CONSTRAINT `fk_grading_scales_school_id` '
                'FOREIGN KEY (`school_id`) REFERENCES `schools` (`id`);'
            ),
        )


def test_grading_scales_migration_rejects_different_foreign_key_actions():
    cursor = GradingScalesRecoveryCursor()
    cursor.foreign_keys = [{
        'table_name': 'grading_scales',
        'column_name': 'school_id',
        'referenced_table_name': 'schools',
        'referenced_column_name': 'id',
        'ordinal_position': 1,
        'delete_rule': 'CASCADE',
        'update_rule': 'RESTRICT',
    }]

    with pytest.raises(migrate_db.MigrationError, match='does not match'):
        migrate_db._execute_resumable_grading_scales_statement(
            cursor,
            (
                'ALTER TABLE `grading_scales` ADD CONSTRAINT `fk_grading_scales_school_id` '
                'FOREIGN KEY (`school_id`) REFERENCES `schools` (`id`);'
            ),
        )


def test_migration_checksum_backfill_refuses_unverified_history():
    with pytest.raises(migrate_db.MigrationError, match='cannot prove the integrity'):
        migrate_db.backfill_migration_checksums()


class ExamFeeRecoveryCursor:
    def __init__(self, *, columns=None, indexes=None, foreign_keys=None):
        self.columns = columns or {}
        self.indexes = indexes or {}
        self.foreign_keys = foreign_keys or {}
        self.executed = []
        self._row = None
        self._rows = []

    def execute(self, statement, params=None):
        self.executed.append((statement, params))
        normalized = ' '.join(statement.lower().split())
        if 'from information_schema.columns' in normalized:
            table_name, column_name = params
            definition = self.columns.get((table_name, column_name))
            self._row = (
                {
                    'data_type': definition[0],
                    'is_nullable': definition[1],
                    'column_default': definition[2],
                }
                if definition else None
            )
        elif 'from information_schema.statistics' in normalized:
            table_name = normalized.split("table_name = '", 1)[1].split("'", 1)[0]
            self._rows = [
                {
                    'index_name': name,
                    'non_unique': definition[0],
                    'columns_in_index': ','.join(definition[1]),
                }
                for name, definition in self.indexes.get(table_name, {}).items()
            ]
        elif 'from information_schema.key_column_usage as k' in normalized:
            self._rows = self.foreign_keys.get(params[0], [])
        else:
            self._row = None
            self._rows = []

    def fetchone(self):
        return self._row

    def fetchall(self):
        return self._rows


def test_exam_fee_recovery_accepts_existing_partial_tenant_columns_and_indexes():
    cursor = ExamFeeRecoveryCursor(
        columns={
            ('grading_details', 'school_id'): ('int', 'NO', '1'),
            ('exam_series', 'school_id'): ('int', 'NO', '1'),
            ('exam_marks', 'school_id'): ('int', 'YES', None),
        },
        indexes={
            'grading_details': {
                'idx_grading_details_school_id': (1, ('school_id',)),
                'idx_grading_details_school_scale': (1, ('school_id', 'scale_id')),
                'uq_grading_details_school_scale_grade': (
                    0, ('school_id', 'scale_id', 'grade'),
                ),
            },
            'exam_series': {
                'idx_exam_series_school_id': (1, ('school_id',)),
            },
            'exam_marks': {
                'idx_exam_marks_school_id': (1, ('school_id',)),
                'idx_exam_marks_school_exam': (1, ('school_id', 'exam_id')),
            },
        },
        foreign_keys={
            'fk_exam_series_school_id': [{
                'table_name': 'exam_series',
                'column_name': 'school_id',
                'referenced_table_name': 'schools',
                'referenced_column_name': 'id',
                'ordinal_position': 1,
                'delete_rule': 'RESTRICT',
                'update_rule': 'RESTRICT',
            }],
        },
    )
    statements = [
        'ALTER TABLE `grading_details` ADD COLUMN `school_id` INT NULL AFTER `principal_remarks`',
        'ALTER TABLE `grading_details` MODIFY COLUMN `school_id` INT NOT NULL DEFAULT 1',
        'ALTER TABLE `grading_details` ADD KEY `idx_grading_details_school_id` (`school_id`)',
        'ALTER TABLE `grading_details` ADD KEY `idx_grading_details_school_scale` (`school_id`, `scale_id`)',
        'ALTER TABLE `grading_details` ADD UNIQUE KEY `uq_grading_details_school_scale_grade` (`school_id`, `scale_id`, `grade`)',
        'ALTER TABLE `exam_series` ADD CONSTRAINT `fk_exam_series_school_id` FOREIGN KEY (`school_id`) REFERENCES `schools` (`id`)',
        'ALTER TABLE `exam_marks` ADD COLUMN `school_id` INT NULL AFTER `p_remarks`',
        'ALTER TABLE `exam_marks` MODIFY COLUMN `school_id` INT NOT NULL DEFAULT 1',
        'ALTER TABLE `exam_marks` ADD KEY `idx_exam_marks_school_id` (`school_id`)',
    ]

    assert all(
        migrate_db._execute_resumable_exam_fee_statement(cursor, statement)
        for statement in statements
    )
    executed_ddl = [
        statement for statement, _params in cursor.executed
        if statement.lower().startswith('alter table')
    ]
    assert executed_ddl == [
        'ALTER TABLE `exam_marks` MODIFY COLUMN `school_id` INT NOT NULL DEFAULT 1',
    ]


@pytest.mark.parametrize(
    'statement',
    [
        (
            'UPDATE `exam_marks` em '
            'JOIN `studentinfo` si ON em.`student_id` = si.`AdmNo` '
            'SET em.`school_id` = si.`school_id` WHERE em.`school_id` IS NULL'
        ),
        (
            'UPDATE `fee_adjustments` fa '
            'JOIN `studentinfo` si ON fa.`admno` = si.`AdmNo` '
            'SET fa.`school_id` = si.`school_id` WHERE fa.`school_id` IS NULL'
        ),
    ],
)
def test_exam_fee_backfill_uses_explicit_common_collation(statement):
    cursor = ExamFeeRecoveryCursor()

    assert migrate_db._execute_resumable_exam_fee_statement(cursor, statement)

    executed = [sql for sql, _params in cursor.executed]
    assert len(executed) == 1
    assert 'CONVERT(' in executed[0]
    assert executed[0].count('COLLATE utf8mb4_unicode_ci') == 2
    assert 'ON em.`student_id` = si.`AdmNo`' not in executed[0]
    assert 'ON fa.`admno` = si.`AdmNo`' not in executed[0]


def test_fee_ledger_backfill_uses_explicit_common_collation():
    cursor = ExamFeeRecoveryCursor()
    statement = (
        'UPDATE `fee_ledger` fl '
        'JOIN `studentinfo` si ON fl.`admno` = si.`AdmNo` '
        'SET fl.`school_id` = si.`school_id` '
        'WHERE fl.`school_id` IS NULL OR fl.`school_id` = 1'
    )

    assert migrate_db._migration_statement_is_handled(
        cursor,
        'migrations/031_harden_fee_payment_tenancy.sql',
        statement,
    )

    executed = [sql for sql, _params in cursor.executed]
    assert len(executed) == 1
    assert (
        'CONVERT(fl.`admno` USING utf8mb4) COLLATE utf8mb4_unicode_ci'
        in executed[0]
    )
    assert (
        'CONVERT(si.`AdmNo` USING utf8mb4) COLLATE utf8mb4_unicode_ci'
        in executed[0]
    )
    assert 'WHERE fl.`school_id` IS NULL OR fl.`school_id` = 1' in executed[0]


def test_exam_fee_recovery_adds_missing_fee_adjustment_tenant_column_and_fk():
    cursor = ExamFeeRecoveryCursor()
    add_column = (
        'ALTER TABLE `fee_adjustments` ADD COLUMN `school_id` INT NULL AFTER `approved_by`'
    )
    add_fk = (
        'ALTER TABLE `fee_adjustments` ADD CONSTRAINT `fk_fee_adjustments_school_id` '
        'FOREIGN KEY (`school_id`) REFERENCES `schools` (`id`)'
    )

    assert migrate_db._execute_resumable_exam_fee_statement(cursor, add_column)
    assert migrate_db._execute_resumable_exam_fee_statement(cursor, add_fk)
    assert [statement for statement, _params in cursor.executed if statement.startswith('ALTER')] == [
        add_column,
        add_fk,
    ]


def test_exam_fee_recovery_recognizes_already_scoped_fee_structure_index():
    expected_index = (
        0,
        (
            'school_id',
            'academic_year_id',
            'term_id',
            'class_group_code',
            'student_category',
            'class_id',
        ),
    )
    cursor = ExamFeeRecoveryCursor(
        indexes={'fee_structures': {'unique_structure_scope': expected_index}},
    )
    statements = [
        'ALTER TABLE `fee_structures` DROP INDEX `unique_structure_scope`',
        (
            'ALTER TABLE `fee_structures` ADD UNIQUE KEY `unique_structure_scope` '
            '(`school_id`, `academic_year_id`, `term_id`, `class_group_code`, '
            '`student_category`, `class_id`)'
        ),
    ]

    assert all(
        migrate_db._execute_resumable_exam_fee_statement(cursor, statement)
        for statement in statements
    )
    assert not any(
        statement.startswith('ALTER TABLE')
        for statement, _params in cursor.executed
    )


def test_exam_fee_recovery_rejects_incompatible_existing_index():
    cursor = ExamFeeRecoveryCursor(
        indexes={
            'exam_marks': {
                'idx_exam_marks_school_id': (0, ('exam_id',)),
            },
        },
    )

    with pytest.raises(migrate_db.MigrationError, match='incompatible'):
        migrate_db._execute_resumable_exam_fee_statement(
            cursor,
            'ALTER TABLE `exam_marks` ADD KEY `idx_exam_marks_school_id` (`school_id`)',
        )


@pytest.mark.parametrize(
    ('statement', 'table_name', 'first_index', 'second_index', 'second_columns'),
    [
        (
            'ALTER TABLE `grading_details` '
            'ADD KEY `idx_grading_details_school_id` (`school_id`), '
            'ADD KEY `idx_grading_details_school_scale` (`school_id`, `scale_id`)',
            'grading_details',
            'idx_grading_details_school_id',
            'idx_grading_details_school_scale',
            'school_id`, `scale_id',
        ),
        (
            'ALTER TABLE `exam_marks` '
            'ADD KEY `idx_exam_marks_school_id` (`school_id`), '
            'ADD KEY `idx_exam_marks_school_exam` (`school_id`, `exam_id`)',
            'exam_marks',
            'idx_exam_marks_school_id',
            'idx_exam_marks_school_exam',
            'school_id`, `exam_id',
        ),
        (
            'ALTER TABLE `fee_adjustments` '
            'ADD KEY `idx_fee_adjustments_school_id` (`school_id`), '
            'ADD KEY `idx_fee_adjustments_school_admno` (`school_id`, `admno`)',
            'fee_adjustments',
            'idx_fee_adjustments_school_id',
            'idx_fee_adjustments_school_admno',
            'school_id`, `admno',
        ),
    ],
)
def test_exam_fee_recovery_adds_only_missing_index_from_compound_ddl(
    statement, table_name, first_index, second_index, second_columns
):
    cursor = ExamFeeRecoveryCursor(
        indexes={
            table_name: {
                first_index: (1, ('school_id',)),
            },
        },
    )

    assert migrate_db._execute_resumable_exam_fee_statement(cursor, statement)
    alter_statements = [
        sql for sql, _params in cursor.executed
        if sql.startswith('ALTER TABLE')
    ]
    assert len(alter_statements) == 1
    assert second_index in alter_statements[0]
    assert second_columns in alter_statements[0]


def test_multi_tenant_migration_skips_compatible_schema_baseline_objects():
    cursor = ExamFeeRecoveryCursor(
        columns={
            ('buses', 'school_id'): ('int', 'NO', '1'),
            ('buses', 'active'): ('tinyint', 'YES', '1'),
        },
        indexes={
            'buses': {
                'idx_buses_school_id': (1, ('school_id',)),
            },
        },
        foreign_keys={
            'fk_buses_school_id': [{
                'table_name': 'buses',
                'column_name': 'school_id',
                'referenced_table_name': 'schools',
                'referenced_column_name': 'id',
                'ordinal_position': 1,
                'delete_rule': 'RESTRICT',
                'update_rule': 'RESTRICT',
            }],
        },
    )
    statements = [
        'ALTER TABLE `buses` ADD COLUMN `school_id` INT NOT NULL DEFAULT 1 AFTER `current_mileage`',
        'ALTER TABLE `buses` ADD KEY `idx_buses_school_id` (`school_id`)',
        (
            'ALTER TABLE `buses` ADD CONSTRAINT `fk_buses_school_id` '
            'FOREIGN KEY (`school_id`) REFERENCES `schools` (`id`)'
        ),
        'ALTER TABLE `buses` ADD COLUMN `active` TINYINT(1) DEFAULT 1',
    ]

    assert all(
        migrate_db._migration_statement_is_handled(
            cursor, 'migrations/012_multi_tenant_missing_tables.sql', statement
        )
        for statement in statements
    )
    assert cursor.executed
    assert not any(
        statement.lower().startswith('alter table')
        for statement, _params in cursor.executed
    )


def test_multi_tenant_migration_rejects_conflicting_existing_tenant_column():
    cursor = ExamFeeRecoveryCursor(
        columns={('buses', 'school_id'): ('varchar', 'NO', None)},
    )

    with pytest.raises(migrate_db.MigrationError, match='incompatible definition'):
        migrate_db._migration_statement_is_handled(
            cursor,
            'migrations/012_multi_tenant_missing_tables.sql',
            'ALTER TABLE `buses` ADD COLUMN `school_id` INT NOT NULL DEFAULT 1 AFTER `current_mileage`',
        )


def test_multi_tenant_migration_resumes_item_stock_after_legacy_index_was_dropped():
    cursor = ExamFeeRecoveryCursor()

    assert migrate_db._migration_statement_is_handled(
        cursor,
        'migrations/012_multi_tenant_missing_tables.sql',
        'ALTER TABLE `item_stock` DROP INDEX `item_name`',
    )
    assert not any(
        statement.lower().startswith('alter table')
        for statement, _params in cursor.executed
    )


def test_multi_tenant_migration_routes_all_direct_alter_statements_through_recovery():
    cursor = ExamFeeRecoveryCursor(
        indexes={
            'item_stock': {
                'idx_item_stock_name_school': (0, ('item_name', 'school_id')),
            },
        },
    )
    migration_path = 'migrations/012_multi_tenant_missing_tables.sql'
    migration_sql = open(migration_path, encoding='utf-8').read()
    alter_statements = [
        statement for statement in migrate_db._split_sql_statements(migration_sql)
        if statement.lstrip().lower().startswith('alter table')
    ]

    handled = [
        migrate_db._migration_statement_is_handled(
            cursor, migration_path, statement
        )
        for statement in alter_statements
    ]

    assert len(alter_statements) == 33
    assert all(handled)


def test_attendance_migration_student_keys_match_studentinfo_admno():
    migration_sql = open(
        'migrations/015_create_attendance_module.sql',
        encoding='utf-8',
    ).read()
    assert migration_sql.count('`student_id` INT NOT NULL') == 2
    assert migration_sql.count(
        'FOREIGN KEY (`student_id`) REFERENCES `studentinfo` (`AdmNo`)'
    ) == 2

    class MetadataCursor:
        def __init__(self, row):
            self.row = row

        def execute(self, statement):
            assert 'information_schema.columns' in statement

        def fetchone(self):
            return self.row

    statement = next(
        statement for statement in migrate_db._split_sql_statements(migration_sql)
        if 'CREATE TABLE IF NOT EXISTS `student_attendance`' in statement
    )
    for row in (
        ('varchar(20)', 'varchar', 'utf8mb4', 'utf8mb4_general_ci'),
        {
            'column_type': 'int(11)', 'data_type': 'int',
            'character_set_name': None, 'collation_name': None,
        },
    ):
        adapted = migrate_db._adapt_attendance_student_key(
            MetadataCursor(row),
            'migrations/015_create_attendance_module.sql',
            statement,
        )
        if isinstance(row, dict):
            assert '`student_id` INT(11) NOT NULL' in adapted
        else:
            assert (
                '`student_id` VARCHAR(20) CHARACTER SET utf8mb4 '
                'COLLATE utf8mb4_general_ci NOT NULL'
            ) in adapted


def test_procurement_tenancy_adds_ledger_supplier_id_before_indexing_it():
    historical_sql = open(
        'migrations/016_harden_procurement_tenancy.sql',
        encoding='utf-8',
    ).read()
    prerequisite_sql = open(
        'migrations/015z_create_procurement_finance_prerequisites.sql',
        encoding='utf-8',
    ).read()
    add_supplier_index = (
        'ADD KEY IF NOT EXISTS `idx_finance_ledger_entries_school_supplier` '
        '(`school_id`, `supplier_id`)'
    )

    assert '`supplier_id` INT NULL' in prerequisite_sql
    assert add_supplier_index in historical_sql

    class MissingColumnCursor:
        def __init__(self):
            self.executed = []

        def execute(self, statement):
            self.executed.append(statement)

        def fetchone(self):
            return None

    cursor = MissingColumnCursor()
    migrate_db._ensure_finance_ledger_supplier_column(
        cursor,
        'migrations/016_harden_procurement_tenancy.sql',
        f'ALTER TABLE finance_ledger_entries {add_supplier_index}',
    )
    assert cursor.executed[-1] == (
        'ALTER TABLE `finance_ledger_entries` '
        'ADD COLUMN `supplier_id` INT NULL AFTER `account_id`'
    )


def test_votehead_clash_migration_does_not_duplicate_payroll_ledger_foreign_key():
    payroll_migration = open(
        'migrations/025_payroll_phase_b.sql',
        encoding='utf-8',
    ).read()
    repair_migration = open(
        'migrations/026_fix_votehead_table_clash.sql',
        encoding='utf-8',
    ).read()

    assert 'ADD CONSTRAINT fk_ledger_payroll_votehead' in payroll_migration
    statement = next(
        statement for statement in migrate_db._split_sql_statements(repair_migration)
        if 'ADD CONSTRAINT fk_ledger_payroll_votehead' in statement
    )

    class ExistingForeignKeyCursor:
        def __init__(self, rows):
            self.rows = rows

        def execute(self, _statement):
            pass

        def fetchall(self):
            return self.rows

    matching_tuple = ('votehead_id', 'payroll_voteheads', 'id', 'set null', 1)
    matching_dict = {
        'column_name': 'votehead_id',
        'referenced_table_name': 'payroll_voteheads',
        'referenced_column_name': 'id',
        'delete_rule': 'set null',
        'ordinal_position': 1,
    }
    for row in (matching_tuple, matching_dict):
        assert migrate_db._execute_existing_payroll_votehead_fk_statement(
            ExistingForeignKeyCursor([row]), statement
        )
    assert not migrate_db._execute_existing_payroll_votehead_fk_statement(
        ExistingForeignKeyCursor([]), statement
    )


def test_teacher_allocation_history_replaces_legacy_index_and_preflights_rows():
    migration_sql = open(
        'migrations/071_preserve_teacher_allocation_history.sql',
        encoding='utf-8',
    ).read()
    normalized_sql = ''.join(migration_sql.split())
    assert 'teacher_allocations_history_unique_columns' in normalized_sql
    assert 'teacher_id,class_id,subject_id,academic_year_id' in normalized_sql
    assert (
        'ADDUNIQUEKEY`unique_teacher_class_subject`'
        '(`school_id`,`teacher_id`,`class_id`,`subject_id`,`academic_year_id`)'
    ) in normalized_sql

    class AllocationPreflightCursor:
        def __init__(self, duplicate_count=0, null_school_count=0):
            self._result = []
            self.duplicate_count = duplicate_count
            self.null_school_count = null_school_count

        def execute(self, statement):
            normalized = ' '.join(statement.lower().split())
            if 'from information_schema.statistics' in normalized:
                self._result = [
                    ('unique_teacher_class_subject', 0, 1, 'teacher_id'),
                    ('unique_teacher_class_subject', 0, 2, 'class_id'),
                    ('unique_teacher_class_subject', 0, 3, 'subject_id'),
                    ('unique_teacher_class_subject', 0, 4, 'academic_year_id'),
                ]
            elif 'where school_id is null' in normalized:
                self._result = (self.null_school_count,)
            elif 'having count(*) > 1' in normalized:
                self._result = (self.duplicate_count,)
            else:
                raise AssertionError(f'Unexpected preflight query: {statement}')

        def fetchall(self):
            return self._result

        def fetchone(self):
            return self._result

    path = 'migrations/071_preserve_teacher_allocation_history.sql'
    migrate_db._validate_teacher_allocation_history_indexes(
        AllocationPreflightCursor(), path
    )
    with pytest.raises(migrate_db.MigrationError, match='duplicate teacher history'):
        migrate_db._validate_teacher_allocation_history_indexes(
            AllocationPreflightCursor(duplicate_count=1), path
        )
    with pytest.raises(migrate_db.MigrationError, match='without school ownership'):
        migrate_db._validate_teacher_allocation_history_indexes(
            AllocationPreflightCursor(null_school_count=1), path
        )


def test_admission_collation_migrations_noop_when_legacy_key_is_numeric():
    for path in (
        'migrations/065_align_student_allocation_key_collation.sql',
        'migrations/066_align_parent_admission_number_collation.sql',
    ):
        migration_sql = open(path, encoding='utf-8').read().lower()
        assert 'set @sql := coalesce((' in migration_sql
        assert "), 'select 1')" in migration_sql


def test_migration_074_marker_runs_canonical_allocation_key_handler(monkeypatch):
    calls = []
    monkeypatch.setattr(
        'core.allocation_key_migration.apply_canonical_allocation_key_migration',
        lambda cursor: calls.append(cursor),
    )
    cursor = object()

    handled = migrate_db._migration_statement_is_handled(
        cursor,
        'migrations/074_align_class_allocation_student_id_with_canonical_admission_key.sql',
        "SELECT 'migration-074-canonical-allocation-key-v1';",
    )

    assert handled is True
    assert calls == [cursor]
