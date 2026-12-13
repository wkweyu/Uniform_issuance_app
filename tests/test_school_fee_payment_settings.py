from types import SimpleNamespace

import core.db
from flask import render_template, url_for
from models import School


class SchoolProfileCursor:
    def __init__(self):
        self.executed = []

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return None

    def execute(self, query, params):
        self.executed.append((query, params))

    def fetchone(self):
        return {'school_id': 3, 'school_name': 'Test School', 'logo': ''}


class SchoolProfileConnection:
    def __init__(self):
        self.cursor_obj = SchoolProfileCursor()
        self.commit_calls = 0
        self.closed = False

    def cursor(self, *_args, **_kwargs):
        return self.cursor_obj

    def commit(self):
        self.commit_calls += 1

    def close(self):
        self.closed = True


def test_school_profile_saves_editable_payment_details(client, app, db_session, monkeypatch):
    school = School(name='Test School', code='TEST')
    db_session.add(school)
    db_session.commit()
    connection = SchoolProfileConnection()
    monkeypatch.setattr(core.db, 'get_db_connection', lambda: connection)

    with client.session_transaction() as state:
        state['userNo'] = 5
        state['school_id'] = school.id
        state['is_admin'] = True
        state['logged_in'] = True

    response = client.post('/school_profile', data={
        'school_name': 'Test School',
        'currency': 'KES',
        'bank_name': 'Test Bank',
        'bank_branch': 'Main Branch',
        'bank_account_name': 'Test School Fees',
        'bank_account_number': '001234567',
        'paybill_number': '123456',
        'paybill_account': 'Admission number',
        'payment_instructions': 'Use the student admission number as reference.',
    })

    update_query, params = connection.cursor_obj.executed[1]
    assert response.status_code == 302
    assert 'bank_name=%s' in update_query
    assert 'payment_instructions=%s' in update_query
    assert params[7:14] == (
        'Test Bank', 'Main Branch', 'Test School Fees', '001234567',
        '123456', 'Admission number',
        'Use the student admission number as reference.',
    )
    assert connection.commit_calls == 1
    assert connection.closed


def test_fee_structure_print_includes_configured_payment_details(app):
    school = SimpleNamespace(
        school_name='Test School',
        school_logo='',
        school_address='P.O. Box 100',
        school_phone='0700000000',
        school_email='fees@example.test',
        school_website='',
        school_currency='KES',
        bank_name='Test Bank',
        bank_branch='Main Branch',
        bank_account_name='Test School Fees',
        bank_account_number='001234567',
        paybill_number='123456',
        paybill_account='Admission number',
        payment_instructions='Include the admission number as reference.',
    )
    with app.test_request_context('/admin/fees/structures/card'):
        html = render_template(
            'fee_structure_card.html',
            is_pdf=True,
            school=school,
            data={1: {'name': 'Tuition', 'terms': {1: 1000}, 'yearly': 1000}},
            terms=[{'id': 1, 'term_number': 1}],
            years=[{'id': 10, 'year': 2027}],
            year_id=10,
            group_code='Grade 1-3',
            class_id=10,
            category='General',
            sponsor_id=1,
            sponsor_name='KTDA',
            selected_label='Grade 1 - Stream E',
            is_locked=False,
            back_url=url_for('fees.fees_dashboard'),
        )

    assert 'Test Bank' in html
    assert '001234567' in html
    assert '123456' in html
    assert 'Include the admission number as reference.' in html
