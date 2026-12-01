"""Baseline tests for Student Module (StudentService layer)."""
from decimal import Decimal
import pytest
from blueprints.students.services import StudentService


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