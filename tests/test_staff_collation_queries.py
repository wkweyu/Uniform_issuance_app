from blueprints.payroll.services import PayrollService
from blueprints.staff.services import StaffService


class RecordingCursor:
    def __init__(self):
        self.executed = []

    def execute(self, query, params=()):
        self.executed.append(query)

    def fetchall(self):
        return []

    def fetchone(self):
        return {'count': 0}


class RecordingConnection:
    def __init__(self):
        self.recording_cursor = RecordingCursor()

    def cursor(self, *_args, **_kwargs):
        return self.recording_cursor


def _normalized_staff_id_comparisons(query):
    return (
        'CONVERT(' in query
        and 'USING utf8mb4) COLLATE utf8mb4_unicode_ci' in query
    )


def test_staff_directory_and_reconciliation_normalize_cross_table_ids():
    connection = RecordingConnection()
    service = StaffService(connection, 1, 1)

    service.list_staff()
    assert _normalized_staff_id_comparisons(connection.recording_cursor.executed[-1])

    service.reconciliation_summary()
    reconciliation_queries = connection.recording_cursor.executed[1:]
    cross_comparison_queries = [
        query for query in reconciliation_queries
        if 'JOIN staff s' in query or 'CONVERT(u.StaffID' in query
    ]
    assert len(cross_comparison_queries) == 3
    assert all(
        _normalized_staff_id_comparisons(query)
        for query in cross_comparison_queries
    )


def test_payroll_staff_joins_normalize_cross_table_ids():
    connection = RecordingConnection()
    service = PayrollService(connection, 1)

    service.get_employees()
    service.get_staff_not_on_payroll()

    assert len(connection.recording_cursor.executed) == 2
    assert all(
        _normalized_staff_id_comparisons(query)
        for query in connection.recording_cursor.executed
    )
