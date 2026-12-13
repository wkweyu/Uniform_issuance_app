import pymysql
from datetime import datetime
from typing import Dict, List, Optional
from core.audit import audit_log
from core.tenancy import require_current_school_id
from flask import g

class TransportService:
    def __init__(self, connection: pymysql.Connection, school_id: Optional[int] = None):
        self.connection = connection
        self.cursor = connection.cursor(pymysql.cursors.DictCursor)
        self.school_id = school_id or require_current_school_id()

    def get_buses(self) -> List[Dict]:
        self.cursor.execute("""
            SELECT b.*, CONCAT_WS(' ', d.firstname, d.surname) AS assigned_driver,
                   CONCAT_WS(' ', cd.firstname, cd.surname) AS assigned_co_driver,
                   (b.active=1 AND LOWER(ds.status)='active' AND ds.is_teacher=0 AND LOWER(TRIM(COALESCE(ds.department,'')))='transport'
                    AND LOWER(cds.status)='active' AND cds.is_teacher=0 AND LOWER(TRIM(COALESCE(cds.department,'')))='transport'
                    AND b.driver_membership_id<>b.co_driver_membership_id) AS crew_ready
            FROM buses b
            LEFT JOIN school_staff ds ON ds.id = b.driver_membership_id AND ds.school_id = b.school_id
            LEFT JOIN staff d ON CONVERT(d.staffID USING utf8mb4) COLLATE utf8mb4_unicode_ci = CONVERT(ds.staff_id USING utf8mb4) COLLATE utf8mb4_unicode_ci
            LEFT JOIN school_staff cds ON cds.id = b.co_driver_membership_id AND cds.school_id = b.school_id
            LEFT JOIN staff cd ON CONVERT(cd.staffID USING utf8mb4) COLLATE utf8mb4_unicode_ci = CONVERT(cds.staff_id USING utf8mb4) COLLATE utf8mb4_unicode_ci
            WHERE b.school_id = %s ORDER BY b.reg_no
        """, (self.school_id,))
        return self.cursor.fetchall()

    def get_transport_staff(self) -> List[Dict]:
        self.cursor.execute("""
            SELECT ss.id, ss.staff_id, CONCAT_WS(' ', s.firstname, s.surname) AS full_name,
                   ss.job_title, ss.department
            FROM school_staff ss JOIN staff s ON CONVERT(s.staffID USING utf8mb4) COLLATE utf8mb4_unicode_ci = CONVERT(ss.staff_id USING utf8mb4) COLLATE utf8mb4_unicode_ci
            WHERE ss.school_id = %s AND LOWER(ss.status) = 'active' AND ss.is_teacher = 0
              AND LOWER(TRIM(COALESCE(ss.department, ''))) = 'transport'
            ORDER BY s.surname, s.firstname, ss.staff_id
        """, (self.school_id,))
        return self.cursor.fetchall()

    def _validate_transport_crew(self, driver_id, co_driver_id, excluding_bus_id=None):
        try:
            driver_id, co_driver_id = int(driver_id), int(co_driver_id)
        except (TypeError, ValueError):
            raise ValueError("Select both a Transport department driver and co-driver.")
        if driver_id == co_driver_id:
            raise ValueError("The driver and co-driver must be different staff members.")
        ids = [driver_id, co_driver_id]
        self.cursor.execute("""
            SELECT id FROM school_staff WHERE school_id = %s AND id IN (%s, %s)
              AND LOWER(status) = 'active' AND is_teacher = 0
              AND LOWER(TRIM(COALESCE(department, ''))) = 'transport'
        """, (self.school_id, *ids))
        if len(self.cursor.fetchall()) != 2:
            raise ValueError("Drivers must be active support staff registered in the Transport department.")
        sql = """SELECT id FROM buses WHERE school_id = %s AND
                 (driver_membership_id IN (%s, %s) OR co_driver_membership_id IN (%s, %s))"""
        params = [self.school_id, driver_id, co_driver_id, driver_id, co_driver_id]
        if excluding_bus_id:
            sql += " AND id <> %s"; params.append(excluding_bus_id)
        self.cursor.execute(sql, params)
        if self.cursor.fetchone():
            raise ValueError("Each Transport staff member can be assigned to only one bus at a time.")
        return driver_id, co_driver_id

    def get_bus_by_id(self, bus_id: int) -> Optional[Dict]:
        self.cursor.execute("SELECT * FROM buses WHERE id = %s AND school_id = %s", (bus_id, self.school_id))
        return self.cursor.fetchone()

    def _assert_bus_belongs_to_school(self, bus_id: int) -> None:
        self.cursor.execute("SELECT id FROM buses WHERE id = %s AND school_id = %s", (bus_id, self.school_id))
        if not self.cursor.fetchone():
            raise ValueError("Bus not found for the active school.")

    def _assert_bus_ready(self, bus_id: int) -> None:
        self.cursor.execute("""SELECT b.id FROM buses b
            JOIN school_staff ds ON ds.id=b.driver_membership_id AND ds.school_id=b.school_id
            JOIN school_staff cds ON cds.id=b.co_driver_membership_id AND cds.school_id=b.school_id
            WHERE b.id=%s AND b.school_id=%s AND b.active=1 AND b.driver_membership_id<>b.co_driver_membership_id
            AND LOWER(ds.status)='active' AND ds.is_teacher=0 AND LOWER(TRIM(COALESCE(ds.department,'')))='transport'
            AND LOWER(cds.status)='active' AND cds.is_teacher=0 AND LOWER(TRIM(COALESCE(cds.department,'')))='transport'""", (bus_id, self.school_id))
        if not self.cursor.fetchone():
            raise ValueError("Select an active bus with both a driver and co-driver assigned.")

    def _assert_route_belongs_to_school(self, route_id: int) -> None:
        self.cursor.execute("""SELECT r.id FROM transport_routes r JOIN buses b ON b.id=r.bus_id AND b.school_id=r.school_id
            JOIN school_staff ds ON ds.id=b.driver_membership_id AND ds.school_id=b.school_id
            JOIN school_staff cds ON cds.id=b.co_driver_membership_id AND cds.school_id=b.school_id
            WHERE r.id=%s AND r.school_id=%s AND r.is_active=1 AND b.active=1
              AND LOWER(ds.status)='active' AND ds.is_teacher=0 AND LOWER(TRIM(COALESCE(ds.department,'')))='transport'
              AND LOWER(cds.status)='active' AND cds.is_teacher=0 AND LOWER(TRIM(COALESCE(cds.department,'')))='transport'
              AND b.driver_membership_id <> b.co_driver_membership_id""", (route_id, self.school_id))
        if not self.cursor.fetchone():
            raise ValueError("Route not found for the active school.")

    @audit_log('add_bus')
    def add_bus(self, data: Dict):
        driver_id, co_driver_id = self._validate_transport_crew(data.get('driver_membership_id'), data.get('co_driver_membership_id'))
        model = data['model']
        self.cursor.execute("""
            INSERT INTO buses (reg_no, model, capacity, current_mileage, driver_name, driver_membership_id, co_driver_membership_id, school_id)
            VALUES (%s, %s, %s, %s, NULL, %s, %s, %s)
        """, (data['reg_no'], model, data['capacity'], data['current_mileage'], driver_id, co_driver_id, self.school_id))
        self.connection.commit()

    @audit_log('update_bus')
    def update_bus(self, bus_id: int, data: Dict):
        self._assert_bus_belongs_to_school(bus_id)
        driver_id, co_driver_id = self._validate_transport_crew(data.get('driver_membership_id'), data.get('co_driver_membership_id'), bus_id)
        model = data['model']
        self.cursor.execute("""
            UPDATE buses SET reg_no=%s, model=%s, capacity=%s, current_mileage=%s, driver_membership_id=%s, co_driver_membership_id=%s
            WHERE id=%s AND school_id=%s
        """, (data['reg_no'], model, data['capacity'], data['current_mileage'], driver_id, co_driver_id, bus_id, self.school_id))
        self.connection.commit()

    @audit_log('delete_bus')
    def delete_bus(self, bus_id: int):
        self._assert_bus_belongs_to_school(bus_id)
        self.cursor.execute("DELETE FROM buses WHERE id=%s AND school_id=%s", (bus_id, self.school_id))
        self.connection.commit()

    @audit_log('record_service')
    def record_service(self, data: Dict):
        self._assert_bus_belongs_to_school(data['bus_id'])
        self.cursor.execute("""
            INSERT INTO bus_services (bus_id, service_date, service_type, description, cost, garage_name, mileage_at_service, school_id)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        """, (data['bus_id'], data['service_date'], data['service_type'], data['description'], data['cost'], data['garage_name'], data['mileage_at_service'], self.school_id))

        # Update bus mileage if newer
        self.cursor.execute("UPDATE buses SET current_mileage = GREATEST(current_mileage, %s) WHERE id = %s AND school_id = %s", (data['mileage_at_service'], data['bus_id'], self.school_id))
        self.connection.commit()

    def get_service_history(self, bus_id: Optional[int] = None) -> List[Dict]:
        query = "SELECT s.*, b.reg_no FROM bus_services s JOIN buses b ON s.bus_id = b.id AND s.school_id = b.school_id WHERE s.school_id = %s"
        params = [self.school_id]
        if bus_id:
            query += " AND s.bus_id = %s"
            params.append(bus_id)
        query += " ORDER BY s.service_date DESC"
        self.cursor.execute(query, params)
        return self.cursor.fetchall()

    @audit_log('issue_fuel')
    def issue_fuel(self, data: Dict):
        self._assert_bus_belongs_to_school(data['bus_id'])
        # Generate voucher number
        self.cursor.execute("SELECT COUNT(*) as count FROM fuel_vouchers WHERE school_id = %s", (self.school_id,))
        count = self.cursor.fetchone()['count'] + 1
        voucher_no = f"FV-{datetime.now().year}-{count:04d}"

        self.cursor.execute("""
            INSERT INTO fuel_vouchers (voucher_no, bus_id, date_issued, fuel_type, quantity, unit_price, total_cost, current_mileage, issued_by, school_id)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """, (voucher_no, data['bus_id'], data['date_issued'], data['fuel_type'], data['quantity'], data['unit_price'], data['total_cost'], data['current_mileage'], data['issued_by'], self.school_id))

        self.cursor.execute("UPDATE buses SET current_mileage = GREATEST(current_mileage, %s) WHERE id = %s AND school_id = %s", (data['current_mileage'], data['bus_id'], self.school_id))
        self.connection.commit()
        return voucher_no

    def get_fuel_vouchers(self, start_date: Optional[str] = None, end_date: Optional[str] = None) -> List[Dict]:
        query = "SELECT v.*, b.reg_no FROM fuel_vouchers v JOIN buses b ON v.bus_id = b.id AND v.school_id = b.school_id WHERE v.school_id = %s"
        params = [self.school_id]
        if start_date: query += " AND v.date_issued >= %s"; params.append(start_date)
        if end_date: query += " AND v.date_issued <= %s"; params.append(end_date)
        query += " ORDER BY v.date_issued DESC"
        self.cursor.execute(query, params)
        return self.cursor.fetchall()

    def get_fuel_voucher_for_print(self, voucher_no: str) -> Optional[Dict]:
        self.cursor.execute(
            """
            SELECT v.*, b.reg_no, b.driver_name, COALESCE(u.username, CAST(v.issued_by AS CHAR)) as issued_by
            FROM fuel_vouchers v
            JOIN buses b ON v.bus_id = b.id AND v.school_id = b.school_id
            LEFT JOIN users u ON v.issued_by = u.userNo AND v.school_id = u.school_id
            WHERE v.voucher_no = %s AND v.school_id = %s
            """,
            (voucher_no, self.school_id),
        )
        return self.cursor.fetchone()

    def get_fleet_dashboard_summary(self) -> Dict:
        self.cursor.execute("SELECT COUNT(*) as count FROM buses WHERE school_id = %s", (self.school_id,))
        bus_count = self.cursor.fetchone()['count']

        self.cursor.execute("SELECT COALESCE(SUM(total_cost), 0) as total FROM fuel_vouchers WHERE school_id = %s", (self.school_id,))
        fuel_cost = self.cursor.fetchone()['total']

        self.cursor.execute("SELECT COALESCE(SUM(cost), 0) as total FROM bus_services WHERE school_id = %s", (self.school_id,))
        service_cost = self.cursor.fetchone()['total']

        return {
            'bus_count': bus_count,
            'fuel_cost_total': fuel_cost,
            'service_cost_total': service_cost,
        }

    def get_routes(self) -> List[Dict]:
        self.cursor.execute("""
            SELECT r.*, b.reg_no as bus_reg_no, b.driver_name,
                   CONCAT_WS(' ', d.firstname, d.surname) AS assigned_driver,
                   CONCAT_WS(' ', cd.firstname, cd.surname) AS assigned_co_driver,
                   (b.active=1 AND LOWER(ds.status)='active' AND ds.is_teacher=0 AND LOWER(TRIM(COALESCE(ds.department,'')))='transport'
                    AND LOWER(cds.status)='active' AND cds.is_teacher=0 AND LOWER(TRIM(COALESCE(cds.department,'')))='transport'
                    AND b.driver_membership_id<>b.co_driver_membership_id) AS crew_ready
            FROM transport_routes r
            LEFT JOIN buses b ON r.bus_id = b.id AND r.school_id = b.school_id
            LEFT JOIN school_staff ds ON ds.id = b.driver_membership_id AND ds.school_id = b.school_id
            LEFT JOIN staff d ON CONVERT(d.staffID USING utf8mb4) COLLATE utf8mb4_unicode_ci = CONVERT(ds.staff_id USING utf8mb4) COLLATE utf8mb4_unicode_ci
            LEFT JOIN school_staff cds ON cds.id = b.co_driver_membership_id AND cds.school_id = b.school_id
            LEFT JOIN staff cd ON CONVERT(cd.staffID USING utf8mb4) COLLATE utf8mb4_unicode_ci = CONVERT(cds.staff_id USING utf8mb4) COLLATE utf8mb4_unicode_ci
            WHERE r.school_id = %s
            ORDER BY r.name
        """, (self.school_id,))
        return self.cursor.fetchall() or []

    def get_route_by_id(self, route_id: int) -> Optional[Dict]:
        return next((route for route in self.get_routes() if route['id'] == route_id), None)

    def get_transport_assignments(self, route_id: Optional[int] = None, search_query: Optional[str] = None) -> List[Dict]:
        query = """
            SELECT s.AdmNo, CONCAT_WS(' ', COALESCE(s.FName, ''), COALESCE(s.MName, ''), COALESCE(s.SName, '')) as student_name,
                   s.Sex as gender, s.category, r.id as route_id, r.name as route_name, COALESCE(r.amount, 0) as route_amount,
                   COALESCE(c_current.display_name, c_legacy.class_name, 'Unassigned') as class_name,
                   p.pName as parent_name, p.phone1 as parent_phone
            FROM studentinfo s
            JOIN transport_routes r ON s.route_id = r.id AND s.school_id = r.school_id
            LEFT JOIN class_allocation modern_ca ON CONVERT(s.AdmNo USING utf8mb4) COLLATE utf8mb4_unicode_ci = CONVERT(modern_ca.student_id USING utf8mb4) COLLATE utf8mb4_unicode_ci AND modern_ca.is_current = TRUE AND s.school_id = modern_ca.school_id
            LEFT JOIN classes c_current ON modern_ca.class_id = c_current.classID AND modern_ca.school_id = c_current.school_id
            LEFT JOIN classallocation legacy_ca ON CONVERT(s.AdmNo USING utf8mb4) COLLATE utf8mb4_unicode_ci = CONVERT(legacy_ca.AdmNo USING utf8mb4) COLLATE utf8mb4_unicode_ci AND s.school_id = legacy_ca.school_id
            LEFT JOIN classes c_legacy ON legacy_ca.classID = c_legacy.classID AND legacy_ca.school_id = c_legacy.school_id
            LEFT JOIN parentinfo p ON s.parentID = p.parentid AND s.school_id = p.school_id
            WHERE s.school_id = %s
        """
        params = [self.school_id]
        if route_id:
            query += " AND s.route_id = %s"
            params.append(route_id)
        if search_query:
            query += " AND (s.AdmNo LIKE %s OR CONCAT_WS(' ', COALESCE(s.FName, ''), COALESCE(s.MName, ''), COALESCE(s.SName, '')) LIKE %s OR r.name LIKE %s)"
            params.extend([f"%{search_query}%", f"%{search_query}%", f"%{search_query}%"])
        query += """ GROUP BY s.AdmNo, s.FName, s.MName, s.SName, s.Sex, s.category, r.id, r.name, r.amount,
                             c_current.display_name, c_legacy.class_name, p.pName, p.phone1
                    ORDER BY r.name, s.FName, s.SName"""
        self.cursor.execute(query, params)
        return self.cursor.fetchall() or []

    def get_transport_revenue_summary(self) -> List[Dict]:
        query = """
            SELECT r.id as route_id, r.name as route_name, COALESCE(r.amount, 0) as route_charge,
                   COALESCE(b.reg_no, 'Unassigned') as bus_reg_no,
                   COALESCE(NULLIF(CONCAT_WS(' ', d.firstname, d.surname), ''), b.driver_name, 'N/A') as driver_name,
                   COALESCE(NULLIF(CONCAT_WS(' ', cd.firstname, cd.surname), ''), 'N/A') as co_driver_name,
                   COUNT(s.AdmNo) as student_count,
                   (COUNT(s.AdmNo) * COALESCE(r.amount, 0)) as expected_revenue,
                   COALESCE(SUM(paid_tbl.paid_amount), 0) as collected_revenue
            FROM transport_routes r
            LEFT JOIN buses b ON r.bus_id = b.id AND r.school_id = b.school_id
            LEFT JOIN school_staff ds ON ds.id=b.driver_membership_id AND ds.school_id=b.school_id
            LEFT JOIN staff d ON CONVERT(d.staffID USING utf8mb4) COLLATE utf8mb4_unicode_ci = CONVERT(ds.staff_id USING utf8mb4) COLLATE utf8mb4_unicode_ci
            LEFT JOIN school_staff cds ON cds.id=b.co_driver_membership_id AND cds.school_id=b.school_id
            LEFT JOIN staff cd ON CONVERT(cd.staffID USING utf8mb4) COLLATE utf8mb4_unicode_ci = CONVERT(cds.staff_id USING utf8mb4) COLLATE utf8mb4_unicode_ci
            LEFT JOIN studentinfo s ON r.id = s.route_id AND r.school_id = s.school_id
            LEFT JOIN (
                SELECT fl.admno, fl.school_id, SUM(fl.amount) as paid_amount
                FROM fee_ledger fl
            JOIN fee_voteheads fv ON fl.votehead_id = fv.id AND fl.school_id = fv.school_id
                WHERE fv.name = 'Transport' AND fl.type = 'PAYMENT'
                GROUP BY fl.admno, fl.school_id
            ) paid_tbl ON CONVERT(s.AdmNo USING utf8mb4) COLLATE utf8mb4_unicode_ci = CONVERT(paid_tbl.admno USING utf8mb4) COLLATE utf8mb4_unicode_ci AND s.school_id = paid_tbl.school_id
            WHERE r.school_id = %s
            GROUP BY r.id, r.name, r.amount, b.reg_no, b.driver_name, d.firstname, d.surname, cd.firstname, cd.surname
            ORDER BY r.name
        """
        self.cursor.execute(query, (self.school_id,))
        return self.cursor.fetchall() or []

    def get_unassigned_active_students(self, search_query: Optional[str] = None, limit: int = 100) -> List[Dict]:
        query = """
            SELECT s.AdmNo, CONCAT_WS(' ', COALESCE(s.FName, ''), COALESCE(s.MName, ''), COALESCE(s.SName, '')) as student_name,
                   COALESCE(c_current.display_name, c_legacy.class_name, 'Unassigned') as class_name,
                   current_route.name AS current_route_name
            FROM studentinfo s
            LEFT JOIN class_allocation modern_ca ON CONVERT(s.AdmNo USING utf8mb4) COLLATE utf8mb4_unicode_ci = CONVERT(modern_ca.student_id USING utf8mb4) COLLATE utf8mb4_unicode_ci AND modern_ca.is_current = TRUE AND s.school_id = modern_ca.school_id
            LEFT JOIN classes c_current ON modern_ca.class_id = c_current.classID AND modern_ca.school_id = c_current.school_id
            LEFT JOIN classallocation legacy_ca ON CONVERT(s.AdmNo USING utf8mb4) COLLATE utf8mb4_unicode_ci = CONVERT(legacy_ca.AdmNo USING utf8mb4) COLLATE utf8mb4_unicode_ci AND s.school_id = legacy_ca.school_id
            LEFT JOIN classes c_legacy ON legacy_ca.classID = c_legacy.classID AND legacy_ca.school_id = c_legacy.school_id
            LEFT JOIN transport_routes current_route ON s.route_id = current_route.id AND s.school_id = current_route.school_id
            WHERE s.school_id = %s AND UPPER(TRIM(COALESCE(s.blocked, 'NO'))) NOT IN ('YES', '1', 'TRUE')
              AND (%s = '' OR s.AdmNo LIKE %s OR CONCAT_WS(' ', COALESCE(s.FName,''), COALESCE(s.MName,''), COALESCE(s.SName,'')) LIKE %s)
            GROUP BY s.AdmNo, s.FName, s.MName, s.SName, c_current.display_name, c_legacy.class_name, current_route.name
            ORDER BY s.FName, s.SName
            LIMIT %s
        """
        search_query = (search_query or '').strip()
        pattern = f"%{search_query}%"
        self.cursor.execute(query, (self.school_id, search_query, pattern, pattern, max(1, min(int(limit), 250))))
        return self.cursor.fetchall() or []

    @audit_log('assign_student_transport')
    def assign_student_transport(self, admno: str, route_id: int, user_id: int):
        self._assert_route_belongs_to_school(route_id)
        try:
            self.connection.begin()
            self.cursor.execute("SELECT AdmNo, route_id FROM studentinfo WHERE AdmNo = %s AND school_id = %s FOR UPDATE", (admno, self.school_id))
            student = self.cursor.fetchone()
            if not student:
                raise ValueError("Student not found for active school.")
            if int(student.get('route_id') or 0) == int(route_id):
                raise ValueError("This student is already assigned to the selected route.")

            self.cursor.execute("""SELECT tr.name, tr.amount FROM transport_routes tr
                JOIN buses b ON b.id=tr.bus_id AND b.school_id=tr.school_id
                WHERE tr.id=%s AND tr.school_id=%s AND tr.is_active=1 AND b.active=1
                AND b.driver_membership_id IS NOT NULL AND b.co_driver_membership_id IS NOT NULL""", (route_id, self.school_id))
            route_data = self.cursor.fetchone()
            if not route_data:
                raise ValueError("Choose an active route with an assigned driver and co-driver.")
            self.cursor.execute("SELECT id FROM academic_years WHERE is_current=TRUE AND school_id=%s LIMIT 1", (self.school_id,))
            year = self.cursor.fetchone()
            self.cursor.execute("SELECT id FROM uniform_term_dates WHERE CURDATE() BETWEEN start_date AND end_date AND school_id=%s LIMIT 1", (self.school_id,))
            term = self.cursor.fetchone()
            if not year or not term:
                raise ValueError("Set the current academic year and active term before assigning transport so the route fee can be posted correctly.")

            self.cursor.execute("SELECT id FROM fee_voteheads WHERE name='Transport' AND school_id=%s LIMIT 1", (self.school_id,))
            votehead = self.cursor.fetchone()
            if votehead:
                votehead_id = votehead['id']
            else:
                self.cursor.execute("INSERT INTO fee_voteheads (name, description, school_id) VALUES ('Transport', 'Standard Transport Charges', %s)", (self.school_id,))
                votehead_id = self.cursor.lastrowid

            self.cursor.execute("""SELECT COALESCE(SUM(CASE
                WHEN fl.type='CHARGE' THEN fl.amount
                WHEN fl.type='ADJUSTMENT' AND fa.adjustment_type='DEBIT' THEN fl.amount
                WHEN fl.type='ADJUSTMENT' AND fa.adjustment_type='CREDIT' THEN -fl.amount
                ELSE 0 END), 0) AS billed
                FROM fee_ledger fl LEFT JOIN fee_adjustments fa ON fa.ledger_id=fl.id AND fa.school_id=fl.school_id
                WHERE fl.school_id=%s AND fl.admno=%s AND fl.academic_year_id=%s AND fl.term_id=%s
                AND fl.votehead_id=%s AND fl.type IN ('CHARGE','ADJUSTMENT')""",
                (self.school_id, student['AdmNo'], year['id'], term['id'], votehead_id))
            billed = float(self.cursor.fetchone()['billed'] or 0)
            delta = round(float(route_data['amount'] or 0) - billed, 2)
            self.cursor.execute("UPDATE studentinfo SET route_id=%s, category='Transport' WHERE AdmNo=%s AND school_id=%s", (route_id, student['AdmNo'], self.school_id))
            if delta:
                from blueprints.fees.services import FeesService
                FeesService(self.connection, school_id=self.school_id).create_account_adjustment(
                    admno=student['AdmNo'], adjustment_type='DEBIT' if delta > 0 else 'CREDIT',
                    votehead_id=votehead_id, amount=abs(delta), year_id=year['id'], term_id=term['id'],
                    effective_date=datetime.now().date().isoformat(),
                    reason=f"Transport route change to {route_data['name']}",
                    supporting_reference=f"TRANSPORT-ROUTE-{route_id}-TERM-{term['id']}",
                    user_id=user_id, manage_transaction=False,
                )
            self.connection.commit()
        except Exception:
            self.connection.rollback()
            raise

    @audit_log('add_route')
    def add_route(self, data: Dict):
        bus_id = data.get('bus_id')
        if not bus_id:
            raise ValueError("A staffed bus is required for every route.")
        self._assert_bus_ready(bus_id)
        self.cursor.execute("""
            INSERT INTO transport_routes (name, amount, description, bus_id, school_id)
            VALUES (%s, %s, %s, %s, %s)
        """, (data['name'], data['amount'], data['description'], bus_id, self.school_id))
        self.connection.commit()

    @audit_log('update_route')
    def update_route(self, route_id: int, data: Dict):
        self._assert_route_belongs_to_school(route_id)
        bus_id = data.get('bus_id')
        if not bus_id:
            raise ValueError("A staffed bus is required for every route.")
        self._assert_bus_ready(bus_id)
        self.cursor.execute("""
            UPDATE transport_routes
            SET name=%s, amount=%s, description=%s, bus_id=%s
            WHERE id=%s AND school_id=%s
        """, (data['name'], data['amount'], data['description'], bus_id, route_id, self.school_id))
        self.connection.commit()

    @audit_log('delete_route')
    def delete_route(self, route_id: int):
        self._assert_route_belongs_to_school(route_id)
        self.cursor.execute("DELETE FROM transport_routes WHERE id = %s AND school_id = %s", (route_id, self.school_id))
        self.connection.commit()
