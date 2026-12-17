from datetime import datetime

import pytest

from blueprints.exams.services import ExamManagementError
from blueprints.exams.services import ExamManagementService
from blueprints.classes.services import ClassManagementService
from blueprints.fees.services import FeesService


_TEST_TABLE_COLUMNS = {
    'uniform_term_dates': {'academic_year_id', 'year', 'school_id'},
    'fee_payments': {
        'school_id', 'receiving_account_id', 'cashier_session_id', 'reposted_payment_id',
    },
    'fee_receipts': {'school_id'},
    'fee_payment_allocations': {'school_id'},
    'fee_structures': {'school_id', 'status'},
    'student_billing_profiles': {'fee_structure_version_id', 'school_id'},
    'student_waivers': {'school_id', 'allocation_mode'},
    'fee_voteheads': {'code', 'school_id'},
}


class RecordingCursor:
    def __init__(self, responses=None):
        self.responses = list(responses or [])
        self.executed = []
        self.lastrowid = 0
        self.last_query = ''

    def execute(self, query, params=None):
        self.executed.append((query, params))
        self.last_query = query

    def fetchone(self):
        if not self.responses:
            return None
        response_type, value = self.responses.pop(0)
        if response_type != 'one':
            raise AssertionError(f'Expected fetchone response, got {response_type}')
        return value

    def fetchall(self):
        normalized_query = self.last_query.strip().lower()
        if normalized_query.startswith('show columns from '):
            table_name = normalized_query.split('show columns from ', 1)[1].strip().strip('`').split()[0]
            if self.responses and self.responses[0][0] == 'all':
                columns = self.responses[0][1]
                if columns and all(isinstance(row, dict) and 'Field' in row for row in columns):
                    self.responses.pop(0)
                    return columns
            return [{'Field': column} for column in sorted(_TEST_TABLE_COLUMNS.get(table_name, set()))]
        if not self.responses:
            return []
        response_type, value = self.responses.pop(0)
        if response_type != 'all':
            raise AssertionError(f'Expected fetchall response, got {response_type}')
        return value


class RecordingConnection:
    def __init__(self, responses=None):
        self.cursor_obj = RecordingCursor(responses=responses)
        self.commit_calls = 0
        self.rollback_calls = 0
        self.begin_calls = 0

    def cursor(self, *_args, **_kwargs):
        return self.cursor_obj

    def commit(self):
        self.commit_calls += 1

    def rollback(self):
        self.rollback_calls += 1

    def begin(self):
        self.begin_calls += 1


def test_exam_service_scopes_grading_scale_reads_to_school():
    connection = RecordingConnection(
        responses=[
            ('all', [{'id': 10, 'name': 'Tenant A Scale'}]),
            ('all', [{'id': 20, 'grade': 'A'}]),
        ]
    )
    service = ExamManagementService(connection, school_id=7)

    scales = service.get_all_grading_scales()
    details = service.get_grading_details(10)

    assert scales == [{'id': 10, 'name': 'Tenant A Scale'}]
    assert details == [{'id': 20, 'grade': 'A'}]
    assert connection.cursor_obj.executed[0][1] == (7,)
    assert 'where school_id = %s' in connection.cursor_obj.executed[0][0].lower()
    assert connection.cursor_obj.executed[1][1] == (10, 7)
    assert 'where scale_id = %s and school_id = %s' in connection.cursor_obj.executed[1][0].lower()


def test_class_service_returns_grading_assignment_template_fields():
    connection = RecordingConnection(
        responses=[('all', [{
            'classID': 4,
            'display_name': 'Grade 1 Stream A',
            'academic_year_id': 2026,
            'class_group_code': 'Grade 1-3',
            'class_group': 'Grade 1-3',
            'stream_code': 'A',
            'grading_scale_id': 2,
        }])]
    )
    service = ClassManagementService(connection, school_id=9)

    classes = service.get_active_classes()

    assert classes[0]['grading_scale_id'] == 2
    assert classes[0]['class_group'] == 'Grade 1-3'
    query, params = connection.cursor_obj.executed[0]
    assert 'grading_scale_id' in query
    assert params == (9,)


