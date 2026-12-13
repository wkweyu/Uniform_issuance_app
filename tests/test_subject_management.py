from blueprints.classes.services import ClassManagementService, ValidationError
import pytest


class SubjectCursor:
    def __init__(self, columns=None):
        self.columns = columns or {
            'subjectNo', 'school_id', 'subjectName', 'code', 'is_active',
        }
        self.executed = []
        self._rows = []
        self.rowcount = 1
        self.lastrowid = 41

    def execute(self, query, params=()):
        self.executed.append((query, params))
        if 'information_schema.columns' in query:
            self._rows = [{'column_name': column} for column in self.columns]
        elif query.lstrip().upper().startswith('SELECT'):
            self._rows = [] if 'LIMIT 1' in query or 'WHERE `subjectNo` = %s' in query else []
            if 'WHERE `subjectNo` = %s AND school_id = %s' in query:
                self._rows = [{'id': params[0]}]

    def fetchall(self):
        return self._rows

    def fetchone(self):
        return self._rows[0] if self._rows else None


class SubjectConnection:
    def __init__(self, columns=None):
        self.cursor_obj = SubjectCursor(columns)
        self.commits = 0

    def cursor(self, *_args, **_kwargs):
        return self.cursor_obj

    def commit(self):
        self.commits += 1


def test_subject_create_update_and_status_are_school_scoped():
    connection = SubjectConnection()
    service = ClassManagementService(connection, school_id=17)

    assert service.create_subject('Mathematics', 'MAT') == 41
    insert_query, insert_params = connection.cursor_obj.executed[-1]
    assert 'INSERT INTO subjects' in insert_query
    assert insert_params == (17, 'Mathematics', 'MAT', 1)

    service.update_subject(41, 'Mathematics and Numeracy', 'MAT')
    update_query, update_params = connection.cursor_obj.executed[-1]
    assert 'WHERE `subjectNo` = %s AND school_id = %s' in update_query
    assert update_params == ('Mathematics and Numeracy', 'MAT', 41, 17)

    service.set_subject_active(41, False)
    status_query, status_params = connection.cursor_obj.executed[-1]
    assert 'UPDATE subjects SET `is_active` = %s' in status_query
    assert status_params == (0, 41, 17)
    assert connection.commits == 3


def test_active_subject_list_filters_deactivated_rows():
    connection = SubjectConnection()
    service = ClassManagementService(connection, school_id=17)

    service.get_active_subjects()

    query, params = connection.cursor_obj.executed[-1]
    assert 'COALESCE(`is_active`, 1) = 1' in query
    assert params == (17,)


def test_subject_crud_supports_legacy_id_and_name_columns():
    connection = SubjectConnection({'id', 'school_id', 'name'})
    service = ClassManagementService(connection, school_id=17)

    service.get_active_subjects()

    query, params = connection.cursor_obj.executed[-1]
    assert 'SELECT `id` AS id' in query
    assert "'' AS code" in query
    assert '`name` AS name' in query
    assert params == (17,)


def test_subject_names_are_validated():
    service = ClassManagementService(SubjectConnection(), school_id=17)
    with pytest.raises(ValidationError, match='Subject name is required'):
        service.create_subject('  ', 'MAT')
