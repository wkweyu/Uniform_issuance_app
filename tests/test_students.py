"""Baseline tests for Student Module (StudentService layer)."""
from decimal import Decimal
from datetime import date, datetime
from pathlib import Path
import sqlite3
import pytest
from blueprints.students.services import (
    StudentService,
    build_profile_activity_timeline,
    display_student_status,
    format_admission_register_date,
    normalize_bulk_admission_row,
)
from core.student_class_history import record_student_class_movement


@pytest.mark.parametrize(
    ('value', 'expected'),
    [
        (None, 'Not recorded'),
        ('', 'Not recorded'),
        ('-', 'Not recorded'),
        ('  -  ', 'Not recorded'),
        (date(2026, 2, 3), '03 Feb 2026'),
        (datetime(2026, 2, 3, 0, 0), '03 Feb 2026'),
        (datetime(2026, 2, 3, 11, 45), '03 Feb 2026, 11:45'),
        ('2020-01-03 11:00:00', '03 Jan 2020, 11:00'),
        ('2026-02-03T11:45:00+03:00', '03 Feb 2026, 11:45 +03:00'),
        ('legacy date value', 'legacy date value'),
    ],
)
def test_admission_register_date_format_preserves_meaningful_time(value, expected):
    assert format_admission_register_date(value) == expected


@pytest.mark.parametrize(
    ('value', 'expected'),
    [
        ('YES', 'Blocked'), (' yes ', 'Blocked'), ('1', 'Blocked'), ('TRUE', 'Blocked'),
        ('NO', 'Active'), ('0', 'Active'), ('FALSE', 'Active'), (None, 'Active'), ('', 'Active'),
        ('REVIEW', 'REVIEW'),
    ],
)
def test_student_status_display_matches_existing_binary_status_semantics(value, expected):
    assert display_student_status(value) == expected


@pytest.mark.parametrize(
    ('gender', 'category', 'route_id', 'expected_gender', 'expected_category', 'expected_error'),
    [
        ('Female', 'Day', '', 'F', 'Day', None),
        ('M', 'Day + Transport', '', 'M', 'Transport', 'Select a transport route'),
        ('Male', 'Transport', '12', 'M', 'Transport', None),
    ],
)
def test_bulk_admission_normalizes_values_and_requires_route_for_transport(
    gender, category, route_id, expected_gender, expected_category, expected_error,
):
    values, errors = normalize_bulk_admission_row({
        'admno': 'QA-1', 'fname': 'Ada', 'lname': 'Lovelace',
        'gender': gender, 'category': category, 'class_id': '15',
        'route_id': route_id, 'parent_phone': '0700000000',
    })

    assert values['gender'] == expected_gender
    assert values['category'] == expected_category
    assert errors == ([expected_error] if expected_error else [])


class RecordingCursor:
    def __init__(self, responses=None):
        self.responses = list(responses or [])
        self.executed = []

    def execute(self, query, params=None):
        self.executed.append((query, params))

    def fetchone(self):
        if not self.responses:
            return None
        rt, val = self.responses.pop(0)
        if rt != 'one':
            raise AssertionError(f'Expected fetchone, got {rt}')
        return val

    def fetchall(self):
        if not self.responses:
            return []
        rt, val = self.responses.pop(0)
        if rt != 'all':
            raise AssertionError(f'Expected fetchall, got {rt}')
        return val


class RecordingConnection:
    def __init__(self, responses=None):
        self.cursor_obj = RecordingCursor(responses=responses)
        self.commit_calls = 0
        self.rollback_calls = 0
        self.begin_calls = 0

    def cursor(self, *a, **kw):
        return self.cursor_obj

    def commit(self):
        self.commit_calls += 1

    def rollback(self):
        self.rollback_calls += 1

    def begin(self):
        self.begin_calls += 1


def test_student_admission_writes_parent_and_class_allocation():
    connection = RecordingConnection(
        responses=[
            ('one', {'stream_code': 'A', 'academic_year_id': 2026}),
            ('one', {'id': 2026}),
            ('one', {'name': 'Route 1', 'amount': Decimal('2500.00')}),
            ('one', {'id': 3}),
            ('one', {'acquired': 1}),
            ('one', None),
            ('one', None),
            ('one', {'next_id': 42}),
            ('one', None),
            ('one', {'year': 2026}),
            ('one', None),
            ('one', {'released': 1}),
        ]
    )
    service = StudentService(connection, school_id=74)
    result = StudentService.admit_student.__wrapped__(
        service,
        {'admno': '1001', 'fname': 'Jane', 'mname': 'W', 'lname': 'Doe',
         'gender': 'F', 'dob': '2014-01-01', 'birth_cert': 'BC123',
         'religion': 'Christian', 'boarding': 'NO', 'category': 'Day',
         'route_id': 9, 'alt_contact': '0712345678', 'stream': 'A',
         'student_group_id': 3},
        {'pName': 'Janet Doe', 'phone1': '0700000000',
         'email': 'parent@example.com', 'nationalID': '12345678',
         'address': 'Town', 'hometown': 'Village'},
        15, 2026,
    )
    assert result == '1001'
    assert connection.commit_calls == 1


@pytest.mark.parametrize(
    ('existing_allocation', 'expected_final_query'),
    [
        (None, "INSERT INTO classallocation"),
        ({'allocationID': 83}, "UPDATE classallocation"),
    ],
)
def test_legacy_classallocation_uses_academic_year_value_not_surrogate_id(
    existing_allocation, expected_final_query,
):
    connection = RecordingConnection(
        responses=[('one', {'year': 2026}), ('one', existing_allocation)]
    )
    service = StudentService(connection, school_id=74)

    service._sync_legacy_classallocation(connection.cursor_obj, 'QA-123', 15, 3)

    year_lookup, year_params = connection.cursor_obj.executed[0]
    legacy_lookup, legacy_params = connection.cursor_obj.executed[1]
    assert 'FROM academic_years' in year_lookup
    assert year_params == (3, 74)
    assert 'thisYear = %s' in legacy_lookup
    assert legacy_params == ('QA-123', 2026, 74)
    assert expected_final_query in connection.cursor_obj.executed[2][0]
    if existing_allocation:
        assert connection.cursor_obj.executed[2][1] == (15, 83, 74)
    else:
        assert connection.cursor_obj.executed[2][1] == ('QA-123', 15, 2026, 74)