def test_exam_service_scopes_exam_series_and_class_queries_to_school():
    connection = RecordingConnection(
        responses=[
            ('one', {'id': 4, 'name': 'Midterm', 'academic_year_name': '2026', 'is_current': 1}),
            ('all', [{'classID': 3, 'display_name': 'Grade 4 A'}]),
        ]
    )
    service = ExamManagementService(connection, school_id=11)

    exam = service.get_exam_series(4)

    assert exam['id'] == 4
    assert exam['classes'] == [{'classID': 3, 'display_name': 'Grade 4 A'}]

    first_query, first_params = connection.cursor_obj.executed[0]
    second_query, second_params = connection.cursor_obj.executed[1]

    assert first_params == (4, 11)
    assert 'e.school_id = ay.school_id' in first_query
    assert 'where e.id = %s and e.school_id = %s' in first_query.lower()

    assert second_params == (4, 11)
    assert 'c.school_id = ec.school_id' in second_query
    assert 'where ec.exam_id = %s and ec.school_id = %s' in second_query.lower()


def test_exam_service_scopes_all_exams_list_to_school():
    connection = RecordingConnection(
        responses=[('all', [{'id': 4, 'name': 'Midterm', 'academic_year_name': 2026, 'class_count': 2}])]
    )
    service = ExamManagementService(connection, school_id=11)

    exams = service.get_all_exams()

    assert exams == [{'id': 4, 'name': 'Midterm', 'academic_year_name': 2026, 'class_count': 2}]
    query, params = connection.cursor_obj.executed[0]
    assert params == (11,)
    assert 'e.school_id = ay.school_id' in query
    assert 'where ec.exam_id = e.id and ec.school_id = e.school_id' in query.lower()
    assert 'where e.school_id = %s' in query.lower()


def test_exam_service_scopes_exam_class_list_to_school():
    connection = RecordingConnection(
        responses=[('all', [{'classID': 5, 'display_name': 'Grade 6 Blue'}])]
    )
    service = ExamManagementService(connection, school_id=13)

    classes = service.get_exam_classes(9)

    assert classes == [{'classID': 5, 'display_name': 'Grade 6 Blue'}]
    query, params = connection.cursor_obj.executed[0]
    assert params == (9, 13)
    assert 'c.school_id = ec.school_id' in query
    assert 'where ec.exam_id = %s and ec.school_id = %s' in query.lower()


def test_exam_service_rejects_marks_lookup_for_foreign_exam_before_mark_query():
    connection = RecordingConnection(
        responses=[('one', None)]
    )
    service = ExamManagementService(connection, school_id=13)

    with pytest.raises(ExamManagementError, match='Exam series not found for the active school'):
        service.get_marks_for_class_subject(exam_id=9, class_id=5, subject_id=2)

    assert len(connection.cursor_obj.executed) == 1
    query, params = connection.cursor_obj.executed[0]
    assert params == (9, 13)
    assert 'select id from exam_series where id = %s and school_id = %s' in query.lower()


def test_exam_service_rejects_exam_creation_without_participating_classes():
    connection = RecordingConnection(responses=[('one', {'id': 2026})])
    service = ExamManagementService(connection, school_id=13)

    with pytest.raises(ExamManagementError, match='Select at least one participating class'):
        service.create_exam_series('Midterm', 2026, 2, 9, [])

    assert connection.commit_calls == 0
    assert connection.rollback_calls == 1
    assert all('insert into exam_series' not in query.lower() for query, _ in connection.cursor_obj.executed)


def test_exam_service_rejects_classes_outside_exam_academic_year():
    connection = RecordingConnection(
        responses=[
            ('one', {'id': 2026}),
            ('all', []),
        ]
    )
    service = ExamManagementService(connection, school_id=13)

    with pytest.raises(ExamManagementError, match='active classes for the exam'):
        service.create_exam_series('Midterm', 2026, 2, 9, [4])

    query, params = connection.cursor_obj.executed[1]
    assert params == (4, 13, 2026)
    assert 'academic_year_id = %s' in query
    assert 'is_active = true' in query.lower()
    assert connection.rollback_calls == 1


def test_exam_service_disallows_editing_locked_exam():
    connection = RecordingConnection(
        responses=[('one', {'id': 4, 'academic_year_id': 2026, 'is_locked': 1})]
    )
    service = ExamManagementService(connection, school_id=13)

    with pytest.raises(ExamManagementError, match='Unlock the exam series'):
        service.update_exam_series(4, 'Updated Midterm', [8])

    assert connection.rollback_calls == 1
    assert len(connection.cursor_obj.executed) == 1


def test_exam_service_prevents_removing_a_class_with_recorded_marks():
    connection = RecordingConnection(
        responses=[
            ('one', {'id': 4, 'academic_year_id': 2026, 'is_locked': 0}),
            ('all', [{'classID': 9}]),
            ('all', [{'class_id': 8}]),
            ('one', {'class_id': 8, 'display_name': 'Grade 7 A'}),
        ]
    )
    service = ExamManagementService(connection, school_id=13)

    with pytest.raises(ExamManagementError, match='Cannot remove Grade 7 A'):
        service.update_exam_series(4, 'Updated Midterm', [9])

    assert connection.rollback_calls == 1
    assert all('update exam_series set name' not in query.lower() for query, _ in connection.cursor_obj.executed)


