from blueprints.classes.services import ClassManagementService


class Cursor:
    def __init__(self):
        self.executed = []

    def execute(self, query, params=()):
        self.executed.append((query, params))

    def fetchone(self):
        return {'userNo': 17}

    def fetchall(self):
        return [{'userNo': 17, 'username': 'legacy.teacher', 'StaffID': 'T017'}]


class Connection:
    def __init__(self):
        self.recording_cursor = Cursor()

    def cursor(self, *_args, **_kwargs):
        return self.recording_cursor


def test_teacher_picker_preserves_live_behavior_when_school_has_no_teacher_grants():
    connection = Connection()
    service = ClassManagementService(connection, school_id=9)

    teachers = service.get_active_teachers()

    query, params = connection.recording_cursor.executed[-1]
    normalized = ' '.join(query.lower().split())
    assert teachers[0]['userNo'] == 17
    assert params == (9,)
    assert 'u.access_flag = 1 and u.school_id = %s' in normalized
    assert 'not exists (select 1 from user_module_access configured' in normalized
    assert "configured.module_code in ('classes', 'exams')" in normalized
    assert "ss.status = 'active' and ss.is_teacher = 1" in normalized
    assert "uma.module_code = 'classes'" in normalized
    assert "uma.module_code = 'exams'" in normalized


def test_teacher_validation_uses_same_legacy_compatibility_gate():
    connection = Connection()
    service = ClassManagementService(connection, school_id=9)

    service._assert_teacher_belongs_to_school(17)

    query, params = connection.recording_cursor.executed[-1]
    normalized = ' '.join(query.lower().split())
    assert params == (17, 9)
    assert 'not exists (select 1 from user_module_access configured' in normalized
    assert "configured.module_code in ('classes', 'exams')" in normalized
    assert "ss.status = 'active' and ss.is_teacher = 1" in normalized
