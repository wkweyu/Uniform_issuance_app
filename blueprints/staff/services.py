import json
import re
from datetime import date

import pymysql

from blueprints.auth.utils import hash_password


class StaffError(ValueError):
    """Raised when a staff profile operation violates its domain rules."""


_STAFF_ID = re.compile(r'^[A-Za-z0-9._-]{1,12}$')
_GENERATED_STAFF_ID = re.compile(r'^STF([0-9]{9})$', re.I)
_EMPLOYMENT_STATUSES = {'active', 'inactive', 'terminated'}
_IDENTITY_FIELDS = ('initials', 'surname', 'firstname', 'phone1', 'phone2')


def _next_generated_staff_id(existing_ids):
    highest = 0
    for value in existing_ids:
        match = _GENERATED_STAFF_ID.fullmatch(str(value or ''))
        if match:
            highest = max(highest, int(match.group(1)))
    if highest >= 999_999_999:
        raise StaffError('The automatic staff ID range is exhausted; enter a staff ID manually.')
    return f'STF{highest + 1:09d}'


class StaffService:
    def __init__(self, connection, school_id, actor_user_id):
        if not school_id or not actor_user_id:
            raise StaffError('A valid school and signed-in user are required.')
        self.connection = connection
        self.cursor = connection.cursor(pymysql.cursors.DictCursor)
        self.school_id = int(school_id)
        self.actor_user_id = int(actor_user_id)

    @staticmethod
    def _normalize_staff_id(value):
        staff_id = (value or '').strip()
        if not _STAFF_ID.fullmatch(staff_id):
            raise StaffError('Staff ID must be 1-12 letters, numbers, dots, underscores, or hyphens.')
        return staff_id

    def _generate_staff_id(self):
        # Lock the generated-ID key range during this transaction so concurrent
        # creates choose different next IDs on InnoDB databases.
        self.cursor.execute(
            "SELECT staffID FROM staff WHERE staffID LIKE %s FOR UPDATE",
            ('STF%',),
        )
        return _next_generated_staff_id(
            row['staffID'] for row in self.cursor.fetchall()
        )

    @staticmethod
    def _normalize_date(value, field):
        if not value:
            return None
        try:
            return date.fromisoformat(value)
        except ValueError as exc:
            raise StaffError(f'{field} must be a valid date.') from exc

    def list_staff(self, search=''):
        query = (
            "SELECT ss.id AS membership_id, ss.staff_id, ss.status, ss.job_title, ss.department, "
            "ss.is_teacher, ss.start_date, ss.end_date, s.initials, s.surname, "
            "s.firstname, s.phone1, s.phone2, u.username, "
            "pe.id AS payroll_employee_id, pe.is_active AS payroll_active "
            "FROM school_staff ss "
            "JOIN staff s ON "
            "CONVERT(s.staffID USING utf8mb4) COLLATE utf8mb4_unicode_ci = "
            "CONVERT(ss.staff_id USING utf8mb4) COLLATE utf8mb4_unicode_ci "
            "LEFT JOIN users u ON u.userNo = ss.user_id AND u.school_id = ss.school_id "
            "LEFT JOIN payroll_employees pe "
            "ON pe.school_id = ss.school_id AND "
            "CONVERT(pe.staff_id USING utf8mb4) COLLATE utf8mb4_unicode_ci = "
            "CONVERT(ss.staff_id USING utf8mb4) COLLATE utf8mb4_unicode_ci "
            "WHERE ss.school_id = %s"
        )
        params = [self.school_id]
        search = (search or '').strip()
        if search:
            query += (
                " AND (ss.staff_id LIKE %s OR s.surname LIKE %s "
                "OR s.firstname LIKE %s OR ss.job_title LIKE %s OR ss.department LIKE %s)"
            )
            term = f'%{search}%'
            params.extend([term, term, term, term, term])
        query += " ORDER BY s.surname, s.firstname, ss.staff_id"
        self.cursor.execute(query, tuple(params))
        return self.cursor.fetchall()

    def get_membership(self, membership_id):
        self.cursor.execute(
            "SELECT ss.id AS membership_id, ss.school_id, ss.staff_id, ss.user_id, "
            "ss.status, ss.job_title, ss.department, ss.is_teacher, ss.start_date, ss.end_date, "
            "s.initials, s.surname, s.firstname, s.phone1, s.phone2, u.username, "
            "u.access_flag AS user_active, "
            "pe.id AS payroll_employee_id, pe.is_active AS payroll_active "
            "FROM school_staff ss "
            "JOIN staff s ON "
            "CONVERT(s.staffID USING utf8mb4) COLLATE utf8mb4_unicode_ci = "
            "CONVERT(ss.staff_id USING utf8mb4) COLLATE utf8mb4_unicode_ci "
            "LEFT JOIN users u ON u.userNo = ss.user_id AND u.school_id = ss.school_id "
            "LEFT JOIN payroll_employees pe "
            "ON pe.school_id = ss.school_id AND "
            "CONVERT(pe.staff_id USING utf8mb4) COLLATE utf8mb4_unicode_ci = "
            "CONVERT(ss.staff_id USING utf8mb4) COLLATE utf8mb4_unicode_ci "
            "WHERE ss.id = %s AND ss.school_id = %s",
            (membership_id, self.school_id),
        )
        row = self.cursor.fetchone()
        if not row:
            raise StaffError('Staff record not found for this school.')
        return row

    def create_membership(
        self,
        staff_id,
        surname,
        firstname,
        initials='',
        phone1='',
        phone2='',
        job_title='',
        department='',
        is_teacher=False,
        start_date=None,
    ):
        supplied_staff_id = (staff_id or '').strip()
        if supplied_staff_id:
            staff_id = self._normalize_staff_id(supplied_staff_id)
        fields = {
            'surname': (surname or '').strip(),
            'firstname': (firstname or '').strip(),
            'initials': (initials or '').strip(),
            'phone1': (phone1 or '').strip(),
            'phone2': (phone2 or '').strip(),
        }
        if len(fields['surname']) > 128 or len(fields['firstname']) > 128:
            raise StaffError('First and last names must be at most 128 characters.')
        for field in ('initials',):
            if len(fields[field]) > 128:
                raise StaffError(f'{field.capitalize()} must be at most 128 characters.')
        for field in ('phone1', 'phone2'):
            if len(fields[field]) > 16:
                raise StaffError(f'{field.capitalize()} must be at most 16 characters.')
        job_title = (job_title or '').strip()
        if len(job_title) > 128:
            raise StaffError('Job title must be at most 128 characters.')
        department = (department or '').strip()
        if len(department) > 100:
            raise StaffError('Department must be at most 100 characters.')
        start_date = self._normalize_date(start_date, 'Start date')

        self.connection.begin()
        try:
            generated_staff_id = not supplied_staff_id
            if generated_staff_id:
                staff_id = self._generate_staff_id()
            self.cursor.execute(
                "SELECT staffID FROM staff WHERE staffID = %s FOR UPDATE",
                (staff_id,),
            )
            identity_exists = self.cursor.fetchone() is not None
            if not identity_exists:
                if not fields['surname'] or not fields['firstname']:
                    raise StaffError(
                        'First and last names are required when creating a new staff identity.'
                    )
                self.cursor.execute(
                    "INSERT INTO staff (staffID, surname, firstname, initials, phone1, phone2) "
                    "VALUES (%s, %s, %s, %s, %s, %s)",
                    (
                        staff_id, fields['surname'], fields['firstname'],
                        fields['initials'], fields['phone1'], fields['phone2'],
                    ),
                )
                self._audit_identity(staff_id, 'created', list(_IDENTITY_FIELDS))

            self.cursor.execute(
                "SELECT id FROM school_staff WHERE school_id = %s AND staff_id = %s",
                (self.school_id, staff_id),
            )
            if self.cursor.fetchone():
                raise StaffError('This staff member already has a record at this school.')

            self.cursor.execute(
                "INSERT INTO school_staff "
                "(school_id, staff_id, status, job_title, department, is_teacher, start_date, created_by, updated_by) "
                "VALUES (%s, %s, 'active', %s, %s, %s, %s, %s, %s)",
                (
                    self.school_id, staff_id, job_title or None, department or None, int(bool(is_teacher)),
                    start_date, self.actor_user_id, self.actor_user_id,
                ),
            )
            membership_id = self.cursor.lastrowid
            self.connection.commit()
            return membership_id, identity_exists, staff_id
        except Exception:
            self.connection.rollback()
            raise

    def update_employment(
        self, membership_id, job_title, is_teacher, status, start_date, end_date, department=''
    ):
        job_title = (job_title or '').strip()
        if len(job_title) > 128:
            raise StaffError('Job title must be at most 128 characters.')
        department = (department or '').strip()
        if len(department) > 100:
            raise StaffError('Department must be at most 100 characters.')
        if status not in _EMPLOYMENT_STATUSES:
            raise StaffError('Employment status is invalid.')
        start_date = self._normalize_date(start_date, 'Start date')
        end_date = self._normalize_date(end_date, 'End date')
        if start_date and end_date and end_date < start_date:
            raise StaffError('End date cannot be earlier than start date.')

        self.connection.begin()
        try:
            membership = self.get_membership(membership_id)
            self.cursor.execute(
                "UPDATE school_staff SET job_title = %s, department = %s, is_teacher = %s, status = %s, "
                "start_date = %s, end_date = %s, updated_by = %s "
                "WHERE id = %s AND school_id = %s",
                (
                    job_title or None, department or None, int(bool(is_teacher)), status, start_date,
                    end_date, self.actor_user_id, membership_id, self.school_id,
                ),
            )
            if status != 'active':
                if membership['user_id']:
                    self.cursor.execute(
                        "UPDATE users SET access_flag = 0 "
                        "WHERE userNo = %s AND school_id = %s",
                        (membership['user_id'], self.school_id),
                    )
                self.cursor.execute(
                    "UPDATE payroll_employees SET is_active = 0 "
                    "WHERE staff_id = %s AND school_id = %s",
                    (membership['staff_id'], self.school_id),
                )
            if bool(is_teacher) and membership['user_id'] and status == 'active':
                self._grant_teacher_modules(membership['user_id'])
            self.connection.commit()
        except Exception:
            self.connection.rollback()
            raise

    def link_login(self, membership_id, user_id=None, username=None, password=None):
        self.connection.begin()
        try:
            membership = self.get_membership(membership_id)
            if membership['user_id']:
                raise StaffError('A login account is already linked to this staff membership.')

            if username is not None:
                username = (username or '').strip()
                if not username or len(username) > 32:
                    raise StaffError('Username must be 1–32 characters.')
                if not password or len(password) < 8:
                    raise StaffError('New login passwords must contain at least 8 characters.')
                self.cursor.execute(
                    "SELECT userNo FROM users WHERE username = %s",
                    (username,),
                )
                if self.cursor.fetchone():
                    raise StaffError('That username is already in use.')
                self.cursor.execute(
                    "INSERT INTO users (StaffID, username, pwd, access_flag, TA, school_id) "
                    "VALUES (%s, %s, %s, 1, 0, %s)",
                    (
                        membership['staff_id'], username, hash_password(password),
                        self.school_id,
                    ),
                )
                user_id = self.cursor.lastrowid
            else:
                try:
                    user_id = int(user_id)
                except (TypeError, ValueError) as exc:
                    raise StaffError('Select a valid school login account.') from exc
                self.cursor.execute(
                    "SELECT userNo, StaffID FROM users "
                    "WHERE userNo = %s AND school_id = %s AND access_flag = 1 "
                    "FOR UPDATE",
                    (user_id, self.school_id),
                )
                user = self.cursor.fetchone()
                if not user:
                    raise StaffError('Login account must be active and belong to this school.')
                if user['StaffID'] and user['StaffID'] != membership['staff_id']:
                    raise StaffError('This login is already associated with another staff ID.')
                self.cursor.execute(
                    "SELECT id FROM school_staff WHERE user_id = %s",
                    (user_id,),
                )
                if self.cursor.fetchone():
                    raise StaffError('This login is already linked to a staff profile.')
                self.cursor.execute(
                    "UPDATE users SET StaffID = %s WHERE userNo = %s AND school_id = %s",
                    (membership['staff_id'], user_id, self.school_id),
                )

            self.cursor.execute(
                "UPDATE school_staff SET user_id = %s, updated_by = %s "
                "WHERE id = %s AND school_id = %s AND user_id IS NULL",
                (user_id, self.actor_user_id, membership_id, self.school_id),
            )
            if self.cursor.rowcount != 1:
                raise StaffError('Unable to link this login to the school staff record.')
            if membership['is_teacher'] and membership['status'] == 'active':
                self._grant_teacher_modules(user_id)
            self.connection.commit()
            return user_id, username is not None
        except pymysql.err.IntegrityError as exc:
            self.connection.rollback()
            raise StaffError('The login or staff membership conflicts with an existing record.') from exc
        except Exception:
            self.connection.rollback()
            raise

    def set_login_active(self, membership_id, active):
        self.connection.begin()
        try:
            membership = self.get_membership(membership_id)
            if not membership['user_id']:
                raise StaffError('No login is linked to this staff membership.')
            if active and membership['status'] != 'active':
                raise StaffError('Reactivate the school employment record before its login.')
            self.cursor.execute(
                "UPDATE users SET access_flag = %s "
                "WHERE userNo = %s AND school_id = %s",
                (int(bool(active)), membership['user_id'], self.school_id),
            )
            if self.cursor.rowcount != 1:
                raise StaffError('Linked login was not found in this school.')
            self.connection.commit()
        except Exception:
            self.connection.rollback()
            raise

    def _grant_teacher_modules(self, user_id):
        self.cursor.execute(
            "INSERT INTO user_module_access (user_id, school_id, module_code, can_write, granted_by) "
            "VALUES (%s, %s, 'classes', 1, %s), (%s, %s, 'exams', 1, %s) "
            "ON DUPLICATE KEY UPDATE can_write = GREATEST(can_write, VALUES(can_write))",
            (
                user_id, self.school_id, self.actor_user_id,
                user_id, self.school_id, self.actor_user_id,
            ),
        )

    def update_global_identity(
        self, staff_id, surname, firstname, initials='', phone1='', phone2=''
    ):
        staff_id = self._normalize_staff_id(staff_id)
        fields = {
            'surname': (surname or '').strip(),
            'firstname': (firstname or '').strip(),
            'initials': (initials or '').strip(),
            'phone1': (phone1 or '').strip(),
            'phone2': (phone2 or '').strip(),
        }
        if not fields['surname'] or not fields['firstname']:
            raise StaffError('First and last names are required.')
        if len(fields['surname']) > 128 or len(fields['firstname']) > 128:
            raise StaffError('First and last names must be at most 128 characters.')
        if len(fields['initials']) > 128 or len(fields['phone1']) > 16 or len(fields['phone2']) > 16:
            raise StaffError('One or more identity fields exceed the allowed length.')

        self.connection.begin()
        try:
            self.cursor.execute(
                "SELECT surname, firstname, initials, phone1, phone2 "
                "FROM staff WHERE staffID = %s FOR UPDATE",
                (staff_id,),
            )
            old = self.cursor.fetchone()
            if not old:
                raise StaffError('Canonical staff identity not found.')
            changed = [
                field for field in _IDENTITY_FIELDS
                if (old.get(field) or '') != (fields[field] or '')
            ]
            self.cursor.execute(
                "UPDATE staff SET surname = %s, firstname = %s, initials = %s, "
                "phone1 = %s, phone2 = %s WHERE staffID = %s",
                (
                    fields['surname'], fields['firstname'], fields['initials'],
                    fields['phone1'], fields['phone2'], staff_id,
                ),
            )
            if changed:
                self._audit_identity(staff_id, 'updated', changed)
            self.connection.commit()
        except Exception:
            self.connection.rollback()
            raise

    def _audit_identity(self, staff_id, action, changed_fields):
        self.cursor.execute(
            "INSERT INTO staff_identity_audit "
            "(staff_id, actor_user_id, actor_school_id, action, changed_fields) "
            "VALUES (%s, %s, %s, %s, %s)",
            (
                staff_id, self.actor_user_id, self.school_id,
                action, json.dumps(changed_fields),
            ),
        )

    def unlinked_users(self, membership_id):
        self.get_membership(membership_id)
        self.cursor.execute(
            "SELECT u.userNo, u.username FROM users u "
            "LEFT JOIN school_staff ss ON ss.user_id = u.userNo "
            "WHERE u.school_id = %s AND u.access_flag = 1 "
            "AND ss.id IS NULL ORDER BY u.username",
            (self.school_id,),
        )
        return self.cursor.fetchall()

    def reconciliation_summary(self):
        queries = {
            'duplicate_canonical_identities': (
                "SELECT COUNT(*) AS count FROM ("
                "SELECT staffID FROM staff GROUP BY staffID HAVING COUNT(*) > 1"
                ") duplicates"
            ),
            'duplicate_school_memberships': (
                "SELECT COUNT(*) AS count FROM ("
                "SELECT school_id, staff_id FROM school_staff "
                "GROUP BY school_id, staff_id HAVING COUNT(*) > 1"
                ") duplicates"
            ),
            'conflicting_login_links': (
                "SELECT COUNT(*) AS count FROM ("
                "SELECT user_id FROM school_staff WHERE user_id IS NOT NULL "
                "GROUP BY user_id HAVING COUNT(*) > 1"
                ") duplicates"
            ),
            'orphan_user_staff_references': (
                "SELECT COUNT(*) AS count FROM users u "
                "LEFT JOIN staff s ON "
                "CONVERT(s.staffID USING utf8mb4) COLLATE utf8mb4_unicode_ci = "
                "CONVERT(u.StaffID USING utf8mb4) COLLATE utf8mb4_unicode_ci "
                "WHERE u.StaffID IS NOT NULL AND u.StaffID <> '' AND s.staffID IS NULL"
            ),
            'unlinked_user_staff_references': (
                "SELECT COUNT(*) AS count FROM users u "
                "JOIN staff s ON "
                "CONVERT(s.staffID USING utf8mb4) COLLATE utf8mb4_unicode_ci = "
                "CONVERT(u.StaffID USING utf8mb4) COLLATE utf8mb4_unicode_ci "
                "LEFT JOIN school_staff ss ON ss.user_id = u.userNo "
                "AND ss.school_id = u.school_id AND "
                "CONVERT(ss.staff_id USING utf8mb4) COLLATE utf8mb4_unicode_ci = "
                "CONVERT(s.staffID USING utf8mb4) COLLATE utf8mb4_unicode_ci "
                "WHERE u.StaffID IS NOT NULL AND u.StaffID <> '' AND ss.id IS NULL"
            ),
            'conflicting_staff_login_references': (
                "SELECT COUNT(*) AS count FROM school_staff ss "
                "JOIN users u ON u.userNo = ss.user_id "
                "WHERE CONVERT(u.StaffID USING utf8mb4) COLLATE utf8mb4_unicode_ci <> "
                "CONVERT(ss.staff_id USING utf8mb4) COLLATE utf8mb4_unicode_ci"
            ),
            'missing_school_references': (
                "SELECT COUNT(*) AS count FROM school_staff ss "
                "LEFT JOIN schools sc ON sc.id = ss.school_id WHERE sc.id IS NULL"
            ),
            'cross_school_memberships': (
                "SELECT COUNT(*) AS count FROM ("
                "SELECT staff_id FROM school_staff GROUP BY staff_id "
                "HAVING COUNT(DISTINCT school_id) > 1"
                ") memberships"
            ),
        }
        result = {}
        for key, query in queries.items():
            self.cursor.execute(query)
            result[key] = int(self.cursor.fetchone()['count'])
        self.cursor.execute(
            "SELECT COUNT(*) AS count FROM school_staff ss "
            "JOIN users u ON u.userNo = ss.user_id "
            "WHERE u.school_id <> ss.school_id"
        )
        result['cross_school_login_links'] = int(self.cursor.fetchone()['count'])
        return result