def test_exam_service_allows_adding_class_to_exam_with_existing_classes():
    connection = RecordingConnection(
        responses=[
            ('one', {'id': 4, 'academic_year_id': 2026, 'is_locked': 0}),
            ('all', [{'classID': 8}, {'classID': 9}]),
            ('all', [{'class_id': 8}]),
        ]
    )
    service = ExamManagementService(connection, school_id=13)

    assert service.update_exam_series(4, 'Updated Midterm', [8, 9]) is True
    assert connection.commit_calls == 1
    assert connection.rollback_calls == 0
    assert any('insert into exam_classes' in query.lower() for query, _ in connection.cursor_obj.executed)


def test_bulk_marks_roll_back_all_rows_when_any_student_is_not_eligible():
    connection = RecordingConnection(
        responses=[
            ('one', {'id': 4, 'is_locked': 0}),
            ('one', {'class_id': 8, 'allocation_id': 80}),
            ('all', []),
            ('one', None),
        ]
    )
    service = ExamManagementService(connection, school_id=13)

    with pytest.raises(ExamManagementError, match='Student, subject, and exam assignment'):
        service.save_marks_bulk(4, [
            {'student_id': '1001', 'subject_id': 12, 'mark': '71', 'is_absent': False},
            {'student_id': '1002', 'subject_id': 12, 'mark': '88', 'is_absent': False},
        ])

    assert connection.begin_calls == 1
    assert connection.commit_calls == 0
    assert connection.rollback_calls == 1
    assert not any(
        'insert into exam_marks' in query.lower()
        for query, _ in connection.cursor_obj.executed
    )


def test_save_mark_persists_all_remarks_and_commits_once():
    connection = RecordingConnection(
        responses=[
            ('one', {'id': 4, 'is_locked': 0}),
            ('one', {'class_id': 8, 'allocation_id': 80}),
            ('all', []),
            ('one', None),
            ('one', None),
        ]
    )
    service = ExamManagementService(connection, school_id=13)

    assert service.save_mark(
        4, '1001', 12, 71, False, 'Subject remark', 'Class remark', 'Head remark'
    ) is True

    assert connection.commit_calls == 1
    insert_query, insert_params = next(
        (query, params)
        for query, params in connection.cursor_obj.executed
        if 'insert into exam_marks' in query.lower()
    )
    assert insert_params[6:9] == ('Subject remark', 'Class remark', 'Head remark')


def test_exam_subjects_include_class_subjects_for_students_without_enrollments():
    connection = RecordingConnection(
        responses=[
            ('one', {
                'classID': 5, 'display_name': 'Grade 1 A',
                'academic_year_id': 2026, 'exam_academic_year_id': 2026,
            }),
            ('all', [
                {'id': 1, 'code': 'ENG', 'name': 'English'},
                {'id': 2, 'code': 'MTH', 'name': 'Mathematics'},
            ]),
            ('all', [{'subject_id': 1}]),
            ('one', {'count': 1}),
        ]
    )
    service = ExamManagementService(connection, school_id=13)

    subjects = service.get_exam_subjects_for_class(4, 5)

    assert [subject['id'] for subject in subjects] == [1, 2]


@pytest.mark.parametrize('include_historical', [False, True])
def test_exam_subjects_use_individual_enrollments_when_all_students_have_them(
    include_historical,
):
    connection = RecordingConnection(
        responses=[
            ('one', {
                'classID': 5, 'display_name': 'Grade 1 A',
                'academic_year_id': 2026, 'exam_academic_year_id': 2026,
            }),
            ('all', [
                {'id': 1, 'code': 'ENG', 'name': 'English'},
                {'id': 2, 'code': 'MTH', 'name': 'Mathematics'},
            ]),
            ('all', [{'subject_id': 2}]),
            ('one', {'count': 0}),
        ]
    )
    service = ExamManagementService(connection, school_id=13)

    subjects = service.get_exam_subjects_for_class(
        4, 5, include_historical=include_historical
    )

    assert [subject['id'] for subject in subjects] == [2]
    allocation_queries = [
        connection.cursor_obj.executed[index][0]
        for index in (2, 3)
    ]
    assert all(
        ('ca.is_current = TRUE' in query) is (not include_historical)
        for query in allocation_queries
    )


