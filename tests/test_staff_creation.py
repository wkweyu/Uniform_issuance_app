import pytest
from flask import Flask

from blueprints.staff.routes import _parse_staff_csv, bulk_import_template
from blueprints.staff.services import StaffError


def test_staff_csv_accepts_legacy_ids_and_blank_ids_for_generation():
    rows, errors = _parse_staff_csv(
        b'staff_id,surname,firstname,staff_type,job_title,start_date\n'
        b'LEGACY-44,Otieno,Ada,teacher,Science Teacher,2026-01-15\n'
        b',Njeri,Wanjiku,support,Bursar,\n'
    )

    assert not errors
    assert rows[0][1]['staff_id'] == 'LEGACY-44'
    assert rows[0][2] == 'teacher'
    assert rows[1][1]['staff_id'] == ''
    assert rows[1][2] == 'support'


def test_staff_csv_supports_common_header_aliases_and_default_support_type():
    rows, errors = _parse_staff_csv(
        b'StaffID,Last_Name,First_Name,Position\n'
        b'OLD-2,Kamau,Peter,Driver\n'
    )

    assert not errors
    assert rows[0][1]['staff_id'] == 'OLD-2'
    assert rows[0][1]['job_title'] == 'Driver'
    assert rows[0][2] == 'support'


def test_staff_csv_reports_invalid_type_and_requires_name_headers():
    rows, errors = _parse_staff_csv(
        b'surname,firstname,staff_type\n'
        b'Kariuki,Mina,contractor\n'
    )
    assert rows == []
    assert errors == [(2, 'staff_type must be teacher or support')]

    with pytest.raises(StaffError, match='surname and firstname'):
        _parse_staff_csv(b'staff_id,job_title\nX1,Teacher\n')


def test_bulk_import_template_download_has_expected_csv_headers():
    app = Flask(__name__)
    with app.app_context():
        response = bulk_import_template.__wrapped__()

    assert response.mimetype == 'text/csv'
    assert response.headers['Content-Disposition'].endswith('staff_import_template.csv')
    assert response.get_data(as_text=True).strip() == (
        'staff_id,surname,firstname,initials,phone1,phone2,job_title,department,staff_type,start_date'
    )
