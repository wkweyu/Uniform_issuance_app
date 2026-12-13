from decimal import Decimal
from pathlib import Path

import pytest

from blueprints.finance.services import FinanceError, FinanceService
from blueprints.fees.services import FeesError, FeesService
from tests.test_exam_fee_isolation import RecordingConnection


def test_create_account_validates_main_and_subaccount_type():
    connection = RecordingConnection(
        responses=[('one', {'id': 8, 'type': 'INCOME', 'parent_id': None})]
    )
    service = FinanceService(connection, school_id=4)

    account_id = service.create_account('4100-1', 'Tuition', 'income', parent_id=8)

    assert account_id == connection.cursor_obj.lastrowid
    assert connection.commit_calls == 1
    assert connection.cursor_obj.executed[-1][1] == ('4100-1', 'Tuition', 'INCOME', 8, 4)


def test_create_account_rejects_parent_from_another_school():
    connection = RecordingConnection(responses=[('one', None)])
    service = FinanceService(connection, school_id=4)

    with pytest.raises(FinanceError, match='does not belong'):
        service.create_account('4100-1', 'Tuition', 'INCOME', parent_id=8)

    assert connection.cursor_obj.executed[-1][1] == (8, 4)
    assert connection.rollback_calls == 1
    assert connection.commit_calls == 0


def test_terms_for_year_supports_legacy_term_year_column():
    connection = RecordingConnection(
        responses=[
            ('all', [{'Field': 'id'}, {'Field': 'year'}, {'Field': 'term_number'}, {'Field': 'school_id'}]),
            ('all', [{'id': 12, 'term_number': 2}]),
        ]
    )
    service = FeesService(connection, school_id=4)

    terms = service.get_terms_for_academic_year(2026)

    assert terms == [{'id': 12, 'term_number': 2}]
    query, params = connection.cursor_obj.executed[-1]
    assert 'join academic_years' in query.lower()
    assert params == (2026, 4)


def test_yearly_fee_structure_uses_compatible_term_lookup():
    connection = RecordingConnection()
    service = FeesService(connection, school_id=4)
    requested_years = []
    service.get_terms_for_academic_year = lambda year_id: requested_years.append(year_id) or []

    service.create_yearly_fee_structure(2026, None, 'all', 'Regular', {}, user_id=1)

    assert requested_years == [2026]
    assert connection.commit_calls == 1
    assert not any('uniform_term_dates' in query.lower() for query, _ in connection.cursor_obj.executed)


def test_sponsored_students_use_general_structure_after_category_specific_lookup():
    connection = RecordingConnection(
        responses=[
            ('one', {
                'category': 'Day',
                'student_group_name': None,
                'sponsor_id': 1,
                'class_id': 10,
                'class_group_code': 'Grade 1-3',
            }),
            ('one', None),
            ('one', None),
            ('one', None),
            ('one', {'id': 66}),
            ('all', [{
                'structure_id': 66,
                'votehead_id': 4,
                'votehead_name': 'Tuition',
                'amount': Decimal('12500.00'),
            }]),
        ]
    )
    service = FeesService(connection, school_id=2)

    items = service.get_student_fee_structure('26001', term_id=4)

    assert items[0]['structure_id'] == 66
    category_lookup = next(
        (query, params)
        for query, params in connection.cursor_obj.executed
        if 'student_category collate utf8mb4_unicode_ci' in query.lower()
        and 'General' in params
    )
    query, params = category_lookup
    assert 'student_category collate utf8mb4_unicode_ci' in query.lower()
    assert 'sponsor_id <=> %s' in query.lower()
    assert params == (4, 10, 'General', 1, 2)


def test_assigned_students_for_general_sponsor_structure_are_sponsor_scoped():
    connection = RecordingConnection(
        responses=[
            ('one', {
                'id': 66,
                'academic_year_id': 10,
                'term_id': 4,
                'class_id': 10,
                'class_group_code': 'Grade 1-3',
                'student_category': 'General',
                'sponsor_id': 1,
            }),
            ('all', [{'AdmNo': '26001', 'category': 'Day', 'stream_code': 'E'}]),
        ]
    )
    service = FeesService(connection, school_id=2)

    students = service.get_assigned_students_for_structure(66)

    assert students == [{'AdmNo': '26001', 'category': 'Day', 'stream_code': 'E'}]
    query, params = connection.cursor_obj.executed[-1]
    assert 'si.sponsor_id <=> %s' in query
    assert 'collate utf8mb4_unicode_ci' in query.lower()
    assert 'admno = si.admno collate utf8mb4_general_ci' in query.lower()
    assert "lower(convert(si.blocked using utf8mb4)) in ('0', 'no', 'false')" in query.lower()
    assert params[3:7] == (1, 'General', 'General', 'General')
    assert params[-1] == 10