def test_exam_rankings_assign_tied_places_and_exclude_unmarked_students(monkeypatch):
    connection = RecordingConnection()
    service = ExamManagementService(connection, school_id=13)
    classes = [
        {'classID': 5, 'display_name': 'Grade 1 A'},
        {'classID': 6, 'display_name': 'Grade 1 B'},
    ]
    tabulations = {
        5: {'tabulation': [
            {'admno': '1001', 'average': 90, 'total': 180, 'numeric_subjects': 2},
            {'admno': '1002', 'average': 0, 'total': 0, 'numeric_subjects': 0},
        ]},
        6: {'tabulation': [
            {'admno': '1003', 'average': 90, 'total': 90, 'numeric_subjects': 1},
            {'admno': '1004', 'average': 70, 'total': 70, 'numeric_subjects': 1},
        ]},
    }
    monkeypatch.setattr(service, 'get_exam_classes', lambda _exam_id: classes)
    monkeypatch.setattr(
        service,
        'get_class_tabulation',
        lambda _exam_id, class_id: tabulations[class_id],
    )

    rankings = service.get_exam_rankings(4)

    assert [(row['admno'], row['rank']) for row in rankings] == [
        ('1001', 1), ('1003', 1), ('1004', 3),
    ]


def test_class_tabulation_counts_zero_and_missing_as_zero_but_keeps_states(monkeypatch):
    connection = RecordingConnection(
        responses=[
            ('all', [
                {'AdmNo': '1001', 'FName': 'No', 'LName': 'Mark'},
                {'AdmNo': '1002', 'FName': 'Zero', 'LName': 'Score'},
                {'AdmNo': '1003', 'FName': 'Absent', 'LName': 'Learner'},
            ]),
        ]
    )
    service = ExamManagementService(connection, school_id=13)
    class_info = {
        'classID': 5,
        'display_name': 'Grade 1 A',
        'exam_academic_year_id': 2026,
    }
    subject = {'id': 12, 'name': 'Mathematics', 'code': 'MTH'}
    monkeypatch.setattr(service, '_get_exam_class_details', lambda *_args: class_info)
    monkeypatch.setattr(
        service,
        'get_exam_subjects_for_class',
        lambda *_args, **_kwargs: [subject],
    )
    monkeypatch.setattr(
        service,
        'get_marks_for_class_subject',
        lambda *_args: [
            {'AdmNo': '1002', 'mark': 0, 'is_absent': False, 'grade': None},
            {'AdmNo': '1001', 'mark': None, 'is_absent': False, 'grade': None},
            {'AdmNo': '1003', 'mark': None, 'is_absent': True, 'grade': None},
        ],
    )
    monkeypatch.setattr(service, 'get_class_grading_scale_id', lambda _class_id: None)
    monkeypatch.setattr(service, 'get_grade_for_mark', lambda *_args: None)

    class_data = service.get_class_tabulation(4, 5)
    tabulation = class_data['tabulation']

    assert [(row['admno'], row['rank']) for row in tabulation] == [
        ('1001', 1), ('1002', 1), ('1003', 1),
    ]
    assert [row['marks'][0]['state'] for row in tabulation] == [
        'missing', 'scored', 'absent',
    ]
    assert [row['average'] for row in tabulation] == [0, 0, 0]
    assert class_data['eligible_mark_count'] == 3
    assert class_data['entered_mark_count'] == 2


