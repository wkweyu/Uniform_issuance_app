from datetime import date, datetime, timezone
from flask import g, current_app
from core.audit import audit_log
from core.tenancy import require_current_school_id
from core.student_class_history import record_student_class_movement

STUDENT_DATA_QUALITY_ISSUES = (
    ('first_name', 'Missing first name', 'missing_first_name'),
    ('surname', 'Missing surname', 'missing_surname'),
    ('gender', 'Missing gender', 'missing_gender'),
    ('category', 'Missing student category', 'missing_category'),
    ('guardian_contact', 'Missing guardian record or primary phone', 'missing_guardian_contact'),
    ('class_allocation', 'Missing or unresolved class placement', 'missing_class_allocation'),
    ('potential_duplicate', 'Potential duplicate birth certificate', 'potential_duplicate'),
)


def display_student_status(value):
    """Display the existing binary blocked flag consistently across Student pages.

    Empty legacy values follow the established toggle semantics and mean
    Active. Unknown non-empty values are returned as stored for review.
    """
    raw_value = str(value or '').strip()
    normalized = raw_value.upper()
    if normalized in {'YES', '1', 'TRUE'}:
        return 'Blocked'
    if normalized in {'NO', '0', 'FALSE', ''}:
        return 'Active'
    return raw_value


def format_admission_register_date(value):
    """Format stored admission-date values without discarding meaningful time."""
    if value is None or (isinstance(value, str) and value.strip() in ('', '-')):
        return 'Not recorded'

    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, date):
        return value.strftime('%d %b %Y')
    else:
        raw_value = str(value).strip()
        if not raw_value:
            return 'Not recorded'
        try:
            parsed = datetime.fromisoformat(
                raw_value[:-1] + '+00:00' if raw_value.endswith('Z') else raw_value
            )
        except ValueError:
            try:
                return date.fromisoformat(raw_value).strftime('%d %b %Y')
            except ValueError:
                # Keep unexpected legacy data visible for administrative review.
                return raw_value

    formatted = parsed.strftime('%d %b %Y')
    has_time = parsed.time().replace(tzinfo=None) != datetime.min.time()
    if has_time or parsed.tzinfo is not None:
        time_format = '%H:%M:%S' if parsed.second or parsed.microsecond else '%H:%M'
        formatted += ', ' + parsed.strftime(time_format)
        if parsed.tzinfo is not None:
            offset = parsed.strftime('%z')
            if len(offset) == 5:
                offset = f'{offset[:3]}:{offset[3:]}'
            if offset:
                formatted += f' {offset}'
    return formatted


def build_profile_activity_timeline(
    admission_date=None,
    academic_history=None,
    payment_history=None,
    uniform_history=None,
    subjects=None,
    attendance_records=None,
    status_history=None,
    include_attendance=False,
    include_status_history=False,
    limit=50,
):
    """Combine already-loaded profile history without issuing more queries.

    Only events with a recorded date are included. Attendance and status-change
    detail is included only for the same admin audience that can already see
    those records on the profile.
    """
    try:
        limit = max(1, min(int(limit), 100))
    except (TypeError, ValueError):
        limit = 50

    events = []

    def clean_text(value):
        return '' if value is None else str(value).strip()

    def parse_timestamp(value):
        if isinstance(value, datetime):
            parsed = value
        elif isinstance(value, date):
            parsed = datetime.combine(value, datetime.min.time())
        else:
            value = str(value or '').strip()
            if not value:
                return None
            try:
                parsed = datetime.fromisoformat(value[:-1] + '+00:00' if value.endswith('Z') else value)
            except (TypeError, ValueError):
                return None
        if parsed.tzinfo is not None:
            parsed = parsed.astimezone(timezone.utc).replace(tzinfo=None)
        return parsed

    def add_event(occurred_at, source, title, details='', reference=None, amount=None):
        sort_at = parse_timestamp(occurred_at)
        if sort_at is None:
            return
        events.append({
            'occurred_at': sort_at,
            'source': source,
            'title': title,
            'details': details,
            'reference': reference,
            'amount': amount,
            '_sort_at': sort_at,
        })

    if admission_date:
        add_event(admission_date, 'Admissions', 'Student admitted')

    for record in (academic_history or ())[:limit]:
        class_name = clean_text(record.get('class_name'))
        year = record.get('thisYear')
        class_group = clean_text(record.get('class_group'))
        history_type = clean_text(record.get('history_type')).lower()
        from_class = clean_text(record.get('from_class_name'))
        to_class = clean_text(record.get('to_class_name'))
        details = ' · '.join(str(value) for value in (year, class_group, record.get('reason')) if value not in (None, ''))
        if history_type == 'movement':
            title = f'Class moved: {from_class} → {to_class}' if from_class and to_class else f'Class changed: {class_name}'
        else:
            title = f'Class placement: {class_name}' if class_name else 'Class placement recorded'
        add_event(
            record.get('AllcDate'), 'Academics',
            title, details,
        )

    for payment in (payment_history or ())[:limit]:
        status = str(payment.get('status') or '').strip().upper()
        title = 'Fee payment recorded' if status in ('', 'COMPLETED', 'SUCCESS', 'PAID') else f'Fee payment {status.lower()}'
        reference = payment.get('rcptno') or payment.get('receipt_no')
        details = ' · '.join(str(value) for value in (
            reference,
            payment.get('payment_mode'),
            payment.get('fncYear'),
        ) if value not in (None, ''))
        add_event(
            payment.get('date_of_payment') or payment.get('date'),
            'Fees', title, details, reference,
            payment.get('amount_paid') if payment.get('amount_paid') is not None else payment.get('amount'),
        )

    for receipt in (uniform_history or ())[:limit]:
        reference = receipt.get('receipt_no')
        add_event(
            receipt.get('issued_on'), 'Uniforms', 'Uniforms issued',
            f'Receipt {reference}' if reference else '', reference, receipt.get('total'),
        )

    for subject in (subjects or ())[:limit]:
        subject_name = clean_text(subject.get('subject_name'))
        subject_code = clean_text(subject.get('subject_code'))
        add_event(
            subject.get('enrollment_date'), 'Academics',
            f'Subject enrolled: {subject_name}' if subject_name else 'Subject enrollment recorded',
            f'Code {subject_code}' if subject_code else '',
        )

    if include_attendance:
        for record in (attendance_records or ())[:limit]:
            status = str(record.get('status') or 'Not recorded').replace('_', ' ').title()
            class_name = clean_text(record.get('class_name'))
            add_event(
                record.get('attendance_date'), 'Attendance', f'Attendance marked: {status}', class_name,
            )

    if include_status_history:
        for record in (status_history or ())[:limit]:
            previous_status = str(record.get('previous_status') or 'Unknown').title()
            new_status = str(record.get('new_status') or 'Unknown').title()
            details = clean_text(record.get('reason'))
            actor = record.get('changed_by')
            if actor not in (None, ''):
                details = ' · '.join(value for value in (details, f'Officer #{actor}') if value)
            add_event(
                record.get('effective_at'), 'Student Status',
                f'Status changed: {previous_status} → {new_status}', details,
            )

    events.sort(key=lambda event: event['_sort_at'], reverse=True)
    for event in events:
        event.pop('_sort_at', None)
    return events[:limit]


def normalize_bulk_admission_row(row):
    """Normalize CSV admission values and report required fields from manual admission."""
    values = {
        'admno': str(row.get('admno') or '').strip(),
        'fname': str(row.get('fname') or '').strip(),
        'mname': str(row.get('mname') or '').strip(),
        'lname': str(row.get('lname') or '').strip(),
        'parent_phone': str(row.get('parent_phone') or '').strip(),
    }
    errors = []

    if not values['admno']:
        errors.append('Missing admission number')
    if not values['fname']:
        errors.append('Missing first name')
    if not values['lname']:
        errors.append('Missing surname')

    gender_input = str(row.get('gender') or '').strip().casefold()
    values['gender'] = {'m': 'M', 'male': 'M', 'f': 'F', 'female': 'F'}.get(gender_input, '')
    if not gender_input:
        errors.append('Select gender')
    elif not values['gender']:
        errors.append('Invalid gender (use M or F)')

    category_input = str(row.get('category') or '').strip().casefold()
    category_values = {
        'day': 'Day', 'day scholar': 'Day',
        'boarding': 'Boarding',
        'transport': 'Transport', 'day + transport': 'Transport',
    }
    values['category'] = category_values.get(category_input, '')
    if not category_input:
        errors.append('Select student category')
    elif not values['category']:
        errors.append('Invalid student category')

    class_value = str(row.get('class_id') or '').strip()
    try:
        values['class_id'] = int(class_value)
        if values['class_id'] <= 0:
            raise ValueError
    except (TypeError, ValueError):
        values['class_id'] = None
        errors.append('Select a valid class')

    route_value = str(row.get('route_id') or '').strip()
    values['route_id'] = int(route_value) if route_value.isdigit() and int(route_value) > 0 else None
    if not values['parent_phone']:
        errors.append('Enter primary guardian phone')
    if values['category'] == 'Transport' and not values['route_id']:
        errors.append('Select a transport route')
    if values['category'] != 'Transport':
        values['route_id'] = None

    return values, errors