def test_legacy_classallocation_rejects_academic_year_from_another_school():
    connection = RecordingConnection(responses=[('one', None)])
    service = StudentService(connection, school_id=74)

    with pytest.raises(ValueError, match='Academic year not found for the active school'):
        service._sync_legacy_classallocation(connection.cursor_obj, 'QA-123', 15, 3)

    assert len(connection.cursor_obj.executed) == 1


def test_profile_loading_returns_student():
    connection = RecordingConnection(responses=[('one', {'AdmNo': '1003', 'parent_phone': '0700000000'})])
    service = StudentService(connection, school_id=69)
    profile = service.get_student_by_admno('1003')
    assert profile['AdmNo'] == '1003'
    assert profile['parent_phone'] == '0700000000'


def test_profile_loading_returns_none():
    connection = RecordingConnection(responses=[('one', None)])
    service = StudentService(connection, school_id=69)
    profile = service.get_student_by_admno('9999')
    assert profile is None


@pytest.mark.parametrize(
    ('method_name', 'args', 'fetch_mode'),
    [
        ('get_student_by_admno', ('QA-123',), 'one'),
        ('get_student_class_info', ('QA-123',), 'one'),
        ('get_student_academic_history', ('QA-123',), 'all'),
        ('get_uniform_history', ('QA-123',), 'all'),
        ('get_enrolled_subjects', ('QA-123',), 'all'),
        ('get_siblings', ('0700000000', 'QA-123'), 'all'),
        ('get_fee_summary', ('QA-123',), 'one'),
        ('get_payment_history', ('QA-123',), 'all'),
        ('get_exam_summaries', ('QA-123',), 'all'),
        ('get_transport_route_by_id', (12,), 'one'),
        ('get_student_status_history', ('QA-123',), 'all'),
    ],
)
def test_student_profile_data_reads_are_school_scoped(method_name, args, fetch_mode):
    response_value = None if fetch_mode == 'one' else []
    connection = RecordingConnection(responses=[(fetch_mode, response_value)])
    service = StudentService(connection, school_id=74)

    getattr(service, method_name)(*args)

    assert len(connection.cursor_obj.executed) == 1
    query, params = connection.cursor_obj.executed[0]
    normalized_query = ''.join(query.lower().split())
    assert 'school_id=%s' in normalized_query
    assert 74 in params


@pytest.mark.parametrize(
    ('current_status', 'expected_status'),
    [
        ('NO', 'YES'),
        ('YES', 'NO'),
        ('1', 'NO'),
        ('TRUE', 'NO'),
        ('0', 'YES'),
        ('FALSE', 'YES'),
        (None, 'YES'),
        ('', 'YES'),
    ],
)
def test_student_status_toggle_flips_active_and_blocked_states(current_status, expected_status):
    connection = RecordingConnection(responses=[('one', {'blocked': current_status})])
    service = StudentService(connection, school_id=74)

    result = StudentService.toggle_status.__wrapped__(
        service,
        'QA-123',
        reason='Status reviewed by school administrator.',
        changed_by=19,
    )

    assert result == expected_status
    assert connection.cursor_obj.executed[1][1] == (expected_status, 'QA-123', 74)
    history_query, history_params = connection.cursor_obj.executed[2]
    assert 'INSERT INTO student_status_history' in history_query
    assert history_params == (
        74,
        'QA-123',
        'BLOCKED' if expected_status == 'NO' else 'ACTIVE',
        'ACTIVE' if expected_status == 'NO' else 'BLOCKED',
        'Status reviewed by school administrator.',
        19,
    )
    assert connection.commit_calls == 1


def test_student_status_toggle_rejects_missing_reason_or_actor_without_writing():
    connection = RecordingConnection()
    service = StudentService(connection, school_id=74)

    with pytest.raises(ValueError, match='reason is required'):
        StudentService.toggle_status.__wrapped__(service, 'QA-123', reason='  ', changed_by=19)
    with pytest.raises(ValueError, match='responsible administrator'):
        StudentService.toggle_status.__wrapped__(service, 'QA-123', reason='Reviewed', changed_by=None)

    assert connection.cursor_obj.executed == []
    assert connection.commit_calls == 0


def test_student_status_history_is_school_scoped_and_limit_is_bounded():
    connection = RecordingConnection(responses=[('all', [])])
    service = StudentService(connection, school_id=74)

    result = service.get_student_status_history('QA-123', limit=500)

    assert result == []
    query, params = connection.cursor_obj.executed[0]
    assert 'WHERE school_id = %s AND admno = %s' in query
    assert 'ORDER BY effective_at DESC, id DESC' in query
    assert params == (74, 'QA-123', 50)