@pytest.mark.parametrize('include_historical', [False, True])
def test_class_tabulation_excludes_unenrolled_subjects_from_learner_average(
    monkeypatch,
    include_historical,
):
    connection = RecordingConnection(
        responses=[
            ('all', [
                {
                    'AdmNo': '1001', 'FName': 'Ada', 'LName': 'One',
                    'allocation_id': 101,
                },
                {
                    'AdmNo': '1002', 'FName': 'Ben', 'LName': 'Two',
                    'allocation_id': 102,
                },
            ]),
            ('all', [
                {'class_allocation_id': 101, 'subject_id': 12},
                {'class_allocation_id': 101, 'subject_id': 13},
                {'class_allocation_id': 102, 'subject_id': 12},
            ]),
        ]
    )
    service = ExamManagementService(connection, school_id=13)
    monkeypatch.setattr(
        service,
        '_get_exam_class_details',
        lambda *_args: {
            'classID': 5,
            'display_name': 'Grade 1 A',
            'exam_academic_year_id': 2026,
        },
    )
    monkeypatch.setattr(
        service,
        'get_exam_subjects_for_class',
        lambda *_args, **_kwargs: [
            {'id': 12, 'name': 'Mathematics', 'code': 'MTH'},
            {'id': 13, 'name': 'Science', 'code': 'SCI'},
        ],
    )

    def marks_for_subject(_exam_id, _class_id, subject_id):
        if subject_id == 12:
            return [
                {'AdmNo': '1001', 'mark': 100, 'is_absent': False, 'grade': 'A'},
                {'AdmNo': '1002', 'mark': 50, 'is_absent': False, 'grade': 'C'},
            ]
        return []

    monkeypatch.setattr(service, 'get_marks_for_class_subject', marks_for_subject)
    monkeypatch.setattr(service, 'get_class_grading_scale_id', lambda _class_id: None)
    monkeypatch.setattr(service, 'get_grade_for_mark', lambda *_args: None)

    class_data = service.get_class_tabulation(
        4, 5, include_historical=include_historical
    )
    students = {
        row['admno']: row for row in class_data['tabulation']
    }
    allocation_queries = [query for query, _params in connection.cursor_obj.executed[:2]]
    assert all(
        ('ca.is_current = TRUE' in query) is (not include_historical)
        for query in allocation_queries
    )

    assert students['1001']['eligible_subjects'] == 2
    assert students['1001']['average'] == 50
    assert students['1002']['eligible_subjects'] == 1
    assert students['1002']['average'] == 50
    assert students['1002']['marks'][1]['state'] == 'ineligible'
    assert class_data['eligible_mark_count'] == 3
    assert class_data['entered_mark_count'] == 2
    subject_stats = {
        row['subject_id']: row for row in class_data['subject_stats']
    }
    assert subject_stats[12]['average'] == 75
    assert subject_stats[12]['eligible_count'] == 2
    assert subject_stats[13]['average'] == 0
    assert subject_stats[13]['missing_count'] == 1
    assert subject_stats[13]['statistics']['eligible_count'] == 1
    assert subject_stats[13]['statistics']['mean'] == 0


def test_report_card_distinguishes_scored_absent_and_missing_marks(monkeypatch):
    connection = RecordingConnection(
        responses=[
            ('one', {'allocation_id': 101, 'class_id': 5}),
            ('all', [
                {'subject_id': 12, 'mark': 0, 'is_absent': False},
                {'subject_id': 13, 'mark': None, 'is_absent': True},
            ]),
        ]
    )
    service = ExamManagementService(connection, school_id=13)
    subjects = [
        {'id': 12, 'name': 'Mathematics', 'code': 'MTH'},
        {'id': 13, 'name': 'English', 'code': 'ENG'},
        {'id': 14, 'name': 'Science', 'code': 'SCI'},
    ]
    monkeypatch.setattr(service, '_get_active_class_subjects', lambda _class_id: subjects)
    monkeypatch.setattr(service, '_get_student_active_subject_ids', lambda _allocation_id: [])
    monkeypatch.setattr(service, 'get_class_grading_scale_id', lambda _class_id: None)
    monkeypatch.setattr(
        service,
        'get_grade_for_mark',
        lambda _mark, _scale_id: {
            'grade': 'E',
            'points': 1,
            'remarks': 'Fail',
            'class_teacher_remarks': 'Needs support',
            'principal_remarks': 'Review',
        },
    )

    result = service.get_student_results('1001', 4)

    allocation_query, allocation_params = connection.cursor_obj.executed[0]
    assert 'e.academic_year_id = ca.academic_year_id' in allocation_query
    assert 'ca.is_current' not in allocation_query
    assert allocation_params == (4, '1001', 13)

    assert [subject['state'] for subject in result['subjects']] == [
        'scored', 'absent', 'missing',
    ]
    assert result['summary'] == {
        'total_marks': 0,
        'mean_mark': 0,
        'mean_grade': 'E',
        'subjects_taken': 3,
        'scored_subjects': 1,
        'absent_subjects': 1,
        'missing_subjects': 1,
        'partial_subjects': 0,
        'absent_components': 0,
        'missing_components': 0,
    }


def test_report_card_resolves_student_from_historical_exam_year(monkeypatch):
    connection = RecordingConnection(responses=[
        ('one', {
            'AdmNo': '1001', 'FName': 'Ada', 'LName': 'Student',
            'class_name': 'Grade 1 A', 'exam_name': 'Term 1', 'term': 1,
            'academic_year': 2025, 'classID': 5,
        }),
    ])
    service = ExamManagementService(connection, school_id=13)
    monkeypatch.setattr(service, 'get_student_results', lambda *_args: {
        'subjects': [], 'summary': {'subjects_taken': 0},
    })
    tabulation_calls = []

    def get_tabulation(*_args, **kwargs):
        tabulation_calls.append(kwargs)
        return {
            'tabulation': [{'admno': '1001', 'rank': 3, 'eligible_subjects': 2}],
        }

    monkeypatch.setattr(service, 'get_class_tabulation', get_tabulation)

    result = service.get_report_card_data('1001', 4)

    query, params = connection.cursor_obj.executed[0]
    assert 'e.academic_year_id = ca.academic_year_id' in query
    assert 'ca.is_current' not in query
    assert params == (4, '1001', 13)
    assert result['info']['academic_year'] == 2025
    assert result['rank'] == 3
    assert result['class_size'] == 1
    assert tabulation_calls == [{'include_historical': True}]


