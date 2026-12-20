import pymysql
from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Dict, List, Optional
from core.audit import audit_log
from core.tenancy import require_current_school_id
from blueprints.fees.services import FeesError, FeesService
from flask import g

class InventoryService:
    def __init__(self, connection: pymysql.Connection, school_id: Optional[int] = None):
        self.connection = connection
        self.cursor = connection.cursor(pymysql.cursors.DictCursor)
        self.school_id = school_id or require_current_school_id()

    def get_class_groups(self) -> List[Dict]:
        self.cursor.execute(
            "SELECT code, name FROM class_group_settings WHERE school_id = %s ORDER BY code",
            (self.school_id,),
        )
        return self.cursor.fetchall()

    def get_item_name_options(self) -> List[Dict]:
        self.cursor.execute(
            "SELECT DISTINCT item_name FROM uniform_prices WHERE school_id = %s ORDER BY item_name",
            (self.school_id,),
        )
        return self.cursor.fetchall()

    def get_uniform_items_for_group(self, class_group: str) -> List[Dict]:
        self.cursor.execute("SELECT item_name, price FROM uniform_prices WHERE class_group = %s AND school_id = %s", (class_group, self.school_id))
        return self.cursor.fetchall()

    def get_uniform_issuance_items(self, class_group: str) -> List[Dict]:
        """Load a class catalog and same-school stock in one read.

        Older catalog rows may store either the configured class-group name or
        its code. Resolve both forms through this school's class-group settings
        so existing prices remain usable after the profile starts displaying
        the configured name.
        """
        self.cursor.execute("""
            SELECT up.item_name, up.class_group AS configured_group, up.price, ist.item_id,
                   COALESCE(ist.current_stock, 0) AS current_stock
            FROM uniform_prices up
            LEFT JOIN class_group_settings cgs
                ON cgs.school_id = up.school_id
                AND (
                    CONVERT(cgs.name USING utf8mb4) COLLATE utf8mb4_unicode_ci =
                    CONVERT(%s USING utf8mb4) COLLATE utf8mb4_unicode_ci
                    OR CONVERT(cgs.code USING utf8mb4) COLLATE utf8mb4_unicode_ci =
                       CONVERT(%s USING utf8mb4) COLLATE utf8mb4_unicode_ci
                )
            LEFT JOIN item_stock ist
                ON CONVERT(ist.item_name USING utf8mb4) COLLATE utf8mb4_unicode_ci =
                   CONVERT(up.item_name USING utf8mb4) COLLATE utf8mb4_unicode_ci
                AND ist.school_id = up.school_id
            WHERE up.school_id = %s
              AND (
                    CONVERT(up.class_group USING utf8mb4) COLLATE utf8mb4_unicode_ci =
                    CONVERT(%s USING utf8mb4) COLLATE utf8mb4_unicode_ci
                    OR (
                        cgs.id IS NOT NULL
                        AND (
                            CONVERT(up.class_group USING utf8mb4) COLLATE utf8mb4_unicode_ci =
                            CONVERT(cgs.name USING utf8mb4) COLLATE utf8mb4_unicode_ci
                            OR CONVERT(up.class_group USING utf8mb4) COLLATE utf8mb4_unicode_ci =
                               CONVERT(cgs.code USING utf8mb4) COLLATE utf8mb4_unicode_ci
                        )
                    )
              )
            ORDER BY up.item_name,
                     CASE WHEN CONVERT(up.class_group USING utf8mb4) COLLATE utf8mb4_unicode_ci =
                                    CONVERT(cgs.name USING utf8mb4) COLLATE utf8mb4_unicode_ci
                          THEN 0 ELSE 1 END,
                     up.class_group
        """, (class_group, class_group, self.school_id, class_group))

        # If a legacy database has both code-keyed and name-keyed rows for an
        # item, prefer the configured name row and display one issuable item.
        items_by_name = {}
        for item in self.cursor.fetchall():
            items_by_name.setdefault(item['item_name'], item)
        return list(items_by_name.values())

    @audit_log('add_uniform_item')
    def add_uniform_item(self, item_name: str, class_groups: List[str]):
        # Logic from app.py
        for group in class_groups:
            self.cursor.execute("INSERT INTO uniform_prices (item_name, class_group, price, school_id) VALUES (%s, %s, 0, %s)", (item_name, group, self.school_id))

        # Initialize stock
        self.cursor.execute("SELECT item_id FROM item_stock WHERE item_name = %s AND school_id = %s", (item_name, self.school_id))
        if not self.cursor.fetchone():
            self.cursor.execute("INSERT INTO item_stock (item_name, current_stock, reorder_level, school_id) VALUES (%s, 0, 10, %s)", (item_name, self.school_id))

        self.connection.commit()

    @audit_log('delete_uniform_item')
    def delete_uniform_item(self, item_name: str):
        normalized_item_name = (item_name or '').strip()
        if not normalized_item_name:
            raise ValueError("Item name is required.")
        self.cursor.execute(
            "SELECT item_name FROM uniform_prices WHERE item_name = %s AND school_id = %s LIMIT 1",
            (normalized_item_name, self.school_id),
        )
        if not self.cursor.fetchone():
            raise ValueError("Item not found for the active school.")
        self.cursor.execute("DELETE FROM uniform_prices WHERE item_name = %s AND school_id = %s", (normalized_item_name, self.school_id))
        self.cursor.execute("DELETE FROM item_stock WHERE item_name = %s AND school_id = %s", (normalized_item_name, self.school_id))
        self.connection.commit()

    def get_all_prices(self):
        self.cursor.execute("""
            SELECT item_name, class_group, price 
            FROM uniform_prices 
            WHERE school_id = %s 
            ORDER BY item_name, class_group
        """, (self.school_id,))
        return self.cursor.fetchall()

    @audit_log('update_uniform_price')
    def update_price(self, item_name, class_group, price):
        self.cursor.execute("""
            UPDATE uniform_prices 
            SET price = %s 
            WHERE item_name = %s AND class_group = %s AND school_id = %s
        """, (price, item_name, class_group, self.school_id))
        self.connection.commit()

    @audit_log('add_uniform_price')
    def add_uniform_price(self, item_name: str, class_group: str, price):
        """Add a missing class-group price to an existing school uniform item."""
        item_name = (item_name or '').strip()
        class_group = (class_group or '').strip()
        if not item_name or not class_group:
            raise ValueError("Uniform item and class group are required.")

        self.cursor.execute(
            """
            SELECT item_name
            FROM uniform_prices
            WHERE CONVERT(item_name USING utf8mb4) COLLATE utf8mb4_unicode_ci =
                  CONVERT(%s USING utf8mb4) COLLATE utf8mb4_unicode_ci
              AND school_id = %s
            ORDER BY item_name
            LIMIT 1
            """,
            (item_name, self.school_id),
        )
        item = self.cursor.fetchone()
        if not item:
            raise ValueError("Uniform item not found for the active school.")
        item_name = item['item_name']

        self.cursor.execute(
            """
            SELECT code, name
            FROM class_group_settings
            WHERE school_id = %s
              AND (
                    CONVERT(name USING utf8mb4) COLLATE utf8mb4_unicode_ci =
                    CONVERT(%s USING utf8mb4) COLLATE utf8mb4_unicode_ci
                 OR CONVERT(code USING utf8mb4) COLLATE utf8mb4_unicode_ci =
                    CONVERT(%s USING utf8mb4) COLLATE utf8mb4_unicode_ci
              )
            LIMIT 1
            """,
            (self.school_id, class_group, class_group),
        )
        group = self.cursor.fetchone()
        if not group:
            raise ValueError("Class group not found for the active school.")
        class_group = group.get('name') or group['code']

        self.cursor.execute(
            """
            SELECT 1
            FROM uniform_prices
            WHERE CONVERT(item_name USING utf8mb4) COLLATE utf8mb4_unicode_ci =
                  CONVERT(%s USING utf8mb4) COLLATE utf8mb4_unicode_ci
              AND CONVERT(class_group USING utf8mb4) COLLATE utf8mb4_unicode_ci =
                  CONVERT(%s USING utf8mb4) COLLATE utf8mb4_unicode_ci
              AND school_id = %s
            LIMIT 1
            """,
            (item_name, class_group, self.school_id),
        )
        if self.cursor.fetchone():
            raise ValueError("A price is already configured for this item and class group. Reload the page to edit it.")

        try:
            self.cursor.execute(
                """
                INSERT INTO uniform_prices (item_name, class_group, price, school_id)
                VALUES (%s, %s, %s, %s)
                """,
                (item_name, class_group, price, self.school_id),
            )
        except pymysql.err.IntegrityError as exc:
            self.connection.rollback()
            raise ValueError(
                "This item and class-group combination cannot be added because it is already reserved in the uniform catalog."
            ) from exc
        self.connection.commit()

    def get_stock_levels(self) -> List[Dict]:
        self.cursor.execute("""
            SELECT up.item_name,
                GROUP_CONCAT(DISTINCT up.class_group ORDER BY up.class_group) as class_groups,
                ist.item_id,
                COALESCE(ist.current_stock, 0) as current_stock,
                COALESCE(ist.reorder_level, 10) as reorder_level,
                ist.last_restock_date
            FROM uniform_prices up
            LEFT JOIN item_stock ist ON up.item_name = ist.item_name AND up.school_id = ist.school_id
            WHERE up.school_id = %s
            GROUP BY up.item_name, ist.item_id, ist.current_stock, ist.reorder_level, ist.last_restock_date
            ORDER BY up.item_name
        """, (self.school_id,))
        return self.cursor.fetchall()

    @audit_log('adjust_stock')
    def adjust_stock(self, item_name: str, quantity: int, type: str, user_id: int, notes: str = "", reference: str = "", commit: bool = True):
        # Get current stock
        self.cursor.execute("SELECT current_stock, item_id FROM item_stock WHERE item_name = %s AND school_id = %s", (item_name, self.school_id))
        current = self.cursor.fetchone()

        if not current:
            self.cursor.execute("INSERT INTO item_stock (item_name, current_stock, reorder_level, updated_at, school_id) VALUES (%s, 0, 10, NOW(), %s)", (item_name, self.school_id))
            if commit:
                self.connection.commit()
            self.cursor.execute("SELECT current_stock, item_id FROM item_stock WHERE item_name = %s AND school_id = %s", (item_name, self.school_id))
            current = self.cursor.fetchone()

        prev_stock = current['current_stock']
        item_id = current['item_id']

        if type == 'PURCHASE':
            new_stock = prev_stock + quantity
        elif type == 'ADJUSTMENT':
            new_stock = quantity
        else: # ISSUANCE
            new_stock = prev_stock - quantity

        self.cursor.execute("UPDATE item_stock SET current_stock = %s, updated_at = NOW() WHERE item_id = %s AND school_id = %s", (new_stock, item_id, self.school_id))

        self.cursor.execute("""
            INSERT INTO stock_movements (item_id, movement_type, quantity, previous_stock, new_stock, reference_no, notes, user_id, school_id)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
        """, (item_id, type, quantity, prev_stock, new_stock, reference, notes, user_id, self.school_id))

        if commit:
            self.connection.commit()

    def get_stock_movements(self, start_date: Optional[str] = None, end_date: Optional[str] = None) -> List[Dict]:
        query = """
            SELECT sm.movement_date, is.item_name, sm.movement_type, sm.quantity, sm.previous_stock, sm.new_stock, sm.reference_no, sm.student_admno, sm.notes, u.username
            FROM stock_movements sm
            JOIN item_stock is ON sm.item_id = is.item_id AND sm.school_id = is.school_id
            LEFT JOIN users u ON sm.user_id = u.userNo AND u.school_id = sm.school_id
            WHERE sm.school_id = %s
        """
        params = [self.school_id]
        if start_date: query += " AND sm.movement_date >= %s"; params.append(start_date)
        if end_date: query += " AND sm.movement_date <= %s"; params.append(end_date)
        query += " ORDER BY sm.movement_date DESC"
        self.cursor.execute(query, params)
        return self.cursor.fetchall()

    def get_stock_ledger(self, item_name: str, start_date: Optional[str] = None, end_date: Optional[str] = None) -> List[Dict]:
        query = """
            SELECT sm.*, u.username
            FROM stock_movements sm
            JOIN item_stock ist ON sm.item_id = ist.item_id AND sm.school_id = ist.school_id
            LEFT JOIN users u ON sm.user_id = u.userNo AND u.school_id = sm.school_id
            WHERE ist.item_name = %s AND sm.school_id = %s
        """
        params = [item_name, self.school_id]
        if start_date: query += " AND sm.movement_date >= %s"; params.append(start_date)
        if end_date: query += " AND sm.movement_date <= %s"; params.append(end_date)
        query += " ORDER BY sm.movement_date ASC, sm.movement_id ASC"
        self.cursor.execute(query, params)
        return self.cursor.fetchall()

    def get_current_term(self, for_update: bool = False):
        query = """
            SELECT id, term_number, year
            FROM uniform_term_dates
            WHERE CURDATE() BETWEEN start_date AND end_date AND school_id = %s
            ORDER BY start_date DESC, id DESC
            LIMIT 1
        """
        if for_update:
            query += " FOR UPDATE"
        self.cursor.execute(query, (self.school_id,))
        return self.cursor.fetchone()

    def get_all_term_dates(self):
        self.cursor.execute("SELECT id, term_number, year, start_date, end_date FROM uniform_term_dates WHERE school_id = %s ORDER BY start_date DESC", (self.school_id,))
        return self.cursor.fetchall()

    def add_term_date(self, term_number, year, start_date, end_date):
        self.cursor.execute("""
            INSERT INTO uniform_term_dates (term_number, year, start_date, end_date, school_id)
            VALUES (%s, %s, %s, %s, %s)
        """, (term_number, year, start_date, end_date, self.school_id))
        self.connection.commit()

    def delete_term_date(self, term_id):
        self.cursor.execute("DELETE FROM uniform_term_dates WHERE id = %s AND school_id = %s", (term_id, self.school_id))
        self.connection.commit()

    def get_student_by_admno(self, admno: str):
        self.cursor.execute("""
            SELECT si.AdmNo, si.FName, si.MName, si.SName,
                   COALESCE(
                       NULLIF(TRIM(c_current.display_name), ''),
                       NULLIF(TRIM(c_current.class_name), ''),
                       NULLIF(TRIM(c_legacy.display_name), ''),
                       NULLIF(TRIM(c_legacy.class_name), '')
                   ) AS display_name,
                   COALESCE(
                       cgs_current.name,
                       NULLIF(TRIM(c_current.class_group), ''),
                       cgs_legacy.name,
                       NULLIF(TRIM(c_legacy.class_group), '')
                   ) AS class_group
            FROM studentinfo si
            LEFT JOIN class_allocation modern_ca
                ON modern_ca.id = (
                    SELECT ca.id
                    FROM class_allocation ca
                    WHERE ca.student_id = si.AdmNo
                      AND ca.school_id = si.school_id
                      AND ca.is_current = TRUE
                    ORDER BY ca.allocation_date DESC, ca.id DESC
                    LIMIT 1
                )
            LEFT JOIN classes c_current
                ON modern_ca.class_id = c_current.classID
                AND modern_ca.school_id = c_current.school_id
            LEFT JOIN class_group_settings cgs_current
                ON CONVERT(c_current.class_group_code USING utf8mb4) COLLATE utf8mb4_unicode_ci =
                   CONVERT(cgs_current.code USING utf8mb4) COLLATE utf8mb4_unicode_ci
                AND cgs_current.school_id = si.school_id
            LEFT JOIN classallocation legacy_ca
                ON legacy_ca.allocationID = (
                    SELECT ca.allocationID
                    FROM classallocation ca
                    WHERE ca.AdmNo = si.AdmNo
                      AND ca.school_id = si.school_id
                    ORDER BY ca.AllcDate DESC, ca.allocationID DESC
                    LIMIT 1
                )
            LEFT JOIN classes c_legacy
                ON legacy_ca.classID = c_legacy.classID
                AND legacy_ca.school_id = si.school_id
            LEFT JOIN class_group_settings cgs_legacy
                ON CONVERT(c_legacy.class_group_code USING utf8mb4) COLLATE utf8mb4_unicode_ci =
                   CONVERT(cgs_legacy.code USING utf8mb4) COLLATE utf8mb4_unicode_ci
                AND cgs_legacy.school_id = si.school_id
            WHERE si.AdmNo = %s AND si.school_id = %s
        """, (admno, self.school_id))
        return self.cursor.fetchone()

    def _assert_student_belongs_to_school(self, admno: str) -> Dict:
        if not admno:
            raise ValueError("Student admission number is required.")
        student = self.get_student_by_admno(admno)
        if not student:
            raise ValueError("Student not found for the active school.")
        return student

    def _assert_item_belongs_to_school(
        self, item_name: str, item_id: Optional[int] = None,
    ) -> Dict:
        if item_id is not None:
            self.cursor.execute(
                """
                SELECT item_id, item_name, current_stock
                FROM item_stock
                WHERE item_id = %s AND school_id = %s
                FOR UPDATE
                """,
                (item_id, self.school_id),
            )
        else:
            # Keep compatibility with older in-app clients while new forms
            # submit the stable inventory ID. Preserve the exact DB value;
            # trimming it can make a displayed item fail the later lookup.
            self.cursor.execute(
                """
                SELECT item_id, item_name, current_stock
                FROM item_stock
                WHERE item_name = %s AND school_id = %s
                FOR UPDATE
                """,
                (item_name, self.school_id),
            )
        stock_record = self.cursor.fetchone()
        if not stock_record:
            raise ValueError(
                f"No inventory stock record exists for {item_name or 'the selected item'} in the active school. "
                "Stock may have changed since this form was opened; reload and verify this school's stock record before retrying."
            )
        return stock_record

    def _validate_issuance_items(self, items, class_group: str) -> List[Dict]:
        if not isinstance(items, list) or not items:
            raise ValueError("At least one issuance item is required.")
        if not class_group:
            raise ValueError("The student's class group is not configured for uniform pricing.")

        normalized_items = []
        stock_records = {}
        stock_records_by_name = {}
        for item in items:
            if not isinstance(item, dict):
                raise ValueError("Each issuance item must be an object.")

            submitted_name = item.get('item_name')
            item_name = str(submitted_name) if submitted_name is not None else ''

            raw_item_id = item.get('item_id')
            item_id = None
            if raw_item_id not in (None, ''):
                try:
                    item_id = int(raw_item_id)
                except (TypeError, ValueError, OverflowError):
                    raise ValueError("Each issuance item must include a valid inventory item ID.")
                if item_id <= 0:
                    raise ValueError("Each issuance item must include a valid inventory item ID.")
            if item_id is None and not item_name.strip():
                raise ValueError("Each issuance item must include an item name or inventory item ID.")

            try:
                submitted_quantity = Decimal(str(item.get('quantity', 0)))
            except (InvalidOperation, TypeError, ValueError):
                raise ValueError("Each issuance item must include a valid quantity.")

            if not submitted_quantity.is_finite() or submitted_quantity != submitted_quantity.to_integral_value():
                raise ValueError("Each issuance item must include a whole-number quantity.")
            try:
                quantity = int(submitted_quantity)
            except (OverflowError, ValueError):
                raise ValueError("Each issuance item must include a valid quantity.")
            if quantity <= 0:
                raise ValueError("Each issuance item must have a quantity greater than zero.")

            try:
                submitted_price = Decimal(str(item.get('price')))
                submitted_total = Decimal(str(item.get('total')))
            except (InvalidOperation, TypeError, ValueError):
                raise ValueError("Each issuance item must include valid price and total values.")

            if not submitted_price.is_finite() or not submitted_total.is_finite():
                raise ValueError("Each issuance item must include finite price and total values.")
            if submitted_price < 0 or submitted_total < 0:
                raise ValueError("Each issuance item must include non-negative price and total values.")
            try:
                submitted_price_cents = submitted_price.quantize(Decimal('0.01'))
                submitted_total_cents = submitted_total.quantize(
                    Decimal('0.01'), rounding=ROUND_HALF_UP,
                )
            except InvalidOperation:
                raise ValueError("Each issuance item must include valid price and total precision.")
            if submitted_price != submitted_price_cents:
                raise ValueError("Uniform prices must use no more than two decimal places.")

            if item_id is not None:
                if item_id not in stock_records:
                    stock_records[item_id] = self._assert_item_belongs_to_school(item_name, item_id)
                stock_record = stock_records[item_id]
            else:
                if item_name not in stock_records_by_name:
                    stock_record = self._assert_item_belongs_to_school(item_name)
                    stock_records_by_name[item_name] = stock_record
                    stock_records[stock_record['item_id']] = stock_record
                stock_record = stock_records_by_name[item_name]
            # Use the school-owned canonical item name for price lookup,
            # stock movement, and receipt records. The client name is display
            # data only when the stable inventory ID is present.
            canonical_item_name = stock_record.get('item_name') or item_name

            self.cursor.execute("""
                SELECT MIN(price) AS minimum_price, MAX(price) AS maximum_price,
                       COUNT(*) AS price_count
                FROM uniform_prices
                WHERE CONVERT(item_name USING utf8mb4) COLLATE utf8mb4_unicode_ci =
                      CONVERT(%s USING utf8mb4) COLLATE utf8mb4_unicode_ci
                  AND CONVERT(class_group USING utf8mb4) COLLATE utf8mb4_unicode_ci =
                      CONVERT(%s USING utf8mb4) COLLATE utf8mb4_unicode_ci
                  AND school_id = %s
            """, (canonical_item_name, class_group, self.school_id))
            configured_price = self.cursor.fetchone()
            if not configured_price or not configured_price.get('price_count'):
                raise ValueError(
                    f"No uniform price is configured for {canonical_item_name} for this student's class group."
                )
            if configured_price['minimum_price'] is None or configured_price['maximum_price'] is None:
                raise ValueError(
                    f"No valid uniform price is configured for {canonical_item_name} for this student's class group."
                )
            if configured_price['minimum_price'] != configured_price['maximum_price']:
                raise ValueError(
                    f"Different prices are configured for {canonical_item_name} in this class group. "
                    "Ask an administrator to correct the uniform price list."
                )

            try:
                price = Decimal(str(configured_price['minimum_price'])).quantize(Decimal('0.01'))
            except InvalidOperation:
                raise ValueError(
                    f"The configured price for {canonical_item_name} is invalid. "
                    "Ask an administrator to correct the uniform price list."
                )
            if submitted_price != price:
                raise ValueError(
                    f"The configured price for {canonical_item_name} has changed. "
                    "Reload the issuance form and try again."
                )

            try:
                total = (price * quantity).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
            except InvalidOperation:
                raise ValueError(f"The quantity for {canonical_item_name} is too large to issue.")
            if submitted_total_cents != total:
                raise ValueError(
                    f"The total for {canonical_item_name} does not match its quantity and configured price."
                )

            normalized_items.append(
                {
                    'item_id': stock_record.get('item_id'),
                    'item_name': canonical_item_name,
                    'quantity': quantity,
                    'price': price,
                    'total': total,
                }
            )

        requested_by_item = {}
        item_names_by_id = {}
        for item in normalized_items:
            requested_by_item[item['item_id']] = (
                requested_by_item.get(item['item_id'], 0) + item['quantity']
            )
            item_names_by_id[item['item_id']] = item['item_name']

        for item_id, requested_quantity in requested_by_item.items():
            stock_record = stock_records[item_id]
            item_name = (
                stock_record.get('item_name')
                or item_names_by_id.get(item_id)
                or 'selected item'
            )
            raw_stock = stock_record.get('current_stock')
            try:
                available_stock = Decimal(str(raw_stock if raw_stock is not None else 0))
            except (InvalidOperation, TypeError, ValueError):
                raise ValueError(
                    f"The recorded stock for {item_name} is invalid. "
                    "Ask an administrator to correct the stock record."
                )
            if not available_stock.is_finite() or available_stock != available_stock.to_integral_value():
                raise ValueError(
                    f"The recorded stock for {item_name} is invalid. "
                    "Ask an administrator to correct the stock record."
                )
            available_stock = int(available_stock)
            if available_stock < 0:
                raise ValueError(
                    f"The recorded stock for {item_name} is negative. "
                    "Correct the stock before issuing this item."
                )
            if requested_quantity > available_stock:
                raise ValueError(
                    f"Insufficient stock for {item_name}. Available: {available_stock}; "
                    f"requested: {requested_quantity}."
                )

        return normalized_items

    def _post_uniform_fee_debit(
        self, admno, term_info, year_id, issued_total, receipt_no, user_id,
    ):
        fees_service = FeesService(self.connection, school_id=self.school_id)
        return fees_service.post_uniform_issuance_charge(
            admno=admno,
            year_id=year_id,
            term_id=term_info['id'],
            academic_year=term_info['year'],
            term_number=term_info['term_number'],
            amount=issued_total,
            receipt_no=receipt_no,
            user_id=user_id,
            manage_transaction=False,
        )

    @audit_log('process_uniform_issuance')
    def process_issuance(self, admno, items, user_id, receipt_no, total_amount):
        try:
            self.connection.begin()
            student = self._assert_student_belongs_to_school(admno)
            normalized_items = self._validate_issuance_items(items, student.get('class_group'))
            term_info = self.get_current_term(for_update=True)
            if not term_info or not term_info.get('year') or not term_info.get('term_number'):
                raise ValueError('No active school term is configured for uniform issuance.')
            self.cursor.execute("""
                SELECT id FROM academic_years
                WHERE year = %s AND school_id = %s
                LIMIT 1 FOR UPDATE
            """, (term_info['year'], self.school_id))
            academic_year = self.cursor.fetchone()
            if not academic_year:
                raise ValueError('No academic year is configured for the active uniform term.')

            issued_total = sum(
                (item['total'] for item in normalized_items),
                start=Decimal('0.00'),
            ).quantize(Decimal('0.01'))

            # 1. Deduct stock and record movements
            for item in normalized_items:
                self.adjust_stock(
                    item['item_name'], 
                    item['quantity'], 
                    'ISSUANCE', 
                    user_id, 
                    f"Issued to {admno}", 
                    receipt_no,
                    commit=False,
                )

                # 2. Save to uniform_receipts
                self.cursor.execute("""
                    INSERT INTO uniform_receipts
                        (receipt_no, AdmNo, item_name, quantity, price, total, yr, term,
                         issued_by, school_id, issued_on)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, NOW())
                """, (
                    receipt_no, admno, item['item_name'], item['quantity'], item['price'],
                    item['total'], term_info['year'], term_info['term_number'], user_id, self.school_id,
                ))

            try:
                self._post_uniform_fee_debit(
                    admno, term_info, academic_year['id'], issued_total, receipt_no, user_id,
                )
            except FeesError as exc:
                raise ValueError(str(exc)) from exc
            
            self.connection.commit()
            return True
        except Exception as e:
            self.connection.rollback()
            raise e

    def get_receipt_details(self, receipt_no: str):
        self.cursor.execute("""
            SELECT ur.*, si.FName, si.SName, u.username as issuer_name
            FROM uniform_receipts ur
            JOIN studentinfo si ON ur.AdmNo = si.AdmNo AND ur.school_id = si.school_id
            LEFT JOIN users u ON ur.issued_by = u.userNo AND ur.school_id = u.school_id
            WHERE ur.receipt_no = %s AND ur.school_id = %s
        """, (receipt_no, self.school_id))
        return self.cursor.fetchall()

    def get_issued_summary(self, start_date=None, end_date=None):
        query = """
            SELECT item_name, SUM(quantity) as total_quantity, SUM(total) as total_amount, COUNT(DISTINCT receipt_no) as receipts
            FROM uniform_receipts
            WHERE school_id = %s
        """
        params = [self.school_id]
        if start_date:
            query += " AND DATE(issued_on) >= %s"
            params.append(start_date)
        if end_date:
            query += " AND DATE(issued_on) <= %s"
            params.append(end_date)
        query += " GROUP BY item_name ORDER BY total_amount DESC"
        self.cursor.execute(query, params)
        return self.cursor.fetchall()

    def get_items_totals(self, start_date=None, end_date=None):
        query = """
            SELECT item_name, SUM(quantity) as total_quantity
            FROM uniform_receipts
            WHERE school_id = %s
        """
        params = [self.school_id]
        if start_date:
            query += " AND DATE(issued_on) >= %s"
            params.append(start_date)
        if end_date:
            query += " AND DATE(issued_on) <= %s"
            params.append(end_date)
        query += " GROUP BY item_name"
        self.cursor.execute(query, params)
        return self.cursor.fetchall()

    def get_receipts_register(self, start_date=None, end_date=None):
        query = """
            SELECT ur.receipt_no, ur.AdmNo, si.FName, si.SName, ur.total, ur.issued_on, u.username as issued_by
            FROM uniform_receipts ur
            JOIN studentinfo si ON ur.AdmNo = si.AdmNo AND ur.school_id = si.school_id
            LEFT JOIN users u ON ur.issued_by = u.userNo AND ur.school_id = u.school_id
            WHERE ur.school_id = %s
        """
        params = [self.school_id]
        if start_date:
            query += " AND DATE(ur.issued_on) >= %s"
            params.append(start_date)
        if end_date:
            query += " AND DATE(ur.issued_on) <= %s"
            params.append(end_date)
        query += " ORDER BY ur.issued_on DESC"
        self.cursor.execute(query, params)
        return self.cursor.fetchall()