def test_profile_activity_timeline_reuses_dated_history_and_gates_admin_events():
    history = {
        'admission_date': date(2026, 1, 2),
        'academic_history': [{
            'thisYear': 2026, 'AllcDate': date(2026, 1, 8),
            'class_name': 'Grade 1 A', 'class_group': 'Grade 1-3',
        }],
        'payment_history': [{
            'date_of_payment': '2026-01-09 10:00:00', 'amount_paid': Decimal('500.00'),
            'status': 'COMPLETED', 'rcptno': 'RCP-1', 'payment_mode': 'CASH', 'fncYear': 2026,
        }],
        'uniform_history': [{
            'issued_on': datetime(2026, 1, 10, 9, 0), 'receipt_no': 'UNI-1',
            'total': Decimal('1200.00'),
        }],
        'subjects': [{
            'enrollment_date': '2026-01-11', 'subject_name': 'Mathematics', 'subject_code': 'MAT',
        }],
        'attendance_records': [{
            'attendance_date': '2026-01-12', 'status': 'absent', 'class_name': 'Grade 1 A',
        }],
        'status_history': [{
            'effective_at': '2026-01-13T09:00:00Z', 'previous_status': 'ACTIVE',
            'new_status': 'BLOCKED', 'reason': 'Reviewed', 'changed_by': 19,
        }],
    }

    standard_user_events = build_profile_activity_timeline(
        **history, include_attendance=False, include_status_history=False, limit=3,
    )
    assert len(standard_user_events) == 3
    assert [event['source'] for event in standard_user_events] == [
        'Academics', 'Uniforms', 'Fees',
    ]
    assert all(event['source'] not in {'Attendance', 'Student Status'} for event in standard_user_events)
    assert standard_user_events[0]['title'] == 'Subject enrolled: Mathematics'

    admin_events = build_profile_activity_timeline(
        **history, include_attendance=True, include_status_history=True,
    )
    assert [event['source'] for event in admin_events[:3]] == [
        'Student Status', 'Attendance', 'Academics',
    ]
    assert admin_events[0]['details'] == 'Reviewed · Officer #19'
    assert admin_events[-1]['title'] == 'Student admitted'


def test_profile_activity_timeline_describes_same_year_class_movement():
    events = build_profile_activity_timeline(
        academic_history=[{
            'thisYear': 2026,
            'AllcDate': '2026-05-03 10:15:00',
            'history_type': 'movement',
            'from_class_name': 'Grade 2 A',
            'to_class_name': 'Grade 2 B',
            'class_name': 'Grade 2 A → Grade 2 B',
            'class_group': 'Grade 1-3',
            'reason': 'Stream correction',
        }],
    )

    assert len(events) == 1
    assert events[0]['title'] == 'Class moved: Grade 2 A → Grade 2 B'
    assert events[0]['details'] == '2026 · Grade 1-3 · Stream correction'


def test_profile_activity_timeline_accepts_numeric_subject_code_and_legacy_text_fields():
    events = build_profile_activity_timeline(
        subjects=[{
            'enrollment_date': '2026-02-01',
            'subject_name': 'Mathematics',
            'subject_code': 101,
        }],
        academic_history=[{
            'AllcDate': '2026-01-15',
            'class_name': 1,
            'class_group': 3,
            'history_type': 'placement',
        }],
        status_history=[{
            'effective_at': '2026-02-02',
            'reason': 7,
        }],
        include_status_history=True,
    )

    assert [event['details'] for event in events] == ['7', 'Code 101', '3']
    assert events[1]['title'] == 'Subject enrolled: Mathematics'


def test_record_student_class_movement_is_transaction_scoped_and_skips_noop():
    connection = RecordingConnection()
    cursor = connection.cursor_obj

    assert record_student_class_movement(
        cursor,
        school_id=74,
        student_id='QA-123',
        academic_year_id=2026,
        from_class_id=12,
        to_class_id=13,
        movement_source='student_profile_edit',
        changed_by=19,
    ) is True
    assert record_student_class_movement(
        cursor,
        school_id=74,
        student_id='QA-123',
        academic_year_id=2026,
        from_class_id=13,
        to_class_id=13,
        movement_source='student_profile_edit',
        changed_by=19,
    ) is False

    assert len(cursor.executed) == 1
    query, params = cursor.executed[0]
    assert 'insert into student_class_movement_history' in query.lower()
    assert params == (74, 'QA-123', 2026, 12, 13, 'student_profile_edit', None, 19)


def test_student_academic_history_includes_forward_only_movements_and_legacy_fallback():
    connection = RecordingConnection(responses=[('all', [])])
    service = StudentService(connection, school_id=74)

    assert service.get_student_academic_history('QA-123') == []

    query, params = connection.cursor_obj.executed[0]
    normalized_query = ''.join(query.lower().split())
    assert 'student_class_movement_history' in normalized_query
    assert 'movements.school_id=ca.school_id' in normalized_query
    assert 'movements.student_id=ca.student_id' in normalized_query
    assert 'unionall' in normalized_query
    assert 'from_class.display_name' in normalized_query
    assert 'to_class.display_name' in normalized_query
    assert 'fromclassallocationa' in normalized_query
    assert params == ('QA-123', 74, 'QA-123', 74, 'QA-123', 74)