def test_most_improved_handles_previous_exam_without_requested_class(monkeypatch):
    connection = RecordingConnection(responses=[('one', {'id': 3})])
    service = ExamManagementService(connection, school_id=13)
    monkeypatch.setattr(
        service,
        'get_exam_series',
        lambda _exam_id: {
            'created_at': datetime(2026, 3, 1),
            'academic_year_id': 2026,
            'term': 1,
        },
    )
    ranking_calls = []

    def rankings(exam_id, class_id=None, limit=None):
        ranking_calls.append((exam_id, class_id, limit))
        if exam_id == 4:
            return [{
                'admno': '1001', 'name': 'Ada', 'class_name': 'Grade 1 B',
                'average': 80, 'numeric_subjects': 2,
            }]
        return [{
            'admno': '1001', 'name': 'Ada', 'class_name': 'Grade 1 A',
            'average': 70, 'numeric_subjects': 2,
        }]

    monkeypatch.setattr(service, 'get_exam_rankings', rankings)

    improved = service.get_most_improved(4, class_id=6)

    assert improved[0]['improvement'] == 10
    assert ranking_calls == [(4, 6, None), (3, None, None)]


def test_stream_analysis_orders_classes_by_mean_score(monkeypatch):
    connection = RecordingConnection()
    service = ExamManagementService(connection, school_id=13)
    classes = [
        {
            'classID': 5, 'display_name': 'Grade 1 A',
            'class_group_code': 'Grade 1-3', 'stream_code': 'A',
        },
        {
            'classID': 6, 'display_name': 'Grade 1 B',
            'class_group_code': 'Grade 1-3', 'stream_code': 'B',
        },
    ]
    tabulations = {
        5: {'tabulation': [
            {'average': 60, 'numeric_subjects': 1},
            {'average': 40, 'numeric_subjects': 1},
        ]},
        6: {'tabulation': [
            {'average': 90, 'numeric_subjects': 1},
        ]},
    }
    monkeypatch.setattr(service, 'get_exam_classes', lambda _exam_id: classes)
    monkeypatch.setattr(
        service,
        'get_class_tabulation',
        lambda _exam_id, class_id: tabulations[class_id],
    )

    analysis = service.get_stream_performance_comparison(4)

    assert [row['stream'] for row in analysis[0]['streams']] == ['B', 'A']
    assert [row['mean_score'] for row in analysis[0]['streams']] == [90, 50]


def test_grading_save_rejects_overlapping_ranges_before_deleting_existing_rows():
    connection = RecordingConnection(
        responses=[('one', {'id': 2})]
    )
    service = ExamManagementService(connection, school_id=13)

    with pytest.raises(ExamManagementError, match='overlap'):
        service.save_grading_details(2, [
            {'grade': 'A', 'min_mark': '0', 'max_mark': '60', 'points': '4'},
            {'grade': 'B', 'min_mark': '50', 'max_mark': '100', 'points': '3'},
        ])

    assert connection.commit_calls == 0
    assert not any(
        'delete from grading_details' in query.lower()
        for query, _ in connection.cursor_obj.executed
    )


def test_grading_scale_assignments_update_atomically_for_school():
    connection = RecordingConnection(
        responses=[
            ('all', [{'classID': 3}, {'classID': 4}]),
            ('one', {'id': 10}),
        ]
    )
    service = ExamManagementService(connection, school_id=13)

    assert service.assign_scales_to_classes({3: 10, 4: None}) is True

    assert connection.begin_calls == 1
    assert connection.commit_calls == 1
    assert connection.rollback_calls == 0
    updates = [
        params for query, params in connection.cursor_obj.executed
        if 'update classes' in query.lower()
    ]
    assert updates == [(10, 3, 13), (None, 4, 13)]


def test_grading_scale_assignment_rolls_back_when_scale_is_foreign():
    connection = RecordingConnection(
        responses=[
            ('all', [{'classID': 3}]),
            ('one', None),
        ]
    )
    service = ExamManagementService(connection, school_id=13)

    with pytest.raises(ExamManagementError, match='Grading scale not found'):
        service.assign_scales_to_classes({3: 999})

    assert connection.begin_calls == 1
    assert connection.commit_calls == 0
    assert connection.rollback_calls == 1
    assert not any(
        'update classes' in query.lower()
        for query, _ in connection.cursor_obj.executed
    )