class InventoryTransactionService:
    """
    Centralized Enterprise Inventory Transaction Engine.
    All stock balance mutations across all modules MUST pass through this service.
    Direct updates to item_stock.current_stock are prohibited.
    """
    def __init__(self, connection: pymysql.Connection, school_id: Optional[int] = None):
        self.connection = connection
        self.cursor = connection.cursor(pymysql.cursors.DictCursor)
        self.school_id = school_id or require_current_school_id()

    def _get_or_create_item_master(self, item_name: str, classification_code: str = "CONSUMABLE") -> int:
        """Finds or initializes an item_master record for the given item_name."""
        self.cursor.execute(
            "SELECT id FROM item_master WHERE name = %s AND school_id = %s",
            (item_name, self.school_id)
        )
        row = self.cursor.fetchone()
        if row:
            return row['id']

        # Find classification_id
        self.cursor.execute(
            "SELECT id FROM item_classifications WHERE code = %s",
            (classification_code,)
        )
        class_row = self.cursor.fetchone()
        class_id = class_row['id'] if class_row else 1

        self.cursor.execute(
            """INSERT INTO item_master (school_id, classification_id, name, created_at)
               VALUES (%s, %s, %s, NOW())""",
            (self.school_id, class_id, item_name)
        )
        return self.cursor.lastrowid

    def _get_or_create_stock_record(self, item_name: str, location_id: Optional[int] = None, business_unit_id: Optional[int] = None) -> Dict:
        """Finds or initializes item_stock balance for the given item name and location."""
        item_master_id = self._get_or_create_item_master(item_name)

        query = "SELECT * FROM item_stock WHERE item_name = %s AND school_id = %s"
        params = [item_name, self.school_id]

        if location_id is not None:
            query += " AND location_id = %s"
            params.append(location_id)
        else:
            query += " AND location_id IS NULL"

        self.cursor.execute(query, tuple(params))
        record = self.cursor.fetchone()

        if not record:
            self.cursor.execute(
                """INSERT INTO item_stock (item_name, item_master_id, current_stock, reorder_level, location_id, business_unit_id, school_id, updated_at)
                   VALUES (%s, %s, 0, 10, %s, %s, %s, NOW())""",
                (item_name, item_master_id, location_id, business_unit_id, self.school_id)
            )
            self.cursor.execute(query, tuple(params))
            record = self.cursor.fetchone()

        return record

    @audit_log('receive_stock')
    def receive_stock(self, item_name: str, quantity: float, unit_cost: float, user_id: int, location_id: Optional[int] = None, business_unit_id: Optional[int] = None, ref_no: str = "", notes: str = "", autocommit: bool = True) -> Dict:
        """Increases stock balance for goods receipt / purchases."""
        record = self._get_or_create_stock_record(item_name, location_id, business_unit_id)
        prev_stock = float(record['current_stock'])
        new_stock = prev_stock + float(quantity)
        stock_id = record['item_id']
        item_master_id = record.get('item_master_id') or self._get_or_create_item_master(item_name)

        self.cursor.execute(
            "UPDATE item_stock SET current_stock = %s, unit_cost = %s, item_master_id = %s, updated_at = NOW() WHERE item_id = %s AND school_id = %s",
            (new_stock, unit_cost, item_master_id, stock_id, self.school_id)
        )

        self.cursor.execute(
            """INSERT INTO stock_movements (item_id, item_master_id, movement_type, quantity, previous_stock, new_stock, unit_cost, reference_no, notes, user_id, school_id, location_id, business_unit_id)
               VALUES (%s, %s, 'PURCHASE', %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
            (stock_id, item_master_id, quantity, prev_stock, new_stock, unit_cost, ref_no, notes, user_id, self.school_id, location_id, business_unit_id)
        )
        if autocommit:
            self.connection.commit()
        return {'item_id': stock_id, 'item_master_id': item_master_id, 'previous_stock': prev_stock, 'new_stock': new_stock}

    @audit_log('issue_stock')
    def issue_stock(self, item_name: str, quantity: float, user_id: int, location_id: Optional[int] = None, business_unit_id: Optional[int] = None, ref_no: str = "", notes: str = "", student_admno: Optional[str] = None, autocommit: bool = True) -> Dict:
        """Deducts stock balance for sales / uniform issuance."""
        record = self._get_or_create_stock_record(item_name, location_id, business_unit_id)
        prev_stock = float(record['current_stock'])
        new_stock = prev_stock - float(quantity)
        stock_id = record['item_id']
        item_master_id = record.get('item_master_id') or self._get_or_create_item_master(item_name)

        self.cursor.execute(
            "UPDATE item_stock SET current_stock = %s, item_master_id = %s, updated_at = NOW() WHERE item_id = %s AND school_id = %s",
            (new_stock, item_master_id, stock_id, self.school_id)
        )

        self.cursor.execute(
            """INSERT INTO stock_movements (item_id, item_master_id, movement_type, quantity, previous_stock, new_stock, reference_no, student_admno, notes, user_id, school_id, location_id, business_unit_id)
               VALUES (%s, %s, 'ISSUANCE', %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
            (stock_id, item_master_id, quantity, prev_stock, new_stock, ref_no, student_admno, notes, user_id, self.school_id, location_id, business_unit_id)
        )
        if autocommit:
            self.connection.commit()
        return {'item_id': stock_id, 'item_master_id': item_master_id, 'previous_stock': prev_stock, 'new_stock': new_stock}

    @audit_log('consume_stock')
    def consume_stock(self, item_name: str, quantity: float, user_id: int, dept_id: int, location_id: Optional[int] = None, business_unit_id: Optional[int] = None, ref_no: str = "", notes: str = "", autocommit: bool = True) -> Dict:
        """Deducts stock balance for internal department consumption (e.g. kitchen)."""
        return self.issue_stock(
            item_name=item_name,
            quantity=quantity,
            user_id=user_id,
            location_id=location_id,
            business_unit_id=business_unit_id,
            ref_no=ref_no,
            notes=f"Department Consumption (Dept ID: {dept_id}). {notes}",
            autocommit=autocommit
        )

    @audit_log('produce_stock')
    def produce_stock(self, batch_id: int, item_name: str, quantity: float, unit_cost: float, user_id: int, location_id: Optional[int] = None, business_unit_id: Optional[int] = None, ref_no: str = "", notes: str = "", autocommit: bool = True) -> Dict:
        """Increases stock balance for agricultural / manufacturing batch production yield."""
        record = self._get_or_create_stock_record(item_name, location_id, business_unit_id)
        prev_stock = float(record['current_stock'])
        new_stock = prev_stock + float(quantity)
        stock_id = record['item_id']
        item_master_id = record.get('item_master_id') or self._get_or_create_item_master(item_name)

        self.cursor.execute(
            "UPDATE item_stock SET current_stock = %s, unit_cost = %s, item_master_id = %s, updated_at = NOW() WHERE item_id = %s AND school_id = %s",
            (new_stock, unit_cost, item_master_id, stock_id, self.school_id)
        )

        self.cursor.execute(
            """INSERT INTO stock_movements (item_id, item_master_id, movement_type, quantity, previous_stock, new_stock, unit_cost, reference_no, notes, user_id, school_id, location_id, business_unit_id)
               VALUES (%s, %s, 'PRODUCTION', %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
            (stock_id, item_master_id, quantity, prev_stock, new_stock, unit_cost, ref_no or f"BATCH-{batch_id}", notes, user_id, self.school_id, location_id, business_unit_id)
        )
        if autocommit:
            self.connection.commit()
        return {'item_id': stock_id, 'item_master_id': item_master_id, 'previous_stock': prev_stock, 'new_stock': new_stock}

    @audit_log('transfer_stock')
    def transfer_stock(self, item_name: str, quantity: float, from_location_id: int, to_location_id: int, user_id: int, ref_no: str = "", notes: str = "", autocommit: bool = True) -> Dict:
        """Transfers stock balance between locations."""
        from_record = self._get_or_create_stock_record(item_name, from_location_id)
        to_record = self._get_or_create_stock_record(item_name, to_location_id)
        item_master_id = from_record.get('item_master_id') or self._get_or_create_item_master(item_name)

        # Deduct from source
        from_prev = float(from_record['current_stock'])
        from_new = from_prev - float(quantity)
        self.cursor.execute(
            "UPDATE item_stock SET current_stock = %s, item_master_id = %s, updated_at = NOW() WHERE item_id = %s AND school_id = %s",
            (from_new, item_master_id, from_record['item_id'], self.school_id)
        )
        self.cursor.execute(
            """INSERT INTO stock_movements (item_id, item_master_id, movement_type, quantity, previous_stock, new_stock, reference_no, notes, user_id, school_id, location_id)
               VALUES (%s, %s, 'TRANSFER', %s, %s, %s, %s, %s, %s, %s, %s)""",
            (from_record['item_id'], item_master_id, quantity, from_prev, from_new, ref_no, f"Transfer to location {to_location_id}. {notes}", user_id, self.school_id, from_location_id)
        )

        # Add to destination
        to_prev = float(to_record['current_stock'])
        to_new = to_prev + float(quantity)
        self.cursor.execute(
            "UPDATE item_stock SET current_stock = %s, item_master_id = %s, updated_at = NOW() WHERE item_id = %s AND school_id = %s",
            (to_new, item_master_id, to_record['item_id'], self.school_id)
        )
        self.cursor.execute(
            """INSERT INTO stock_movements (item_id, item_master_id, movement_type, quantity, previous_stock, new_stock, reference_no, notes, user_id, school_id, location_id)
               VALUES (%s, %s, 'TRANSFER', %s, %s, %s, %s, %s, %s, %s, %s)""",
            (to_record['item_id'], item_master_id, quantity, to_prev, to_new, ref_no, f"Transfer from location {from_location_id}. {notes}", user_id, self.school_id, to_location_id)
        )

        if autocommit:
            self.connection.commit()
        return {'from_new_stock': from_new, 'to_new_stock': to_new}

    @audit_log('adjust_stock')
    def adjust_stock(self, item_name: str, new_quantity: float, user_id: int, location_id: Optional[int] = None, business_unit_id: Optional[int] = None, reason: str = "", approved_by: Optional[int] = None, autocommit: bool = True) -> Dict:
        """Adjusts stock balance directly to new_quantity following administrative approval."""
        record = self._get_or_create_stock_record(item_name, location_id, business_unit_id)
        prev_stock = float(record['current_stock'])
        stock_id = record['item_id']
        item_master_id = record.get('item_master_id') or self._get_or_create_item_master(item_name)
        adj_qty = float(new_quantity) - prev_stock

        self.cursor.execute(
            "UPDATE item_stock SET current_stock = %s, item_master_id = %s, updated_at = NOW() WHERE item_id = %s AND school_id = %s",
            (new_quantity, item_master_id, stock_id, self.school_id)
        )

        self.cursor.execute(
            """INSERT INTO stock_movements (item_id, item_master_id, movement_type, quantity, previous_stock, new_stock, reference_no, notes, user_id, school_id, location_id, business_unit_id)
               VALUES (%s, %s, 'ADJUSTMENT', %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
            (stock_id, item_master_id, adj_qty, prev_stock, new_quantity, f"APP-{approved_by or user_id}", f"Stock adjustment. Reason: {reason}", user_id, self.school_id, location_id, business_unit_id)
        )
        if autocommit:
            self.connection.commit()
        return {'item_id': stock_id, 'item_master_id': item_master_id, 'previous_stock': prev_stock, 'new_stock': new_quantity}

    @audit_log('writeoff_stock')
    def writeoff_stock(self, item_name: str, quantity: float, user_id: int, loss_type_id: int, location_id: Optional[int] = None, business_unit_id: Optional[int] = None, reason: str = "", approved_by: Optional[int] = None, autocommit: bool = True) -> Dict:
        """Deducts stock balance for spoilage or damage write-offs following supervisor approval."""
        record = self._get_or_create_stock_record(item_name, location_id, business_unit_id)
        prev_stock = float(record['current_stock'])
        new_stock = prev_stock - float(quantity)
        stock_id = record['item_id']
        item_master_id = record.get('item_master_id') or self._get_or_create_item_master(item_name)

        self.cursor.execute(
            "UPDATE item_stock SET current_stock = %s, item_master_id = %s, updated_at = NOW() WHERE item_id = %s AND school_id = %s",
            (new_stock, item_master_id, stock_id, self.school_id)
        )

        self.cursor.execute(
            """INSERT INTO stock_movements (item_id, item_master_id, movement_type, quantity, previous_stock, new_stock, reference_no, notes, user_id, school_id, location_id, business_unit_id)
               VALUES (%s, %s, 'SPOILAGE', %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
            (stock_id, item_master_id, quantity, prev_stock, new_stock, f"WRITEOFF-LOSS-{loss_type_id}", f"Stock writeoff. Reason: {reason}", user_id, self.school_id, location_id, business_unit_id)
        )
        if autocommit:
            self.connection.commit()
        return {'item_id': stock_id, 'item_master_id': item_master_id, 'previous_stock': prev_stock, 'new_stock': new_stock}

    @audit_log('return_stock')
    def return_stock(self, item_name: str, quantity: float, user_id: int, location_id: Optional[int] = None, ref_no: str = "", notes: str = "", autocommit: bool = True) -> Dict:
        """Restores stock balance for student uniform returns / exchanges."""
        record = self._get_or_create_stock_record(item_name, location_id)
        prev_stock = float(record['current_stock'])
        new_stock = prev_stock + float(quantity)
        stock_id = record['item_id']
        item_master_id = record.get('item_master_id') or self._get_or_create_item_master(item_name)

        self.cursor.execute(
            "UPDATE item_stock SET current_stock = %s, item_master_id = %s, updated_at = NOW() WHERE item_id = %s AND school_id = %s",
            (new_stock, item_master_id, stock_id, self.school_id)
        )

        self.cursor.execute(
            """INSERT INTO stock_movements (item_id, item_master_id, movement_type, quantity, previous_stock, new_stock, reference_no, notes, user_id, school_id, location_id)
               VALUES (%s, %s, 'UNIFORM_RETURN', %s, %s, %s, %s, %s, %s, %s, %s)""",
            (stock_id, item_master_id, quantity, prev_stock, new_stock, ref_no, notes, user_id, self.school_id, location_id)
        )
        if autocommit:
            self.connection.commit()
        return {'item_id': stock_id, 'item_master_id': item_master_id, 'previous_stock': prev_stock, 'new_stock': new_stock}