def test_student_data_quality_is_school_scoped_searchable_and_paginated():
    connection = RecordingConnection(responses=[
        ('one', {'total': 51}),
        ('all', [{
            'AdmNo': 'QA-123', 'FName': '', 'SName': 'Example', 'Sex': '',
            'blocked': 'NO', 'Date_Adm': None, 'guardian_name': None,
            'guardian_phone': None, 'class_name': None,
            'missing_first_name': 1, 'missing_surname': 0, 'missing_gender': 1,
            'missing_category': 0,
            'missing_guardian_contact': 1, 'missing_class_allocation': 1,
            'potential_duplicate': 1, 'duplicate_birth_group_size': 2,
            'duplicate_birth_admission_numbers': 'QA-123|QA-124',
        }]),
    ])
    service = StudentService(connection, school_id=74)

    result = service.get_student_data_quality(
        query='  Ada  ', issue_filter='guardian_contact', page=9
    )

    count_sql, count_params = connection.cursor_obj.executed[0]
    rows_sql, rows_params = connection.cursor_obj.executed[1]
    assert 's.school_id = %s' in count_sql
    assert 's.school_id = p.school_id' in count_sql
    assert 'ca.school_id = s.school_id' in count_sql
    assert 'modern_ca.school_id = c_current.school_id' in count_sql
    assert 'legacy_ca.school_id = c_legacy.school_id' in count_sql
    assert 'duplicate_birth.school_id = s.school_id' in count_sql
    assert 'group by school_id, upper(trim(birth))' in count_sql.lower()
    assert 'having count(distinct admno) > 1' in count_sql.lower()
    assert "upper(trim(birth)) not in ('0', 'n/a', 'na', 'none', 'unknown', '-')" in count_sql.lower()
    assert "nullif(trim(s.category), '') is null" in count_sql.lower()
    for optional_field_condition in (
        "nullif(trim(s.dob), '') is null",
        "nullif(trim(s.birth), '') is null",
        "nullif(trim(s.email), '') is null",
        "nullif(trim(p.pname), '') is null",
    ):
        assert optional_field_condition not in count_sql.lower()
    assert '(p.parentid IS NULL OR NULLIF(TRIM(p.phone1), \'\') IS NULL)' in count_sql
    assert count_params == (74, '%Ada%', '%Ada%', '%Ada%', '%Ada%', '%Ada%')
    assert 'LIMIT %s OFFSET %s' in rows_sql
    assert 's.DoB' not in rows_sql
    assert "nullif(trim(s.birth), '') is null" not in rows_sql.lower()
    assert rows_params == (74, '%Ada%', '%Ada%', '%Ada%', '%Ada%', '%Ada%', 50, 50)
    assert result['total'] == 51
    assert result['page'] == 2
    assert result['pages'] == 2
    assert result['students'][0]['issues'] == [
        'Missing first name', 'Missing gender',
        'Missing guardian record or primary phone', 'Missing or unresolved class placement',
        'Potential duplicate birth certificate',
    ]
    assert result['students'][0]['duplicate_match_count'] == 1
    assert result['students'][0]['duplicate_admission_numbers'] == ['QA-124']


def test_student_data_quality_duplicate_filter_is_school_scoped_and_read_only():
    connection = RecordingConnection(responses=[
        ('one', {'total': 2}),
        ('all', [{
            'AdmNo': 'QA-123', 'FName': 'Ada', 'SName': 'Lovelace', 'Sex': 'Female',
            'blocked': 'NO', 'Date_Adm': None, 'guardian_name': None,
            'guardian_phone': None, 'class_name': 'Grade 1 A',
            'potential_duplicate': 1, 'duplicate_birth_group_size': 2,
            'duplicate_birth_admission_numbers': 'QA-123|QA-124',
        }]),
    ])
    service = StudentService(connection, school_id=74)

    result = service.get_student_data_quality(issue_filter='potential_duplicate')

    count_sql, count_params = connection.cursor_obj.executed[0]
    rows_sql, rows_params = connection.cursor_obj.executed[1]
    assert count_params == (74,)
    assert rows_params == (74, 50, 0)
    assert 'duplicate_birth.school_id = s.school_id' in count_sql
    assert 'duplicate_birth.school_id = s.school_id' in rows_sql
    assert 'duplicate_birth.school_id IS NOT NULL' in count_sql
    assert "upper(trim(birth)) not in ('0', 'n/a', 'na', 'none', 'unknown', '-')" in rows_sql.lower()
    assert result['issue_filter'] == 'potential_duplicate'
    assert result['students'][0]['duplicate_match_count'] == 1
    assert result['students'][0]['duplicate_admission_numbers'] == ['QA-124']
    assert result['students'][0]['issues'] == ['Potential duplicate birth certificate']


def test_student_data_quality_flags_missing_required_category():
    connection = RecordingConnection(responses=[
        ('one', {'total': 1}),
        ('all', [{
            'AdmNo': 'QA-125', 'FName': 'Grace', 'SName': 'Hopper', 'Sex': 'Female',
            'category': '', 'blocked': 'NO', 'Date_Adm': None,
            'guardian_name': 'Example Guardian', 'guardian_phone': '+254700000000',
            'class_name': 'Grade 1 A', 'missing_category': 1,
            'duplicate_birth_group_size': 0,
            'duplicate_birth_admission_numbers': None,
        }]),
    ])
    service = StudentService(connection, school_id=74)

    result = service.get_student_data_quality(issue_filter='category')

    count_sql, count_params = connection.cursor_obj.executed[0]
    rows_sql, rows_params = connection.cursor_obj.executed[1]
    assert "nullif(trim(s.category), '') is null" in count_sql.lower()
    assert count_params == (74,)
    assert 's.category' in rows_sql
    assert rows_params == (74, 50, 0)
    assert result['issue_filter'] == 'category'
    assert result['students'][0]['issues'] == ['Missing student category']


def test_student_directory_visual_layout_uses_scoped_full_width_erp_rules():
    from pathlib import Path

    repo_root = Path(__file__).resolve().parents[1]
    shared_css = (repo_root / 'static' / 'css' / 'student-erp.css').read_text(encoding='utf-8')
    base_template = (repo_root / 'templates' / 'base.html').read_text(encoding='utf-8')
    directory_template = (repo_root / 'templates' / 'student_list.html').read_text(encoding='utf-8')

    assert 'student-module-main' in base_template
    assert "v='student-directory-20261220-1'" in base_template
    assert '.student-module-main {' in shared_css
    assert 'width: 100%;' in shared_css
    assert '.student-col-name { width: 21%; }' in shared_css
    assert '.student-col-actions { width: 13%; }' in shared_css
    assert 'padding-left: 2.35rem;' in shared_css
    assert 'white-space: nowrap;' in shared_css
    assert 'data-label="Admission Date"]' in shared_css
    assert '.student-directory-filters {' in shared_css
    assert 'student-directory-actions' in directory_template
    assert directory_template.count('{{ directory_pagination() }}') == 2


