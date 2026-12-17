import pymysql
from datetime import datetime
from typing import Dict, List, Optional
import logging
import uuid
from core.audit import audit_log
from core.tenancy import require_current_school_id
from core.student_class_history import record_student_class_movement

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class ClassManagementException(Exception):
    pass

class ValidationError(ClassManagementException):
    pass

class PromotionError(ClassManagementException):
    pass

class ClassManagementService:
    def __init__(self, connection: pymysql.Connection, school_id: Optional[int] = None):
        self.connection = connection
        self.cursor = connection.cursor(pymysql.cursors.DictCursor)
        self.school_id = school_id or require_current_school_id()

    def _assert_academic_year_belongs_to_school(self, academic_year_id: int) -> None:
        self.cursor.execute(
            "SELECT id FROM academic_years WHERE id = %s AND school_id = %s",
            (academic_year_id, self.school_id),
        )
        if not self.cursor.fetchone():
            raise ValidationError("Academic year not found for the active school.")

    def _assert_class_belongs_to_school(self, class_id: int) -> Dict:
        self.cursor.execute(
            "SELECT classID, academic_year_id FROM classes WHERE classID = %s AND school_id = %s",
            (class_id, self.school_id),
        )
        class_row = self.cursor.fetchone()
        if not class_row:
            raise ValidationError("Class not found for the active school.")
        return class_row

    def _assert_teacher_belongs_to_school(self, teacher_id: int) -> None:
        self.cursor.execute(
            "SELECT u.userNo FROM users u "
            "LEFT JOIN school_staff ss ON ss.user_id = u.userNo AND ss.school_id = u.school_id "
            "WHERE u.userNo = %s AND u.school_id = %s AND u.access_flag = 1 "
            "AND (NOT EXISTS (SELECT 1 FROM user_module_access configured "
            "WHERE configured.school_id = u.school_id "
            "AND configured.module_code IN ('classes', 'exams')) "
            "OR (ss.status = 'active' AND ss.is_teacher = 1 "
            "AND EXISTS (SELECT 1 FROM user_module_access uma "
            "WHERE uma.user_id = u.userNo AND uma.school_id = u.school_id "
            "AND uma.module_code = 'classes') "
            "AND EXISTS (SELECT 1 FROM user_module_access uma "
            "WHERE uma.user_id = u.userNo AND uma.school_id = u.school_id "
            "AND uma.module_code = 'exams'))) ",
            (teacher_id, self.school_id),
        )
        if not self.cursor.fetchone():
            raise ValidationError(
                "Teacher not found for the active school. Where Classes or Exams access is configured, "
                "the teacher also needs an active teaching membership and both grants."
            )

    def _assert_students_belong_to_school(self, student_ids: List[int]) -> List[int]:
        filtered_ids = [student_id for student_id in student_ids if student_id is not None]
        if not filtered_ids:
            return []
        placeholders = ', '.join(['%s'] * len(filtered_ids))
        self.cursor.execute(
            f"SELECT AdmNo FROM studentinfo WHERE AdmNo IN ({placeholders}) AND school_id = %s",
            tuple(filtered_ids) + (self.school_id,),
        )
        found_ids = {str(row['AdmNo']) for row in self.cursor.fetchall()}
        missing_ids = [student_id for student_id in filtered_ids if str(student_id) not in found_ids]
        if missing_ids:
            raise ValidationError("One or more students do not belong to the active school.")
        return filtered_ids

    def _assert_stream_belongs_to_school(self, stream_code: str) -> None:
        if not self.validate_stream(stream_code):
            raise ValidationError("Stream not found for the active school.")

    def _assert_subjects_belong_to_school(self, subject_ids: List[int]) -> None:
        filtered_ids = [subject_id for subject_id in subject_ids if subject_id is not None]
        if not filtered_ids:
            return
        placeholders = ', '.join(['%s'] * len(filtered_ids))
        try:
            self.cursor.execute(
                f"SELECT subjectNo as id FROM subjects WHERE subjectNo IN ({placeholders}) AND school_id = %s",
                tuple(filtered_ids) + (self.school_id,),
            )
        except Exception:
            self.cursor.execute(
                f"SELECT id FROM subjects WHERE id IN ({placeholders}) AND school_id = %s",
                tuple(filtered_ids) + (self.school_id,),
            )
        found_ids = {row['id'] for row in self.cursor.fetchall()}
        missing_ids = [subject_id for subject_id in filtered_ids if subject_id not in found_ids]
        if missing_ids:
            raise ValidationError("One or more subjects do not belong to the active school.")

    def _assert_allocation_belongs_to_school(self, allocation_id: int) -> Dict:
        self.cursor.execute(
            "SELECT id, class_id FROM class_allocation WHERE id = %s AND school_id = %s",
            (allocation_id, self.school_id),
        )
        allocation = self.cursor.fetchone()
        if not allocation:
            raise ValidationError("Class allocation not found for the active school.")
        return allocation

    def _assert_subjects_belong_to_class(self, class_id: int, subject_ids: List[int]) -> None:
        filtered_ids = [subject_id for subject_id in subject_ids if subject_id is not None]
        if not filtered_ids:
            return
        placeholders = ', '.join(['%s'] * len(filtered_ids))
        self.cursor.execute(
            f"SELECT subject_id FROM class_subjects WHERE class_id = %s AND subject_id IN ({placeholders}) AND is_active = TRUE AND school_id = %s",
            (class_id, *filtered_ids, self.school_id),
        )
        allowed_subject_ids = {row['subject_id'] for row in self.cursor.fetchall()}
        missing_subject_ids = [subject_id for subject_id in filtered_ids if subject_id not in allowed_subject_ids]
        if missing_subject_ids:
            raise ValidationError("One or more subjects are not allocated to the student's class.")

    def _assert_subjects_belong_to_allocation_class(self, allocation_id: int, class_id: int, subject_ids: List[int]) -> None:
        self._assert_subjects_belong_to_class(class_id, subject_ids)

    def get_dashboard_stats(self) -> Dict:
        self.cursor.execute("SELECT COUNT(*) as count FROM academic_years WHERE school_id = %s", (self.school_id,))
        ay_count = self.cursor.fetchone()['count']

        self.cursor.execute("SELECT COUNT(*) as count FROM classes WHERE school_id = %s", (self.school_id,))
        total_classes = self.cursor.fetchone()['count']

        self.cursor.execute("SELECT COUNT(*) as count FROM class_allocation WHERE is_current = TRUE AND school_id = %s", (self.school_id,))
        total_students = self.cursor.fetchone()['count']

        self.cursor.execute("SELECT COUNT(*) as count FROM subjects WHERE school_id = %s", (self.school_id,))
        total_subjects = self.cursor.fetchone()['count']

        self.cursor.execute("SELECT year FROM academic_years WHERE is_current = TRUE AND school_id = %s LIMIT 1", (self.school_id,))
        result = self.cursor.fetchone()
        current_year = result['year'] if result else None

        return {
            'academic_years_count': ay_count,
            'total_classes': total_classes,
            'total_students': total_students,
            'total_subjects': total_subjects,
            'current_year': current_year
        }

    def get_classes_with_details(self) -> List[Dict]:
        self.cursor.execute("""
            SELECT c.classID, c.class_name, c.class_group, c.stream_code,
                   c.display_name, a.year, COUNT(ca.id) as student_count
            FROM classes c
            LEFT JOIN academic_years a ON c.academic_year_id = a.id AND c.school_id = a.school_id
            LEFT JOIN class_allocation ca ON c.classID = ca.class_id AND ca.is_current = TRUE AND c.school_id = ca.school_id
            WHERE a.is_current = TRUE AND c.school_id = %s
            GROUP BY c.classID
            ORDER BY c.class_name ASC
        """, (self.school_id,))
        return self.cursor.fetchall()

    def get_classes_missing_subjects(self) -> List[str]:
        self.cursor.execute("""
            SELECT c.display_name
            FROM classes c
            LEFT JOIN class_subjects cs ON c.classID = cs.class_id AND cs.is_active = TRUE AND cs.school_id = %s
            LEFT JOIN academic_years ay ON c.academic_year_id = ay.id AND c.school_id = ay.school_id
            WHERE ay.is_current = TRUE AND c.is_active = TRUE AND c.school_id = %s
            GROUP BY c.classID
            HAVING COUNT(cs.subject_id) = 0
        """, (self.school_id, self.school_id))
        return [row['display_name'] for row in self.cursor.fetchall()]

    def get_classes_missing_teachers(self) -> List[str]:
        self.cursor.execute("""
            SELECT c.display_name
            FROM classes c
            LEFT JOIN academic_years ay ON c.academic_year_id = ay.id AND c.school_id = ay.school_id
            LEFT JOIN class_teachers ct ON c.classID = ct.class_id AND ct.academic_year_id = ay.id AND ct.is_active = TRUE
            WHERE ay.is_current = TRUE AND c.is_active = TRUE AND c.school_id = %s
            GROUP BY c.classID
            HAVING COUNT(ct.teacher_id) = 0
        """, (self.school_id,))
        return [row['display_name'] for row in self.cursor.fetchall()]

    def get_class_subjects_missing_teachers(self) -> List[str]:
        # Fallback to multiple schemas as seen in app.py
        try:
            self.cursor.execute("""
                SELECT c.display_name, s.subjectName as subject_name
                FROM classes c
                JOIN class_subjects cs ON c.classID = cs.class_id AND cs.is_active = TRUE AND cs.school_id = %s
                JOIN subjects s ON cs.subject_id = s.subjectNo AND s.school_id = %s
                LEFT JOIN teacher_allocations ta ON c.classID = ta.class_id AND cs.subject_id = ta.subject_id AND ta.is_active = TRUE AND ta.school_id = %s
                LEFT JOIN academic_years ay ON c.academic_year_id = ay.id AND c.school_id = ay.school_id
                WHERE ay.is_current = TRUE AND c.is_active = TRUE AND c.school_id = %s
                GROUP BY c.classID, cs.subject_id
                HAVING COUNT(ta.teacher_id) = 0
            """, (self.school_id, self.school_id, self.school_id, self.school_id))
            return [f"{row['display_name']} - {row['subject_name']}" for row in self.cursor.fetchall()]
        except:
            return []

    def update_class(self, class_id: int, class_name: str, class_group: str, stream_code: str):
        self._assert_class_belongs_to_school(class_id)
        self._assert_stream_belongs_to_school(stream_code)
        self.cursor.execute("""
            UPDATE classes SET class_name = %s, class_group = %s, stream_code = %s WHERE classID = %s AND school_id = %s
        """, (class_name, class_group, stream_code, class_id, self.school_id))
        self.connection.commit()

    def delete_class(self, class_id: int):
        self._assert_class_belongs_to_school(class_id)
        self.cursor.execute("SELECT COUNT(*) as count FROM class_allocation WHERE class_id = %s AND school_id = %s", (class_id, self.school_id))
        if self.cursor.fetchone()['count'] > 0:
            raise ValidationError("Cannot delete class with students.")
        self.cursor.execute("DELETE FROM classes WHERE classID = %s AND school_id = %s", (class_id, self.school_id))
        self.connection.commit()

    def get_active_classes(self) -> List[Dict]:
        self.cursor.execute(
            """
            SELECT classID, display_name, academic_year_id,
                   class_group_code, class_group_code AS class_group,
                   stream_code, grading_scale_id
            FROM classes
            WHERE is_active = TRUE AND school_id = %s
            ORDER BY display_name
            """,
            (self.school_id,),
        )
        return self.cursor.fetchall()

    def get_class_summary_report(self) -> List[Dict]:
        self.cursor.execute("""
            SELECT c.display_name, ay.year, COUNT(ca.id) as students
            FROM classes c
            LEFT JOIN class_allocation ca ON c.classID = ca.class_id AND ca.is_current = TRUE AND ca.school_id = c.school_id
            JOIN academic_years ay ON c.academic_year_id = ay.id AND ay.school_id = c.school_id
            WHERE c.school_id = %s
            GROUP BY c.classID, ay.year
            ORDER BY ay.year DESC, c.display_name
        """, (self.school_id,))
        return self.cursor.fetchall()

    def get_recent_promotions_log(self, limit: int = 20) -> List[Dict]:
        self.cursor.execute("""
            SELECT old_class_id, new_class_id, student_count, promotion_date
            FROM class_promotion_log
            WHERE school_id = %s
            ORDER BY promotion_date DESC LIMIT %s
        """, (self.school_id, limit))
        return self.cursor.fetchall()

    def get_all_academic_years(self) -> List[Dict]:
        self.cursor.execute("SELECT id, year, name, start_date, end_date, is_current FROM academic_years WHERE school_id = %s ORDER BY year DESC", (self.school_id,))
        return self.cursor.fetchall()

    def create_academic_year(
        self,
        year: int,
        name: str,
        start_date: str,
        end_date: str,
        is_current: bool = False,
    ) -> int:
        try:
            year = int(year)
        except (TypeError, ValueError):
            raise ValidationError("Academic year must be a valid year.")
        name = (name or "").strip()
        if not 1 <= year <= 9999:
            raise ValidationError("Academic year must be between 1 and 9999.")
        if not name or len(name) > 50:
            raise ValidationError("Academic year name is required and must be at most 50 characters.")
        try:
            parsed_start_date = datetime.strptime(start_date, "%Y-%m-%d").date()
            parsed_end_date = datetime.strptime(end_date, "%Y-%m-%d").date()
        except (TypeError, ValueError):
            raise ValidationError("Enter valid academic year start and end dates.")
        if parsed_end_date < parsed_start_date:
            raise ValidationError("Academic year end date must be on or after its start date.")

        self.cursor.execute(
            "SELECT id, school_id FROM academic_years WHERE year = %s LIMIT 1",
            (year,),
        )
        existing_year = self.cursor.fetchone()
        if existing_year:
            if existing_year["school_id"] == self.school_id:
                raise ValidationError("This academic year is already configured for your school.")
            raise ValidationError(
                "This year is already configured for another school. The current database schema "
                "requires academic-year numbers to be globally unique."
            )

        self.connection.begin()
        try:
            if is_current:
                self.cursor.execute(
                    "UPDATE academic_years SET is_current = FALSE WHERE school_id = %s",
                    (self.school_id,),
                )
            self.cursor.execute(
                """
                INSERT INTO academic_years
                    (year, name, start_date, end_date, is_current, school_id)
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (
                    year,
                    name,
                    parsed_start_date,
                    parsed_end_date,
                    bool(is_current),
                    self.school_id,
                ),
            )
            academic_year_id = self.cursor.lastrowid
            self.connection.commit()
            return academic_year_id
        except pymysql.err.IntegrityError as exc:
            self.connection.rollback()
            if exc.args and exc.args[0] == 1062:
                raise ValidationError(
                    "This year is already configured. Academic-year numbers must be globally unique."
                ) from exc
            raise
        except Exception:
            self.connection.rollback()
            raise

    def set_current_academic_year(self, academic_year_id: int) -> None:
        self._assert_academic_year_belongs_to_school(academic_year_id)
        self.connection.begin()
        try:
            self.cursor.execute(
                "UPDATE academic_years SET is_current = FALSE WHERE school_id = %s",
                (self.school_id,),
            )
            self.cursor.execute(
                "UPDATE academic_years SET is_current = TRUE WHERE id = %s AND school_id = %s",
                (academic_year_id, self.school_id),
            )
            self.connection.commit()
        except Exception:
            self.connection.rollback()
            raise

    def get_current_academic_year(self) -> Optional[Dict]:
        self.cursor.execute("SELECT id, year, name, start_date, end_date, is_current FROM academic_years WHERE is_current = TRUE AND school_id = %s LIMIT 1", (self.school_id,))
        result = self.cursor.fetchone()
        if not result:
            self.cursor.execute("SELECT id, year, name, start_date, end_date, is_current FROM academic_years WHERE school_id = %s ORDER BY year DESC LIMIT 1", (self.school_id,))
            result = self.cursor.fetchone()
        return result

    def get_class_groups(self) -> Dict[str, Dict]:
        self.cursor.execute("SELECT code, name FROM class_group_settings WHERE school_id = %s ORDER BY code", (self.school_id,))
        results = self.cursor.fetchall()
        if not results: # Fallback to hardcoded if settings table empty
             return {
                'Playgroup-PP2': {'name': 'Playgroup-PP2'},
                'Grade 1-3': {'name': 'Grade 1-3'},
                'Grade 4-6': {'name': 'Grade 4-6'},
                'Grade 7-9': {'name': 'Grade 7-9'},
            }
        return {row['code']: {'name': row['name']} for row in results}

    def get_allowed_streams(self, school_id: int) -> List[Dict]:
        self.cursor.execute("SELECT code, name FROM stream_settings WHERE school_id = %s AND is_active = TRUE ORDER BY code", (school_id,))
        return self.cursor.fetchall()

    def validate_stream(self, stream_code: str) -> bool:
        self.cursor.execute("SELECT id FROM stream_settings WHERE code = %s AND school_id = %s AND is_active = TRUE", (stream_code, self.school_id))
        return self.cursor.fetchone() is not None

    @audit_log('create_class')
    def create_class(self, academic_year_id: int, class_group_code: str, stream_code: str, created_by: int, class_name: str) -> Dict:
        display_name = f"{class_name} – Stream {stream_code}"
        self._assert_academic_year_belongs_to_school(academic_year_id)
        self._assert_stream_belongs_to_school(stream_code)
        self.connection.begin()
        try:
            self.cursor.execute("""
                INSERT INTO classes (academic_year_id, class_group_code, stream_code, display_name, is_active, created_by, created_at, updated_at, class_name, class_group, school_id)
                VALUES (%s, %s, %s, %s, TRUE, %s, NOW(), NOW(), %s, %s, %s)
            """, (academic_year_id, class_group_code, stream_code, display_name, created_by, class_name, class_group_code, self.school_id))
            class_id = self.cursor.lastrowid
            self.connection.commit()
            self.cursor.execute("SELECT * FROM classes WHERE classID = %s AND school_id = %s", (class_id, self.school_id))
            return self.cursor.fetchone()
        except Exception as e:
            self.connection.rollback()
            raise e

    @audit_log('promote_students')
    def promote_students(
        self,
        old_class_id: int,
        new_class_id: int,
        promoted_by: int,
        notes: str,
        student_ids: Optional[List[str]] = None,
        progression_type: str = 'PROMOTION',
    ) -> Dict:
        if old_class_id == new_class_id:
            raise PromotionError("Choose different source and destination classes.")

        progression_type = str(progression_type or 'PROMOTION').strip().upper()
        if progression_type not in ('PROMOTION', 'REPETITION'):
            raise PromotionError("Choose promotion or grade repetition.")

        selected_student_ids = None
        if student_ids is not None:
            if not isinstance(student_ids, (list, tuple)):
                raise PromotionError("Selected students must be provided as a list.")
            selected_student_ids = []
            for student_id in student_ids:
                normalized_id = str(student_id or '').strip()
                if not normalized_id:
                    raise PromotionError("Each selected student must have a valid admission number.")
                if normalized_id not in selected_student_ids:
                    selected_student_ids.append(normalized_id)
            if not selected_student_ids:
                raise PromotionError("Select at least one student to promote.")

        batch_id = str(uuid.uuid4())[:8]
        self.connection.begin()
        try:
            self.cursor.execute("""
                SELECT c.classID, c.academic_year_id, c.class_name,
                       c.class_group_code, ay.year
                FROM classes c
                JOIN academic_years ay ON ay.id = c.academic_year_id
                    AND ay.school_id = c.school_id
                WHERE c.classID = %s AND c.school_id = %s AND c.is_active = TRUE
                FOR UPDATE
            """, (old_class_id, self.school_id))
            old_class = self.cursor.fetchone()
            self.cursor.execute("""
                SELECT c.classID, c.academic_year_id, c.class_name,
                       c.class_group_code, ay.year
                FROM classes c
                JOIN academic_years ay ON ay.id = c.academic_year_id
                    AND ay.school_id = c.school_id
                WHERE c.classID = %s AND c.school_id = %s AND c.is_active = TRUE
                FOR UPDATE
            """, (new_class_id, self.school_id))
            new_class = self.cursor.fetchone()

            if not old_class or not new_class:
                raise PromotionError("Source or destination class was not found as an active class for the active school.")

            try:
                old_year = int(old_class['year'])
                new_year = int(new_class['year'])
            except (KeyError, TypeError, ValueError):
                raise PromotionError("The source or destination academic year is invalid.") from None
            if new_year != old_year + 1:
                raise PromotionError("The destination class must belong to the academic year immediately after the source year.")

            if progression_type == 'REPETITION':
                source_class_name = str(old_class.get('class_name') or '').strip()
                destination_class_name = str(new_class.get('class_name') or '').strip()
                source_group_code = str(old_class.get('class_group_code') or '').strip()
                destination_group_code = str(new_class.get('class_group_code') or '').strip()
                if (
                    not source_class_name
                    or source_class_name.casefold() != destination_class_name.casefold()
                    or not source_group_code
                    or source_group_code.casefold() != destination_group_code.casefold()
                ):
                    raise PromotionError(
                        "Grade repetition requires the same configured class name and class group in the next academic year."
                    )

            source_allocation_query = """
                SELECT id, student_id
                FROM class_allocation
                WHERE class_id = %s AND is_current = TRUE AND school_id = %s
            """
            source_allocation_params = [old_class_id, self.school_id]
            if selected_student_ids is not None:
                placeholders = ', '.join(['%s'] * len(selected_student_ids))
                source_allocation_query += f" AND student_id IN ({placeholders})"
                source_allocation_params.extend(selected_student_ids)
            source_allocation_query += " FOR UPDATE"
            self.cursor.execute(source_allocation_query, tuple(source_allocation_params))
            source_allocations = self.cursor.fetchall()
            if not source_allocations:
                if selected_student_ids is not None:
                    raise PromotionError("None of the selected students are currently allocated to the source class.")
                raise PromotionError("The source class has no currently allocated students to promote.")

            student_ids = [allocation['student_id'] for allocation in source_allocations]
            if selected_student_ids is not None:
                found_student_ids = {str(student_id) for student_id in student_ids}
                if any(student_id not in found_student_ids for student_id in selected_student_ids):
                    raise PromotionError(
                        "One or more selected students are no longer currently allocated to the source class. Reload the roster and try again."
                    )
            self._assert_students_belong_to_school(student_ids)
            placeholders = ', '.join(['%s'] * len(student_ids))
            self.cursor.execute(
                f"SELECT student_id FROM class_allocation "
                f"WHERE academic_year_id = %s AND student_id IN ({placeholders}) "
                "AND school_id = %s FOR UPDATE",
                (new_class['academic_year_id'], *student_ids, self.school_id),
            )
            existing_destination_allocations = self.cursor.fetchall()
            if existing_destination_allocations:
                raise PromotionError("One or more students already have an allocation in the destination academic year.")

            self.cursor.execute(
                "SELECT subject_id FROM class_subjects "
                "WHERE class_id = %s AND is_active = TRUE AND school_id = %s",
                (new_class_id, self.school_id),
            )
            destination_subject_rows = self.cursor.fetchall()
            destination_subject_ids = list(dict.fromkeys(
                row['subject_id'] for row in destination_subject_rows
            ))
            if destination_subject_ids:
                self._assert_subjects_belong_to_school(destination_subject_ids)

            for allocation in source_allocations:
                self.cursor.execute("""
                    INSERT INTO class_allocation
                        (student_id, class_id, academic_year_id, allocation_date,
                         promoted_from_id, is_current, school_id)
                    VALUES (%s, %s, %s, NOW(), %s, TRUE, %s)
                """, (
                    allocation['student_id'], new_class_id,
                    new_class['academic_year_id'], allocation['id'], self.school_id,
                ))
                new_allocation_id = self.cursor.lastrowid
                for subject_id in destination_subject_ids:
                    self.cursor.execute("""
                        INSERT INTO student_subjects
                            (class_allocation_id, subject_id, enrollment_date, is_active, school_id)
                        VALUES (%s, %s, NOW(), TRUE, %s)
                        ON DUPLICATE KEY UPDATE is_active = TRUE
                    """, (new_allocation_id, subject_id, self.school_id))

            allocation_ids = [allocation['id'] for allocation in source_allocations]
            allocation_placeholders = ', '.join(['%s'] * len(allocation_ids))
            self.cursor.execute(
                f"UPDATE class_allocation SET is_current = FALSE "
                f"WHERE id IN ({allocation_placeholders}) AND is_current = TRUE AND school_id = %s",
                (*allocation_ids, self.school_id),
            )

            self.cursor.execute("""
                INSERT INTO class_promotion_log
                    (batch_id, old_class_id, new_class_id, student_count, promotion_date,
                     promoted_by, notes, school_id)
                VALUES (%s, %s, %s, %s, CURDATE(), %s, %s, %s)
            """, (
                batch_id, old_class_id, new_class_id, len(source_allocations),
                promoted_by,
                (
                    f"Grade repetition: {notes}"
                    if progression_type == 'REPETITION' and str(notes or '').strip()
                    else 'Grade repetition'
                    if progression_type == 'REPETITION'
                    else notes
                ),
                self.school_id,
            ))
            self.connection.commit()
            if progression_type == 'REPETITION':
                return {
                    'success': True,
                    'students_repeated': len(source_allocations),
                    'message': f"Repeated {len(source_allocations)} student(s) in the same configured grade.",
                }
            return {
                'success': True,
                'students_promoted': len(source_allocations),
                'message': f"Promoted {len(source_allocations)} student(s).",
            }
        except Exception:
            self.connection.rollback()
            raise

    def get_all_streams(self) -> List[Dict]:
        self.cursor.execute("SELECT id, code, name, is_active FROM stream_settings WHERE school_id = %s ORDER BY code", (self.school_id,))
        return self.cursor.fetchall()

    def add_stream(self, code: str, name: str):
        self.cursor.execute("INSERT INTO stream_settings (school_id, code, name, is_active) VALUES (%s, %s, %s, TRUE)", (self.school_id, code, name))
        self.connection.commit()

    def toggle_stream(self, stream_id: int):
        self.cursor.execute("SELECT id FROM stream_settings WHERE id = %s AND school_id = %s", (stream_id, self.school_id))
        if not self.cursor.fetchone():
            raise ValidationError("Stream not found for the active school.")
        self.cursor.execute("UPDATE stream_settings SET is_active = NOT is_active WHERE id = %s AND school_id = %s", (stream_id, self.school_id))
        self.connection.commit()

    def delete_stream(self, stream_id: int):
        self.cursor.execute("SELECT id FROM stream_settings WHERE id = %s AND school_id = %s", (stream_id, self.school_id))
        if not self.cursor.fetchone():
            raise ValidationError("Stream not found for the active school.")
        self.cursor.execute("DELETE FROM stream_settings WHERE id = %s AND school_id = %s", (stream_id, self.school_id))
        self.connection.commit()

    def _subject_storage_columns(self) -> Dict[str, str]:
        self.cursor.execute(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_schema = DATABASE() AND table_name = 'subjects'"
        )
        columns = {row['column_name'].lower() for row in self.cursor.fetchall()}
        id_column = 'subjectNo' if 'subjectno' in columns else 'id' if 'id' in columns else None
        name_column = 'subjectName' if 'subjectname' in columns else 'name' if 'name' in columns else None
        if not id_column or not name_column or 'school_id' not in columns:
            raise ValidationError('The subjects table is missing required school-scoped fields.')
        return {
            'id': id_column,
            'name': name_column,
            'code': 'code' if 'code' in columns else None,
            'active': 'is_active' if 'is_active' in columns else None,
        }

    def get_subjects(self, active_only: bool = False) -> List[Dict]:
        fields = self._subject_storage_columns()
        code_expr = f"`{fields['code']}`" if fields['code'] else "''"
        active_expr = f"COALESCE(`{fields['active']}`, 1)" if fields['active'] else '1'
        status_supported = 1 if fields['active'] else 0
        query = (
            f"SELECT `{fields['id']}` AS id, {code_expr} AS code, "
            f"`{fields['name']}` AS name, {active_expr} AS is_active, "
            f"{status_supported} AS status_supported "
            "FROM subjects WHERE school_id = %s"
        )
        if active_only and fields['active']:
            query += f" AND COALESCE(`{fields['active']}`, 1) = 1"
        query += f" ORDER BY `{fields['code']}`" if fields['code'] else f" ORDER BY `{fields['name']}`"
        self.cursor.execute(query, (self.school_id,))
        return self.cursor.fetchall()

    def get_active_subjects(self) -> List[Dict]:
        return self.get_subjects(active_only=True)

    def create_subject(self, name: str, code: str = '') -> int:
        name = (name or '').strip()
        code = (code or '').strip()
        if not name:
            raise ValidationError('Subject name is required.')
        if len(name) > 100:
            raise ValidationError('Subject name must be at most 100 characters.')
        if len(code) > 50:
            raise ValidationError('Subject code must be at most 50 characters.')

        fields = self._subject_storage_columns()
        if code and fields['code']:
            self.cursor.execute(
                f"SELECT `{fields['id']}` AS id FROM subjects "
                f"WHERE school_id = %s AND `{fields['code']}` = %s LIMIT 1",
                (self.school_id, code),
            )
            if self.cursor.fetchone():
                raise ValidationError('A subject with this code already exists at this school.')

        columns = ['school_id', fields['name']]
        values = [self.school_id, name]
        if fields['code']:
            columns.append(fields['code'])
            values.append(code or None)
        if fields['active']:
            columns.append(fields['active'])
            values.append(1)
        sql_columns = ', '.join(f"`{column}`" for column in columns)
        placeholders = ', '.join(['%s'] * len(values))
        self.cursor.execute(
            f"INSERT INTO subjects ({sql_columns}) VALUES ({placeholders})",
            tuple(values),
        )
        self.connection.commit()
        return self.cursor.lastrowid

    def update_subject(self, subject_id: int, name: str, code: str = '') -> None:
        name = (name or '').strip()
        code = (code or '').strip()
        if not name:
            raise ValidationError('Subject name is required.')
        if len(name) > 100:
            raise ValidationError('Subject name must be at most 100 characters.')
        if len(code) > 50:
            raise ValidationError('Subject code must be at most 50 characters.')
        fields = self._subject_storage_columns()
        self.cursor.execute(
            f"SELECT `{fields['id']}` AS id FROM subjects "
            f"WHERE `{fields['id']}` = %s AND school_id = %s",
            (subject_id, self.school_id),
        )
        if not self.cursor.fetchone():
            raise ValidationError('Subject not found for the active school.')
        if code and fields['code']:
            self.cursor.execute(
                f"SELECT `{fields['id']}` AS id FROM subjects "
                f"WHERE school_id = %s AND `{fields['code']}` = %s "
                f"AND `{fields['id']}` <> %s LIMIT 1",
                (self.school_id, code, subject_id),
            )
            if self.cursor.fetchone():
                raise ValidationError('A subject with this code already exists at this school.')

        if fields['code']:
            self.cursor.execute(
                f"UPDATE subjects SET `{fields['name']}` = %s, `{fields['code']}` = %s "
                f"WHERE `{fields['id']}` = %s AND school_id = %s",
                (name, code or None, subject_id, self.school_id),
            )
        else:
            self.cursor.execute(
                f"UPDATE subjects SET `{fields['name']}` = %s "
                f"WHERE `{fields['id']}` = %s AND school_id = %s",
                (name, subject_id, self.school_id),
            )
        self.connection.commit()

    def set_subject_active(self, subject_id: int, active: bool) -> None:
        fields = self._subject_storage_columns()
        if not fields['active']:
            raise ValidationError('This subjects table does not support active status.')
        self.cursor.execute(
            f"UPDATE subjects SET `{fields['active']}` = %s "
            f"WHERE `{fields['id']}` = %s AND school_id = %s",
            (int(bool(active)), subject_id, self.school_id),
        )
        if self.cursor.rowcount != 1:
            raise ValidationError('Subject not found for the active school.')
        self.connection.commit()

    def get_allocated_subject_ids(self, class_id: int) -> List[int]:
        self.cursor.execute("SELECT subject_id FROM class_subjects WHERE class_id = %s AND is_active = TRUE AND school_id = %s", (class_id, self.school_id))
        return [row['subject_id'] for row in self.cursor.fetchall()]

    @audit_log('allocate_subjects_to_class')
    def allocate_subjects_to_class(self, class_id: int, subject_ids: List[int], compulsory: bool = True):
        self._assert_class_belongs_to_school(class_id)
        self._assert_subjects_belong_to_school(subject_ids)
        self.connection.begin()
        try:
            self.cursor.execute("DELETE FROM class_subjects WHERE class_id = %s AND school_id = %s", (class_id, self.school_id))
            for sid in subject_ids:
                self.cursor.execute("INSERT INTO class_subjects (class_id, subject_id, is_compulsory, is_active, school_id) VALUES (%s, %s, %s, TRUE, %s)", (class_id, sid, compulsory, self.school_id))
            self.connection.commit()
        except Exception as e:
            self.connection.rollback()
            raise e

    def get_active_teachers(self) -> List[Dict]:
        self.cursor.execute(
            "SELECT u.userNo, u.username, u.StaffID FROM users u "
            "LEFT JOIN school_staff ss ON ss.user_id = u.userNo AND ss.school_id = u.school_id "
            "WHERE u.access_flag = 1 AND u.school_id = %s "
            "AND (NOT EXISTS (SELECT 1 FROM user_module_access configured "
            "WHERE configured.school_id = u.school_id "
            "AND configured.module_code IN ('classes', 'exams')) "
            "OR (ss.status = 'active' AND ss.is_teacher = 1 "
            "AND EXISTS (SELECT 1 FROM user_module_access uma "
            "WHERE uma.user_id = u.userNo AND uma.school_id = u.school_id "
            "AND uma.module_code = 'classes') "
            "AND EXISTS (SELECT 1 FROM user_module_access uma "
            "WHERE uma.user_id = u.userNo AND uma.school_id = u.school_id "
            "AND uma.module_code = 'exams'))) "
            "ORDER BY u.username",
            (self.school_id,),
        )
        return self.cursor.fetchall()

    def get_teacher_assignment_history(self) -> List[Dict]:
        eligibility = (
            "CASE "
            "WHEN u.userNo IS NULL THEN 'Account missing' "
            "WHEN u.access_flag <> 1 THEN 'Login inactive' "
            "WHEN NOT EXISTS (SELECT 1 FROM user_module_access configured "
            "WHERE configured.school_id = u.school_id "
            "AND configured.module_code IN ('classes', 'exams')) "
            "THEN 'Eligible for new assignments (legacy access)' "
            "WHEN ss.id IS NULL THEN 'Staff link missing' "
            "WHEN ss.status <> 'active' OR ss.is_teacher <> 1 THEN 'Staff membership inactive' "
            "WHEN NOT EXISTS (SELECT 1 FROM user_module_access uma "
            "WHERE uma.user_id = u.userNo AND uma.school_id = u.school_id "
            "AND uma.module_code = 'classes') "
            "OR NOT EXISTS (SELECT 1 FROM user_module_access uma "
            "WHERE uma.user_id = u.userNo AND uma.school_id = u.school_id "
            "AND uma.module_code = 'exams') THEN 'Missing Classes or Exams access' "
            "ELSE 'Eligible for new assignments' END"
        )
        self.cursor.execute(
            "SELECT 'Class teacher' AS assignment_type, ct.teacher_id, "
            "u.username, u.StaffID, c.class_name, ct.class_id, "
            "ct.academic_year_id, NULL AS subject_id, ct.is_active, "
            f"{eligibility} AS eligibility "
            "FROM class_teachers ct "
            "JOIN classes c ON c.classID = ct.class_id AND c.school_id = %s "
            "LEFT JOIN users u ON u.userNo = ct.teacher_id AND u.school_id = %s "
            "LEFT JOIN school_staff ss ON ss.user_id = u.userNo AND ss.school_id = %s "
            "WHERE c.school_id = %s",
            (self.school_id, self.school_id, self.school_id, self.school_id),
        )
        class_teacher_rows = self.cursor.fetchall()
        self.cursor.execute(
            "SELECT 'Subject teacher' AS assignment_type, ta.teacher_id, "
            "u.username, u.StaffID, c.class_name, ta.class_id, "
            "ta.academic_year_id, ta.subject_id, ta.is_active, "
            f"{eligibility} AS eligibility "
            "FROM teacher_allocations ta "
            "JOIN classes c ON c.classID = ta.class_id AND c.school_id = ta.school_id "
            "LEFT JOIN users u ON u.userNo = ta.teacher_id AND u.school_id = ta.school_id "
            "LEFT JOIN school_staff ss ON ss.user_id = u.userNo AND ss.school_id = ta.school_id "
            "WHERE ta.school_id = %s",
            (self.school_id,),
        )
        subject_teacher_rows = self.cursor.fetchall()
        # PyMySQL cursor adapters and compatible drivers may return either a
        # list or tuple from fetchall(); normalize before combining the sets.
        return list(class_teacher_rows or []) + list(subject_teacher_rows or [])

    @audit_log('set_class_teacher')
    def set_class_teacher(self, class_id: int, teacher_id: int, ay_id: int):
        self._assert_class_belongs_to_school(class_id)
        self._assert_teacher_belongs_to_school(teacher_id)
        self._assert_academic_year_belongs_to_school(ay_id)
        self.connection.begin()
        try:
            # The established schema has one row per class/year. Upsert the
            # assignment so retries (including retries after a later subject
            # allocation failed) do not collide with unique_class_year.
            self.cursor.execute(
                "INSERT INTO class_teachers (teacher_id, class_id, academic_year_id, is_active) "
                "VALUES (%s, %s, %s, TRUE) "
                "ON DUPLICATE KEY UPDATE teacher_id = VALUES(teacher_id), is_active = TRUE",
                (teacher_id, class_id, ay_id),
            )
            self.connection.commit()
        except Exception as e:
            self.connection.rollback()
            raise e

    @audit_log('allocate_teacher_to_subject')
    def allocate_teacher_to_class_subject(self, teacher_id: int, class_id: int, subject_id: int, ay_id: int):
        self._assert_class_belongs_to_school(class_id)
        self._assert_teacher_belongs_to_school(teacher_id)
        self._assert_subjects_belong_to_school([subject_id])
        self._assert_academic_year_belongs_to_school(ay_id)
        self.connection.begin()
        try:
            self.cursor.execute("UPDATE teacher_allocations SET is_active = FALSE WHERE class_id = %s AND subject_id = %s AND academic_year_id = %s AND school_id = %s", (class_id, subject_id, ay_id, self.school_id))
            self.cursor.execute(
                "INSERT INTO teacher_allocations "
                "(teacher_id, class_id, subject_id, academic_year_id, allocation_date, is_active, school_id) "
                "VALUES (%s, %s, %s, %s, CURDATE(), TRUE, %s) "
                "ON DUPLICATE KEY UPDATE teacher_id = VALUES(teacher_id), "
                "allocation_date = VALUES(allocation_date), is_active = TRUE, school_id = VALUES(school_id)",
                (teacher_id, class_id, subject_id, ay_id, self.school_id),
            )
            self.connection.commit()
        except Exception as e:
            self.connection.rollback()
            raise e

    def get_class_hub_data(self, class_id: int) -> Dict:
        self.cursor.execute("SELECT c.*, ay.year as academic_year_name FROM classes c JOIN academic_years ay ON c.academic_year_id = ay.id WHERE c.classID = %s AND c.school_id = %s", (class_id, self.school_id))
        class_details = self.cursor.fetchone()
        if not class_details: raise ValidationError("Class not found")

        ay_id = class_details['academic_year_id']
        self.cursor.execute("SELECT u.username, u.userNo, u.StaffID FROM class_teachers ct JOIN classes c ON c.classID = ct.class_id AND c.school_id = %s JOIN users u ON ct.teacher_id = u.userNo WHERE ct.class_id = %s AND ct.academic_year_id = %s AND ct.is_active = TRUE", (self.school_id, class_id, ay_id))
        class_teacher = self.cursor.fetchone()

        try:
             self.cursor.execute("""
                SELECT s.subjectNo as subject_id, s.code, s.subjectName as name, cs.is_compulsory, u.username as teacher_name, u.userNo as teacher_id
                FROM class_subjects cs
                JOIN subjects s ON cs.subject_id = s.subjectNo
                LEFT JOIN teacher_allocations ta ON ta.class_id = cs.class_id AND ta.subject_id = s.subjectNo AND ta.is_active = TRUE AND ta.school_id = %s
                LEFT JOIN users u ON ta.teacher_id = u.userNo
                WHERE cs.class_id = %s AND cs.is_active = TRUE AND cs.school_id = %s
            """, (self.school_id, class_id, self.school_id))
        except:
             self.cursor.execute("""
                SELECT s.id as subject_id, s.code, s.name, cs.is_compulsory, u.username as teacher_name, u.userNo as teacher_id
                FROM class_subjects cs
                JOIN subjects s ON cs.subject_id = s.id
                LEFT JOIN teacher_allocations ta ON ta.class_id = cs.class_id AND ta.subject_id = s.id AND ta.is_active = TRUE AND ta.school_id = %s
                LEFT JOIN users u ON ta.teacher_id = u.userNo
                WHERE cs.class_id = %s AND cs.is_active = TRUE AND cs.school_id = %s
            """, (self.school_id, class_id, self.school_id))
        subjects = self.cursor.fetchall()

        self.cursor.execute("SELECT si.AdmNo, si.FName, si.SName, si.Sex as Gender, ca.id as allocation_id FROM class_allocation ca JOIN studentinfo si ON ca.student_id = si.AdmNo WHERE ca.class_id = %s AND ca.is_current = TRUE AND si.school_id = %s ORDER BY si.FName, si.SName", (class_id, self.school_id))
        students = self.cursor.fetchall()

        return {
            'class_details': class_details,
            'class_teacher': class_teacher,
            'subjects': subjects,
            'students': students,
            'all_teachers': self.get_active_teachers(),
            'all_subjects': self.get_active_subjects(),
            'available_students': self.get_available_students(ay_id)
        }

    def get_available_students(self, ay_id: int) -> List[Dict]:
        self.cursor.execute("SELECT AdmNo, FName, SName, Sex as Gender FROM studentinfo WHERE AdmNo NOT IN (SELECT student_id FROM class_allocation WHERE academic_year_id = %s AND is_current = TRUE AND school_id = %s) AND school_id = %s ORDER BY FName, SName", (ay_id, self.school_id, self.school_id))
        return self.cursor.fetchall()

    def get_class_academic_year_id(self, class_id: int) -> int:
        self.cursor.execute("SELECT academic_year_id FROM classes WHERE classID = %s AND school_id = %s", (class_id, self.school_id))
        res = self.cursor.fetchone()
        return res['academic_year_id'] if res else None

    def enroll_all_students_in_class_subjects(self, class_id: int, subject_ids: Optional[List[int]]) -> int:
        self._assert_class_belongs_to_school(class_id)
        self.cursor.execute("SELECT id FROM class_allocation WHERE class_id = %s AND is_current = TRUE AND school_id = %s", (class_id, self.school_id))
        allocs = self.cursor.fetchall()
        if not subject_ids:
            self.cursor.execute("SELECT subject_id FROM class_subjects WHERE class_id = %s AND is_active = TRUE AND school_id = %s", (class_id, self.school_id))
            subject_ids = [s['subject_id'] for s in self.cursor.fetchall()]
        self._assert_subjects_belong_to_school(subject_ids)
        self._assert_subjects_belong_to_class(class_id, subject_ids)

        self.connection.begin()
        count = 0
        try:
            for a in allocs:
                for sid in subject_ids:
                    self.cursor.execute("INSERT INTO student_subjects (class_allocation_id, subject_id, enrollment_date, is_active, school_id) VALUES (%s, %s, NOW(), TRUE, %s) ON DUPLICATE KEY UPDATE is_active = TRUE", (a['id'], sid, self.school_id))
                    count += 1
            self.connection.commit()
            return count
        except Exception as e:
            self.connection.rollback()
            raise e

    def allocate_students_to_class(
        self,
        class_id: int,
        student_ids: List[int],
        academic_year_id: Optional[int] = None,
        changed_by: Optional[int] = None,
    ) -> int:
        class_row = self._assert_class_belongs_to_school(class_id)
        resolved_academic_year_id = academic_year_id or class_row['academic_year_id']
        if not resolved_academic_year_id:
            raise ValidationError("Academic year is required for class allocation.")
        self._assert_academic_year_belongs_to_school(resolved_academic_year_id)
        if class_row.get('academic_year_id') and class_row['academic_year_id'] != resolved_academic_year_id:
            raise ValidationError("Academic year does not match the selected class.")

        unique_student_ids = list(dict.fromkeys(self._assert_students_belong_to_school(student_ids)))
        if not unique_student_ids:
            return 0

        placeholders = ', '.join(['%s'] * len(unique_student_ids))
        self.connection.begin()
        try:
            self.cursor.execute(
                f"SELECT id, student_id, class_id, academic_year_id, is_current FROM class_allocation "
                f"WHERE student_id IN ({placeholders}) AND school_id = %s FOR UPDATE",
                (*unique_student_ids, self.school_id),
            )
            existing_allocations = self.cursor.fetchall()
            current_in_target_year = [
                allocation for allocation in existing_allocations
                if allocation['academic_year_id'] == resolved_academic_year_id
                and allocation['is_current']
            ]
            if current_in_target_year:
                raise ValidationError("One or more students are already allocated in the selected academic year.")

            allocations_by_student_and_year = {}
            for allocation in existing_allocations:
                key = (str(allocation['student_id']), allocation['academic_year_id'])
                allocations_by_student_and_year.setdefault(key, []).append(allocation)

            target_allocations = {}
            for student_id in unique_student_ids:
                rows = allocations_by_student_and_year.get(
                    (str(student_id), resolved_academic_year_id), []
                )
                if len(rows) > 1:
                    raise ValidationError(
                        "Duplicate allocation history exists for a selected student and academic year; reconcile it before allocation."
                    )
                if rows:
                    target_allocations[str(student_id)] = rows[0]

            prior_current_ids = [
                allocation['id'] for allocation in existing_allocations
                if allocation['is_current']
                and allocation['academic_year_id'] != resolved_academic_year_id
            ]
            if prior_current_ids:
                prior_placeholders = ', '.join(['%s'] * len(prior_current_ids))
                self.cursor.execute(
                    f"UPDATE class_allocation SET is_current = FALSE "
                    f"WHERE id IN ({prior_placeholders}) AND is_current = TRUE AND school_id = %s",
                    (*prior_current_ids, self.school_id),
                )

            for student_id in unique_student_ids:
                previous_target_allocation = target_allocations.get(str(student_id))
                if previous_target_allocation:
                    record_student_class_movement(
                        self.cursor,
                        school_id=self.school_id,
                        student_id=student_id,
                        academic_year_id=resolved_academic_year_id,
                        from_class_id=previous_target_allocation.get('class_id'),
                        to_class_id=class_id,
                        movement_source='class_allocation',
                        changed_by=changed_by,
                    )
                    self.cursor.execute(
                        "UPDATE class_allocation SET class_id = %s, allocation_date = NOW(), is_current = TRUE "
                        "WHERE id = %s AND school_id = %s",
                        (class_id, previous_target_allocation['id'], self.school_id),
                    )
                else:
                    self.cursor.execute(
                        "INSERT INTO class_allocation (student_id, class_id, academic_year_id, allocation_date, is_current, school_id) VALUES (%s, %s, %s, NOW(), TRUE, %s)",
                        (student_id, class_id, resolved_academic_year_id, self.school_id),
                    )
            self.connection.commit()
            return len(unique_student_ids)
        except Exception as e:
            self.connection.rollback()
            raise e

    def enroll_student_in_subjects(self, allocation_id: int, subject_ids: List[int]):
        allocation = self._assert_allocation_belongs_to_school(allocation_id)
        self._assert_subjects_belong_to_school(subject_ids)
        self._assert_subjects_belong_to_allocation_class(allocation_id, allocation['class_id'], subject_ids)
        self.connection.begin()
        try:
            for sid in subject_ids:
                self.cursor.execute("INSERT INTO student_subjects (class_allocation_id, subject_id, enrollment_date, is_active, school_id) VALUES (%s, %s, NOW(), TRUE, %s) ON DUPLICATE KEY UPDATE is_active = TRUE", (allocation_id, sid, self.school_id))
            self.connection.commit()
        except Exception as e:
            self.connection.rollback()
            raise e

    def replace_student_subject_enrollments(self, allocation_id: int, subject_ids: List[int]):
        allocation = self._assert_allocation_belongs_to_school(allocation_id)
        self._assert_subjects_belong_to_school(subject_ids)
        self._assert_subjects_belong_to_allocation_class(allocation_id, allocation['class_id'], subject_ids)
        self.connection.begin()
        try:
            self.cursor.execute(
                "UPDATE student_subjects SET is_active = FALSE WHERE class_allocation_id = %s AND school_id = %s",
                (allocation_id, self.school_id),
            )
            for sid in subject_ids:
                self.cursor.execute(
                    "INSERT INTO student_subjects (class_allocation_id, subject_id, enrollment_date, is_active, school_id) VALUES (%s, %s, NOW(), TRUE, %s) ON DUPLICATE KEY UPDATE is_active = TRUE",
                    (allocation_id, sid, self.school_id),
                )
            self.connection.commit()
        except Exception as e:
            self.connection.rollback()
            raise e

    def get_subjects_for_class_form(self, class_id: int) -> List[Dict]:
        try:
            self.cursor.execute("""
                SELECT s.subjectNo as id, s.code, s.subjectName as name
                FROM class_subjects cs
                JOIN subjects s ON cs.subject_id = s.subjectNo
                WHERE cs.class_id = %s AND cs.is_active = TRUE AND cs.school_id = %s AND s.school_id = %s
                ORDER BY s.code
            """, (class_id, self.school_id, self.school_id))
        except:
             self.cursor.execute("""
                SELECT s.id as id, s.code, s.name
                FROM class_subjects cs
                JOIN subjects s ON cs.subject_id = s.id
                WHERE cs.class_id = %s AND cs.is_active = TRUE AND cs.school_id = %s AND s.school_id = %s
                ORDER BY s.code
            """, (class_id, self.school_id, self.school_id))
        return self.cursor.fetchall()

    def get_classes_by_year(self, year_id: int) -> List[Dict]:
        self.cursor.execute("""
            SELECT c.classID, c.display_name, c.class_group_code, c.stream_code,
                   COUNT(DISTINCT ca.student_id) AS current_student_count
            FROM classes c
            LEFT JOIN class_allocation ca ON ca.class_id = c.classID
                AND ca.is_current = TRUE AND ca.school_id = c.school_id
            JOIN academic_years ay ON ay.id = c.academic_year_id
                AND ay.school_id = c.school_id
            WHERE c.academic_year_id = %s AND c.is_active = TRUE AND c.school_id = %s
            GROUP BY c.classID, c.display_name, c.class_group_code, c.stream_code
            ORDER BY c.display_name
        """, (year_id, self.school_id))
        return self.cursor.fetchall()

    def get_current_students_in_class(self, class_id: int) -> List[Dict]:
        """Return a school-scoped current roster for the promotion selector."""
        self.cursor.execute(
            "SELECT classID FROM classes "
            "WHERE classID = %s AND school_id = %s AND is_active = TRUE",
            (class_id, self.school_id),
        )
        if not self.cursor.fetchone():
            raise ValidationError("Class not found as an active class for the active school.")

        self.cursor.execute("""
            SELECT DISTINCT si.AdmNo AS student_id,
                   CONCAT_WS(' ', NULLIF(TRIM(si.FName), ''),
                                  NULLIF(TRIM(si.MName), ''),
                                  NULLIF(TRIM(si.SName), '')) AS full_name
            FROM class_allocation ca
            JOIN studentinfo si ON si.AdmNo = ca.student_id
                AND si.school_id = ca.school_id
            WHERE ca.class_id = %s AND ca.is_current = TRUE
              AND ca.school_id = %s
            ORDER BY full_name, si.AdmNo
        """, (class_id, self.school_id))
        return self.cursor.fetchall()

    def remove_student_from_class(self, allocation_id: int):
        self._assert_allocation_belongs_to_school(allocation_id)
        self.cursor.execute("UPDATE class_allocation SET is_current = FALSE WHERE id = %s AND school_id = %s", (allocation_id, self.school_id))
        self.connection.commit()