class StudentService:
    _ADMISSION_NUMBER_LOCK_NAME = 'uniform_issuance_admission_number'
    _ADMISSION_NUMBER_LOCK_TIMEOUT = 10

    def __init__(self, connection, school_id=None):
        self.connection = connection
        self.school_id = school_id or require_current_school_id()

    @staticmethod
    def _has_reference(value):
        return value not in (None, '', 0, '0')

    def get_academic_year_options(self):
        cursor = self.connection.cursor()
        cursor.execute("""
            SELECT year, name, is_current
            FROM academic_years
            WHERE school_id = %s
            ORDER BY year DESC
        """, (self.school_id,))
        return cursor.fetchall()

    def get_classes(self, academic_year=None):
        cursor = self.connection.cursor()
        if academic_year:
            cursor.execute("""
                SELECT DISTINCT
                    COALESCE(NULLIF(TRIM(c.display_name), ''), TRIM(c.class_name)) AS display_name,
                    COALESCE(NULLIF(TRIM(c.display_name), ''), TRIM(c.class_name)) AS class_name
                FROM classes c
                LEFT JOIN academic_years class_year
                    ON class_year.id = c.academic_year_id
                    AND class_year.school_id = c.school_id
                WHERE c.school_id = %s
                  AND (
                    class_year.year = %s
                    OR EXISTS (
                        SELECT 1
                        FROM class_allocation year_allocation
                        JOIN academic_years allocation_year
                            ON allocation_year.id = year_allocation.academic_year_id
                            AND allocation_year.school_id = year_allocation.school_id
                        WHERE year_allocation.school_id = c.school_id
                          AND year_allocation.class_id = c.classID
                          AND allocation_year.year = %s
                    )
                    OR EXISTS (
                        SELECT 1
                        FROM classallocation legacy_year_allocation
                        WHERE legacy_year_allocation.school_id = c.school_id
                          AND legacy_year_allocation.classID = c.classID
                          AND legacy_year_allocation.thisYear = %s
                    )
                  )
                ORDER BY display_name
            """, (self.school_id, academic_year, academic_year, academic_year))
            return cursor.fetchall()

        cursor.execute("""
            SELECT DISTINCT
                COALESCE(NULLIF(TRIM(display_name), ''), TRIM(class_name)) AS display_name,
                MIN(classID) AS classID
            FROM classes
            WHERE is_active = TRUE AND school_id = %s
            GROUP BY COALESCE(NULLIF(TRIM(display_name), ''), TRIM(class_name))
            ORDER BY display_name
        """, (self.school_id,))
        return cursor.fetchall()

    def get_admission_register_classes(self):
        """Include archived classes so historical admissions remain filterable."""
        cursor = self.connection.cursor()
        cursor.execute("""
            SELECT DISTINCT
                COALESCE(NULLIF(TRIM(display_name), ''), TRIM(class_name)) AS display_name
            FROM classes
            WHERE school_id = %s
              AND COALESCE(NULLIF(TRIM(display_name), ''), TRIM(class_name)) IS NOT NULL
              AND COALESCE(NULLIF(TRIM(display_name), ''), TRIM(class_name)) != ''
            ORDER BY display_name
        """, (self.school_id,))
        return cursor.fetchall()

    def get_transport_routes(self):
        cursor = self.connection.cursor()
        cursor.execute("""SELECT tr.id, tr.name, tr.amount FROM transport_routes tr
            JOIN buses b ON b.id = tr.bus_id AND b.school_id = tr.school_id
            JOIN school_staff ds ON ds.id=b.driver_membership_id AND ds.school_id=b.school_id
            JOIN school_staff cds ON cds.id=b.co_driver_membership_id AND cds.school_id=b.school_id
            WHERE tr.is_active = TRUE AND tr.school_id = %s AND b.active = 1
              AND b.driver_membership_id<>b.co_driver_membership_id
              AND LOWER(ds.status)='active' AND ds.is_teacher=0 AND LOWER(TRIM(COALESCE(ds.department,'')))='transport'
              AND LOWER(cds.status)='active' AND cds.is_teacher=0 AND LOWER(TRIM(COALESCE(cds.department,'')))='transport'
            ORDER BY tr.name""", (self.school_id,))
        return cursor.fetchall()

    def search_students(self, query, limit=15):
        search_text = (query or '').strip()
        normalized_search = ' '.join(search_text.split()).lower().replace(' ', '')
        pattern = f"%{search_text}%"
        normalized_pattern = f"%{normalized_search}%"
        cursor = self.connection.cursor()
        cursor.execute("""
                 SELECT si.AdmNo,
                     si.FName,
                     si.SName,
                     CONCAT_WS(' ', COALESCE(si.FName, ''), COALESCE(si.MName, ''), COALESCE(si.SName, '')) AS name,
                     c.display_name as class_name
            FROM studentinfo si
                        LEFT JOIN class_allocation ca ON si.AdmNo = ca.student_id AND ca.is_current = TRUE AND si.school_id = ca.school_id
                        LEFT JOIN classes c ON ca.class_id = c.classID AND ca.school_id = c.school_id
            WHERE si.school_id = %s
              AND (
                    si.AdmNo LIKE %s
                    OR LOWER(CONCAT_WS(' ', COALESCE(si.FName, ''), COALESCE(si.MName, ''), COALESCE(si.SName, ''))) LIKE %s
                    OR REPLACE(LOWER(CONCAT_WS(' ', COALESCE(si.FName, ''), COALESCE(si.MName, ''), COALESCE(si.SName, ''))), ' ', '') LIKE %s
              )
            ORDER BY si.AdmNo
            LIMIT %s
        """, (self.school_id, pattern, pattern, normalized_pattern, limit))
        return cursor.fetchall()

    def get_student_by_admno(self, admno):
        cursor = self.connection.cursor()
        cursor.execute("""
            SELECT s.*,
                   p.pName as parent_name,
                   p.phone1 as parent_phone,
                   p.email as parent_email,
                   p.address as home_address,
                   p.hometown as residency,
                     p.nationalID as parent_id,
                     sg.name as student_group_name
            FROM studentinfo s
            LEFT JOIN parentinfo p ON s.parentID = p.parentid AND s.school_id = p.school_id
                 LEFT JOIN student_groups sg ON s.student_group_id = sg.id AND s.school_id = sg.school_id
            WHERE s.AdmNo = %s AND s.school_id = %s
        """, (admno, self.school_id))
        return cursor.fetchone()

    def get_admission_form_profile(self, admno):
        cursor = self.connection.cursor()
        cursor.execute(
            """
            SELECT
                s.*,
                CONCAT(COALESCE(s.FName, ''), ' ', COALESCE(s.MName, ''), ' ', COALESCE(s.SName, '')) as Fullname,
                c.display_name as class_name,
                tr.name as route_name,
                tr.amount as route_amount,
                b.reg_no AS route_bus,
                CONCAT_WS(' ', driver.firstname, driver.surname) AS route_driver,
                CONCAT_WS(' ', codriver.firstname, codriver.surname) AS route_co_driver
            FROM studentinfo s
            LEFT JOIN class_allocation ca ON s.AdmNo = ca.student_id AND ca.is_current = TRUE AND s.school_id = ca.school_id
            LEFT JOIN classes c ON ca.class_id = c.classID AND ca.school_id = c.school_id
            LEFT JOIN transport_routes tr ON s.route_id = tr.id AND s.school_id = tr.school_id
            LEFT JOIN buses b ON b.id = tr.bus_id AND b.school_id = tr.school_id
            LEFT JOIN school_staff driver_membership ON driver_membership.id = b.driver_membership_id AND driver_membership.school_id = b.school_id
            LEFT JOIN staff driver ON CONVERT(driver.staffID USING utf8mb4) COLLATE utf8mb4_unicode_ci = CONVERT(driver_membership.staff_id USING utf8mb4) COLLATE utf8mb4_unicode_ci
            LEFT JOIN school_staff codriver_membership ON codriver_membership.id = b.co_driver_membership_id AND codriver_membership.school_id = b.school_id
            LEFT JOIN staff codriver ON CONVERT(codriver.staffID USING utf8mb4) COLLATE utf8mb4_unicode_ci = CONVERT(codriver_membership.staff_id USING utf8mb4) COLLATE utf8mb4_unicode_ci
            WHERE s.AdmNo = %s AND s.school_id = %s
            """,
            (admno, self.school_id),
        )
        return cursor.fetchone()

    def get_parent_contact_for_student(self, admno, parent_id=None):
        cursor = self.connection.cursor()
        cursor.execute(
            """
            SELECT pName, phone1, phone2, email, address, hometown
            FROM parentinfo WHERE admno = %s AND school_id = %s
            """,
            (admno, self.school_id),
        )
        parent = cursor.fetchone()
        if parent or not parent_id:
            return parent

        cursor.execute(
            "SELECT pName, phone1, phone2, email, address, hometown FROM parentinfo WHERE parentid = %s AND school_id = %s LIMIT 1",
            (parent_id, self.school_id),
        )
        return cursor.fetchone()

    def get_sibling_profiles(self, parent_id, admno):
        cursor = self.connection.cursor()
        cursor.execute(
            """
            SELECT
                s.AdmNo,
                CONCAT(COALESCE(s.FName, ''), ' ', COALESCE(s.SName, '')) as Fullname,
                c.display_name as class_name
            FROM studentinfo s
            LEFT JOIN class_allocation ca ON s.AdmNo = ca.student_id AND ca.is_current = TRUE AND s.school_id = ca.school_id
            LEFT JOIN classes c ON ca.class_id = c.classID AND ca.school_id = c.school_id
            WHERE s.parentID = %s AND s.AdmNo != %s AND s.school_id = %s
            """,
            (parent_id, admno, self.school_id),
        )
        return cursor.fetchall()

    def check_admno_exists(self, admno):
        cursor = self.connection.cursor()
        cursor.execute("SELECT AdmNo FROM studentinfo WHERE AdmNo = %s AND school_id = %s", (admno, self.school_id))
        return cursor.fetchone() is not None

    @staticmethod
    def _lock_result_value(row, key):
        if isinstance(row, dict):
            return row.get(key)
        if isinstance(row, (tuple, list)) and row:
            return row[0]
        return None

    def _acquire_admission_number_lock(self, cursor):
        cursor.execute(
            "SELECT GET_LOCK(%s, %s) AS acquired",
            (self._ADMISSION_NUMBER_LOCK_NAME, self._ADMISSION_NUMBER_LOCK_TIMEOUT),
        )
        if self._lock_result_value(cursor.fetchone(), 'acquired') != 1:
            raise RuntimeError('Timed out while reserving a student admission number. Please retry.')

    def _release_admission_number_lock(self, cursor):
        cursor.execute(
            "SELECT RELEASE_LOCK(%s) AS released",
            (self._ADMISSION_NUMBER_LOCK_NAME,),
        )
        if self._lock_result_value(cursor.fetchone(), 'released') != 1:
            raise RuntimeError('Could not release the student admission number lock.')

    def _admission_number_exists_globally(self, cursor, admno):
        cursor.execute("SELECT AdmNo FROM studentinfo WHERE AdmNo = %s LIMIT 1", (admno,))
        return cursor.fetchone() is not None

    def _generate_admission_number(self, cursor):
        cursor.execute(
            """
            SELECT MAX(CAST(AdmNo AS DECIMAL(20, 0))) AS max_number
            FROM studentinfo
            WHERE school_id = %s AND AdmNo REGEXP '^[0-9]+$'
            """,
            (self.school_id,),
        )
        row = cursor.fetchone()
        max_number = row.get('max_number') if isinstance(row, dict) else (row[0] if row else None)
        if max_number is None:
            raise ValueError(
                "Enter a numeric admission number once to start this school's automatic sequence."
            )

        next_number = int(max_number) + 1
        while len(str(next_number)) <= 20:
            candidate = str(next_number)
            if not self._admission_number_exists_globally(cursor, candidate):
                return candidate
            next_number += 1

        raise ValueError('The next numeric admission number exceeds the supported 20-character limit.')

    def _assert_student_belongs_to_school(self, admno):
        if not self.check_admno_exists(admno):
            raise ValueError("Student not found for the active school.")

    def _assert_class_belongs_to_school(self, class_id):
        if not self._has_reference(class_id):
            raise ValueError("Class is required.")
        class_data = self.get_class_details(class_id)
        if not class_data:
            raise ValueError("Class not found for the active school.")
        return class_data

    def _assert_academic_year_belongs_to_school(self, academic_year_id):
        if not self._has_reference(academic_year_id):
            raise ValueError("Academic year is required.")
        cursor = self.connection.cursor()
        cursor.execute(
            "SELECT id FROM academic_years WHERE id = %s AND school_id = %s",
            (academic_year_id, self.school_id),
        )
        if not cursor.fetchone():
            raise ValueError("Academic year not found for the active school.")

    def _assert_class_matches_academic_year(self, class_id, academic_year_id):
        class_data = self._assert_class_belongs_to_school(class_id)
        self._assert_academic_year_belongs_to_school(academic_year_id)
        if class_data.get('academic_year_id') != academic_year_id:
            raise ValueError("Academic year does not match the selected class.")
        return class_data

    def _assert_route_belongs_to_school(self, route_id):
        if not self._has_reference(route_id):
            return
        if not self.get_transport_route_by_id(route_id):
            raise ValueError("Transport route not found for the active school.")

    def _assert_student_group_belongs_to_school(self, student_group_id):
        if not self._has_reference(student_group_id):
            return
        cursor = self.connection.cursor()
        cursor.execute(
            "SELECT id FROM student_groups WHERE id = %s AND school_id = %s",
            (student_group_id, self.school_id),
        )
        if not cursor.fetchone():
            raise ValueError("Student group not found for the active school.")

    def _assert_class_allocation_belongs_to_school(self, allocation_id):
        if not self._has_reference(allocation_id):
            raise ValueError("Class allocation is required.")
        cursor = self.connection.cursor()
        cursor.execute(
            "SELECT id FROM class_allocation WHERE id = %s AND school_id = %s",
            (allocation_id, self.school_id),
        )
        if not cursor.fetchone():
            raise ValueError("Class allocation not found for the active school.")

    def _sync_legacy_classallocation(self, cursor, admno, class_id, academic_year_id):
        if not self._has_reference(academic_year_id):
            return
        cursor.execute(
            "SELECT year FROM academic_years WHERE id = %s AND school_id = %s",
            (academic_year_id, self.school_id),
        )
        academic_year = cursor.fetchone()
        if not academic_year or not self._has_reference(academic_year.get('year')):
            raise ValueError("Academic year not found for the active school.")
        year_value = academic_year['year']

        cursor.execute(
            "SELECT allocationID FROM classallocation WHERE AdmNo = %s AND thisYear = %s AND school_id = %s",
            (admno, year_value, self.school_id),
        )
        allocation = cursor.fetchone()

        if allocation:
            cursor.execute(
                "UPDATE classallocation SET classID = %s WHERE allocationID = %s AND school_id = %s",
                (class_id, allocation['allocationID'], self.school_id),
            )
        else:
            cursor.execute(
                "INSERT INTO classallocation (AdmNo, classID, thisYear, AllcDate, school_id) VALUES (%s, %s, %s, NOW(), %s)",
                (admno, class_id, year_value, self.school_id),
            )

    def get_parent_by_phone(self, phone):
        cursor = self.connection.cursor()
        cursor.execute("""
            SELECT parentid FROM parentinfo
            WHERE phone1 = %s AND school_id = %s
            ORDER BY _date DESC LIMIT 1
        """, (phone, self.school_id))
        return cursor.fetchone()

    def get_next_parent_id(self):
        cursor = self.connection.cursor()
        # parentid is the table-wide primary key, not a tenant-scoped key.
        # Admission and bulk-admission callers hold the shared advisory lock,
        # so calculate the next ID across all schools while they serialize.
        cursor.execute("SELECT COALESCE(MAX(parentid), 0) + 1 as next_id FROM parentinfo")
        return cursor.fetchone()['next_id']

    @audit_log('admit_student')
    def admit_student(self, student_data, parent_data, class_id, academic_year_id):
        self._assert_class_matches_academic_year(class_id, academic_year_id)
        self._assert_route_belongs_to_school(student_data.get('route_id'))
        self._assert_student_group_belongs_to_school(student_data.get('student_group_id'))

        cursor = self.connection.cursor()
        self._acquire_admission_number_lock(cursor)
        try:
            self.connection.begin()
            admno = (student_data.get('admno') or '').strip()
            if not admno:
                admno = self._generate_admission_number(cursor)
            elif len(admno) > 20:
                raise ValueError('Admission number must be at most 20 characters.')

            if self._admission_number_exists_globally(cursor, admno):
                raise ValueError(f'Admission number {admno} already exists!')

            # Handle Parent
            final_parent_id = 0
            matched_guardian = None
            parent_name = (parent_data.get('pName') or '').strip()
            parent_phone = (parent_data.get('phone1') or '').strip()
            if parent_name or parent_phone:
                if parent_phone:
                    matched_guardian = self.get_parent_by_phone(parent_phone)
                    if matched_guardian:
                        final_parent_id = matched_guardian['parentid']
                if final_parent_id == 0:
                    final_parent_id = self.get_next_parent_id()

            # Insert student
            cursor.execute("""
                INSERT INTO studentinfo (
                    AdmNo, parentID, FName, MName, SName, Sex, DoB, birth, Religion,
                    boarding, category, route_id, alt_contact, stream, blocked, Date_Adm, student_group_id, school_id
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 0, NOW(), %s, %s)
            """, (
                admno, final_parent_id, student_data['fname'], student_data['mname'],
                student_data['lname'], student_data['gender'], student_data['dob'], student_data['birth_cert'],
                student_data['religion'], student_data['boarding'], student_data['category'],
                student_data.get('route_id'), student_data['alt_contact'], student_data['stream'],
                student_data.get('student_group_id'), self.school_id
            ))

            # Parent Info
            if parent_name or parent_phone:
                cursor.execute(
                    "SELECT parentid FROM parentinfo WHERE admno = %s AND school_id = %s LIMIT 1",
                    (admno, self.school_id)
                )
                existing_parent = cursor.fetchone()
                if existing_parent:
                    cursor.execute("""
                        UPDATE parentinfo
                        SET pName = %s, phone1 = %s, email = %s, nationalID = %s, address = %s, hometown = %s
                        WHERE admno = %s AND school_id = %s
                    """, (
                        parent_name, parent_phone, parent_data['email'],
                        parent_data['nationalID'], parent_data['address'], parent_data['hometown'],
                        admno, self.school_id
                    ))
                elif not matched_guardian:
                    # A phone match reuses the existing guardian row. The
                    # child's parentID creates the sibling link; inserting a
                    # second parentinfo row would duplicate its primary key.
                    cursor.execute("""
                        INSERT INTO parentinfo (parentid, admno, pName, phone1, email, nationalID, address, hometown, regDate, school_id)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, NOW(), %s)
                    """, (
                        final_parent_id, admno, parent_name, parent_phone,
                        parent_data['email'], parent_data['nationalID'], parent_data['address'],
                        parent_data['hometown'], self.school_id
                    ))

            # Class Allocation
            self._sync_legacy_classallocation(cursor, admno, class_id, academic_year_id)
            cursor.execute("""
                INSERT INTO class_allocation (student_id, class_id, academic_year_id, school_id, allocation_date, is_current)
                VALUES (%s, %s, %s, %s, NOW(), TRUE)
            """, (admno, class_id, academic_year_id, self.school_id))

            self.connection.commit()
            return admno
        except Exception as e:
            self.connection.rollback()
            raise e
        finally:
            self._release_admission_number_lock(cursor)

    @audit_log('update_student')
    def update_student(self, admno, student_data, parent_data, class_id, academic_year_id, changed_by=None):
        self._assert_student_belongs_to_school(admno)
        self._assert_class_matches_academic_year(class_id, academic_year_id)
        self._assert_route_belongs_to_school(student_data.get('route_id'))
        self._assert_student_group_belongs_to_school(student_data.get('student_group_id'))

        cursor = self.connection.cursor()
        self.connection.begin()
        try:
            # Update studentinfo
            cursor.execute("""
                UPDATE studentinfo SET
                    FName=%s, MName=%s, SName=%s, Sex=%s, DoB=%s, birth=%s,
                    Religion=%s, category=%s, alt_contact=%s, email=%s,
                    notes=%s, stream=%s, boarding=%s
                WHERE AdmNo = %s AND school_id = %s
            """, (
                student_data['fname'], student_data['mname'], student_data['lname'], student_data['gender'],
                student_data['dob'], student_data['birth_cert'], student_data['religion'],
                student_data['category'], student_data['alt_contact'], student_data['email'],
                student_data['notes'], student_data['stream'], student_data['boarding'],
                admno, self.school_id
            ))

            # Update parentinfo
            if parent_data.get('pName') or parent_data.get('phone1'):
                cursor.execute(
                    "SELECT parentid FROM parentinfo WHERE admno = %s AND school_id = %s LIMIT 1",
                    (admno, self.school_id)
                )
                existing_parent = cursor.fetchone()
                if existing_parent:
                    cursor.execute("""
                        UPDATE parentinfo
                        SET pName = %s, phone1 = %s, email = %s, nationalID = %s, address = %s, hometown = %s
                        WHERE admno = %s AND school_id = %s
                    """, (
                        parent_data['pName'], parent_data['phone1'], parent_data['email'],
                        parent_data['nationalID'], parent_data['address'], parent_data['hometown'],
                        admno, self.school_id
                    ))
                else:
                    cursor.execute("""
                        INSERT INTO parentinfo (admno, pName, phone1, email, nationalID, address, hometown, regDate, parentid, school_id)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, NOW(), 0, %s)
                    """, (
                        admno, parent_data['pName'], parent_data['phone1'], parent_data['email'],
                        parent_data['nationalID'], parent_data['address'], parent_data['hometown'], self.school_id
                    ))

            # Sync Class Allocations
            self._sync_legacy_classallocation(cursor, admno, class_id, academic_year_id)

            if academic_year_id:
                cursor.execute("""
                    SELECT id, class_id FROM class_allocation
                    WHERE student_id = %s AND academic_year_id = %s AND is_current = TRUE AND school_id = %s
                    FOR UPDATE
                """, (admno, academic_year_id, self.school_id))
                modern_allocation = cursor.fetchone()

                if modern_allocation:
                    record_student_class_movement(
                        cursor,
                        school_id=self.school_id,
                        student_id=admno,
                        academic_year_id=academic_year_id,
                        from_class_id=modern_allocation.get('class_id'),
                        to_class_id=class_id,
                        movement_source='student_profile_edit',
                        changed_by=changed_by,
                    )
                    cursor.execute("""
                        UPDATE class_allocation SET class_id = %s WHERE id = %s AND school_id = %s
                    """, (class_id, modern_allocation['id'], self.school_id))
                else:
                    cursor.execute("""
                        INSERT INTO class_allocation (student_id, class_id, academic_year_id, school_id, allocation_date, is_current)
                        VALUES (%s, %s, %s, %s, NOW(), TRUE)
                    """, (admno, class_id, academic_year_id, self.school_id))

            self.connection.commit()
            return True
        except Exception as e:
            self.connection.rollback()
            raise e

    def get_students_list(self, query=None, class_filter=None, status_filter=None, route_filter=None,
                          start_date=None, end_date=None, year_cur=None, page=1, per_page=50,
                          gender_filter=None, category_filter=None, academic_year_filter=None):
        """Return a school-scoped, filterable directory page and its total count.

        Pass ``per_page=None`` for an explicit full filtered result, used by the
        directory's print view. Normal directory requests are always bounded.
        """
        cursor = self.connection.cursor()
        where_clauses = ["s.school_id = %s"]
        params = [self.school_id]

        if query:
            where_clauses.append("""(
                CAST(s.AdmNo AS CHAR) LIKE %s
                OR CONCAT_WS(' ', COALESCE(s.FName, ''), COALESCE(s.MName, ''), COALESCE(s.SName, '')) LIKE %s
                OR COALESCE(p.pName, '') LIKE %s
                OR COALESCE(p.phone1, '') LIKE %s
                OR COALESCE(
                    NULLIF(TRIM(c_current.display_name), ''),
                    NULLIF(TRIM(c_current.class_name), ''),
                    NULLIF(TRIM(c_legacy.display_name), ''),
                    NULLIF(TRIM(c_legacy.class_name), '')
                ) LIKE %s
            )""")
            params.extend([f"%{query}%"] * 5)

        if status_filter:
            if status_filter.upper() == 'ACTIVE':
                where_clauses.append("UPPER(TRIM(COALESCE(s.blocked, ''))) IN ('NO', '0', 'FALSE', '')")
            elif status_filter.upper() == 'BLOCKED':
                where_clauses.append("UPPER(TRIM(COALESCE(s.blocked, ''))) IN ('YES', '1', 'TRUE')")

        normalized_gender = (gender_filter or '').strip().upper()
        if normalized_gender in {'M', 'F'}:
            where_clauses.append("UPPER(TRIM(COALESCE(s.Sex, ''))) IN (%s, %s)")
            params.extend(('M', 'MALE') if normalized_gender == 'M' else ('F', 'FEMALE'))

        normalized_category = (category_filter or '').strip().casefold()
        category_values = {'day': 'Day', 'boarding': 'Boarding', 'transport': 'Transport'}
        normalized_category = category_values.get(normalized_category)
        if normalized_category:
            where_clauses.append("LOWER(TRIM(COALESCE(s.category, ''))) = LOWER(%s)")
            params.append(normalized_category)

        if route_filter:
            where_clauses.append("s.route_id = %s")
            params.append(route_filter)

        if start_date:
            where_clauses.append("DATE(s.Date_Adm) >= %s")
            params.append(start_date)

        if end_date:
            where_clauses.append("DATE(s.Date_Adm) <= %s")
            params.append(end_date)

        try:
            academic_year_filter = int(academic_year_filter) if academic_year_filter not in (None, '') else None
        except (TypeError, ValueError):
            academic_year_filter = None
        if academic_year_filter is not None and academic_year_filter <= 0:
            academic_year_filter = None

        year_join_params = []
        if academic_year_filter is not None:
            directory_year_join = """
                LEFT JOIN academic_years directory_year
                    ON directory_year.year = %s AND directory_year.school_id = s.school_id
            """
            modern_allocation_year_filter = "AND ca.academic_year_id = directory_year.id"
            legacy_allocation_year_filter = "AND ca.thisYear = directory_year.year"
            year_join_params.append(academic_year_filter)
            where_clauses.append(
                "(modern_ca.id IS NOT NULL OR legacy_ca.allocationID IS NOT NULL)"
            )
        else:
            directory_year_join = ""
            modern_allocation_year_filter = "AND ca.is_current = TRUE"
            legacy_allocation_year_filter = ""

        guardian_search_join = """
            LEFT JOIN parentinfo p
                ON s.parentID = p.parentid
                AND s.school_id = p.school_id
        """ if query else ""

        from_and_joins = f"""
            FROM studentinfo s
            {guardian_search_join}
            {directory_year_join}
            LEFT JOIN class_allocation modern_ca
                ON modern_ca.id = (
                    SELECT ca.id
                    FROM class_allocation ca
                    WHERE ca.student_id = s.AdmNo
                      AND ca.school_id = s.school_id
                      {modern_allocation_year_filter}
                    ORDER BY ca.allocation_date DESC, ca.id DESC
                    LIMIT 1
                )
            LEFT JOIN classes c_current
                ON modern_ca.class_id = c_current.classID
                AND modern_ca.school_id = c_current.school_id
            LEFT JOIN classallocation legacy_ca
                ON legacy_ca.allocationID = (
                    SELECT ca.allocationID
                    FROM classallocation ca
                    WHERE ca.AdmNo = s.AdmNo
                      AND ca.school_id = s.school_id
                      {legacy_allocation_year_filter}
                    ORDER BY ca.AllcDate DESC, ca.allocationID DESC
                    LIMIT 1
                )
            LEFT JOIN classes c_legacy
                ON legacy_ca.classID = c_legacy.classID
                AND legacy_ca.school_id = c_legacy.school_id
                AND legacy_ca.school_id = s.school_id
            LEFT JOIN transport_routes tr
                ON s.route_id = tr.id
                AND s.school_id = tr.school_id
        """

        if class_filter:
            where_clauses.append("""LOWER(COALESCE(
                NULLIF(TRIM(c_current.display_name), ''),
                NULLIF(TRIM(c_current.class_name), ''),
                NULLIF(TRIM(c_legacy.display_name), ''),
                NULLIF(TRIM(c_legacy.class_name), '')
            )) = LOWER(%s)""")
            params.append(class_filter)

        where_sql = " AND ".join(where_clauses)
        cursor.execute(
            f"SELECT COUNT(DISTINCT s.AdmNo) AS total {from_and_joins} WHERE {where_sql}",
            tuple(year_join_params + params),
        )
        count_row = cursor.fetchone() or {}
        total = int(count_row.get('total') or 0)

        if per_page is not None:
            try:
                per_page = max(1, min(int(per_page), 200))
            except (TypeError, ValueError):
                per_page = 50
            try:
                page = max(1, int(page or 1))
            except (TypeError, ValueError):
                page = 1
            pages = max(1, (total + per_page - 1) // per_page)
            page = min(page, pages)
        else:
            page = None
            pages = 1

        sql = f"""
            SELECT
                s.AdmNo, s.FName, s.MName, s.SName AS LName, s.Sex AS Gender, s.blocked AS Status,
                s.Date_Adm, tr.name as route_name,
                COALESCE(
                    NULLIF(TRIM(c_current.display_name), ''),
                    NULLIF(TRIM(c_current.class_name), ''),
                    NULLIF(TRIM(c_legacy.display_name), ''),
                    NULLIF(TRIM(c_legacy.class_name), '')
                ) AS class_name,
                COALESCE(c_current.class_group, c_legacy.class_group) AS class_group,
                COALESCE(modern_ca.academic_year_id, legacy_ca.thisYear) AS thisYear
            {from_and_joins}
            WHERE {where_sql}
            ORDER BY s.FName, s.SName, s.AdmNo
        """
        query_params = year_join_params + params
        if per_page is not None:
            offset = (page - 1) * per_page
            sql += " LIMIT %s OFFSET %s"
            query_params.extend([per_page, offset])

        cursor.execute(sql, tuple(query_params))
        return {
            'students': cursor.fetchall(),
            'total': total,
            'page': page,
            'per_page': per_page,
            'pages': pages,
        }

    def get_student_data_quality(self, query=None, issue_filter=None, page=1, per_page=50):
        """Return a bounded, school-scoped list of missing data and identity exceptions.

        Checks follow fields marked required in the current manual admission and
        edit forms. Optional values such as date of birth, birth certificate,
        email and guardian name are deliberately not reported as missing. A
        repeated non-placeholder birth certificate is a review candidate only;
        this method never merges or changes student records.
        """
        issue_conditions = {
            'first_name': "NULLIF(TRIM(s.FName), '') IS NULL",
            'surname': "NULLIF(TRIM(s.SName), '') IS NULL",
            'gender': "NULLIF(TRIM(s.Sex), '') IS NULL",
            'category': "NULLIF(TRIM(s.category), '') IS NULL",
            'guardian_contact': "(p.parentid IS NULL OR NULLIF(TRIM(p.phone1), '') IS NULL)",
            'class_allocation': "COALESCE(NULLIF(TRIM(c_current.display_name), ''), NULLIF(TRIM(c_current.class_name), ''), NULLIF(TRIM(c_legacy.display_name), ''), NULLIF(TRIM(c_legacy.class_name), '')) IS NULL",
            'potential_duplicate': 'duplicate_birth.school_id IS NOT NULL',
        }
        if issue_filter not in issue_conditions:
            issue_filter = None

        all_issue_conditions = ' OR '.join(
            f'({condition})' for condition in issue_conditions.values()
        )
        where_clauses = [f"s.school_id = %s AND ({all_issue_conditions})"]
        params = [self.school_id]
        selected_condition = issue_conditions.get(issue_filter)
        if selected_condition:
            where_clauses.append(f'({selected_condition})')

        search_text = (query or '').strip()
        if search_text:
            class_name_sql = "COALESCE(NULLIF(TRIM(c_current.display_name), ''), NULLIF(TRIM(c_current.class_name), ''), NULLIF(TRIM(c_legacy.display_name), ''), NULLIF(TRIM(c_legacy.class_name), ''))"
            where_clauses.append(f"""(
                CAST(s.AdmNo AS CHAR) LIKE %s
                OR CONCAT_WS(' ', COALESCE(s.FName, ''), COALESCE(s.MName, ''), COALESCE(s.SName, '')) LIKE %s
                OR COALESCE(p.pName, '') LIKE %s
                OR COALESCE(p.phone1, '') LIKE %s
                OR {class_name_sql} LIKE %s
            )""")
            params.extend([f'%{search_text}%'] * 5)

        from_and_joins = """
            FROM studentinfo s
            LEFT JOIN parentinfo p
                ON s.parentID = p.parentid AND s.school_id = p.school_id
            LEFT JOIN (
                SELECT school_id, UPPER(TRIM(birth)) AS birth_key,
                       COUNT(DISTINCT AdmNo) AS record_count,
                       GROUP_CONCAT(DISTINCT CAST(AdmNo AS CHAR)
                                    ORDER BY AdmNo SEPARATOR '|') AS admission_numbers
                FROM studentinfo
                WHERE NULLIF(TRIM(birth), '') IS NOT NULL
                  AND UPPER(TRIM(birth)) NOT IN ('0', 'N/A', 'NA', 'NONE', 'UNKNOWN', '-')
                GROUP BY school_id, UPPER(TRIM(birth))
                HAVING COUNT(DISTINCT AdmNo) > 1
            ) duplicate_birth
                ON duplicate_birth.school_id = s.school_id
                AND duplicate_birth.birth_key = UPPER(TRIM(s.birth))
            LEFT JOIN class_allocation modern_ca
                ON modern_ca.id = (
                    SELECT ca.id
                    FROM class_allocation ca
                    WHERE ca.student_id = s.AdmNo
                      AND ca.school_id = s.school_id
                      AND ca.is_current = TRUE
                    ORDER BY ca.allocation_date DESC, ca.id DESC
                    LIMIT 1
                )
            LEFT JOIN classes c_current
                ON modern_ca.class_id = c_current.classID
                AND modern_ca.school_id = c_current.school_id
            LEFT JOIN classallocation legacy_ca
                ON legacy_ca.allocationID = (
                    SELECT ca.allocationID
                    FROM classallocation ca
                    WHERE ca.AdmNo = s.AdmNo
                      AND ca.school_id = s.school_id
                    ORDER BY ca.AllcDate DESC, ca.allocationID DESC
                    LIMIT 1
                )
            LEFT JOIN classes c_legacy
                ON legacy_ca.classID = c_legacy.classID
                AND legacy_ca.school_id = c_legacy.school_id
        """
        where_sql = ' AND '.join(where_clauses)
        cursor = self.connection.cursor()
        cursor.execute(
            f"SELECT COUNT(DISTINCT s.AdmNo) AS total {from_and_joins} WHERE {where_sql}",
            tuple(params),
        )
        count_row = cursor.fetchone() or {}
        total = int(count_row.get('total', 0) if isinstance(count_row, dict) else count_row[0])

        try:
            page = max(1, int(page))
        except (TypeError, ValueError):
            page = 1
        try:
            per_page = max(1, min(int(per_page), 100))
        except (TypeError, ValueError):
            per_page = 50
        pages = max(1, (total + per_page - 1) // per_page)
        page = min(page, pages)
        offset = (page - 1) * per_page

        issue_selects = ',\n'.join(
            f"CASE WHEN {issue_conditions[key]} THEN 1 ELSE 0 END AS {flag}"
            for key, _label, flag in STUDENT_DATA_QUALITY_ISSUES
        )
        cursor.execute(f"""
            SELECT
                s.AdmNo,
                s.FName,
                s.SName,
                s.Sex,
                s.category,
                s.blocked,
                s.Date_Adm,
                COALESCE(duplicate_birth.record_count, 0) AS duplicate_birth_group_size,
                duplicate_birth.admission_numbers AS duplicate_birth_admission_numbers,
                p.pName AS guardian_name,
                p.phone1 AS guardian_phone,
                COALESCE(
                    NULLIF(TRIM(c_current.display_name), ''),
                    NULLIF(TRIM(c_current.class_name), ''),
                    NULLIF(TRIM(c_legacy.display_name), ''),
                    NULLIF(TRIM(c_legacy.class_name), '')
                ) AS class_name,
                {issue_selects}
            {from_and_joins}
            WHERE {where_sql}
            ORDER BY CASE WHEN s.Date_Adm IS NULL THEN 1 ELSE 0 END,
                     s.Date_Adm ASC, s.AdmNo ASC
            LIMIT %s OFFSET %s
        """, tuple(params + [per_page, offset]))
        students = cursor.fetchall()
        for student in students:
            try:
                duplicate_group_size = int(student.get('duplicate_birth_group_size') or 0)
            except (TypeError, ValueError):
                duplicate_group_size = 0
            student['duplicate_match_count'] = max(0, duplicate_group_size - 1)
            matching_admission_numbers = str(
                student.get('duplicate_birth_admission_numbers') or ''
            ).split('|')
            student['duplicate_admission_numbers'] = [
                admission_number.strip()
                for admission_number in matching_admission_numbers
                if admission_number.strip()
                and admission_number.strip() != str(student.get('AdmNo') or '')
            ][:5]
            student['issues'] = [
                label for _key, label, flag in STUDENT_DATA_QUALITY_ISSUES
                if student.get(flag)
            ]

        return {
            'students': students,
            'total': total,
            'page': page,
            'per_page': per_page,
            'pages': pages,
            'issue_filter': issue_filter or '',
            'query': search_text,
        }

    def _admission_register_query_parts(self, query=None, class_filter=None, status_filter=None,
                                        start_date=None, end_date=None):
        where_clauses = ["s.school_id = %s"]
        params = [self.school_id]

        if query:
            where_clauses.append("""(
                CAST(s.AdmNo AS CHAR) LIKE %s
                OR CONCAT_WS(' ', COALESCE(s.FName, ''), COALESCE(s.MName, ''), COALESCE(s.SName, '')) LIKE %s
                OR COALESCE(p.pName, '') LIKE %s
                OR COALESCE(p.phone1, '') LIKE %s
                OR COALESCE(c_current.display_name, c_current.class_name,
                            c_legacy.display_name, c_legacy.class_name, '') LIKE %s
            )""")
            pattern = f"%{query}%"
            params.extend([pattern] * 5)

        if class_filter:
            where_clauses.append("""LOWER(COALESCE(
                NULLIF(TRIM(c_current.display_name), ''),
                NULLIF(TRIM(c_current.class_name), ''),
                NULLIF(TRIM(c_legacy.display_name), ''),
                NULLIF(TRIM(c_legacy.class_name), '')
            )) = LOWER(%s)""")
            params.append(class_filter)

        if status_filter:
            if status_filter.upper() == 'ACTIVE':
                where_clauses.append("UPPER(TRIM(COALESCE(s.blocked, ''))) IN ('NO', '0', 'FALSE', '')")
            elif status_filter.upper() == 'BLOCKED':
                where_clauses.append("UPPER(TRIM(COALESCE(s.blocked, ''))) IN ('YES', '1', 'TRUE')")

        if start_date:
            where_clauses.append("DATE(s.Date_Adm) >= %s")
            params.append(start_date)
        if end_date:
            where_clauses.append("DATE(s.Date_Adm) <= %s")
            params.append(end_date)

        from_sql = """
            FROM studentinfo s
            LEFT JOIN parentinfo p
                ON s.parentID = p.parentid AND s.school_id = p.school_id
            LEFT JOIN class_allocation modern_ca
                ON s.AdmNo = modern_ca.student_id
                AND modern_ca.is_current = TRUE
                AND s.school_id = modern_ca.school_id
                AND NOT EXISTS (
                    SELECT 1
                    FROM class_allocation newer_ca
                    JOIN academic_years newer_year
                        ON newer_ca.academic_year_id = newer_year.id
                        AND newer_ca.school_id = newer_year.school_id
                    JOIN academic_years current_year
                        ON modern_ca.academic_year_id = current_year.id
                        AND modern_ca.school_id = current_year.school_id
                    WHERE newer_ca.student_id = modern_ca.student_id
                      AND newer_ca.school_id = modern_ca.school_id
                      AND newer_ca.is_current = TRUE
                      AND (
                          newer_year.year > current_year.year
                          OR (
                              newer_year.year = current_year.year
                              AND newer_ca.id > modern_ca.id
                          )
                      )
                )
            LEFT JOIN classes c_current
                ON modern_ca.class_id = c_current.classID
                AND modern_ca.school_id = c_current.school_id
            LEFT JOIN classallocation legacy_ca
                ON legacy_ca.allocationID = (
                    SELECT ca.allocationID
                    FROM classallocation ca
                    WHERE ca.AdmNo = s.AdmNo AND ca.school_id = s.school_id
                    ORDER BY ca.AllcDate DESC, ca.allocationID DESC
                    LIMIT 1
                )
            LEFT JOIN classes c_legacy
                ON legacy_ca.classID = c_legacy.classID
                AND legacy_ca.school_id = s.school_id
        """
        return from_sql, ' AND '.join(where_clauses), params

    def _fetch_admission_register_rows(self, from_sql, where_sql, params,
                                       limit=None, offset=0):
        cursor = self.connection.cursor()
        sql = f"""
            SELECT
                s.AdmNo,
                s.FName,
                s.MName,
                s.SName,
                s.Sex,
                s.Date_Adm,
                s.category,
                s.blocked,
                s.stream,
                p.pName,
                p.phone1 AS parent_phone,
                COALESCE(
                    NULLIF(TRIM(c_current.display_name), ''),
                    NULLIF(TRIM(c_current.class_name), ''),
                    NULLIF(TRIM(c_legacy.display_name), ''),
                    NULLIF(TRIM(c_legacy.class_name), '')
                ) AS class_name
            {from_sql}
            WHERE {where_sql}
            ORDER BY
                CASE WHEN s.Date_Adm IS NULL THEN 1 ELSE 0 END,
                s.Date_Adm ASC,
                CAST(s.AdmNo AS UNSIGNED) ASC,
                s.AdmNo ASC
        """
        query_params = list(params)
        if limit is not None:
            sql += " LIMIT %s OFFSET %s"
            query_params.extend([limit, offset])
        cursor.execute(sql, tuple(query_params))
        return cursor.fetchall()

    def get_admission_register(self, query=None, class_filter=None, status_filter=None,
                               start_date=None, end_date=None):
        """Return the complete school admission register for official printing."""
        from_sql, where_sql, params = self._admission_register_query_parts(
            query=query,
            class_filter=class_filter,
            status_filter=status_filter,
            start_date=start_date,
            end_date=end_date,
        )
        return self._fetch_admission_register_rows(from_sql, where_sql, params)

    def get_admission_register_page(self, query=None, class_filter=None, status_filter=None,
                                    start_date=None, end_date=None, page=1, per_page=50,
                                    print_all=False):
        """Return a bounded screen page or the complete filtered print register."""
        from_sql, where_sql, params = self._admission_register_query_parts(
            query=query,
            class_filter=class_filter,
            status_filter=status_filter,
            start_date=start_date,
            end_date=end_date,
        )
        if print_all:
            students = self._fetch_admission_register_rows(from_sql, where_sql, params)
            return {
                'students': students,
                'total': len(students),
                'page': None,
                'per_page': None,
                'pages': 1,
            }

        try:
            per_page = max(1, min(int(per_page), 200))
        except (TypeError, ValueError):
            per_page = 50
        try:
            page = max(1, int(page or 1))
        except (TypeError, ValueError):
            page = 1

        cursor = self.connection.cursor()
        cursor.execute(
            f"SELECT COUNT(DISTINCT s.AdmNo) AS total {from_sql} WHERE {where_sql}",
            tuple(params),
        )
        count_row = cursor.fetchone() or {}
        total = int(count_row.get('total') or 0)
        pages = max(1, (total + per_page - 1) // per_page)
        page = min(page, pages)
        students = self._fetch_admission_register_rows(
            from_sql,
            where_sql,
            params,
            limit=per_page,
            offset=(page - 1) * per_page,
        )
        return {
            'students': students,
            'total': total,
            'page': page,
            'per_page': per_page,
            'pages': pages,
        }

    def get_student_academic_history(self, admno):
        cursor = self.connection.cursor()
        cursor.execute("""
            SELECT history.thisYear, history.AllcDate, history.class_name, history.class_group,
                   history.history_type, history.from_class_name, history.to_class_name,
                   history.reason, history.movement_source
            FROM (
                SELECT ay.year AS thisYear, ca.allocation_date AS AllcDate,
                       COALESCE(NULLIF(TRIM(c.display_name), ''), NULLIF(TRIM(c.class_name), '')) AS class_name,
                       c.class_group, 'allocation' AS history_type,
                       NULL AS from_class_name, NULL AS to_class_name,
                       NULL AS reason, NULL AS movement_source
                FROM class_allocation ca
                JOIN academic_years ay ON ca.academic_year_id = ay.id AND ca.school_id = ay.school_id
                JOIN classes c ON ca.class_id = c.classID AND ca.school_id = c.school_id
                WHERE ca.student_id = %s AND ca.school_id = %s
                  AND NOT EXISTS (
                      SELECT 1 FROM student_class_movement_history movements
                      WHERE movements.school_id = ca.school_id
                        AND movements.student_id = ca.student_id
                        AND movements.academic_year_id = ca.academic_year_id
                  )

                UNION ALL

                SELECT ay.year AS thisYear, movements.changed_at AS AllcDate,
                       CONCAT(
                           COALESCE(NULLIF(TRIM(from_class.display_name), ''), NULLIF(TRIM(from_class.class_name), ''), 'Unassigned'),
                           ' → ',
                           COALESCE(NULLIF(TRIM(to_class.display_name), ''), NULLIF(TRIM(to_class.class_name), ''), 'Unassigned')
                       ) AS class_name,
                       to_class.class_group, 'movement' AS history_type,
                       COALESCE(NULLIF(TRIM(from_class.display_name), ''), NULLIF(TRIM(from_class.class_name), ''), 'Unassigned') AS from_class_name,
                       COALESCE(NULLIF(TRIM(to_class.display_name), ''), NULLIF(TRIM(to_class.class_name), ''), 'Unassigned') AS to_class_name,
                       movements.reason, movements.movement_source
                FROM student_class_movement_history movements
                JOIN academic_years ay
                  ON movements.academic_year_id = ay.id AND movements.school_id = ay.school_id
                JOIN classes from_class
                  ON movements.from_class_id = from_class.classID AND movements.school_id = from_class.school_id
                JOIN classes to_class
                  ON movements.to_class_id = to_class.classID AND movements.school_id = to_class.school_id
                WHERE movements.student_id = %s AND movements.school_id = %s

                UNION ALL

                SELECT a.thisYear AS thisYear, a.AllcDate AS AllcDate,
                       COALESCE(NULLIF(TRIM(c.display_name), ''), NULLIF(TRIM(c.class_name), '')) AS class_name,
                       c.class_group, 'allocation' AS history_type,
                       NULL AS from_class_name, NULL AS to_class_name,
                       NULL AS reason, NULL AS movement_source
                FROM classallocation a
                JOIN classes c ON a.classID = c.classID AND a.school_id = c.school_id
                WHERE a.AdmNo = %s AND a.school_id = %s
                  AND NOT EXISTS (
                      SELECT 1
                      FROM class_allocation ca2
                      JOIN academic_years ay2 ON ca2.academic_year_id = ay2.id AND ca2.school_id = ay2.school_id
                      WHERE ca2.student_id = a.AdmNo
                        AND ay2.year = a.thisYear
                        AND ca2.school_id = a.school_id
                  )
            ) history
            ORDER BY history.thisYear DESC, history.AllcDate DESC
        """, (admno, self.school_id, admno, self.school_id, admno, self.school_id))
        return cursor.fetchall()

    def get_uniform_history(self, admno):
        cursor = self.connection.cursor()
        cursor.execute("""
            SELECT receipt_no, MAX(issued_on) as issued_on, SUM(total) as total, MAX(issued_by) as issued_by
            FROM uniform_receipts
            WHERE AdmNo = %s AND school_id = %s
            GROUP BY receipt_no
            ORDER BY issued_on DESC
        """, (str(admno), self.school_id))
        return cursor.fetchall()

    def get_enrolled_subjects(self, admno):
        cursor = self.connection.cursor()
        cursor.execute("""
            SELECT s.subjectName as subject_name, s.code as subject_code, ss.enrollment_date
            FROM student_subjects ss
            JOIN subjects s ON ss.subject_id = s.subjectNo AND ss.school_id = s.school_id
            JOIN class_allocation ca ON ss.class_allocation_id = ca.id AND ss.school_id = ca.school_id
            WHERE ca.student_id = %s AND ca.is_current = TRUE AND s.school_id = %s
        """, (admno, self.school_id))
        return cursor.fetchall()

    def get_siblings(self, phone, current_admno):
        cursor = self.connection.cursor()
        cursor.execute("""
            SELECT s.AdmNo, s.FName, s.MName, s.SName as LName,
                   COALESCE(c_current.display_name, c_legacy.class_name) as class_name
            FROM studentinfo s
            JOIN parentinfo p ON s.parentID = p.parentid AND s.school_id = p.school_id
            LEFT JOIN class_allocation modern_ca ON s.AdmNo = modern_ca.student_id AND modern_ca.is_current = TRUE AND s.school_id = modern_ca.school_id
            LEFT JOIN classes c_current ON modern_ca.class_id = c_current.classID AND modern_ca.school_id = c_current.school_id
            LEFT JOIN classallocation legacy_ca ON s.AdmNo = legacy_ca.AdmNo AND s.school_id = legacy_ca.school_id
            LEFT JOIN classes c_legacy ON legacy_ca.classID = c_legacy.classID AND legacy_ca.school_id = c_legacy.school_id
            WHERE p.phone1 = %s AND s.AdmNo != %s AND s.school_id = %s
            GROUP BY s.AdmNo
        """, (phone, current_admno, self.school_id))
        return cursor.fetchall()

    @audit_log('toggle_student_status')
    def toggle_status(self, admno, reason=None, changed_by=None):
        reason = (reason or '').strip()
        if not reason:
            raise ValueError('A reason is required for a student status change.')
        if len(reason) > 500:
            raise ValueError('The status change reason must be 500 characters or fewer.')
        try:
            changed_by = int(changed_by)
        except (TypeError, ValueError):
            raise ValueError('A responsible administrator is required for a student status change.') from None
        if changed_by <= 0:
            raise ValueError('A responsible administrator is required for a student status change.')

        cursor = self.connection.cursor()
        cursor.execute("SELECT blocked FROM studentinfo WHERE AdmNo = %s AND school_id = %s", (admno, self.school_id))
        row = cursor.fetchone()
        if not row:
            return None
        current_status = str(row.get('blocked') or '').strip().upper()
        is_blocked = current_status in ('YES', '1', 'TRUE')
        previous_status = 'BLOCKED' if is_blocked else 'ACTIVE'
        new_status = 'NO' if is_blocked else 'YES'
        next_status = 'ACTIVE' if is_blocked else 'BLOCKED'
        try:
            cursor.execute(
                "UPDATE studentinfo SET blocked = %s WHERE AdmNo = %s AND school_id = %s",
                (new_status, admno, self.school_id),
            )
            cursor.execute("""
                INSERT INTO student_status_history
                    (school_id, admno, previous_status, new_status, reason, changed_by, effective_at)
                VALUES (%s, %s, %s, %s, %s, %s, CURRENT_TIMESTAMP)
            """, (
                self.school_id, str(admno), previous_status, next_status, reason, changed_by,
            ))
            self.connection.commit()
        except Exception:
            self.connection.rollback()
            raise
        return new_status

    def search_parents(self, query):
        cursor = self.connection.cursor()
        cursor.execute("""
            SELECT DISTINCT parentid, pName, phone1, email, address, hometown, nationalID
            FROM parentinfo
            WHERE (pName LIKE %s OR phone1 LIKE %s OR nationalID LIKE %s)
              AND school_id = %s
            LIMIT 10
        """, (f"%{query}%", f"%{query}%", f"%{query}%", self.school_id))
        return cursor.fetchall()

    def get_parents_register(self, query=None, start_date=None, end_date=None, page=1, per_page=50):
        """Return a bounded school-scoped guardian page and total matching count.

        Pass ``per_page=None`` only for the explicit complete-register print
        view. Search matches guardian fields or a linked student's name or
        admission number; children are loaded only for the guardians on the
        requested page.
        """
        cursor = self.connection.cursor()

        cursor.execute("SHOW COLUMNS FROM parentinfo LIKE 'parentid'")
        has_parentid = cursor.fetchone() is not None
        id_col = "parentid" if has_parentid else "id"

        cursor.execute("SHOW COLUMNS FROM parentinfo LIKE 'regDate'")
        has_regdate = cursor.fetchone() is not None

        parent_where = ["p.school_id = %s"]
        parent_params = [self.school_id]
        detail_where = ["p.school_id = %s"]
        detail_params = [self.school_id]

        if query:
            wildcard_q = f"%{query}%"
            parent_where.append(f"""(
                p.pName LIKE %s OR p.phone1 LIKE %s OR p.nationalID LIKE %s
                OR EXISTS (
                    SELECT 1 FROM studentinfo search_s
                    WHERE search_s.parentID = p.{id_col}
                      AND search_s.school_id = p.school_id
                      AND (
                          CONCAT_WS(' ', search_s.FName, search_s.MName, search_s.SName) LIKE %s
                          OR CAST(search_s.AdmNo AS CHAR) LIKE %s
                      )
                )
            )""")
            parent_params.extend([wildcard_q] * 5)

            # Keep the existing behavior: a guardian-field match shows all
            # linked children, while a child-only match shows matching children.
            detail_where.append("""(
                p.pName LIKE %s OR p.phone1 LIKE %s OR p.nationalID LIKE %s
                OR CONCAT_WS(' ', s.FName, s.MName, s.SName) LIKE %s
                OR CAST(s.AdmNo AS CHAR) LIKE %s
            )""")
            detail_params.extend([wildcard_q] * 5)

        if has_regdate and start_date:
            parent_where.append("DATE(p.regDate) >= %s")
            detail_where.append("DATE(p.regDate) >= %s")
            parent_params.append(start_date)
            detail_params.append(start_date)
        if has_regdate and end_date:
            parent_where.append("DATE(p.regDate) <= %s")
            detail_where.append("DATE(p.regDate) <= %s")
            parent_params.append(end_date)
            detail_params.append(end_date)

        parent_where_sql = " AND ".join(parent_where)
        detail_where_sql = " AND ".join(detail_where)
        cursor.execute(
            f"SELECT COUNT(*) AS total FROM parentinfo p WHERE {parent_where_sql}",
            tuple(parent_params),
        )
        count_row = cursor.fetchone() or {}
        total = int(count_row.get('total') or 0)

        if per_page is not None:
            try:
                per_page = max(1, min(int(per_page), 200))
            except (TypeError, ValueError):
                per_page = 50
            try:
                page = max(1, int(page or 1))
            except (TypeError, ValueError):
                page = 1
            pages = max(1, (total + per_page - 1) // per_page)
            page = min(page, pages)
            offset = (page - 1) * per_page
            order_by = f"p.regDate DESC, p.{id_col} DESC" if has_regdate else f"p.{id_col} DESC"
            cursor.execute(
                f"""SELECT p.{id_col} AS pid
                    FROM parentinfo p
                    WHERE {parent_where_sql}
                    ORDER BY {order_by}
                    LIMIT %s OFFSET %s""",
                tuple(parent_params + [per_page, offset]),
            )
            parent_ids = [row['pid'] for row in cursor.fetchall()]
        else:
            page = None
            pages = 1
            parent_ids = None

        base_query = f"""
            SELECT
                p.{id_col} AS pid,
                p.pName,
                p.phone1,
                p.nationalID,
                p.email,
                p.hometown,
                p.address,
                {'p.regDate' if has_regdate else 'NULL'} AS regDate,
                s.AdmNo AS child_admno,
                CONCAT_WS(' ', NULLIF(TRIM(s.FName), ''), NULLIF(TRIM(s.MName), ''), NULLIF(TRIM(s.SName), '')) AS child_name,
                COALESCE(
                    NULLIF(TRIM(c_current.display_name), ''),
                    NULLIF(TRIM(c_current.class_name), ''),
                    NULLIF(TRIM(c_legacy.display_name), ''),
                    NULLIF(TRIM(c_legacy.class_name), '')
                ) AS child_class,
                s.blocked AS child_blocked
            FROM parentinfo p
            LEFT JOIN studentinfo s ON s.parentID = p.{id_col} AND s.school_id = p.school_id
            LEFT JOIN class_allocation modern_ca
                ON modern_ca.id = (
                    SELECT ca.id
                    FROM class_allocation ca
                    WHERE ca.student_id = s.AdmNo
                      AND ca.school_id = s.school_id
                      AND ca.is_current = TRUE
                    ORDER BY ca.allocation_date DESC, ca.id DESC
                    LIMIT 1
                )
            LEFT JOIN classes c_current
                ON c_current.classID = modern_ca.class_id
                AND c_current.school_id = modern_ca.school_id
            LEFT JOIN classallocation legacy_ca
                ON legacy_ca.allocationID = (
                    SELECT ca.allocationID
                    FROM classallocation ca
                    WHERE ca.AdmNo = s.AdmNo AND ca.school_id = s.school_id
                    ORDER BY ca.AllcDate DESC, ca.allocationID DESC
                    LIMIT 1
                )
            LEFT JOIN classes c_legacy
                ON c_legacy.classID = legacy_ca.classID
                AND c_legacy.school_id = legacy_ca.school_id
            WHERE {detail_where_sql}
        """

        if parent_ids is not None:
            if not parent_ids:
                rows = []
            else:
                placeholders = ', '.join(['%s'] * len(parent_ids))
                base_query += f" AND p.{id_col} IN ({placeholders})"
                detail_params.extend(parent_ids)
                order_by = f"p.regDate DESC, p.{id_col} DESC, s.AdmNo ASC" if has_regdate else f"p.{id_col} DESC, s.AdmNo ASC"
                base_query += f" ORDER BY {order_by}"
                cursor.execute(base_query, tuple(detail_params))
                rows = cursor.fetchall()
        else:
            order_by = f"p.regDate DESC, p.{id_col} DESC, s.AdmNo ASC" if has_regdate else f"p.{id_col} DESC, s.AdmNo ASC"
            base_query += f" ORDER BY {order_by}"
            cursor.execute(base_query, tuple(detail_params))
            rows = cursor.fetchall()

        results_by_parent = {}
        for r in rows:
            parent_id = r['pid']
            if parent_id not in results_by_parent:
                results_by_parent[parent_id] = {
                    'id': parent_id,
                    'pName': r['pName'] or 'Guardian',
                    'phone1': r['phone1'] or '-',
                    'nationalID': r['nationalID'] or '-',
                    'email': r['email'] or '-',
                    'hometown': r['hometown'] or r['address'] or '-',
                    'regDate': r['regDate'],
                    'children': [],
                    '_child_ids': set(),
                }

            child_admno = r.get('child_admno')
            if child_admno is not None:
                child_key = str(child_admno)
                parent = results_by_parent[parent_id]
                if child_key not in parent['_child_ids']:
                    parent['children'].append({
                        'admno': child_admno,
                        'name': (r.get('child_name') or '').strip() or f'Student {child_key}',
                        'class_name': r.get('child_class'),
                        'status': display_student_status(r.get('child_blocked')),
                    })
                    parent['_child_ids'].add(child_key)

        results = list(results_by_parent.values())
        for parent in results:
            parent.pop('_child_ids', None)
        return {
            'parents': results,
            'total': total,
            'page': page,
            'pages': pages,
            'per_page': per_page,
        }

    def get_parent_info_and_siblings_by_phone(self, phone):
        cursor = self.connection.cursor()
        # 1. Get Siblings
        cursor.execute("""
            SELECT s.AdmNo, s.FName, s.MName, s.SName as LName,
                   COALESCE(c_current.display_name, c_legacy.class_name) as class_name
            FROM studentinfo s
            JOIN parentinfo p ON s.parentID = p.parentid AND s.school_id = p.school_id
            LEFT JOIN class_allocation modern_ca ON s.AdmNo = modern_ca.student_id AND modern_ca.is_current = TRUE AND s.school_id = modern_ca.school_id
            LEFT JOIN classes c_current ON modern_ca.class_id = c_current.classID AND modern_ca.school_id = c_current.school_id
            LEFT JOIN classallocation legacy_ca ON s.AdmNo = legacy_ca.AdmNo AND s.school_id = legacy_ca.school_id
            LEFT JOIN classes c_legacy ON legacy_ca.classID = c_legacy.classID AND legacy_ca.school_id = c_legacy.school_id
            WHERE p.phone1 = %s AND s.school_id = %s
            GROUP BY s.AdmNo
        """, (phone, self.school_id))
        siblings = cursor.fetchall()

        # 2. Get Parent Info
        cursor.execute("""
            SELECT pName, email, phone1, address, hometown, nationalID
            FROM parentinfo
            WHERE phone1 = %s AND school_id = %s
            ORDER BY regDate DESC LIMIT 1
        """, (phone, self.school_id))
        parent = cursor.fetchone()
        return siblings, parent

    def get_student_class_info(self, admno):
        cursor = self.connection.cursor()
        cursor.execute("""
            SELECT
                COALESCE(c_current.class_name, c_legacy.class_name) as class_name,
                COALESCE(c_current.class_group, c_legacy.class_group) as class_group,
                COALESCE(c_current.classID, c_legacy.classID) as classID,
                COALESCE(c_current.stream_code, c_legacy.stream_code, s.stream) as stream,
                COALESCE(modern_ca.academic_year_id, legacy_ca.thisYear) as thisYear
            FROM studentinfo s
            LEFT JOIN class_allocation modern_ca ON s.AdmNo = modern_ca.student_id AND modern_ca.is_current = TRUE AND s.school_id = modern_ca.school_id
            LEFT JOIN classes c_current ON modern_ca.class_id = c_current.classID AND modern_ca.school_id = c_current.school_id
            LEFT JOIN classallocation legacy_ca ON s.AdmNo = legacy_ca.AdmNo AND s.school_id = legacy_ca.school_id
            LEFT JOIN classes c_legacy ON legacy_ca.classID = c_legacy.classID AND legacy_ca.school_id = c_legacy.school_id
            WHERE s.AdmNo = %s AND s.school_id = %s
            ORDER BY modern_ca.allocation_date DESC, legacy_ca.AllcDate DESC LIMIT 1
        """, (admno, self.school_id))
        return cursor.fetchone()

    def get_fee_summary(self, admno):
        cursor = self.connection.cursor()
        cursor.execute("""
            SELECT
                (SELECT SUM(amount) FROM fee_ledger WHERE admno = %s AND type = 'CHARGE' AND school_id = %s) as total_billed,
                (SELECT SUM(amount) FROM fee_payments WHERE admno = %s AND status = 'COMPLETED' AND school_id = %s) as total_paid,
                (SELECT balance_after FROM fee_ledger WHERE admno = %s AND school_id = %s ORDER BY id DESC LIMIT 1) as current_balance
        """, (admno, self.school_id, admno, self.school_id, admno, self.school_id))
        return cursor.fetchone()

    def get_payment_history(self, admno):
        cursor = self.connection.cursor()
        cursor.execute("""
            SELECT fr.receipt_no as rcptno, fp.id as payment_id, fp.payment_date as date_of_payment,
                   fp.amount as amount_paid, fp.payment_mode, fp.reference_number as chequeNo, fp.status, ay.year as fncYear
            FROM fee_payments fp
            JOIN fee_ledger fl ON fp.ledger_id = fl.id AND fp.school_id = fl.school_id
            JOIN fee_receipts fr ON fp.id = fr.payment_id AND fp.school_id = fr.school_id
            JOIN academic_years ay ON fl.academic_year_id = ay.id AND fl.school_id = ay.school_id
            WHERE fp.admno = %s AND fp.school_id = %s
            ORDER BY fp.payment_date DESC, fp.id DESC
        """, (admno, self.school_id))
        return cursor.fetchall()

    def get_exam_summaries(self, admno):
        cursor = self.connection.cursor()
        cursor.execute("""
            SELECT e.id as exam_id, e.name as exam_name, e.term, ay.year as academic_year,
                   COUNT(m.id) as subjects_count, SUM(m.mark) as total_marks, AVG(m.mark) as mean_mark
            FROM exam_marks m
            JOIN exam_series e ON m.exam_id = e.id AND m.school_id = e.school_id
            JOIN academic_years ay ON e.academic_year_id = ay.id AND e.school_id = ay.school_id
            WHERE m.student_id = %s AND m.school_id = %s
            GROUP BY e.id, e.name, e.term, ay.year
            ORDER BY ay.year DESC, e.term DESC
        """, (str(admno), self.school_id))
        return cursor.fetchall()

    def get_class_details(self, class_id):
        cursor = self.connection.cursor()
        cursor.execute("SELECT stream_code, academic_year_id FROM classes WHERE classID = %s AND school_id = %s", (class_id, self.school_id))
        return cursor.fetchone()

    def get_transport_route_by_id(self, route_id):
        cursor = self.connection.cursor()
        cursor.execute("""SELECT tr.name, tr.amount, b.reg_no AS bus_reg_no,
            CONCAT_WS(' ', d.firstname, d.surname) AS driver_name,
            CONCAT_WS(' ', cd.firstname, cd.surname) AS co_driver_name
            FROM transport_routes tr JOIN buses b ON b.id=tr.bus_id AND b.school_id=tr.school_id
            LEFT JOIN school_staff ds ON ds.id=b.driver_membership_id AND ds.school_id=b.school_id
            LEFT JOIN staff d ON CONVERT(d.staffID USING utf8mb4) COLLATE utf8mb4_unicode_ci = CONVERT(ds.staff_id USING utf8mb4) COLLATE utf8mb4_unicode_ci
            LEFT JOIN school_staff cds ON cds.id=b.co_driver_membership_id AND cds.school_id=b.school_id
            LEFT JOIN staff cd ON CONVERT(cd.staffID USING utf8mb4) COLLATE utf8mb4_unicode_ci = CONVERT(cds.staff_id USING utf8mb4) COLLATE utf8mb4_unicode_ci
            WHERE tr.id = %s AND tr.school_id = %s AND tr.is_active=1 AND b.active=1
            AND b.driver_membership_id IS NOT NULL AND b.co_driver_membership_id IS NOT NULL""", (route_id, self.school_id))
        return cursor.fetchone()

    def get_student_status_history(self, admno, limit=10):
        try:
            limit = max(1, min(int(limit), 50))
        except (TypeError, ValueError):
            limit = 10
        cursor = self.connection.cursor()
        cursor.execute("""
            SELECT previous_status, new_status, reason, changed_by, effective_at
            FROM student_status_history
            WHERE school_id = %s AND admno = %s
            ORDER BY effective_at DESC, id DESC
            LIMIT %s
        """, (self.school_id, str(admno), limit))
        return cursor.fetchall()

    def get_or_create_votehead(self, name, description):
        cursor = self.connection.cursor()
        cursor.execute("SELECT id FROM fee_voteheads WHERE name = %s AND school_id = %s", (name, self.school_id))
        vh_res = cursor.fetchone()
        if vh_res:
            return vh_res['id']
        cursor.execute("INSERT INTO fee_voteheads (name, description, school_id) VALUES (%s, %s, %s)",
                     (name, description, self.school_id))
        return cursor.lastrowid

    def get_current_term_id(self):
        cursor = self.connection.cursor()
        cursor.execute("SELECT id FROM uniform_term_dates WHERE CURDATE() BETWEEN start_date AND end_date AND school_id = %s LIMIT 1", (self.school_id,))
        term_res = cursor.fetchone()
        if term_res:
            return term_res['id']
        cursor.execute("SELECT id FROM uniform_term_dates WHERE school_id = %s ORDER BY year DESC, term_number DESC LIMIT 1", (self.school_id,))
        term_res = cursor.fetchone()
        return term_res['id'] if term_res else None

    @audit_log('bulk_import_students')
    def bulk_import_students(self, data, user_id=None):
        admnos = data.get('admno[]', [])
        fnames = data.get('fname[]', [])
        mnames = data.get('mname[]', [])
        lnames = data.get('lname[]', [])
        genders = data.get('gender[]', [])
        dobs = data.get('dob[]', [])
        religions = data.get('religion[]', [])
        categories = data.get('category[]', [])
        route_ids = data.get('route_id[]', [])
        class_ids = data.get('class_id[]', [])
        p_names = data.get('parent_name[]', [])
        p_phones = data.get('parent_phone[]', [])
        p_emails = data.get('parent_email[]', [])
        p_ids = data.get('parent_id_no[]', [])
        p_addresses = data.get('home_address[]', [])
        p_residencies = data.get('residency[]', [])
        source_row_numbers = data.get('source_row_number[]', [])

        success_count = 0
        error_count = 0
        self.bulk_import_row_errors = []

        def record_row_error(row_number, admission_number, reason):
            self.bulk_import_row_errors.append({
                'row': row_number,
                'admno': str(admission_number or '').strip(),
                'reason': str(reason or 'Record could not be processed.'),
            })

        cursor = self.connection.cursor()

        for i in range(len(admnos)):
            try:
                row_number = int(source_row_numbers[i]) if i < len(source_row_numbers) else i + 1
                if row_number < 1:
                    row_number = i + 1
            except (TypeError, ValueError):
                row_number = i + 1

            row_values, validation_errors = normalize_bulk_admission_row({
                'admno': admnos[i] if i < len(admnos) else '',
                'fname': fnames[i] if i < len(fnames) else '',
                'mname': mnames[i] if i < len(mnames) else '',
                'lname': lnames[i] if i < len(lnames) else '',
                'gender': genders[i] if i < len(genders) else '',
                'category': categories[i] if i < len(categories) else '',
                'class_id': class_ids[i] if i < len(class_ids) else '',
                'route_id': route_ids[i] if i < len(route_ids) else '',
                'parent_phone': p_phones[i] if i < len(p_phones) else '',
            })
            admno = row_values['admno']
            if validation_errors:
                error_count += 1
                record_row_error(row_number, admno, '; '.join(validation_errors))
                continue
            class_id = row_values['class_id']
            p_phone = row_values['parent_phone']
            cat = row_values['category']
            route_id = row_values['route_id']

            lock_acquired = False
            try:
                self._acquire_admission_number_lock(cursor)
                lock_acquired = True
                if self._admission_number_exists_globally(cursor, admno):
                    error_count += 1
                    record_row_error(row_number, admno, 'Admission number already exists')
                    continue

                class_info = self.get_class_details(class_id)
                if not class_info:
                    error_count += 1
                    record_row_error(row_number, admno, 'Selected class is unavailable for this school')
                    continue

                route_data = None
                if cat == 'Transport':
                    route_data = self.get_transport_route_by_id(route_id)
                    if not route_data:
                        error_count += 1
                        record_row_error(row_number, admno, 'Transport route is unavailable for this school')
                        continue

                final_parent_id = 0
                matched_guardian = None
                if p_phone:
                    matched_guardian = self.get_parent_by_phone(p_phone)
                    if matched_guardian:
                        final_parent_id = matched_guardian['parentid']

                if final_parent_id == 0:
                    final_parent_id = self.get_next_parent_id()

                self.connection.begin()

                cursor.execute("""
                    INSERT INTO studentinfo (
                        AdmNo, parentID, FName, MName, SName, Sex, DoB, Religion,
                        boarding, category, route_id, stream, blocked, Date_Adm, school_id
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 0, NOW(), %s)
                """, (
                    admno, final_parent_id,
                    row_values['fname'],
                    row_values['mname'],
                    row_values['lname'],
                    row_values['gender'],
                    dobs[i] if i < len(dobs) and dobs[i] else None,
                    religions[i] if i < len(religions) and religions[i] else 'Christianity',
                    'YES' if cat == 'Boarding' else 'NO', cat, route_id,
                    class_info['stream_code'], self.school_id
                ))

                pn = p_names[i].strip() if i < len(p_names) else ''
                if pn or p_phone:
                    cursor.execute(
                        "SELECT parentid FROM parentinfo WHERE admno = %s AND school_id = %s LIMIT 1",
                        (admno, self.school_id)
                    )
                    existing_parent = cursor.fetchone()
                    if existing_parent:
                        cursor.execute("""
                            UPDATE parentinfo
                            SET pName = %s, phone1 = %s, email = %s, nationalID = %s, address = %s, hometown = %s
                            WHERE admno = %s AND school_id = %s
                        """, (
                            pn, p_phone,
                            p_emails[i] if i < len(p_emails) else '',
                            p_ids[i] if i < len(p_ids) else '',
                            p_addresses[i] if i < len(p_addresses) else '',
                            p_residencies[i] if i < len(p_residencies) else '',
                            admno, self.school_id
                        ))
                    elif not matched_guardian:
                        cursor.execute("""
                            INSERT INTO parentinfo (parentid, admno, pName, phone1, email, nationalID, address, hometown, regDate, school_id)
                            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, NOW(), %s)
                        """, (
                            final_parent_id, admno, pn, p_phone,
                            p_emails[i] if i < len(p_emails) else '',
                            p_ids[i] if i < len(p_ids) else '',
                            p_addresses[i] if i < len(p_addresses) else '',
                            p_residencies[i] if i < len(p_residencies) else '',
                            self.school_id
                        ))

                self._sync_legacy_classallocation(cursor, admno, class_id, class_info['academic_year_id'])

                cursor.execute("""
                    INSERT INTO class_allocation (student_id, class_id, academic_year_id, school_id, allocation_date, is_current)
                    VALUES (%s, %s, %s, %s, NOW(), TRUE)
                """, (admno, class_id, class_info['academic_year_id'], self.school_id))

                # Handle Fee Invoicing if category == 'Transport' and route_id
                if route_data:
                    votehead_name = "Transport"
                    votehead_id = self.get_or_create_votehead(votehead_name, "Standard Transport Charges")
                    term_id = self.get_current_term_id()
                    if class_info['academic_year_id'] and term_id:
                        from blueprints.fees.services import FeesService
                        fees_service = FeesService(self.connection, school_id=self.school_id)
                        fees_service.invoice_student(
                            admno=admno,
                            year_id=class_info['academic_year_id'],
                            term_id=term_id,
                            structure_id=0,
                            user_id=user_id or 1,
                            custom_items=[{'votehead_id': votehead_id, 'votehead_name': votehead_name, 'amount': route_data['amount']}]
                        )

                self.connection.commit()
                success_count += 1

            except Exception as e:
                self.connection.rollback()
                error_count += 1
                record_row_error(row_number, admno, 'Record could not be saved; contact an administrator if the problem persists')
                current_app.logger.error(f"Error importing {admno}: {str(e)}")
            finally:
                if lock_acquired:
                    self._release_admission_number_lock(cursor)

        return success_count, error_count

    def get_students_for_subject_enrollment(self):
        cursor = self.connection.cursor()
        cursor.execute("""
            SELECT s.AdmNo as admno, CONCAT(s.FName, ' ', s.SName) as full_name, ca.class_id, c.display_name
            FROM studentinfo s
            JOIN class_allocation ca ON s.AdmNo = ca.student_id AND ca.is_current = TRUE AND s.school_id = ca.school_id
            JOIN classes c ON ca.class_id = c.classID AND ca.school_id = c.school_id
            WHERE s.blocked = 'NO' AND s.school_id = %s
            ORDER BY s.FName, s.SName
        """, (self.school_id,))
        return cursor.fetchall()

    def search_students_for_subjects(self, query):
        cursor = self.connection.cursor()
        cursor.execute("""
                        SELECT s.AdmNo, s.FName, s.MName, s.SName as LName,
                                     COALESCE(c_current.display_name, c_legacy.class_name) as class_name
                        FROM studentinfo s
                        LEFT JOIN class_allocation modern_ca ON s.AdmNo = modern_ca.student_id AND modern_ca.is_current = TRUE AND s.school_id = modern_ca.school_id
                        LEFT JOIN classes c_current ON modern_ca.class_id = c_current.classID AND modern_ca.school_id = c_current.school_id
                        LEFT JOIN classallocation legacy_ca ON s.AdmNo = legacy_ca.AdmNo AND s.school_id = legacy_ca.school_id
                        LEFT JOIN classes c_legacy ON legacy_ca.classID = c_legacy.classID AND legacy_ca.school_id = c_legacy.school_id
            WHERE (s.AdmNo LIKE %s OR s.FName LIKE %s OR s.SName LIKE %s)
              AND s.school_id = %s
            GROUP BY s.AdmNo
            LIMIT 20
        """, (f"%{query}%", f"%{query}%", f"%{query}%", self.school_id))
        return cursor.fetchall()

    def get_current_allocation(self, student_id):
        cursor = self.connection.cursor()
        cursor.execute("""
            SELECT ca.*, c.display_name, c.classID, ay.year
            FROM class_allocation ca
            JOIN classes c ON ca.class_id = c.classID AND ca.school_id = c.school_id
            JOIN academic_years ay ON ca.academic_year_id = ay.id AND ca.school_id = ay.school_id
            WHERE ca.student_id = %s AND ca.is_current = TRUE AND ca.school_id = %s
            LIMIT 1
        """, (student_id, self.school_id))
        return cursor.fetchone()

    def get_available_subjects_for_class(self, class_id):
        cursor = self.connection.cursor()
        cursor.execute("""
            SELECT s.subjectNo as id, s.code, s.subjectName as name, cs.is_compulsory
            FROM class_subjects cs
                        JOIN subjects s ON cs.subject_id = s.subjectNo AND cs.school_id = s.school_id
            WHERE cs.class_id = %s AND cs.is_active = TRUE
              AND cs.school_id = %s AND s.school_id = %s
            ORDER BY s.code
        """, (class_id, self.school_id, self.school_id))
        return cursor.fetchall()

    def get_enrolled_subject_ids(self, allocation_id):
        cursor = self.connection.cursor()
        cursor.execute("""
            SELECT subject_id FROM student_subjects
            WHERE class_allocation_id = %s AND is_active = TRUE AND school_id = %s
        """, (allocation_id, self.school_id))
        return [row['subject_id'] for row in cursor.fetchall()]

    def clear_student_subject_enrollments(self, allocation_id):
        self._assert_class_allocation_belongs_to_school(allocation_id)
        cursor = self.connection.cursor()
        cursor.execute(
            "UPDATE student_subjects SET is_active = FALSE WHERE class_allocation_id = %s AND school_id = %s",
            (allocation_id, self.school_id),
        )
        self.connection.commit()