def test_student_data_quality_uses_safe_defaults_for_invalid_pagination_and_issue():
    connection = RecordingConnection(responses=[('one', {'total': 0}), ('all', [])])
    service = StudentService(connection, school_id=74)

    result = service.get_student_data_quality(issue_filter='arbitrary-sql', page='bad', per_page=1000)

    count_sql, _ = connection.cursor_obj.executed[0]
    assert 'arbitrary-sql' not in count_sql
    assert result['issue_filter'] == ''
    assert result['page'] == 1
    assert result['pages'] == 1
    assert result['per_page'] == 100


def test_admission_register_uses_complete_school_scoped_query_and_filters():
    connection = RecordingConnection(responses=[('all', [])])
    service = StudentService(connection, school_id=74)

    service.get_admission_register(
        query='Smith',
        class_filter='Grade 1 - Stream A',
        status_filter='ACTIVE',
        start_date='2026-01-01',
        end_date='2026-12-31',
    )

    query, params = connection.cursor_obj.executed[0]
    normalized_query = ' '.join(query.lower().split())
    assert 's.school_id = %s' in normalized_query
    assert 's.date_adm' in normalized_query
    assert "upper(trim(coalesce(s.blocked, ''))) in ('no', '0', 'false', '')" in normalized_query
    assert normalized_query.count('limit') == 1
    assert 'limit 500' not in normalized_query
    assert normalized_query.endswith('s.admno asc')
    assert 'cast(s.admno as char) like %s' in normalized_query
    assert "concat_ws(' ', coalesce(s.fname" in normalized_query
    assert "coalesce(p.pname, '') like %s" in normalized_query
    assert "coalesce(p.phone1, '') like %s" in normalized_query
    assert 'c_legacy.class_name' in normalized_query
    assert 'and not exists (' in normalized_query
    assert 'newer_ca.is_current = true' in normalized_query
    assert 'newer_year.year > current_year.year' in normalized_query
    assert 'newer_ca.id > modern_ca.id' in normalized_query
    assert params == (
        74,
        '%Smith%', '%Smith%', '%Smith%', '%Smith%', '%Smith%',
        'Grade 1 - Stream A',
        '2026-01-01',
        '2026-12-31',
    )


def test_admission_register_page_bounds_screen_rows_and_clamps_page():
    connection = RecordingConnection(responses=[
        ('one', {'total': 51}),
        ('all', [{'AdmNo': 'QA-051'}]),
    ])
    service = StudentService(connection, school_id=74)

    result = service.get_admission_register_page(
        query='Smith', class_filter='Grade 1 - Stream A', status_filter='ACTIVE',
        start_date='2026-01-01', end_date='2026-12-31', page=99, per_page=25,
    )

    assert result == {
        'students': [{'AdmNo': 'QA-051'}],
        'total': 51, 'page': 3, 'per_page': 25, 'pages': 3,
    }
    count_query, count_params = connection.cursor_obj.executed[0]
    page_query, page_params = connection.cursor_obj.executed[1]
    assert 'count(distinct s.admno)' in count_query.lower()
    assert 's.school_id = %s' in count_query
    assert "upper(trim(coalesce(s.blocked, ''))) in ('no', '0', 'false', '')" in count_query.lower()
    assert count_params == (
        74, '%Smith%', '%Smith%', '%Smith%', '%Smith%', '%Smith%',
        'Grade 1 - Stream A', '2026-01-01', '2026-12-31',
    )
    assert page_query.rstrip().lower().endswith('limit %s offset %s')
    assert page_params == count_params + (25, 50)


def test_admission_register_print_mode_returns_all_filtered_rows_without_screen_limit():
    connection = RecordingConnection(responses=[
        ('all', [{'AdmNo': 'QA-001'}, {'AdmNo': 'QA-051'}]),
    ])
    service = StudentService(connection, school_id=74)

    result = service.get_admission_register_page(
        query='Smith', status_filter='BLOCKED', page=2, per_page=50, print_all=True,
    )

    assert result == {
        'students': [{'AdmNo': 'QA-001'}, {'AdmNo': 'QA-051'}],
        'total': 2, 'page': None, 'per_page': None, 'pages': 1,
    }
    assert len(connection.cursor_obj.executed) == 1
    query, params = connection.cursor_obj.executed[0]
    assert 's.school_id = %s' in query
    assert "upper(trim(coalesce(s.blocked, ''))) in ('yes', '1', 'true')" in query.lower()
    assert not query.rstrip().lower().endswith('limit %s offset %s')
    assert params == (74, '%Smith%', '%Smith%', '%Smith%', '%Smith%', '%Smith%')


def test_student_directory_paginates_unique_school_scoped_filtered_results():
    connection = RecordingConnection(
        responses=[
            ('one', {'total': 51}),
            ('all', [{'AdmNo': 'QA-050'}]),
        ]
    )
    service = StudentService(connection, school_id=74)

    result = service.get_students_list(
        query='QA',
        class_filter='Grade 1 A',
        status_filter='BLOCKED',
        gender_filter='F',
        category_filter='Transport',
        route_filter=8,
        start_date='2026-01-01',
        end_date='2026-12-31',
        page=99,
        per_page=25,
        academic_year_filter=2025,
    )

    assert result == {
        'students': [{'AdmNo': 'QA-050'}],
        'total': 51,
        'page': 3,
        'per_page': 25,
        'pages': 3,
    }
    count_query, count_params = connection.cursor_obj.executed[0]
    page_query, page_params = connection.cursor_obj.executed[1]
    assert 'COUNT(DISTINCT s.AdmNo)' in count_query
    assert 's.school_id = %s' in count_query
    assert "UPPER(TRIM(COALESCE(s.blocked, ''))) IN ('YES', '1', 'TRUE')" in count_query
    assert "UPPER(TRIM(COALESCE(s.Sex, ''))) IN (%s, %s)" in count_query
    assert "LOWER(TRIM(COALESCE(s.category, ''))) = LOWER(%s)" in count_query
    assert 'LOWER(COALESCE(' in count_query
    assert 'LEFT JOIN parentinfo p' in count_query
    assert 'LEFT JOIN academic_years directory_year' in count_query
    assert 'directory_year.year = %s' in count_query
    assert 'AND ca.academic_year_id = directory_year.id' in count_query
    assert 'AND ca.thisYear = directory_year.year' in count_query
    assert '(modern_ca.id IS NOT NULL OR legacy_ca.allocationID IS NOT NULL)' in count_query
    assert '(modern_ca.id IS NOT NULL OR legacy_ca.allocationID IS NOT NULL)' in page_query
    assert "COALESCE(p.pName, '') LIKE %s" in count_query
    assert "COALESCE(p.phone1, '') LIKE %s" in count_query
    assert 'c_current.display_name' in count_query
    assert count_params == (
        2025, 74, '%QA%', '%QA%', '%QA%', '%QA%', '%QA%', 'F', 'FEMALE', 'Transport', 8,
        '2026-01-01', '2026-12-31', 'Grade 1 A',
    )
    assert 'ORDER BY s.FName, s.SName, s.AdmNo' in page_query
    assert 'LIMIT %s OFFSET %s' in page_query
    assert page_params == count_params + (25, 50)