def test_school_exam_analytics_aggregate_classes_streams_and_subjects(monkeypatch):
    connection = RecordingConnection()
    service = ExamManagementService(connection, school_id=13)
    exam = {
        'id': 4,
        'name': 'End Term',
        'academic_year_name': 2026,
        'term': 3,
    }
    classes = [
        {
            'classID': 5, 'display_name': 'Grade 1 A',
            'class_group_code': 'Grade 1-3', 'stream_code': 'A',
        },
        {
            'classID': 6, 'display_name': 'Grade 1 B',
            'class_group_code': 'Grade 1-3', 'stream_code': 'B',
        },
    ]
    tabs = {
        5: {
            'tabulation': [
                {
                    'admno': '1001', 'name': 'Ada', 'average': 80, 'total': 160,
                    'numeric_subjects': 2, 'eligible_subjects': 2, 'grade': 'A',
                    'marks': [{
                        'subject_id': 12, 'mark': 90, 'grade': 'A',
                        'is_absent': False, 'state': 'scored',
                    }],
                },
                {
                    'admno': '1002', 'name': 'Ben', 'average': 0, 'total': 0,
                    'numeric_subjects': 0, 'eligible_subjects': 1, 'grade': '-',
                    'marks': [{
                        'subject_id': 12, 'mark': None, 'grade': '-',
                        'is_absent': False, 'state': 'missing',
                    }],
                },
            ],
            'subject_stats': [{
                'subject_id': 12, 'code': 'MAT', 'name': 'Mathematics',
                'count': 1, 'eligible_count': 2, 'entered_count': 1,
                'absent_count': 0, 'absent_component_count': 0,
                'missing_count': 1, 'missing_component_count': 0,
                'average': 45,
            }],
            'eligible_mark_count': 4,
            'entered_mark_count': 3,
        },
        6: {
            'tabulation': [{
                'admno': '1003', 'name': 'Cal', 'average': 90, 'total': 90,
                'numeric_subjects': 1, 'eligible_subjects': 1, 'grade': 'A',
                'marks': [{
                    'subject_id': 12, 'mark': 90, 'grade': 'A',
                    'is_absent': False, 'state': 'scored',
                }],
            }],
            'subject_stats': [{
                'subject_id': 12, 'code': 'MAT', 'name': 'Mathematics',
                'count': 1, 'eligible_count': 1, 'entered_count': 1,
                'absent_count': 0, 'absent_component_count': 0,
                'missing_count': 0, 'missing_component_count': 0,
                'average': 90,
            }],
            'eligible_mark_count': 1,
            'entered_mark_count': 1,
        },
    }
    monkeypatch.setattr(service, 'get_exam_series', lambda _exam_id: exam)
    monkeypatch.setattr(service, 'get_exam_classes', lambda _exam_id: classes)
    monkeypatch.setattr(
        service,
        'get_class_tabulation',
        lambda _exam_id, class_id: tabs[class_id],
    )

    overview = service.get_exam_analytics_overview(4)

    assert overview['class_count'] == 2
    assert overview['student_count'] == 3
    assert overview['scored_student_count'] == 2
    assert overview['mean_score'] == pytest.approx(170 / 3)
    assert overview['grade_distribution'] == {'A': 2}
    assert overview['expected_mark_count'] == 5
    assert overview['entered_mark_count'] == 4
    assert overview['mark_coverage_percent'] == 80
    assert overview['subject_stats'] == [{
        'code': 'MAT',
        'name': 'Mathematics',
        'count': 2,
        'eligible_count': 3,
        'entered_count': 2,
        'absent_count': 0,
        'absent_component_count': 0,
        'missing_count': 1,
        'missing_component_count': 0,
        'average': 60,
        'statistics': {
            'eligible_count': 3,
            'highest': 90.0,
            'lowest': 0.0,
            'mean': pytest.approx(60),
            'median': 90.0,
            'mode': [90.0],
            'variance': pytest.approx(1800),
            'standard_deviation': pytest.approx(42.4264068712),
            'quartiles': {'q1': 45, 'q2': 90, 'q3': 90},
            'distribution': {
                '0-<10': 1, '10-<20': 0, '20-<30': 0, '30-<40': 0,
                '40-<50': 0, '50-<60': 0, '60-<70': 0, '70-<80': 0,
                '80-<90': 0, '90-100': 2,
            },
            'grade_distribution': {'A': 2},
            'pass_percentage': None,
            'pass_threshold': None,
            'denominator_policy': 'eligible learners; ABS and MISSING are zero',
        },
    }]
    assert [row['stream'] for row in overview['stream_comparisons'][0]['streams']] == ['B', 'A']
    assert [row['admno'] for row in overview['top_students']] == [
        '1003', '1001', '1002',
    ]


