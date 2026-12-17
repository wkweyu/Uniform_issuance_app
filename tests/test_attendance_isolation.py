from datetime import date
import sqlite3

import pytest

from blueprints.attendance.services import AttendanceService


class RecordingCursor:
    def __init__(self, responses=None):
        self.responses = list(responses or [])
        self.executed = []
        self.lastrowid = 0

    def execute(self, query, params=None):
        self.executed.append((query, params))

    def fetchone(self):
        if not self.responses:
            return None
        response_type, value = self.responses.pop(0)
        if response_type != 'one':
            raise AssertionError(f'Expected fetchone response, got {response_type}')
        return value

    def fetchall(self):
        if not self.responses:
            return []
        response_type, value = self.responses.pop(0)
        if response_type != 'all':
            raise AssertionError(f'Expected fetchall response, got {response_type}')
        return value


class RecordingConnection:
    def __init__(self, responses=None):
        self.cursor_obj = RecordingCursor(responses=responses)
        self.begin_calls = 0
        self.commit_calls = 0
        self.rollback_calls = 0

    def cursor(self, *_args, **_kwargs):
        return self.cursor_obj

    def begin(self):
        self.begin_calls += 1

    def commit(self):
        self.commit_calls += 1

    def rollback(self):
        self.rollback_calls += 1


def test_attendance_register_query_is_school_scoped():
    connection = RecordingConnection(
        responses=[
            ('one', {'classID': 5, 'display_name': 'Grade 4 A'}),
            ('all', [{'student_id': 1001, 'full_name': 'Jane Doe', 'status': 'present', 'remarks': ''}]),
        ]
    )
    service = AttendanceService(connection, school_id=44)

    rows = service.get_class_attendance_register(5, '2026-04-03')

    assert rows == [{'student_id': 1001, 'full_name': 'Jane Doe', 'status': 'present', 'remarks': ''}]
    class_query, class_params = connection.cursor_obj.executed[0]
    register_query, register_params = connection.cursor_obj.executed[1]

    assert class_params == (5, 44)
    assert 'where classid = %s and school_id = %s' in class_query.lower()
    assert register_params == ('2026-04-03', 5, 44)
    assert 'ca.school_id = s.school_id' in register_query
    assert 'ca.class_id = c.classid' in register_query.lower()
    assert 'a.school_id = s.school_id' in register_query
    assert 'left join student_attendance a' in register_query.lower()
    assert 'where ca.class_id = %s' in register_query.lower()
    assert 'and ca.school_id = %s' in register_query.lower()


def test_attendance_record_rejects_foreign_student_membership_before_transaction():
    connection = RecordingConnection(
        responses=[
            ('one', {'classID': 5, 'display_name': 'Grade 4 A'}),
            ('all', [{'student_id': 1001}]),
        ]
    )
    service = AttendanceService(connection, school_id=44)

    with pytest.raises(ValueError, match='One or more students do not belong to the selected class for the active school'):
        service.record_attendance(
            5,
            '2026-04-03',
            [
                {'student_id': 1001, 'status': 'present', 'remarks': ''},
                {'student_id': 1002, 'status': 'absent', 'remarks': 'Sick'},
            ],
            9,
        )

    assert connection.begin_calls == 0
    membership_query, membership_params = connection.cursor_obj.executed[1]
    assert membership_params == [5, 44, 1001, 1002]
    assert 'from class_allocation' in membership_query.lower()
    assert 'school_id = %s' in membership_query.lower()


def test_attendance_summary_query_is_school_scoped():
    connection = RecordingConnection(
        responses=[
            ('one', {'classID': 5, 'display_name': 'Grade 4 A'}),
            ('all', [{'attendance_date': date(2026, 4, 3), 'class_name': 'Grade 4 A', 'status': 'absent', 'total_students': 3}]),
        ]
    )
    service = AttendanceService(connection, school_id=44)

    rows = service.get_attendance_summary('2026-04-01', '2026-04-03', class_id=5)

    assert rows == [{'attendance_date': date(2026, 4, 3), 'class_name': 'Grade 4 A', 'status': 'absent', 'total_students': 3}]
    summary_query, summary_params = connection.cursor_obj.executed[1]
    assert summary_params == [44, '2026-04-01', '2026-04-03', 5]
    assert 'a.school_id = c.school_id' in summary_query
    assert 'from student_attendance a' in summary_query.lower()
    assert 'where a.school_id = %s' in summary_query.lower()
    assert 'and a.class_id = %s' in summary_query.lower()