def test_student_directory_historical_class_options_include_school_year_archives():
    connection = RecordingConnection(responses=[('all', [{'display_name': 'Grade 1 A'}])])
    service = StudentService(connection, school_id=74)

    classes = service.get_classes(academic_year=2025)

    assert classes == [{'display_name': 'Grade 1 A'}]
    query, params = connection.cursor_obj.executed[0]
    assert 'LEFT JOIN academic_years class_year' in query
    assert 'JOIN academic_years allocation_year' in query
    assert 'allocation_year.year = %s' in query
    assert 'legacy_year_allocation.thisYear = %s' in query
    assert 'c.is_active = TRUE' not in query
    assert params == (74, 2025, 2025, 2025)


def test_student_directory_historical_year_executes_modern_and_legacy_allocations():
    """Historical directory rows and archived class choices resolve by calendar year."""
    class SQLiteCursorAdapter:
        def __init__(self, cursor):
            self.cursor = cursor

        def execute(self, query, params=None):
            self.cursor.execute(query.replace('%s', '?'), params or ())

        def fetchone(self):
            row = self.cursor.fetchone()
            return dict(row) if row is not None else None

        def fetchall(self):
            return [dict(row) for row in self.cursor.fetchall()]

    class SQLiteConnectionAdapter:
        def __init__(self, connection):
            self.connection = connection

        def cursor(self):
            return SQLiteCursorAdapter(self.connection.cursor())

    raw = sqlite3.connect(':memory:')
    raw.row_factory = sqlite3.Row
    raw.executescript("""
        CREATE TABLE academic_years (id INTEGER, year INTEGER, school_id INTEGER);
        CREATE TABLE studentinfo (
            AdmNo TEXT, FName TEXT, MName TEXT, SName TEXT, Sex TEXT, blocked TEXT,
            Date_Adm TEXT, school_id INTEGER, parentID INTEGER, category TEXT, route_id INTEGER
        );
        CREATE TABLE classes (
            classID INTEGER, school_id INTEGER, display_name TEXT, class_name TEXT,
            class_group TEXT, academic_year_id INTEGER, is_active BOOLEAN
        );
        CREATE TABLE class_allocation (
            id INTEGER, student_id TEXT, class_id INTEGER, academic_year_id INTEGER,
            school_id INTEGER, allocation_date TEXT, is_current BOOLEAN
        );
        CREATE TABLE classallocation (
            allocationID INTEGER, AdmNo TEXT, classID INTEGER, thisYear INTEGER,
            AllcDate TEXT, school_id INTEGER
        );
        CREATE TABLE transport_routes (id INTEGER, school_id INTEGER, name TEXT);
        INSERT INTO academic_years VALUES (1, 2024, 74), (2, 2025, 74);
        INSERT INTO classes VALUES
            (10, 74, 'Grade 2 A', 'Grade 2 A', 'Grade 1-3', 1, 0),
            (11, 74, 'Grade 3 B', 'Grade 3 B', 'Grade 1-3', 2, 1),
            (12, 74, 'Grade 4 C', 'Grade 4 C', 'Grade 4-6', 2, 1),
            (10, 75, 'Foreign Grade 2 A', 'Foreign Grade 2 A', 'Grade 1-3', 1, 0);
        INSERT INTO studentinfo VALUES
            ('MODERN-1', 'Ada', '', 'Lovelace', 'F', 'NO', '2020-01-01', 74, NULL, 'Day', NULL),
            ('LEGACY-1', 'Grace', '', 'Hopper', 'F', 'NO', '2021-01-01', 74, NULL, 'Day', NULL),
            ('CURRENT-ONLY', 'Katherine', '', 'Johnson', 'F', 'NO', '2022-01-01', 74, NULL, 'Day', NULL),
            ('FOREIGN-1', 'Foreign', '', 'Learner', 'F', 'NO', '2020-01-01', 75, NULL, 'Day', NULL);
        INSERT INTO class_allocation VALUES
            (100, 'MODERN-1', 10, 1, 74, '2024-01-10', 0),
            (101, 'MODERN-1', 11, 2, 74, '2025-01-10', 1),
            (102, 'CURRENT-ONLY', 12, 2, 74, '2025-01-10', 1),
            (103, 'FOREIGN-1', 10, 1, 75, '2024-01-10', 1);
        INSERT INTO classallocation VALUES
            (201, 'LEGACY-1', 10, 2024, '2024-01-15', 74),
                (203, 'FOREIGN-1', 10, 2024, '2024-01-15', 75);
    """)
    service = StudentService(SQLiteConnectionAdapter(raw), school_id=74)

    historical = service.get_students_list(academic_year_filter=2024, page=1, per_page=50)
    archived_classes = service.get_classes(academic_year=2024)

    assert historical['total'] == 2
    assert [(row['AdmNo'], row['class_name']) for row in historical['students']] == [
        ('MODERN-1', 'Grade 2 A'),
        ('LEGACY-1', 'Grade 2 A'),
    ], historical['students']
    assert [row['display_name'] for row in archived_classes] == ['Grade 2 A']