def test_student_sponsor_cannot_change_with_outstanding_balance():
    connection = RecordingConnection(
        responses=[
            ('one', {'id': 7}),
            ('all', [{'AdmNo': 'QA-123', 'sponsor_id': 3}]),
            ('all', [{'admno': 'QA-123', 'balance_after': Decimal('125.00')}]),
        ]
    )
    service = FeesService(connection, school_id=4)

    with pytest.raises(FeesError, match='balance is zero'):
        service.assign_student_sponsor('QA-123', 7)

    assert connection.commit_calls == 0
    assert not any('update studentinfo' in query.lower() for query, _ in connection.cursor_obj.executed)


def test_bulk_sponsor_assignment_updates_clear_balances_and_reports_skips():
    connection = RecordingConnection(
        responses=[
            ('one', {'id': 7}),
            ('all', [
                {'AdmNo': 'A-1', 'sponsor_id': None},
                {'AdmNo': 'A-2', 'sponsor_id': 3},
            ]),
            ('all', [
                {'admno': 'A-1', 'balance_after': Decimal('0.00')},
                {'admno': 'A-2', 'balance_after': Decimal('80.00')},
            ]),
        ]
    )
    service = FeesService(connection, school_id=4)

    result = service.assign_students_sponsor(['A-1', 'A-2'], 7)

    assert result['updated'] == ['A-1']
    assert result['skipped'] == [{'admno': 'A-2', 'balance': Decimal('80.00')}]
    assert connection.commit_calls == 1
    update_query, update_params = connection.cursor_obj.executed[-1]
    assert 'update studentinfo' in update_query.lower()
    assert update_params == (7, 4, 'A-1')


def test_sponsor_student_directory_applies_sponsor_class_stream_and_search_filters():
    connection = RecordingConnection(responses=[('all', [])])
    service = FeesService(connection, school_id=4)

    rows = service.get_sponsor_student_directory(
        sponsor_id=7,
        class_id=14,
        stream='A',
        search='Ada',
        limit=500,
    )

    assert rows == []
    query, params = connection.cursor_obj.executed[-1]
    assert 'si.sponsor_id = %s' in query
    assert 'allocation.class_id = %s' in query
    assert 'classes.stream_code = %s' in query
    assert 'si.admno like %s' in query.lower()
    assert params == (4, 4, 4, 7, 14, 'A', '%Ada%', '%Ada%', '%Ada%', 500)


def test_sponsor_invoice_requires_unconsolidated_charges():
    connection = RecordingConnection(
        responses=[
            ('one', {'id': 7}),
            ('one', {'id': 2026}),
            ('one', {'id': 12}),
            ('all', []),
        ]
    )
    service = FeesService(connection, school_id=4)

    with pytest.raises(FeesError, match='No unbilled sponsor charges'):
        service.create_sponsor_invoice(7, 2026, 12, user_id=1)

    assert connection.rollback_calls == 1
    assert connection.commit_calls == 0


@pytest.mark.parametrize('sponsor_id', [None, 7])
def test_fee_balance_report_parameters_match_sql_placeholders(sponsor_id):
    responses = [('one', {'id': 7}), ('all', [])] if sponsor_id else [('all', [])]
    connection = RecordingConnection(responses=responses)
    service = FeesService(connection, school_id=4)

    service.get_fee_balances_report(academic_year_id=2026, sponsor_id=sponsor_id)

    query, params = connection.cursor_obj.executed[-1]
    assert query.count('%s') == len(params)
    assert 'si.admno collate utf8mb4_general_ci' in query.lower()


def test_sponsor_migration_adds_forward_only_scope_columns():
    migration = Path(__file__).resolve().parents[1] / 'migrations' / '077_sponsor_billing_and_votehead_accounts.sql'
    sql = migration.read_text(encoding='utf-8').lower()

    assert 'add column if not exists `sponsor_id`' in sql
    assert 'add column if not exists `finance_account_id`' in sql
    assert 'create table if not exists `fee_sponsor_invoices`' in sql
    assert 'create table if not exists `fee_sponsor_invoice_items`' in sql


def test_school_payment_details_migration_adds_editable_fields():
    migration = Path(__file__).resolve().parents[1] / 'migrations' / '079_school_fee_payment_details.sql'
    sql = migration.read_text(encoding='utf-8').lower()

    for field in (
        'bank_name', 'bank_branch', 'bank_account_name', 'bank_account_number',
        'paybill_number', 'paybill_account', 'payment_instructions',
    ):
        assert f'`{field}`' in sql
