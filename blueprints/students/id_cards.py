"""School-scoped student ID card lifecycle and print data services."""

from __future__ import annotations

from datetime import date
import calendar
import re
import secrets


ID_CARD_PERMISSIONS = (
    'card_view', 'card_generate', 'card_issue', 'card_bulk', 'card_replace',
    'card_revoke', 'card_configure', 'card_verify',
)
CARD_STATUSES = ('ACTIVE', 'EXPIRED', 'REVOKED', 'REPLACED')
DEFAULT_CARD_CONFIG = {
    'primary_color': '#1e40af',
    'secondary_color': '#6d28d9',
    'orientation': 'portrait',
    'expiry_months': None,
    'footer_text': '',
}


class StudentIDCardError(ValueError):
    """A card operation is invalid for the current school/student state."""


def _row_dict(row, cursor):
    if isinstance(row, dict):
        return row
    return dict(zip((column[0] for column in cursor.description), row))


def _valid_color(value):
    value = str(value or '').strip()
    if not re.fullmatch(r'#[0-9a-fA-F]{6}', value):
        raise StudentIDCardError('Enter a valid six-digit hexadecimal colour.')
    return value.lower()


class StudentIDCardService:
    """Own card records and transactions; all lookups include school_id."""

    def __init__(self, connection, school_id):
        self.connection = connection
        self.school_id = int(school_id)

    def permissions_for_user(self, user_id):
        with self.connection.cursor() as cursor:
            cursor.execute(
                'SELECT permission_code FROM student_document_permissions '
                'WHERE school_id = %s AND user_id = %s',
                (self.school_id, int(user_id)),
            )
            return {row['permission_code'] for row in cursor.fetchall()
                    if row.get('permission_code') in ID_CARD_PERMISSIONS}

    def get_config(self):
        with self.connection.cursor() as cursor:
            cursor.execute(
                'SELECT primary_color, secondary_color, orientation, expiry_months, '
                'footer_text FROM student_id_card_settings WHERE school_id = %s',
                (self.school_id,),
            )
            row = cursor.fetchone()
        return {**DEFAULT_CARD_CONFIG, **(row or {})}

    def save_config(self, *, primary_color, secondary_color, orientation,
                    expiry_months=None, footer_text='', actor_user_id):
        orientation = str(orientation or '').strip().lower()
        if orientation not in {'portrait', 'landscape'}:
            raise StudentIDCardError('Choose portrait or landscape card orientation.')
        if expiry_months in ('', None):
            expiry_months = None
        else:
            try:
                expiry_months = int(expiry_months)
            except (TypeError, ValueError):
                raise StudentIDCardError('Expiry duration must be a whole number of months.') from None
            if not 1 <= expiry_months <= 120:
                raise StudentIDCardError('Expiry duration must be between 1 and 120 months.')
        footer_text = str(footer_text or '').strip()
        if len(footer_text) > 180:
            raise StudentIDCardError('Footer text must be 180 characters or fewer.')
        with self.connection.cursor() as cursor:
            cursor.execute(
                '''INSERT INTO student_id_card_settings
                    (school_id, primary_color, secondary_color, orientation, expiry_months,
                     footer_text, updated_by)
                   VALUES (%s, %s, %s, %s, %s, %s, %s)
                   ON DUPLICATE KEY UPDATE primary_color=VALUES(primary_color),
                     secondary_color=VALUES(secondary_color), orientation=VALUES(orientation),
                     expiry_months=VALUES(expiry_months), footer_text=VALUES(footer_text),
                     updated_by=VALUES(updated_by), updated_at=CURRENT_TIMESTAMP(6)''',
                (self.school_id, _valid_color(primary_color), _valid_color(secondary_color),
                 orientation, expiry_months, footer_text, int(actor_user_id)),
            )
        self.connection.commit()
        return self.get_config()

    def _student_for_update(self, cursor, admno):
        cursor.execute(
            '''SELECT s.AdmNo, s.FName, s.MName, s.SName, s.Sex, s.blocked,
                      COALESCE(NULLIF(TRIM(c.display_name), ''), c.class_name) AS class_name,
                      COALESCE(NULLIF(TRIM(c.stream_code), ''), NULLIF(TRIM(s.stream), '')) AS stream
               FROM studentinfo s
               LEFT JOIN class_allocation ca
                 ON ca.id = (SELECT ca2.id FROM class_allocation ca2
                    WHERE ca2.school_id = s.school_id AND ca2.student_id = s.AdmNo
                    ORDER BY ca2.is_current DESC, ca2.allocation_date DESC, ca2.id DESC LIMIT 1)
               LEFT JOIN classes c ON c.classID = ca.class_id AND c.school_id = s.school_id
               WHERE s.school_id = %s AND s.AdmNo = %s FOR UPDATE''',
            (self.school_id, str(admno)),
        )
        row = cursor.fetchone()
        return row

    def issue(self, *, admno, actor_user_id, expires_at=None,
              replace_card_id=None, ip_address=None):
        """Issue/replace atomically, serializing operations on the student row."""
        if expires_at in ('', None):
            expires_at = None
        elif isinstance(expires_at, str):
            try:
                expires_at = date.fromisoformat(expires_at)
            except ValueError:
                raise StudentIDCardError('Enter a valid expiry date.') from None
        if expires_at and expires_at < date.today():
            raise StudentIDCardError('Card expiry must be today or later.')

        token = secrets.token_urlsafe(32)
        serial = f'{self.school_id}-{secrets.token_hex(6).upper()}'
        try:
            with self.connection.cursor() as cursor:
                student = self._student_for_update(cursor, admno)
                if not student:
                    raise StudentIDCardError('Student not found for the active school.')
                if str(student.get('blocked') or '').strip().upper() in {'YES', '1', 'TRUE'}:
                    raise StudentIDCardError('A blocked student is not eligible for a new card.')
                cursor.execute(
                    '''SELECT id FROM student_documents WHERE school_id=%s AND admno=%s
                       AND category_code='STUDENT_PHOTO' AND document_status='ACTIVE'
                       ORDER BY version_no DESC,id DESC LIMIT 1''',
                    (self.school_id, str(admno)),
                )
                if not cursor.fetchone():
                    raise StudentIDCardError('Upload an active passport photograph before issuing a card.')

                self._expire_due_for_student(cursor, admno, actor_user_id, ip_address)
                cursor.execute(
                    '''SELECT id, card_serial, card_status FROM student_id_cards
                       WHERE school_id=%s AND admno=%s AND card_status='ACTIVE' FOR UPDATE''',
                    (self.school_id, str(admno)),
                )
                current = cursor.fetchone()
                event_type = 'ISSUED'
                replaced_id = None
                if replace_card_id is not None:
                    cursor.execute(
                        '''SELECT id, card_status FROM student_id_cards
                           WHERE id=%s AND school_id=%s AND admno=%s FOR UPDATE''',
                        (int(replace_card_id), self.school_id, str(admno)),
                    )
                    selected = cursor.fetchone()
                    if not selected or selected['card_status'] != 'ACTIVE':
                        raise StudentIDCardError('The selected card is no longer active.')
                    if not current or int(current['id']) != int(selected['id']):
                        raise StudentIDCardError('The selected card is no longer the active card.')
                    replaced_id = int(current['id'])
                    cursor.execute(
                        "UPDATE student_id_cards SET card_status='REPLACED', modified_at=CURRENT_TIMESTAMP(6) "
                        'WHERE id=%s AND school_id=%s AND card_status=\'ACTIVE\'',
                        (replaced_id, self.school_id),
                    )
                    event_type = 'REPLACED'
                elif current:
                    raise StudentIDCardError('An active card already exists. Use Replace or Reprint.')

                if expires_at is None:
                    expiry_months = self.get_config().get('expiry_months')
                    if expiry_months:
                        today = date.today()
                        month_index = today.month - 1 + int(expiry_months)
                        year, month = today.year + month_index // 12, month_index % 12 + 1
                        expires_at = date(year, month, min(today.day, calendar.monthrange(year, month)[1]))

                cursor.execute(
                    '''INSERT INTO student_id_cards
                        (school_id, admno, card_serial, card_token, card_status, issued_at,
                         expires_at, issued_by, replaced_card_id)
                       VALUES (%s, %s, %s, %s, 'ACTIVE', CURRENT_TIMESTAMP(6), %s, %s, %s)''',
                    (self.school_id, str(admno), serial, token, expires_at,
                     int(actor_user_id), replaced_id),
                )
                card_id = cursor.lastrowid
                cursor.execute(
                    '''INSERT INTO student_id_card_events
                        (school_id, card_id, admno, event_type, actor_user_id, details, ip_address)
                       VALUES (%s,%s,%s,%s,%s,%s,%s)''',
                    (self.school_id, card_id, str(admno), event_type, int(actor_user_id),
                     f'Card {serial}' + (f'; replaced card #{replaced_id}' if replaced_id else ''),
                     ip_address),
                )
                if replaced_id:
                    cursor.execute(
                        '''INSERT INTO student_id_card_events
                            (school_id, card_id, admno, event_type, actor_user_id, details, ip_address)
                           VALUES (%s,%s,%s,'REPLACED',%s,%s,%s)''',
                        (self.school_id, replaced_id, str(admno), int(actor_user_id),
                         f'Replaced by card {serial}', ip_address),
                    )
                self.connection.commit()
                return self.get_card(admno, card_id)
        except Exception:
            self.connection.rollback()
            raise

    def _expire_due_for_student(self, cursor, admno, actor_user_id, ip_address=None):
        cursor.execute(
            '''SELECT id, card_serial FROM student_id_cards
               WHERE school_id=%s AND admno=%s AND card_status='ACTIVE'
                 AND expires_at IS NOT NULL AND expires_at < CURRENT_DATE() FOR UPDATE''',
            (self.school_id, str(admno)),
        )
        rows = cursor.fetchall()
        for row in rows:
            cursor.execute(
                "UPDATE student_id_cards SET card_status='EXPIRED', modified_at=CURRENT_TIMESTAMP(6) "
                'WHERE id=%s AND school_id=%s AND card_status=\'ACTIVE\'',
                (int(row['id']), self.school_id),
            )
            cursor.execute(
                '''INSERT INTO student_id_card_events
                   (school_id,card_id,admno,event_type,actor_user_id,details,ip_address)
                   VALUES (%s,%s,%s,'EXPIRED',%s,%s,%s)''',
                (self.school_id, int(row['id']), str(admno), int(actor_user_id),
                 f'Card {row["card_serial"]} reached its expiry date', ip_address),
            )

    def expire_due_cards(self, *, actor_user_id=0, limit=100):
        """Materialize due expiry states and append matching audit events."""
        try:
            limit = int(limit)
        except (TypeError, ValueError):
            raise StudentIDCardError('Expiry reconciliation limit must be a whole number.') from None
        if not 1 <= limit <= 500:
            raise StudentIDCardError('Expiry reconciliation limit must be between 1 and 500.')
        try:
            with self.connection.cursor() as cursor:
                cursor.execute(
                    '''SELECT id, admno, card_serial FROM student_id_cards
                       WHERE school_id=%s AND card_status='ACTIVE' AND expires_at IS NOT NULL
                         AND expires_at<CURRENT_DATE() ORDER BY expires_at,id LIMIT %s FOR UPDATE''',
                    (self.school_id, limit),
                )
                rows = cursor.fetchall()
                for row in rows:
                    cursor.execute(
                        "UPDATE student_id_cards SET card_status='EXPIRED', modified_at=CURRENT_TIMESTAMP(6) "
                        'WHERE id=%s AND school_id=%s AND card_status=\'ACTIVE\'',
                        (int(row['id']), self.school_id),
                    )
                    cursor.execute(
                        '''INSERT INTO student_id_card_events
                           (school_id,card_id,admno,event_type,actor_user_id,details)
                           VALUES (%s,%s,%s,'EXPIRED',%s,%s)''',
                        (self.school_id, int(row['id']), str(row['admno']), int(actor_user_id),
                         f'Card {row["card_serial"]} reached its expiry date'),
                    )
            self.connection.commit()
            return len(rows)
        except Exception:
            self.connection.rollback()
            raise

    def revoke(self, *, admno, card_id, actor_user_id, reason, ip_address=None):
        reason = str(reason or '').strip()
        if not reason:
            raise StudentIDCardError('Enter a reason for revoking this card.')
        if len(reason) > 500:
            raise StudentIDCardError('Revocation reason must be 500 characters or fewer.')
        try:
            with self.connection.cursor() as cursor:
                if not self._student_for_update(cursor, admno):
                    raise StudentIDCardError('Student not found for the active school.')
                cursor.execute(
                    '''SELECT id, card_status FROM student_id_cards
                       WHERE id=%s AND school_id=%s AND admno=%s FOR UPDATE''',
                    (int(card_id), self.school_id, str(admno)),
                )
                row = cursor.fetchone()
                if not row or row['card_status'] != 'ACTIVE':
                    raise StudentIDCardError('Only an active card can be revoked.')
                cursor.execute(
                    '''UPDATE student_id_cards SET card_status='REVOKED', revoked_at=CURRENT_TIMESTAMP(6),
                       revoked_by=%s, revocation_reason=%s, modified_at=CURRENT_TIMESTAMP(6)
                       WHERE id=%s AND school_id=%s AND card_status='ACTIVE' ''',
                    (int(actor_user_id), reason, int(card_id), self.school_id),
                )
                cursor.execute(
                    '''INSERT INTO student_id_card_events
                       (school_id,card_id,admno,event_type,actor_user_id,details,ip_address)
                       VALUES (%s,%s,%s,'REVOKED',%s,%s,%s)''',
                    (self.school_id, int(card_id), str(admno), int(actor_user_id), reason, ip_address),
                )
            self.connection.commit()
        except Exception:
            self.connection.rollback()
            raise

    def reprint(self, *, admno, card_id, actor_user_id, ip_address=None):
        try:
            with self.connection.cursor() as cursor:
                cursor.execute(
                    '''SELECT id, card_status, expires_at,
                              CASE WHEN card_status='ACTIVE' AND expires_at IS NOT NULL
                                         AND expires_at<CURRENT_DATE() THEN 'EXPIRED'
                                   ELSE card_status END AS effective_status
                       FROM student_id_cards
                       WHERE id=%s AND school_id=%s AND admno=%s FOR UPDATE''',
                    (int(card_id), self.school_id, str(admno)),
                )
                card = cursor.fetchone()
                if not card:
                    raise StudentIDCardError('Card not found for the active school.')
                if card['effective_status'] != 'ACTIVE':
                    raise StudentIDCardError('Only a currently active card can be reprinted.')
                cursor.execute(
                    '''INSERT INTO student_id_card_events
                       (school_id,card_id,admno,event_type,actor_user_id,details,ip_address)
                       VALUES (%s,%s,%s,'REPRINTED',%s,'Existing card reprinted',%s)''',
                    (self.school_id, int(card_id), str(admno), int(actor_user_id), ip_address),
                )
            self.connection.commit()
        except Exception:
            self.connection.rollback()
            raise
        return self.get_card(admno, card_id)

    def get_card(self, admno, card_id):
        with self.connection.cursor() as cursor:
            cursor.execute(
                '''SELECT id, school_id, admno, card_serial, card_token, card_status, issued_at,
                          expires_at, issued_by, replaced_card_id, revoked_at, revoked_by,
                          revocation_reason,
                          CASE WHEN card_status='ACTIVE' AND expires_at IS NOT NULL
                                     AND expires_at < CURRENT_DATE() THEN 'EXPIRED'
                               ELSE card_status END AS effective_status
                   FROM student_id_cards WHERE id=%s AND school_id=%s AND admno=%s''',
                (int(card_id), self.school_id, str(admno)),
            )
            return cursor.fetchone()

    def list_student_cards(self, admno):
        with self.connection.cursor() as cursor:
            cursor.execute(
                '''SELECT id, card_serial, card_status, issued_at, expires_at, replaced_card_id,
                          revoked_at, revocation_reason,
                          CASE WHEN card_status='ACTIVE' AND expires_at IS NOT NULL
                                     AND expires_at < CURRENT_DATE() THEN 'EXPIRED'
                               ELSE card_status END AS effective_status
                   FROM student_id_cards WHERE school_id=%s AND admno=%s ORDER BY id DESC''',
                (self.school_id, str(admno)),
            )
            return cursor.fetchall()

    def find_by_token(self, token):
        token = str(token or '').strip()
        if not re.fullmatch(r'[A-Za-z0-9_-]{40,64}', token):
            return None
        with self.connection.cursor() as cursor:
            cursor.execute(
                '''SELECT c.id, c.admno, c.card_serial, c.card_status, c.issued_at, c.expires_at,
                          CASE WHEN c.card_status='ACTIVE' AND c.expires_at IS NOT NULL
                                     AND c.expires_at < CURRENT_DATE() THEN 'EXPIRED'
                               ELSE c.card_status END AS effective_status,
                          CONCAT_WS(' ', s.FName, s.MName, s.SName) AS full_name,
                          COALESCE(NULLIF(TRIM(cl.display_name), ''), cl.class_name) AS class_name,
                          COALESCE(NULLIF(TRIM(cl.stream_code), ''), NULLIF(TRIM(s.stream), '')) AS stream
                   FROM student_id_cards c
                   JOIN studentinfo s ON s.AdmNo=c.admno AND s.school_id=c.school_id
                   LEFT JOIN class_allocation ca ON ca.id=(SELECT ca2.id FROM class_allocation ca2
                       WHERE ca2.school_id=c.school_id AND ca2.student_id=c.admno
                       ORDER BY ca2.is_current DESC, ca2.allocation_date DESC, ca2.id DESC LIMIT 1)
                   LEFT JOIN classes cl ON cl.classID=ca.class_id AND cl.school_id=c.school_id
                   WHERE c.school_id=%s AND c.card_token=%s''',
                (self.school_id, token),
            )
            return cursor.fetchone()

    def get_workspace_students(self, *, search='', class_name='', stream='', card_status='', limit=200):
        conditions = ['s.school_id=%s']
        params = [self.school_id]
        search = str(search or '').strip()
        if search:
            pattern = f'%{search}%'
            conditions.append("(CAST(s.AdmNo AS CHAR) LIKE %s OR CONCAT_WS(' ',s.FName,s.MName,s.SName) LIKE %s)")
            params.extend((pattern, pattern))
        if class_name:
            conditions.append("COALESCE(NULLIF(TRIM(cl.display_name),''),cl.class_name)=%s")
            params.append(str(class_name))
        if stream:
            conditions.append("COALESCE(NULLIF(TRIM(cl.stream_code),''),NULLIF(TRIM(s.stream),''))=%s")
            params.append(str(stream))
        if card_status:
            valid_status = str(card_status).upper()
            if valid_status not in {'NOT_ISSUED', *CARD_STATUSES}:
                raise StudentIDCardError('Invalid card status filter.')
            if valid_status == 'NOT_ISSUED':
                conditions.append('card.id IS NULL')
            else:
                conditions.append("(CASE WHEN card.card_status='ACTIVE' AND card.expires_at IS NOT NULL AND card.expires_at<CURRENT_DATE() THEN 'EXPIRED' ELSE card.card_status END)=%s")
                params.append(valid_status)
        where_sql = ' AND '.join(conditions)
        with self.connection.cursor() as cursor:
            cursor.execute(
                f'''SELECT s.AdmNo, s.FName, s.MName, s.SName, s.Sex,
                           COALESCE(NULLIF(TRIM(cl.display_name),''),cl.class_name) AS class_name,
                           COALESCE(NULLIF(TRIM(cl.stream_code),''),NULLIF(TRIM(s.stream),'')) AS stream,
                           card.id AS card_id, card.card_serial, card.card_status, card.issued_at,
                           card.expires_at,
                           CASE WHEN card.card_status='ACTIVE' AND card.expires_at IS NOT NULL
                                     AND card.expires_at<CURRENT_DATE() THEN 'EXPIRED'
                                ELSE COALESCE(card.card_status,'NOT_ISSUED') END AS effective_status,
                           photo.id AS photo_id
                    FROM studentinfo s
                    LEFT JOIN class_allocation ca ON ca.id=(SELECT ca2.id FROM class_allocation ca2
                        WHERE ca2.school_id=s.school_id AND ca2.student_id=s.AdmNo
                        ORDER BY ca2.is_current DESC, ca2.allocation_date DESC, ca2.id DESC LIMIT 1)
                    LEFT JOIN classes cl ON cl.classID=ca.class_id AND cl.school_id=s.school_id
                    LEFT JOIN student_id_cards card ON card.id=(SELECT c2.id FROM student_id_cards c2
                        WHERE c2.school_id=s.school_id AND c2.admno=s.AdmNo
                        ORDER BY (c2.card_status='ACTIVE' AND (c2.expires_at IS NULL OR c2.expires_at>=CURRENT_DATE())) DESC,
                                 c2.id DESC LIMIT 1)
                    LEFT JOIN student_documents photo ON photo.id=(SELECT p2.id FROM student_documents p2
                        WHERE p2.school_id=s.school_id AND p2.admno=s.AdmNo
                          AND p2.category_code='STUDENT_PHOTO' AND p2.document_status='ACTIVE'
                        ORDER BY p2.version_no DESC,p2.id DESC LIMIT 1)
                    WHERE {where_sql}
                    ORDER BY s.FName,s.SName,s.AdmNo LIMIT %s''',
                tuple(params + [max(1, min(int(limit), 200))]),
            )
            return cursor.fetchall()

    def get_students_by_admnos(self, admnos):
        """Fetch the exact submitted batch, scoped to this school."""
        selected = [str(value).strip() for value in admnos]
        if not selected or len(selected) > 100 or any(not value for value in selected):
            raise StudentIDCardError('Select between 1 and 100 students for one operation.')
        if len(set(selected)) != len(selected):
            raise StudentIDCardError('The selected student list contains duplicates.')
        placeholders = ','.join(['%s'] * len(selected))
        with self.connection.cursor() as cursor:
            cursor.execute(
                f'''SELECT s.AdmNo, s.FName, s.MName, s.SName, s.Sex,
                           COALESCE(NULLIF(TRIM(cl.display_name),''),cl.class_name) AS class_name,
                           COALESCE(NULLIF(TRIM(cl.stream_code),''),NULLIF(TRIM(s.stream),'')) AS stream
                    FROM studentinfo s
                    LEFT JOIN class_allocation ca ON ca.id=(SELECT ca2.id FROM class_allocation ca2
                        WHERE ca2.school_id=s.school_id AND ca2.student_id=s.AdmNo
                        ORDER BY ca2.is_current DESC,ca2.allocation_date DESC,ca2.id DESC LIMIT 1)
                    LEFT JOIN classes cl ON cl.classID=ca.class_id AND cl.school_id=s.school_id
                    WHERE s.school_id=%s AND s.AdmNo IN ({placeholders})''',
                tuple([self.school_id] + selected),
            )
            rows = cursor.fetchall()
        by_admno = {str(row['AdmNo']): row for row in rows}
        if len(by_admno) != len(selected):
            raise StudentIDCardError('One or more selected students are not available for the active school.')
        return by_admno

    def get_school_branding(self):
        with self.connection.cursor() as cursor:
            cursor.execute(
                'SELECT school_name, logo, phone, email, address, website '
                'FROM school_settings WHERE school_id=%s', (self.school_id,),
            )
            row = cursor.fetchone()
        return row or {'school_name': 'School', 'logo': None, 'phone': '', 'email': '', 'address': '', 'website': ''}

    def get_facets(self):
        with self.connection.cursor() as cursor:
            cursor.execute(
                '''SELECT DISTINCT COALESCE(NULLIF(TRIM(c.display_name),''),c.class_name) AS class_name,
                          COALESCE(NULLIF(TRIM(c.stream_code),''),NULLIF(TRIM(s.stream),'')) AS stream
                   FROM studentinfo s
                   LEFT JOIN class_allocation ca ON ca.id=(SELECT ca2.id FROM class_allocation ca2
                     WHERE ca2.school_id=s.school_id AND ca2.student_id=s.AdmNo
                     ORDER BY ca2.is_current DESC,ca2.allocation_date DESC,ca2.id DESC LIMIT 1)
                   LEFT JOIN classes c ON c.classID=ca.class_id AND c.school_id=s.school_id
                   WHERE s.school_id=%s ORDER BY class_name,stream''',
                (self.school_id,),
            )
            rows = cursor.fetchall()
        return {
            'classes': sorted({row['class_name'] for row in rows if row.get('class_name')}),
            'streams': sorted({row['stream'] for row in rows if row.get('stream')}),
        }

    def history(self, admno, card_id):
        card = self.get_card(admno, card_id)
        if not card:
            raise StudentIDCardError('Card not found for the active school.')
        with self.connection.cursor() as cursor:
            cursor.execute(
                '''SELECT event_type, actor_user_id, details, occurred_at
                   FROM student_id_card_events WHERE school_id=%s AND card_id=%s AND admno=%s
                   ORDER BY occurred_at DESC,id DESC''',
                (self.school_id, int(card_id), str(admno)),
            )
            return cursor.fetchall()