def test_school_exam_analytics_rejects_exam_not_found_in_active_tenant():
    connection = RecordingConnection()
    service = ExamManagementService(connection, school_id=13)

    with pytest.raises(ExamManagementError, match='Exam series not found for the active school'):
        service.get_exam_analytics_overview(404)
    assert connection.cursor_obj.executed[0][1] == (404, 13)


def test_class_distribution_includes_unmarked_eligible_learners_without_dash_grade(
    monkeypatch,
):
    service = ExamManagementService(RecordingConnection(), school_id=13)
    monkeypatch.setattr(
        service,
        'get_class_tabulation',
        lambda *_args: {
            'tabulation': [
                {'eligible_subjects': 1, 'average': 90, 'grade': 'A'},
                {'eligible_subjects': 1, 'average': 0, 'grade': '-'},
            ],
            'subject_stats': [],
        },
    )

    distribution = service.get_class_performance_distribution(4, 5)

    assert distribution['distribution'] == {'A': 1}
    assert distribution['total_students'] == 2
    assert distribution['mean_score'] == 45


def test_fees_service_scopes_voteheads_query_and_group_join_to_school():
    connection = RecordingConnection(
        responses=[('all', [{'id': 1, 'name': 'Tuition', 'group_name': 'Boarders'}])]
    )
    service = FeesService(connection, school_id=21)

    voteheads = service.get_voteheads(group_id=8)

    assert voteheads == [{'id': 1, 'name': 'Tuition', 'group_name': 'Boarders'}]
    query, params = connection.cursor_obj.executed[0]
    assert params == (21, 8)
    assert 'v.applicable_student_group_id = g.id and v.school_id = g.school_id' in query.lower()
    assert 'v.school_id = %s' in query


def test_fees_service_scopes_recent_payments_and_receipts_register_to_school():
    connection = RecordingConnection(
        responses=[
            ('all', [{'id': 1, 'receipt_no': 'RCP-2026-00001'}]),
            ('all', [{'id': 2, 'receipt_no': 'RCP-2026-00002'}]),
        ]
    )
    service = FeesService(connection, school_id=31)
    service._table_columns_cache = {
        'fee_payments': {'school_id'},
        'fee_receipts': {'school_id'},
    }

    recent = service.get_recent_payments(1001, limit=3)
    register = service.get_receipts_register(start_date='2026-01-01', end_date='2026-12-31', admno=1001, mode='MPESA')

    assert recent == [{'id': 1, 'receipt_no': 'RCP-2026-00001'}]
    assert register == [{'id': 2, 'receipt_no': 'RCP-2026-00002'}]

    recent_query, recent_params = connection.cursor_obj.executed[0]
    register_query, register_params = connection.cursor_obj.executed[1]

    assert recent_params == (1001, 31, 3)
    assert 'fp.school_id = %s' in recent_query
    assert 'fp.id = fr.payment_id and fp.school_id = fr.school_id' in recent_query.lower()

    assert register_params == [31, '2026-01-01', '2026-12-31', 1001, 'MPESA']
    assert 'where fp.school_id = %s' in register_query.lower()
    assert 'fp.id = fr.payment_id and fp.school_id = fr.school_id' in register_query.lower()
    assert 'fp.admno = si.admno and fp.school_id = si.school_id' in register_query.lower()


def test_fees_service_scopes_student_balance_to_school():
    connection = RecordingConnection(
        responses=[('one', {'balance_after': '1250.50'})]
    )
    service = FeesService(connection, school_id=44)

    balance = service.get_student_balance(2002)

    assert str(balance) == '1250.50'
    query, params = connection.cursor_obj.executed[0]
    assert params == (2002, 44)
    assert 'where admno = %s and school_id = %s' in query.lower()


def test_fees_service_defines_no_ledger_balance_as_zero():
    connection = RecordingConnection(responses=[('one', None)])
    service = FeesService(connection, school_id=44)

    assert str(service.get_student_balance(2002)) == '0.00'


def test_student_profile_fee_statement_summary_is_school_scoped():
    connection = RecordingConnection(responses=[('all', [])])
    service = FeesService(connection, school_id=44)

    summary = service.get_student_statement_summary('QA-123')

    assert summary == []
    query, params = connection.cursor_obj.executed[0]
    normalized_query = ' '.join(query.lower().split())
    assert 'where fl.admno = %s and fl.school_id = %s' in normalized_query
    assert params == ['QA-123', 44]