def test_student_directory_full_result_mode_preserves_filters_without_limit():
    connection = RecordingConnection(
        responses=[('one', {'total': 1200}), ('all', [{'AdmNo': 'QA-1'}])]
    )
    service = StudentService(connection, school_id=74)

    result = service.get_students_list(
        query='A Smith', start_date='2026-01-01', page=None, per_page=None,
    )

    assert result['total'] == 1200
    assert result['page'] is None
    assert result['per_page'] is None
    query, params = connection.cursor_obj.executed[1]
    assert 'LIMIT %s OFFSET %s' not in query
    assert params == (74, '%A Smith%', '%A Smith%', '%A Smith%', '%A Smith%', '%A Smith%', '2026-01-01')


def test_parents_register_filters_dates_and_returns_linkable_student_details():
    connection = RecordingConnection(
        responses=[
            ('one', {'Field': 'parentid'}),
            ('one', {'Field': 'regDate'}),
            ('one', {'total': 1}),
            ('all', [{'pid': 81}]),
            ('all', [
                {
                    'pid': 81, 'pName': 'Jane Smith', 'phone1': '0700000000',
                    'nationalID': '12345', 'email': 'jane@example.test',
                    'hometown': 'Town', 'address': 'Town', 'regDate': '2026-01-02',
                    'child_admno': 'S-100', 'child_name': 'Alex Smith',
                    'child_class': 'Grade 4 A', 'child_blocked': 'NO',
                },
                {
                    'pid': 81, 'pName': 'Jane Smith', 'phone1': '0700000000',
                    'nationalID': '12345', 'email': 'jane@example.test',
                    'hometown': 'Town', 'address': 'Town', 'regDate': '2026-01-02',
                    'child_admno': 'S-101', 'child_name': 'Sam Smith',
                    'child_class': None, 'child_blocked': '1',
                },
            ]),
        ]
    )
    service = StudentService(connection, school_id=74)

    parents = service.get_parents_register(
        query='Smith',
        start_date='2026-01-01',
        end_date='2026-12-31',
    )

    assert parents['total'] == 1
    assert parents['page'] == 1
    assert parents['pages'] == 1
    assert len(parents['parents']) == 1
    assert parents['parents'][0]['children'] == [
        {'admno': 'S-100', 'name': 'Alex Smith', 'class_name': 'Grade 4 A', 'status': 'Active'},
        {'admno': 'S-101', 'name': 'Sam Smith', 'class_name': None, 'status': 'Blocked'},
    ]
    count_query, count_params = connection.cursor_obj.executed[2]
    assert 'count(*) as total from parentinfo p' in count_query.lower()
    assert 'exists (' in count_query.lower()
    assert 'search_s.school_id = p.school_id' in count_query.lower()
    assert count_params == (
        74, '%Smith%', '%Smith%', '%Smith%', '%Smith%', '%Smith%',
        '2026-01-01', '2026-12-31',
    )
    page_query, page_params = connection.cursor_obj.executed[3]
    assert 'limit %s offset %s' in page_query.lower()
    assert page_params[-2:] == (50, 0)
    query, params = connection.cursor_obj.executed[-1]
    assert 'p.school_id = %s' in query
    assert 's.parentID = p.parentid' in query
    assert 's.school_id = p.school_id' in query
    assert 's.AdmNo AS child_admno' in query
    assert 'child_class' in query
    assert 'DATE(p.regDate) >= %s' in query
    assert 'DATE(p.regDate) <= %s' in query
    assert params == (
        74,
        '%Smith%', '%Smith%', '%Smith%', '%Smith%', '%Smith%',
        '2026-01-01',
        '2026-12-31',
        81,
    )


def test_parents_register_page_bounds_parent_rows_and_reports_pagination():
    connection = RecordingConnection(responses=[
        ('one', {'Field': 'parentid'}),
        ('one', {'Field': 'regDate'}),
        ('one', {'total': 121}),
        ('all', [{'pid': 81}]),
        ('all', [{
            'pid': 81, 'pName': 'Guardian', 'phone1': '0700000000',
            'nationalID': '12345', 'email': None, 'hometown': None,
            'address': None, 'regDate': '2026-01-02', 'child_admno': 'S-100',
            'child_name': 'Alex Smith', 'child_class': 'Grade 4 A', 'child_blocked': 'NO',
        }]),
    ])
    service = StudentService(connection, school_id=74)

    result = service.get_parents_register(query='Smith', page=2, per_page=50)

    assert result['total'] == 121
    assert result['page'] == 2
    assert result['pages'] == 3
    assert result['per_page'] == 50
    assert len(result['parents']) == 1
    page_query, page_params = connection.cursor_obj.executed[3]
    assert 'p.school_id = %s' in page_query
    assert 'exists (' in page_query.lower()
    assert 'limit %s offset %s' in page_query.lower()
    assert page_params[-2:] == (50, 50)
    assert len(connection.cursor_obj.executed) == 5  # two schema checks, count, page IDs, page details
    detail_query, detail_params = connection.cursor_obj.executed[4]
    assert 'p.parentid in (%s)' in detail_query.lower()
    assert detail_params[-1] == 81