def test_student_attendance_counts_and_recent_rows_are_school_scoped_and_date_filtered():
    connection = RecordingConnection(
        responses=[
            ('all', [
                {'status': 'absent', 'total_records': 2},
                {'status': 'late', 'total_records': 1},
                {'status': 'present', 'total_records': 5},
            ]),
            ('all', [
                {
                    'id': 18,
                    'attendance_date': date(2026, 4, 3),
                    'class_name': 'Grade 4 A',
                    'status': 'absent',
                    'remarks': 'Sick',
                },
            ]),
        ]
    )
    service = AttendanceService(connection, school_id=44)

    result = service.get_student_attendance(
        1001, start_date='2026-04-01', end_date='2026-04-03', limit=30
    )

    assert result == {
        'counts': {'present': 5, 'absent': 2, 'late': 1, 'excused': 0},
        'total_records': 8,
        'records': [{
            'id': 18,
            'attendance_date': date(2026, 4, 3),
            'class_name': 'Grade 4 A',
            'status': 'absent',
            'remarks': 'Sick',
        }],
    }

    summary_query, summary_params = connection.cursor_obj.executed[0]
    history_query, history_params = connection.cursor_obj.executed[1]
    for query in (summary_query, history_query):
        assert 'a.school_id = s.school_id' in query
        assert 'a.school_id = c.school_id' in query
        assert 'a.school_id = %s' in query
        assert 'a.student_id = %s' in query
    assert summary_params == [44, 1001, '2026-04-01', '2026-04-03']
    assert history_params == [44, 1001, '2026-04-01', '2026-04-03', 30]
    assert 'group by a.status' in summary_query.lower()
    assert 'order by a.attendance_date desc, a.id desc' in history_query.lower()
    assert 'limit %s' in history_query.lower()


def test_student_profile_attendance_matches_selected_students_report_contribution():
    class SQLiteCursor:
        def __init__(self, cursor):
            self.cursor = cursor

        def execute(self, query, params=None):
            return self.cursor.execute(query.replace('%s', '?'), params or ())

        def fetchone(self):
            row = self.cursor.fetchone()
            return dict(row) if row is not None else None

        def fetchall(self):
            return [dict(row) for row in self.cursor.fetchall()]

    class SQLiteConnection:
        def __init__(self):
            self.db = sqlite3.connect(':memory:')
            self.db.row_factory = sqlite3.Row

        def cursor(self):
            return SQLiteCursor(self.db.cursor())

    connection = SQLiteConnection()
    connection.db.executescript(
        """
        CREATE TABLE student_attendance (
            id INTEGER PRIMARY KEY,
            school_id INTEGER,
            class_id INTEGER,
            student_id INTEGER,
            attendance_date TEXT,
            status TEXT,
            remarks TEXT
        );
        CREATE TABLE studentinfo (AdmNo INTEGER, school_id INTEGER);
        CREATE TABLE classes (classID INTEGER, school_id INTEGER, display_name TEXT);
        INSERT INTO studentinfo VALUES (1001, 44), (1001, 45), (1002, 44);
        INSERT INTO classes VALUES (5, 44, 'Grade 4 A'), (5, 45, 'Other School');
        INSERT INTO student_attendance VALUES
            (1, 44, 5, 1001, '2026-04-01', 'present', ''),
            (2, 44, 5, 1001, '2026-04-03', 'absent', 'Sick'),
            (3, 44, 5, 1001, '2026-04-04', 'late', 'Outside selected range'),
            (4, 45, 5, 1001, '2026-04-02', 'absent', 'Other school'),
            (5, 44, 5, 1002, '2026-04-01', 'present', 'Another learner');
        """
    )
    service = AttendanceService(connection, school_id=44)

    report = service.get_attendance_summary('2026-04-01', '2026-04-03', class_id=5)
    profile = service.get_student_attendance(
        1001, start_date='2026-04-01', end_date='2026-04-03', limit=30
    )

    report_counts = {}
    for row in report:
        report_counts[row['status']] = report_counts.get(row['status'], 0) + row['total_students']

    assert report_counts == {'present': 2, 'absent': 1}
    assert profile['counts'] == {'present': 1, 'absent': 1, 'late': 0, 'excused': 0}
    assert profile['total_records'] == 2
    assert [row['id'] for row in profile['records']] == [2, 1]