def test_parents_register_explicit_print_mode_returns_all_filtered_guardians():
    connection = RecordingConnection(responses=[
        ('one', {'Field': 'parentid'}),
        ('one', {'Field': 'regDate'}),
        ('one', {'total': 2}),
        ('all', [
            {'pid': 81, 'pName': 'Guardian One', 'phone1': None, 'nationalID': None,
             'email': None, 'hometown': None, 'address': None, 'regDate': '2026-01-02',
             'child_admno': None, 'child_name': None, 'child_class': None, 'child_blocked': None},
            {'pid': 82, 'pName': 'Guardian Two', 'phone1': None, 'nationalID': None,
             'email': None, 'hometown': None, 'address': None, 'regDate': '2026-01-01',
             'child_admno': None, 'child_name': None, 'child_class': None, 'child_blocked': None},
        ]),
    ])
    service = StudentService(connection, school_id=74)

    result = service.get_parents_register(per_page=None)

    assert result['total'] == 2
    assert result['page'] is None
    assert result['per_page'] is None
    assert [parent['id'] for parent in result['parents']] == [81, 82]
    assert len(connection.cursor_obj.executed) == 4
    detail_query, _params = connection.cursor_obj.executed[-1]
    assert 'limit %s offset %s' not in detail_query.lower()


def test_student_mobile_card_layout_is_limited_to_screen_media():
    repo_root = Path(__file__).resolve().parents[1]
    shared_css = (repo_root / 'static' / 'css' / 'student-erp.css').read_text(encoding='utf-8')
    parents_template = (repo_root / 'templates' / 'parents_register.html').read_text(encoding='utf-8')

    assert '@media screen and (max-width: 800px)' in shared_css
    assert '@media (max-width: 800px)' not in shared_css
    assert '@media screen and (max-width: 800px)' in parents_template
    assert '@media (max-width: 800px)' not in parents_template
    assert '.student-page-header > div:first-child {\n        width: 100%;\n        min-width: 0;\n        flex-direction: column;\n        align-items: flex-start;' in shared_css
    assert 'overflow-wrap: anywhere;' in shared_css
    assert '.student-module .student-overview-grid,' in shared_css


def test_student_profile_identity_and_tab_layout_use_compact_shared_patterns():
    repo_root = Path(__file__).resolve().parents[1]
    shared_css = (repo_root / 'static' / 'css' / 'student-erp.css').read_text(encoding='utf-8')
    profile_template = (repo_root / 'templates' / 'student_profile.html').read_text(encoding='utf-8')

    assert 'display: flex;' in shared_css
    assert 'overflow-x: auto;' in shared_css
    assert 'grid-template-columns: repeat(2, minmax(0, 1fr));' in shared_css
    assert 'class="student-overview-grid"' in profile_template
    assert 'student-profile-grid' not in profile_template
    assert 'student-profile-topbar' in profile_template
    assert 'student-action-menu' in profile_template
    assert 'Admission date' in profile_template
    assert 'Transport route' in profile_template
    assert 'lg:col-span-1' not in profile_template
    assert 'lg:col-span-2' not in profile_template
    assert 'data-profile-tab="uniform"' in profile_template
    assert 'student-profile-avatar' in profile_template
    assert 'student-profile-avatar' in shared_css
    assert 'student-btn student-btn--danger w-full' in profile_template
    assert 'student-btn student-btn--primary w-full' in profile_template


def test_student_register_tables_stack_as_labeled_records_on_mobile():
    repo_root = Path(__file__).resolve().parents[1]
    shared_css = (repo_root / 'static' / 'css' / 'student-erp.css').read_text(encoding='utf-8')
    parents_template = (repo_root / 'templates' / 'parents_register.html').read_text(encoding='utf-8')
    admission_template = (repo_root / 'templates' / 'admission_book.html').read_text(encoding='utf-8')

    assert '.student-module .parents-table-scroll,' in shared_css
    assert '.student-module .admission-table-scroll {' in shared_css
    assert 'overflow: visible;' in shared_css
    assert '.student-module .student-table tbody tr.student-row {' in shared_css
    assert 'content: attr(data-label);' in shared_css
    assert 'grid-template-columns: repeat(2, minmax(0, 1fr));' in shared_css
    assert '<tr class="student-row">' in parents_template
    assert 'data-label="Enrolled Children"' in parents_template
    assert 'data-label="Admission Date"' in admission_template
    assert 'data-label="Guardian Phone"' in admission_template
    assert 'min-width: 1120px' not in admission_template
    assert 'min-width: 1050px' not in parents_template
    assert 'grid-column: 1 / -1;' in parents_template


def test_parent_register_print_columns_use_content_weighted_widths():
    repo_root = Path(__file__).resolve().parents[1]
    parents_template = (repo_root / 'templates' / 'parents_register.html').read_text(encoding='utf-8')
    shared_css = (repo_root / 'static' / 'css' / 'student-erp.css').read_text(encoding='utf-8')

    assert 'grid-cols-1 md:grid-cols-12' in parents_template
    assert 'md:col-span-5' in parents_template
    assert 'md:col-span-3' in parents_template
    assert '.parents-register-filters > *' in shared_css

    for column, width in enumerate((4, 14, 12, 8, 17, 10, 10, 25), start=1):
        selector = f'.student-module .parents-table th:nth-child({column})'
        assert selector in parents_template
        assert f'width: {width}% !important' in parents_template

    assert '.parents-table th:first-child,\n    .parents-table td:first-child' in parents_template
    assert 'min-width: 3rem;' in parents_template
    assert 'white-space: nowrap;' in parents_template
    assert 'min-width: 12mm !important;' in parents_template
    assert 'overflow-wrap: normal !important;' in parents_template
    assert '.child-badge__details {\n            display: inline !important;' in parents_template
    assert '@page {\n            size: A4 landscape;' in parents_template
    assert '.student-module .parents-table thead {\n            display: table-header-group !important;' in parents_template
    assert '.student-module .parents-table tbody {\n            display: table-row-group !important;' in parents_template
    assert '.student-module .parents-table tr {\n            display: table-row !important;' in parents_template
    assert '.student-module .parents-table th,\n        .student-module .parents-table td {\n            display: table-cell !important;' in parents_template
    assert '.student-module .parents-table td::before {\n            content: none !important;' in parents_template
