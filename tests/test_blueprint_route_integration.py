from datetime import datetime
from decimal import Decimal
import csv
import io
from pathlib import Path
import re
import uuid

import pytest
from openpyxl import Workbook

import blueprints.exams.routes as exams_routes
import blueprints.fees.routes as fees_routes
import blueprints.finance.routes as finance_routes
import blueprints.farm.routes as farm_routes
import blueprints.inventory.routes as inventory_routes
import blueprints.procurement.routes as procurement_routes
import blueprints.students.routes as students_routes
import blueprints.students.services as students_services
import core.tenancy as tenancy
import blueprints.transport.routes as transport_routes
import blueprints.classes.routes as classes_routes
from models import School


def test_student_routes_accept_alphanumeric_admission_numbers(app):
    adapter = app.url_map.bind('localhost')
    expected_endpoints = {
        ('/student/QA-123', 'GET'): 'students.student_profile',
        ('/student/QA-123/edit', 'GET'): 'students.edit_student',
        ('/student/QA-123/toggle_status', 'POST'): 'students.toggle_student_status',
        ('/student/QA-123/statement', 'GET'): 'students.student_fee_statement',
        ('/admin/fees/student/QA-123/statement', 'GET'): 'fees.student_statement',
        ('/admin/fees/student/QA-123/statement/pdf', 'GET'): 'fees.export_student_statement_pdf',
        ('/api/fees/student/QA-123/account-statement', 'GET'): 'fees.api_student_account_statement',
    }

    for (path, method), endpoint in expected_endpoints.items():
        matched_endpoint, values = adapter.match(path, method=method)
        assert matched_endpoint == endpoint
        assert values['admno'] == 'QA-123'


def test_student_module_templates_reference_registered_literal_endpoints(app):
    template_names = (
        'student_list.html', 'student_profile.html', 'admission_book.html',
        'parents_register.html', 'manage_prices.html', 'issue_form.html',
        'promote_students.html', 'student.html', 'edit_student.html',
        'bulk_admit.html', 'bulk_import_preview.html',
    )
    registered_endpoints = {rule.endpoint for rule in app.url_map.iter_rules()}
    missing = {}

    for template_name in template_names:
        template_path = Path(app.root_path) / 'templates' / template_name
        source = template_path.read_text(encoding='utf-8')
        endpoints = re.findall(r"url_for\(\s*['\"]([^'\"]+)['\"]", source)
        unresolved = sorted(set(endpoints) - registered_endpoints)
        if unresolved:
            missing[template_name] = unresolved

    assert missing == {}


def test_student_edit_discard_link_returns_to_profile(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(students_routes, "get_db_connection", lambda: DummyConnection())

    class EditStudentServiceStub(StudentServiceStub):
        def get_classes(self):
            return [{"classID": 17, "display_name": "Grade 7 A"}]

    monkeypatch.setattr(students_routes, "StudentService", EditStudentServiceStub)

    response = client.get("/student/QA-123/edit")

    assert response.status_code == 200
    assert b'href="/student/QA-123"' in response.data


class DummyConnection:
    def close(self):
        return None


class FakeCursor:
    def __init__(self, rows=None):
        self.rows = rows or []
        self.executed_sql = None
        self.executed_params = None

    def execute(self, statement, params):
        self.executed_sql = statement
        self.executed_params = params

    def fetchall(self):
        return self.rows


class FakeConnection:
    def __init__(self, rows=None):
        self._rows = rows or []
        self.cursor_obj = FakeCursor(self._rows)

    def cursor(self):
        return self.cursor_obj


class FinanceServiceStub:
    last_instance = None
    create_voucher_error = None
    verify_voucher_error = None
    authorize_voucher_error = None

    def __init__(self, _connection):
        self.school_id = 7
        self.calls = []
        FinanceServiceStub.last_instance = self

    def create_voucher(self, payee, amount, mode, account_id, cheque_no, description, user_id, supplier_id=None, po_id=None, source_account_id=None, vat=Decimal("0"), wht=Decimal("0")):
        self.calls.append(("create_voucher", payee, amount, mode, account_id, cheque_no, description, user_id, supplier_id, po_id, source_account_id, vat, wht))
        if self.create_voucher_error is not None:
            raise self.create_voucher_error
        return 1

    def upsert_budget(self, account_id, annual_amount, fiscal_year, created_by):
        self.calls.append(("upsert_budget", account_id, annual_amount, fiscal_year, created_by))

    def get_budgets(self):
        self.calls.append(("get_budgets",))
        return [{"account_name": "Utilities", "account_code": "5000", "fiscal_year": 2026, "annual_amount": Decimal("120000.00")}]

    def get_accounts(self):
        self.calls.append(("get_accounts",))
        return [{"id": 1, "account_name": "Utilities", "account_code": "5000"}]

    def get_payment_mode_receiving_accounts(self):
        self.calls.append(("get_payment_mode_receiving_accounts",))
        return [{"payment_mode": "CASH", "account_id": 1, "account_code": "1000", "account_name": "Cash on Hand", "is_active": True}]

    def get_fee_settlement_reconciliation(self, start_date=None, end_date=None):
        self.calls.append(("get_fee_settlement_reconciliation", start_date, end_date))
        return [{"payment_mode": "MPESA", "receipt_total": Decimal("1500.00"), "unreconciled_amount": Decimal("0.00")}]

    def get_payment_mode_receiving_account_labels(self):
        self.calls.append(("get_payment_mode_receiving_account_labels",))
        return {"CASH": "1000 - Cash on Hand"}

    def configure_payment_mode_receiving_account(self, payment_mode, account_id, configured_by, is_active=True,
                                                 settlement_account_id=None, clearing_account_id=None,
                                                 default_gl_account_id=None):
        self.calls.append(("configure_payment_mode_receiving_account", payment_mode, account_id, configured_by,
                           is_active, settlement_account_id, clearing_account_id, default_gl_account_id))

    def get_open_cashier_session(self, cashier_user_id):
        self.calls.append(("get_open_cashier_session", cashier_user_id))
        return None

    def get_cashier_sessions(self):
        self.calls.append(("get_cashier_sessions",))
        return []

    def get_cashier_session_variance_threshold(self):
        self.calls.append(("get_cashier_session_variance_threshold",))
        return Decimal("0.00")

    def get_cashier_session_register(self, start_date, end_date, status, cashier_user_id=None):
        self.calls.append(("get_cashier_session_register", start_date, end_date, status, cashier_user_id))
        return []

    def open_cashier_session(self, cashier_user_id, opened_by, opening_float=Decimal("0.00")):
        self.calls.append(("open_cashier_session", cashier_user_id, opened_by, opening_float))
        return 1

    def close_cashier_session(self, session_id, cashier_user_id, actual_cash, closed_by, notes='', variance_reason=''):
        self.calls.append(("close_cashier_session", session_id, cashier_user_id, actual_cash, closed_by, notes, variance_reason))
        return {"expected_cash": Decimal("0.00"), "actual_cash": actual_cash, "variance": actual_cash, "status": "CLOSED"}

    def approve_cashier_session_variance(self, session_id, approved_by):
        self.calls.append(("approve_cashier_session_variance", session_id, approved_by))

    def configure_cashier_session_variance_threshold(self, threshold, updated_by):
        self.calls.append(("configure_cashier_session_variance_threshold", threshold, updated_by))

    def reopen_cashier_session(self, session_id, reopened_by, reason):
        self.calls.append(("reopen_cashier_session", session_id, reopened_by, reason))

    def get_pending_purchase_orders(self):
        self.calls.append(("get_pending_purchase_orders",))
        return [{"id": 5, "po_number": "PO-001"}]

    def get_vouchers(self):
        self.calls.append(("get_vouchers",))
        return [{"id": 17, "voucher_no": "PV-2604-ABCD"}]

    def verify_voucher(self, voucher_id, user_id):
        self.calls.append(("verify_voucher", voucher_id, user_id))
        if self.verify_voucher_error is not None:
            raise self.verify_voucher_error

    def authorize_voucher(self, voucher_id, user_id, source_account_id):
        self.calls.append(("authorize_voucher", voucher_id, user_id, source_account_id))
        if self.authorize_voucher_error is not None:
            raise self.authorize_voucher_error


class FeesServiceStub:
    last_instance = None
    import_mpesa_error = None
    assign_waiver_error = None
    record_payment_error = None
    duplicate_payment = None
    allocation_templates = []
    sponsor_rows = []
    sponsor_student_rows = []

    def __init__(self, _connection):
        self.school_id = 7
        self.calls = []
        FeesServiceStub.last_instance = self

    def get_payment_mode_receiving_account_labels(self):
        self.calls.append(("get_payment_mode_receiving_account_labels",))
        return {"CASH": "1000 - Cash on Hand"}

    def get_receipt_details(self, payment_id):
        self.calls.append(("get_receipt_details", payment_id))
        return {"id": payment_id, "receipt_no": "RCP-2026-00077", "payment_mode": "CASH", "amount": Decimal("1500.00"), "FName": "Test", "SName": "Student"}

    def get_receipt_lifecycle(self, payment_id):
        self.calls.append(("get_receipt_lifecycle", payment_id))
        return [{"event_type": "CANCELLED", "status_after": "CANCELLED", "reason": "Wrong student", "actor_user_id": 10, "correlation_id": "correlation", "occurred_at": "2026-07-31"}]

    def get_receipt_lifecycle_register(self, start_date=None, end_date=None, event_type=None, academic_year_id=None, term_id=None):
        self.calls.append(("get_receipt_lifecycle_register", start_date, end_date, event_type, academic_year_id, term_id))
        return []

    def get_reallocation_register(self, start_date=None, end_date=None, academic_year_id=None, term_id=None):
        self.calls.append(("get_reallocation_register", start_date, end_date, academic_year_id, term_id))
        return []

    def get_collection_cashiers(self):
        return [{"userNo": 24, "username": "Cashier One"}]

    def get_collection_categories(self):
        return ["Boarding", "Day"]

    def get_collection_voteheads(self):
        return [{"id": 4, "name": "Tuition"}]

    def get_distinct_stream_codes(self):
        self.calls.append(("get_distinct_stream_codes",))
        return ["A"]

    def get_sponsors(self, active_only=True):
        self.calls.append(("get_sponsors", active_only))
        if active_only:
            return [row for row in self.sponsor_rows if row.get('is_active')]
        return list(self.sponsor_rows)

    def get_sponsor_student_directory(self, sponsor_id=None, class_id=None, stream=None,
                                      search=None, unassigned_only=False, limit=500):
        self.calls.append((
            "get_sponsor_student_directory", sponsor_id, class_id, stream,
            search, unassigned_only, limit,
        ))
        return list(self.sponsor_student_rows)

    def assign_students_sponsor(self, admnos, sponsor_id):
        self.calls.append(("assign_students_sponsor", admnos, sponsor_id))
        return {"updated": list(admnos), "unchanged": [], "skipped": []}

    def get_sponsor_invoices(self, sponsor_id=None, year_id=None, term_id=None):
        self.calls.append(("get_sponsor_invoices", sponsor_id, year_id, term_id))
        return []

    def get_fee_balances_report(self, academic_year_id=None, class_id=None, stream=None, sponsor_id=None):
        self.calls.append(("get_fee_balances_report", academic_year_id, class_id, stream, sponsor_id))
        return []

    def get_terms_for_academic_year(self, academic_year_id):
        self.calls.append(("get_terms_for_academic_year", academic_year_id))
        return [{"id": 3, "term_number": 1}]

    def get_collection_summary(self, start_date, end_date, payment_mode=None, class_id=None, stream=None, cashier_user_id=None, category=None, votehead_id=None, payment_status=None):
        call = ("get_collection_summary", start_date, end_date, payment_mode)
        filters = (class_id, stream) if class_id or stream else ()
        self.calls.append(call + filters + ((cashier_user_id,) if cashier_user_id else ()) + ((category,) if category else ()) + ((votehead_id,) if votehead_id else ()) + ((payment_status,) if payment_status else ()))
        return []

    def get_collection_status_summary(self, start_date, end_date, payment_mode=None, class_id=None, stream=None, cashier_user_id=None, category=None, votehead_id=None, payment_status=None):
        call = ("get_collection_status_summary", start_date, end_date, payment_mode)
        filters = (class_id, stream) if class_id or stream else ()
        self.calls.append(call + filters + ((cashier_user_id,) if cashier_user_id else ()) + ((category,) if category else ()) + ((votehead_id,) if votehead_id else ()) + ((payment_status,) if payment_status else ()))
        return []

    def get_collection_category_summary(self, start_date, end_date, payment_mode=None, class_id=None, stream=None, cashier_user_id=None, category=None, votehead_id=None, payment_status=None):
        call = ("get_collection_category_summary", start_date, end_date, payment_mode)
        filters = (class_id, stream) if class_id or stream else ()
        self.calls.append(call + filters + ((cashier_user_id,) if cashier_user_id else ()) + ((category,) if category else ()) + ((votehead_id,) if votehead_id else ()) + ((payment_status,) if payment_status else ()))
        return []

    def get_collection_class_summary(self, start_date, end_date, payment_mode=None, class_id=None, stream=None, cashier_user_id=None, category=None, votehead_id=None, payment_status=None):
        call = ("get_collection_class_summary", start_date, end_date, payment_mode)
        filters = (class_id, stream) if class_id or stream else ()
        self.calls.append(call + filters + ((cashier_user_id,) if cashier_user_id else ()) + ((category,) if category else ()) + ((votehead_id,) if votehead_id else ()) + ((payment_status,) if payment_status else ()))
        return []

    def get_collection_votehead_summary(self, start_date, end_date, payment_mode=None, class_id=None, stream=None, cashier_user_id=None, category=None, votehead_id=None, payment_status=None):
        call = ("get_collection_votehead_summary", start_date, end_date, payment_mode)
        filters = (class_id, stream) if class_id or stream else ()
        self.calls.append(call + filters + ((cashier_user_id,) if cashier_user_id else ()) + ((category,) if category else ()) + ((votehead_id,) if votehead_id else ()) + ((payment_status,) if payment_status else ()))
        return []

    def get_fee_revenue_analysis(self, start_date, end_date, academic_year_id=None, term_id=None):
        self.calls.append(("get_fee_revenue_analysis", start_date, end_date, academic_year_id, term_id))
        return []

    def get_fee_ledger_summary(self, start_date, end_date, academic_year_id=None, term_id=None):
        self.calls.append(("get_fee_ledger_summary", start_date, end_date, academic_year_id, term_id))
        return []

    def get_arrears_aging_report(self):
        self.calls.append(("get_arrears_aging_report",))
        return []

    def get_receivables_class_summary(self):
        self.calls.append(("get_receivables_class_summary",))
        return []

    def get_waiver_register(self, start_date, end_date, status, academic_year_id=None, term_id=None):
        self.calls.append(("get_waiver_register", start_date, end_date, status, academic_year_id, term_id))
        return []

    def assign_waiver_to_student_group(self, student_group_id, category_id, year_id, term_id, user_id, votehead_ids):
        self.calls.append(("assign_waiver_to_student_group", student_group_id, category_id, year_id, term_id, user_id, votehead_ids))
        return {"assigned_count": 2, "waiver_ids": [11, 12]}

    def get_category_change_preflight(self, admno, year_id, term_id):
        self.calls.append(("get_category_change_preflight", admno, year_id, term_id))
        return {"eligible": True, "blockers": [], "invoice_references": []}

    def replace_category_invoice(self, **kwargs):
        self.calls.append(("replace_category_invoice", kwargs))
        return {"replacement_reference": "INV-REP-test"}

    def get_invoice_replacement_register(self, start_date=None, end_date=None, academic_year_id=None, term_id=None):
        self.calls.append(("get_invoice_replacement_register", start_date, end_date, academic_year_id, term_id))
        return []

    def record_receipt_print(self, payment_id, user_id):
        self.calls.append(("record_receipt_print", payment_id, user_id))
        return "PRINTED"

    def repost_cancelled_receipt(self, payment_id, new_reference, posting_date, user_id):
        self.calls.append(("repost_cancelled_receipt", payment_id, new_reference, posting_date, user_id))
        return {"payment_id": 88, "receipt_no": "RCP-2026-00088"}

    def archive_receipt(self, payment_id, reason, user_id):
        self.calls.append(("archive_receipt", payment_id, reason, user_id))

    def import_mpesa_statement(self, transactions):
        self.calls.append(("import_mpesa_statement", transactions))
        if self.import_mpesa_error is not None:
            raise self.import_mpesa_error
        return {"imported": len(transactions), "duplicates": 0}

    def assign_waiver_to_student(self, admno, category_id, year_id, term_id, user_id, votehead_ids=None):
        call = ("assign_waiver_to_student", admno, category_id, year_id, term_id, user_id)
        if votehead_ids is not None:
            call += (votehead_ids,)
        self.calls.append(call)

    def revoke_waiver(self, waiver_id, reason, user_id):
        self.calls.append(("revoke_waiver", waiver_id, reason, user_id))
        if self.assign_waiver_error is not None:
            raise self.assign_waiver_error

    def record_payment(self, admno, amount, mode, reference, bank, date, year_id, term_id, user_id,
                       allocation_mode="AUTOMATIC", manual_allocations=None):
        self.calls.append(("record_payment", admno, amount, mode, reference, bank, date, year_id, term_id,
                           user_id, allocation_mode, manual_allocations))
        if self.record_payment_error is not None:
            raise self.record_payment_error
        return {
            "payment_id": 77,
            "receipt_no": "RCP-2026-00077",
            "balance": Decimal("250.00"),
            "allocations": [{"votehead_id": 4, "amount": 1000.0}],
        }

    def get_recent_terms(self):
        self.calls.append(("get_recent_terms",))
        return [{"id": 3, "term_number": 2}]

    def get_voteheads(self):
        self.calls.append(("get_voteheads",))
        return [{"id": 4, "name": "Tuition"}]

    def get_student_groups(self, active_only=True):
        self.calls.append(("get_student_groups", active_only))
        return [{"id": 3, "name": "Scholarship"}, {"id": 7, "name": "Boarding Support"}]

    def bulk_invoice_classes(self, class_ids, year_id, term_id, user_id, specific_votehead_id=None,
                             specific_amount=None, sponsor_id=None, category=None, stream_code=None):
        self.calls.append((
            "bulk_invoice_classes", class_ids, year_id, term_id, user_id,
            specific_votehead_id, specific_amount, sponsor_id, category, stream_code,
        ))
        return 2

    def invoice_student(self, admno, year_id, term_id, structure_id, user_id, custom_items=None):
        self.calls.append(("invoice_student", admno, year_id, term_id, structure_id, user_id, custom_items))
        return [91]

    def create_account_adjustment(self, admno, adjustment_type, votehead_id, amount, year_id, term_id, effective_date, reason, supporting_reference, user_id):
        self.calls.append(("create_account_adjustment", admno, adjustment_type, votehead_id, amount, year_id, term_id, effective_date, reason, supporting_reference, user_id))
        return 31

    def create_fee_refund(self, admno, votehead_id, amount, year_id, term_id, effective_date, refund_method, refund_reference, reason, user_id):
        self.calls.append(("create_fee_refund", admno, votehead_id, amount, year_id, term_id, effective_date, refund_method, refund_reference, reason, user_id))
        return 41

    def get_current_term_id(self):
        self.calls.append(("get_current_term_id",))
        return 3

    def get_student_balance(self, admno):
        self.calls.append(("get_student_balance", admno))
        return Decimal("850.00")

    def get_recent_payments(self, admno, limit=5):
        self.calls.append(("get_recent_payments", admno, limit))
        return [{"id": 77, "receipt_no": "RCP-2026-00077", "amount": Decimal("650.00")}]

    def get_outstanding_voteheads(self, admno):
        self.calls.append(("get_outstanding_voteheads", admno))
        return [{"votehead_id": 4, "votehead_name": "Tuition", "priority": 1, "outstanding": Decimal("850.00")}]

    def get_student_fee_structure(self, admno, term_id=None):
        self.calls.append(("get_student_fee_structure", admno, term_id))
        return [{"structure_id": 81, "votehead_id": 4, "votehead_name": "Tuition", "amount": Decimal("1500.00"), "priority": 1}]

    def get_student_term_summary(self, admno, term_id):
        self.calls.append(("get_student_term_summary", admno, term_id))
        return {
            "charges": Decimal("1500.00"),
            "debits": Decimal("0.00"),
            "payments": Decimal("650.00"),
            "credits": Decimal("0.00"),
            "net_due": Decimal("850.00"),
        }

    def get_student_term_invoices(self, admno, term_id):
        self.calls.append(("get_student_term_invoices", admno, term_id))
        return [{"reference_no": "INV-1001-2026-3", "issued_on": "2026-01-15", "amount": Decimal("1500.00"), "item_count": 1}]

    def get_student_statement_summary(self, admno, year_id=None):
        self.calls.append(("get_student_statement_summary", admno, year_id))
        return [{"academic_year": 2026, "term_number": 1, "closing_balance": Decimal("850.00")}]

    def get_student_finance_timeline(self, admno, limit=100):
        self.calls.append(("get_student_finance_timeline", admno, limit))
        return [{"event_title": "Payment received", "reference_no": "MPS-42"}]

    def find_duplicate_payment(self, mode, reference):
        self.calls.append(("find_duplicate_payment", mode, reference))
        return self.duplicate_payment

    def get_allocation_templates(self):
        self.calls.append(("get_allocation_templates",))
        return self.allocation_templates

    def create_allocation_template(self, name, allocations, user_id):
        self.calls.append(("create_allocation_template", name, allocations, user_id))
        return {"id": 9, "name": name, "items": allocations}

    def get_student_statement(self, admno, year_id=None):
        self.calls.append(("get_student_statement", admno, year_id))
        return [{"admno": admno, "year_id": year_id, "balance": Decimal("0.00")}]

    def get_receipts_register(self, start_date, end_date, admno, mode, query_text=None, status=None, lifecycle_event=None, cashier_user_id=None, academic_year_id=None, term_id=None):
        self.calls.append(("get_receipts_register", start_date, end_date, admno, mode, query_text, status, lifecycle_event, cashier_user_id, academic_year_id, term_id))
        return [{"receipt_no": "RCP-1", "admno": admno, "mode": mode}]


class ProcurementServiceStub:
    last_instance = None
    create_requisition_error = None
    convert_requisition_error = None

    def __init__(self, _connection, school_id=None):
        self.school_id = school_id
        self.calls = []
        ProcurementServiceStub.last_instance = self

    def create_requisition(self, department_id, items, user_id, justification, category='General', academic_year_id=None):
        self.calls.append(("create_requisition", department_id, items, user_id, justification, category, academic_year_id))
        if self.create_requisition_error is not None:
            raise self.create_requisition_error

    def convert_requisition_to_po(self, req_id, supplier_id, user_id):
        self.calls.append(("convert_requisition_to_po", req_id, supplier_id, user_id))
        if self.convert_requisition_error is not None:
            raise self.convert_requisition_error
        return {"id": 88}

    def record_grn(self, po_id, user_id, items, delivery_note_ref, notes):
        self.calls.append(("record_grn", po_id, user_id, items, delivery_note_ref, notes))

    def register_asset(self, data, user_id):
        self.calls.append(("register_asset", data, user_id))

    def set_budget(self, department_id, year_id, category, allocated_amount):
        self.calls.append(("set_budget", department_id, year_id, category, allocated_amount))

    def record_po_payment(self, po_id, amount, payment_mode, reference_no, payment_date, user_id, source_account_id):
        self.calls.append(("record_po_payment", po_id, amount, payment_mode, reference_no, payment_date, user_id, source_account_id))

    def update_purchase_order(self, po_id, supplier_id, order_date, items, notes):
        self.calls.append(("update_purchase_order", po_id, supplier_id, order_date, items, notes))

    def get_suppliers(self, active_only=False):
        self.calls.append(("get_suppliers", active_only))
        return [{"supplierID": 4, "company": "Acme Supplies"}]

    def get_departments(self):
        self.calls.append(("get_departments",))
        return [{"departmentID": 2, "name": "Admin"}]

    def get_academic_years(self):
        self.calls.append(("get_academic_years",))
        return [{"id": 2026, "name": "2026"}]

    def get_current_academic_year_id(self):
        self.calls.append(("get_current_academic_year_id",))
        return 2026

    def get_budgets(self, year_id):
        self.calls.append(("get_budgets", year_id))
        return [{"department_name": "Admin", "allocated_amount": Decimal("50000.00")}]

    def get_stock_items(self):
        self.calls.append(("get_stock_items",))
        return [{"itemID": 1, "item_name": "Desk"}]

    def get_uniform_items_with_stock(self):
        self.calls.append(("get_uniform_items_with_stock",))
        return [{"item_name": "Blazer", "current_stock": 10}]

    def get_purchase_orders(self, status=None, po_number=None, supplier_id=None):
        self.calls.append(("get_purchase_orders", status, po_number, supplier_id))
        return [{"id": 12, "po_number": "PO-001", "supplier_id": supplier_id}]

    def get_purchase_order_status_counts(self):
        self.calls.append(("get_purchase_order_status_counts",))
        return {"pending": 1, "approved": 0}


class ExamServiceStub:
    last_instance = None
    save_mark_error = None
    locked = False

    def __init__(self, _connection):
        self.school_id = 7
        self.calls = []
        ExamServiceStub.last_instance = self

    def save_mark(self, exam_id, student_id, subject_id, mark, is_absent, remarks, ct_remarks="", p_remarks=""):
        self.calls.append((exam_id, student_id, subject_id, mark, is_absent, remarks, ct_remarks, p_remarks))
        if self.save_mark_error is not None:
            raise self.save_mark_error
        return True

    def get_mark_feedback(self, exam_id, student_id, subject_id, mark, is_absent=False):
        self.calls.append(("get_mark_feedback", exam_id, student_id, subject_id, mark, is_absent))
        return {
            "grade": "B", "remarks": "Good", "ct_remarks": "Consistent",
            "p_remarks": "Keep improving",
        }

    def get_exam_class_info(self, exam_id, class_id):
        self.calls.append(("get_exam_class_info", exam_id, class_id))
        return {"classID": class_id, "display_name": "Grade 7 A"}

    def get_exam_series(self, exam_id):
        self.calls.append(("get_exam_series", exam_id))
        return {
            "id": exam_id, "name": "Midterm", "workflow_status": "marks_open",
            "is_locked": False,
        }

    def get_exam_subject(self, exam_id, class_id, subject_id):
        self.calls.append(("get_exam_subject", exam_id, class_id, subject_id))
        return {"id": subject_id, "name": "Mathematics"}

    def get_exam_assessment_components(self, exam_id, class_id, subject_id):
        self.calls.append((
            "get_exam_assessment_components", exam_id, class_id, subject_id
        ))
        return [{
            "id": 21, "name": "CAT", "category": "formative",
            "maximum_mark": 20, "weight_percent": None,
        }]

    def get_exam_subjects_for_class(self, exam_id, class_id):
        self.calls.append(("get_exam_subjects_for_class", exam_id, class_id))
        return [{"id": 12, "name": "Mathematics", "code": "MTH"}]

    def get_exam_component_marks_for_class(
        self, exam_id, class_id, subject_id, student_ids, components=None
    ):
        self.calls.append((
            "get_exam_component_marks_for_class", exam_id, class_id,
            subject_id, student_ids, components,
        ))
        return {}

    def save_exam_component_marks_bulk(
        self, exam_id, class_id, subject_id, marks, actor_user_id
    ):
        self.calls.append((
            "save_exam_component_marks_bulk", exam_id, class_id,
            subject_id, marks, actor_user_id,
        ))
        return len(marks)

    def save_exam_workbook_component_marks(
        self, exam_id, class_id, marks, actor_user_id, source_sha256, row_count
    ):
        self.calls.append((
            "save_exam_workbook_component_marks", exam_id, class_id, marks,
            actor_user_id, source_sha256, row_count,
        ))
        return {"batch_id": 81, "mark_count": len(marks)}

    def get_exam_bundles(self):
        self.calls.append(("get_exam_bundles",))
        return []

    def get_exam_bundle_options(self):
        self.calls.append(("get_exam_bundle_options",))
        return []

    def save_exam_bundle(self, *args, **kwargs):
        self.calls.append(("save_exam_bundle", args, kwargs))
        return 71

    def get_marks_for_class_subject(
        self, exam_id, class_id, subject_id, **kwargs
    ):
        self.calls.append((
            "get_marks_for_class_subject", exam_id, class_id, subject_id, kwargs
        ))
        return [{
            "AdmNo": "1001", "FName": "Ada", "LName": "Lovelace",
            "mark": None, "is_absent": False,
        }]

    def count_exam_eligible_students(self, exam_id, class_id, subject_id, **kwargs):
        self.calls.append((
            "count_exam_eligible_students", exam_id, class_id, subject_id, kwargs
        ))
        return 1

    def get_exam_subjects_status(self, exam_id, class_id):
        self.calls.append(("get_exam_subjects_status", exam_id, class_id))
        return [{
            "id": 12, "name": "Mathematics", "is_complete": False,
            "student_count": 1, "entered_count": 0,
            "status_text": "0/1 entered", "uses_components": False,
        }]

    def override_exam_subject_remark(
        self, exam_id, student_id, subject_id, remarks, reason, actor_user_id
    ):
        self.calls.append((
            "override_exam_subject_remark", exam_id, student_id, subject_id,
            remarks, reason, actor_user_id,
        ))
        return True

    def get_exam_classes(self, exam_id):
        self.calls.append(("get_exam_classes", exam_id))
        return [{"classID": 14, "display_name": "Grade 7 A"}]

    def get_class_tabulation(self, exam_id, class_id):
        self.calls.append(("get_class_tabulation", exam_id, class_id))
        return {
            "class_info": {"classID": class_id, "display_name": "Grade 7 A"},
            "subjects": [], "subject_stats": [], "tabulation": [],
        }

    def save_marks_bulk(self, exam_id, marks):
        self.calls.append(("save_marks_bulk", exam_id, marks))
        return len(marks)

    def assign_scales_to_classes(self, assignments):
        self.calls.append(("assign_scales_to_classes", assignments))

    def get_exam_analytics_overview(self, exam_id):
        self.calls.append(("get_exam_analytics_overview", exam_id))
        return {
            "exam": self.get_exam_series(exam_id),
            "classes": [],
            "class_count": 0,
            "student_count": 0,
            "scored_student_count": 0,
            "mean_score": 0,
            "grade_distribution": {},
            "expected_mark_count": 0,
            "entered_mark_count": 0,
            "mark_coverage_percent": 0,
            "subject_stats": [],
            "stream_comparisons": [],
            "top_students": [],
        }

    def get_all_exams(self):
        self.calls.append(("get_all_exams",))
        return [{
            "id": 5, "name": "Midterm", "academic_year_name": 2026,
            "term": 2, "class_count": 1,
        }]

    def get_all_grading_scales(self):
        self.calls.append(("get_all_grading_scales",))
        return []

    def create_exam_series(self, name, academic_year_id, term, created_by, class_ids):
        self.calls.append(("create_exam_series", name, academic_year_id, term, created_by, class_ids))

    def update_exam_series(self, exam_id, name, class_ids):
        self.calls.append(("update_exam_series", exam_id, name, class_ids))

    def get_exam_series(self, exam_id):
        self.calls.append(("get_exam_series", exam_id))
        return {
            "id": exam_id,
            "name": "Midterm",
            "academic_year_id": 2026,
            "academic_year_name": 2026,
            "term": 2,
            "is_locked": self.locked,
            "classes": [{"classID": 14, "display_name": "Grade 7 A"}],
        }

    def save_grading_details(self, scale_id, grades):
        self.calls.append(("save_grading_details", scale_id, grades))

    def assign_scale_to_class(self, class_id, scale_id):
        self.calls.append(("assign_scale_to_class", class_id, scale_id))


class StudentServiceStub:
    last_instance = None

    def __init__(self, _connection, school_id=None):
        self.school_id = school_id or 7
        self.calls = []
        StudentServiceStub.last_instance = self

    def get_student_by_admno(self, admno):
        self.calls.append(("get_student_by_admno", admno))
        return {"AdmNo": admno, "FName": "Ada", "MName": "", "SName": "Lovelace", "Sex": "F", "category": "Day", "student_group_id": 3, "student_group_name": "Scholarship"}

    def search_students(self, query):
        self.calls.append(("search_students", query))
        return [{"AdmNo": 1001, "name": "Ada Lovelace", "class_name": "Grade 7 A"}]

    def get_student_class_info(self, admno):
        self.calls.append(("get_student_class_info", admno))
        return {"class_name": "Grade 7 A", "classID": 17, "class_group": "Grade 7-9", "stream": "A"}

    def clear_student_subject_enrollments(self, allocation_id):
        self.calls.append(("clear", allocation_id))


class ClassServiceStub:
    last_instance = None
    allocate_students_error = None
    replace_student_subjects_error = None
    allocate_subjects_error = None
    set_class_teacher_error = None
    allocate_teacher_error = None
    batch_enroll_error = None
    create_class_error = None
    promote_students_error = None
    stream_error = None
    academic_year_error = None

    def __init__(self, _connection, school_id=None):
        self.school_id = school_id
        self.calls = []
        ClassServiceStub.last_instance = self

    def enroll_student_in_subjects(self, allocation_id=None, subject_ids=None, class_allocation_id=None):
        allocation_id = class_allocation_id if class_allocation_id is not None else allocation_id
        self.calls.append(("enroll", allocation_id, subject_ids))

    def get_class_academic_year_id(self, class_id):
        self.calls.append(("get_class_academic_year_id", class_id))
        return 2026

    def get_active_classes(self):
        self.calls.append(("get_active_classes",))
        return [{
            "classID": 14, "display_name": "Grade 7 A",
            "stream_code": "A", "academic_year_id": 2026,
            "class_group_code": "Grade 7-9", "class_group": "Grade 7-9",
            "grading_scale_id": 3,
        }]

    def get_all_academic_years(self):
        self.calls.append(("get_all_academic_years",))
        return [{"id": 2026, "year": 2026, "is_current": True}]

    def allocate_subjects_to_class(self, class_id, subject_ids, compulsory=True):
        self.calls.append(("allocate_subjects_to_class", class_id, subject_ids, compulsory))
        if self.allocate_subjects_error is not None:
            raise self.allocate_subjects_error

    def set_class_teacher(self, class_id, teacher_id, ay_id):
        self.calls.append(("set_class_teacher", class_id, teacher_id, ay_id))
        if self.set_class_teacher_error is not None:
            raise self.set_class_teacher_error

    def allocate_teacher_to_class_subject(self, teacher_id, class_id, subject_id, ay_id):
        self.calls.append(("allocate_teacher_to_class_subject", teacher_id, class_id, subject_id, ay_id))
        if self.allocate_teacher_error is not None:
            raise self.allocate_teacher_error

    def enroll_all_students_in_class_subjects(self, class_id, subject_ids):
        self.calls.append(("enroll_all_students_in_class_subjects", class_id, subject_ids))
        if self.batch_enroll_error is not None:
            raise self.batch_enroll_error
        return len(subject_ids or [])

    def allocate_students_to_class(self, class_id, student_ids, academic_year_id=None, changed_by=None):
        self.calls.append(("allocate_students_to_class", class_id, student_ids, academic_year_id, changed_by))
        if self.allocate_students_error is not None:
            raise self.allocate_students_error
        return len(student_ids)

    def replace_student_subject_enrollments(self, allocation_id, subject_ids):
        self.calls.append(("replace_student_subject_enrollments", allocation_id, subject_ids))
        if self.replace_student_subjects_error is not None:
            raise self.replace_student_subjects_error

    def get_all_academic_years(self):
        self.calls.append(("get_all_academic_years",))
        if getattr(self, "get_all_academic_years_error", None) is not None:
            raise self.get_all_academic_years_error
        return [{"id": 2026, "is_current": True, "name": "2026"}]

    def create_academic_year(self, year, name, start_date, end_date, is_current=False):
        self.calls.append(("create_academic_year", year, name, start_date, end_date, is_current))
        if self.academic_year_error is not None:
            raise self.academic_year_error
        return 17

    def set_current_academic_year(self, academic_year_id):
        self.calls.append(("set_current_academic_year", academic_year_id))
        if self.academic_year_error is not None:
            raise self.academic_year_error

    def get_active_classes(self):
        self.calls.append(("get_active_classes",))
        return [{
            "classID": 14, "display_name": "Grade 7 A",
            "stream_code": "A", "academic_year_id": 2026,
            "class_group_code": "Grade 7-9", "class_group": "Grade 7-9",
            "grading_scale_id": 3,
        }]

    def get_class_groups(self):
        self.calls.append(("get_class_groups",))
        return {"Grade 7-9": {"name": "Grade 7-9"}}

    def get_allowed_streams(self, school_id=None):
        self.calls.append(("get_allowed_streams", school_id))
        return [{"code": "A", "name": "Stream A"}]

    def create_class(self, academic_year_id, class_group_code, stream_code, created_by, class_name):
        self.calls.append(("create_class", academic_year_id, class_group_code, stream_code, created_by, class_name))
        if self.create_class_error is not None:
            raise self.create_class_error

    def promote_students(self, old_class_id, new_class_id, promoted_by, notes='', student_ids=None, progression_type='PROMOTION'):
        self.calls.append(("promote_students", old_class_id, new_class_id, promoted_by, notes, student_ids, progression_type))
        if self.promote_students_error is not None:
            raise self.promote_students_error
        return {"message": "Promotion completed"}

    def add_stream(self, stream_code, stream_name):
        self.calls.append(("add_stream", stream_code, stream_name))
        if self.stream_error is not None:
            raise self.stream_error

    def toggle_stream(self, stream_id):
        self.calls.append(("toggle_stream", stream_id))
        if self.stream_error is not None:
            raise self.stream_error

    def delete_stream(self, stream_id):
        self.calls.append(("delete_stream", stream_id))
        if self.stream_error is not None:
            raise self.stream_error

    def get_all_streams(self):
        self.calls.append(("get_all_streams",))
        return [{"id": 1, "code": "A", "name": "Stream A"}]

    def get_classes_by_year(self, year_id):
        self.calls.append(("get_classes_by_year", year_id))
        return [{
            "classID": 14, "display_name": "Grade 7 A",
            "class_group_code": "Grade 7-9", "stream_code": "A",
            "current_student_count": 28,
        }]

    def get_current_students_in_class(self, class_id):
        self.calls.append(("get_current_students_in_class", class_id))
        return [{"student_id": "A-1001", "full_name": "Ada Lovelace"}]

    def get_active_teachers(self):
        self.calls.append(("get_active_teachers",))
        return [{"userNo": 9, "username": "Teacher A"}]

    def get_active_subjects(self):
        self.calls.append(("get_active_subjects",))
        return [{"SubjectNo": 4, "SubjectName": "Math"}]

    def get_allocated_subject_ids(self, class_id):
        self.calls.append(("get_allocated_subject_ids", class_id))
        return [4]


class TransportServiceStub:
    last_instance = None
    add_bus_error = None
    delete_bus_error = None

    def __init__(self, _connection):
        self.calls = []
        TransportServiceStub.last_instance = self

    def add_bus(self, data):
        self.calls.append(("add_bus", data))
        if self.add_bus_error is not None:
            raise self.add_bus_error

    def get_buses(self):
        self.calls.append(("get_buses",))
        return [{"id": 1, "reg_no": "KAA 123A", "model": "ISUZU NQR", "make": "ISUZU NQR", "driver_name": "Jane", "capacity": 45, "current_mileage": 12000}]

    def get_transport_staff(self):
        self.calls.append(("get_transport_staff",))
        return []

    def get_bus_by_id(self, bus_id):
        self.calls.append(("get_bus_by_id", bus_id))
        return {"id": bus_id, "reg_no": "KAA 123A", "model": "ISUZU NQR", "make": "ISUZU NQR", "driver_name": "Jane", "capacity": 45, "current_mileage": 12000}

    def update_bus(self, bus_id, data):
        self.calls.append(("update_bus", bus_id, data))

    def get_fleet_dashboard_summary(self):
        self.calls.append(("get_fleet_dashboard_summary",))
        return {"bus_count": 1, "fuel_cost_total": Decimal("5400.00"), "service_cost_total": Decimal("3200.00")}

    def get_service_history(self):
        self.calls.append(("get_service_history",))
        return [{"id": 8, "service_date": "2026-04-01", "reg_no": "KAA 123A", "service_type": "Oil Change", "description": "Routine", "cost": Decimal("3200.00"), "garage_name": "Garage X", "mileage_at_service": 12000}]

    def get_fuel_vouchers(self, start_date=None, end_date=None):
        self.calls.append(("get_fuel_vouchers", start_date, end_date))
        return [{"id": 11, "voucher_no": "FV-2026-0001", "issued_on": datetime(2026, 4, 3, 8, 30), "reg_no": "KAA 123A", "driver_name": "Jane", "litres": Decimal("30.00"), "total_cost": Decimal("5400.00"), "invoiced": "No"}]

    def delete_bus(self, bus_id):
        self.calls.append(("delete_bus", bus_id))
        if self.delete_bus_error is not None:
            raise self.delete_bus_error


class FarmServiceStub:
    last_instance = None
    record_production_error = None

    def __init__(self, _connection):
        self.calls = []
        FarmServiceStub.last_instance = self

    def record_production(self, activity_id, quantity, spoilage, internal, recorded_by, notes=''):
        self.calls.append(("record_production", activity_id, quantity, spoilage, internal, recorded_by, notes))
        if self.record_production_error is not None:
            raise self.record_production_error


class InventoryServiceStub:
    last_instance = None
    process_issuance_error = None
    delete_item_error = None
    update_price_error = None
    adjust_stock_error = None

    def __init__(self, _connection):
        self.school_id = 7
        self.calls = []
        InventoryServiceStub.last_instance = self

    def add_uniform_item(self, item_name, class_groups):
        self.calls.append(("add_uniform_item", item_name, class_groups))

    def get_all_prices(self):
        self.calls.append(("get_all_prices",))
        return [{"item_name": "Blazer", "class_group": "Grade 1-3", "price": Decimal("1200.00")}]

    def get_class_groups(self):
        self.calls.append(("get_class_groups",))
        return [{"code": "Grade 1-3", "name": "Grade 1-3"}]

    def update_price(self, item_name, class_group, price):
        self.calls.append(("update_price", item_name, class_group, price))
        if self.update_price_error is not None:
            raise self.update_price_error

    def add_uniform_price(self, item_name, class_group, price):
        self.calls.append(("add_uniform_price", item_name, class_group, price))

    def adjust_stock(self, item_name, quantity, movement_type, user_id, notes, purchase_ref=''):
        self.calls.append(("adjust_stock", item_name, quantity, movement_type, user_id, notes, purchase_ref))
        if self.adjust_stock_error is not None:
            raise self.adjust_stock_error

    def get_stock_levels(self):
        self.calls.append(("get_stock_levels",))
        return [{
            "item_name": "Blazer", "class_groups": "Grade 1-3",
            "current_stock": 10, "reorder_level": 5, "last_restock_date": None,
        }]

    def process_issuance(self, admno, items, user_id, receipt_no, total_amount):
        self.calls.append(("process_issuance", admno, items, user_id, receipt_no, total_amount))
        if self.process_issuance_error is not None:
            raise self.process_issuance_error
        return True

    def delete_uniform_item(self, item_name):
        self.calls.append(("delete_uniform_item", item_name))
        if self.delete_item_error is not None:
            raise self.delete_item_error


def _login_admin(client, school_id):
    with client.session_transaction() as session:
        session["userNo"] = 10
        session["school_id"] = school_id
        session["is_admin"] = True
        session["is_super_admin"] = True
        session["username"] = "admin"


def _create_school(db_session):
    suffix = uuid.uuid4().hex[:6].upper()
    school = School(name=f"Integration Tenant {suffix}", code=f"INT{suffix}")
    db_session.add(school)
    db_session.commit()
    return school


def test_admission_book_route_forwards_filters_and_renders_dates_and_print_layout(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    captured = {}
    class FixedDateTime:
        @staticmethod
        def now():
            return datetime(2026, 12, 16, 12, 34)

    monkeypatch.setattr(students_routes, "datetime", FixedDateTime)
    monkeypatch.setattr(students_routes, "get_db_connection", lambda: DummyConnection())
    actual_render_template = students_routes.render_template

    class AdmissionBookServiceStub:
        def __init__(self, _connection):
            pass

        def get_admission_register_classes(self):
            return [{"display_name": "Grade 1 - Stream A"}]

        def get_admission_register_page(self, **filters):
            captured["filters"] = filters
            return {
                "students": [
                    {
                        "AdmNo": "QA-123", "Date_Adm": datetime(2026, 2, 3),
                        "FName": "Ada", "MName": "M", "SName": "Lovelace",
                        "Sex": "F", "class_name": "Grade 1", "stream": "A",
                        "category": "Day", "pName": "Grace Lovelace",
                        "parent_phone": "0700000000", "blocked": "NO",
                    },
                    {
                        "AdmNo": "QA-124", "Date_Adm": "2020-01-03 11:00:00",
                        "FName": "Sam", "MName": "", "SName": "Example",
                        "Sex": "M", "class_name": "Grade 2", "stream": "B",
                        "category": "Boarding", "pName": "Guardian Example",
                        "parent_phone": "0700000001", "blocked": "1",
                    },
                ],
                "total": 102, "page": 2, "per_page": 50, "pages": 3,
            }

    monkeypatch.setattr(students_routes, "StudentService", AdmissionBookServiceStub)

    def capture_render(template, **context):
        captured["template"] = template
        return actual_render_template(template, **context)

    monkeypatch.setattr(students_routes, "render_template", capture_render)
    response = client.get(
        "/students/admission-book?q=Ada&class_filter=Grade+1+-+Stream+A&status=ACTIVE"
        "&start_date=2026-01-01&end_date=2026-12-31&page=2"
    )

    assert response.status_code == 200
    assert captured["template"] == "admission_book.html"
    assert captured["filters"] == {
        "query": "Ada", "class_filter": "Grade 1 - Stream A",
        "status_filter": "ACTIVE", "start_date": "2026-01-01",
        "end_date": "2026-12-31", "page": "2", "per_page": 50,
        "print_all": False,
    }
    assert b"Admission Date" in response.data
    assert b"03 Feb 2026" in response.data
    assert b"03 Jan 2020, 11:00" in response.data
    assert re.search(rb'admission-status[^>]*>\s*Blocked\s*</td>', response.data)
    assert not re.search(rb'admission-status[^>]*>\s*1\s*</td>', response.data)
    assert b'name="q" value="Ada"' in response.data
    assert b'value="Grade 1 - Stream A" selected' in response.data
    assert b'value="ACTIVE" selected' in response.data
    assert b'value="2026-01-01"' in response.data
    assert b'value="2026-12-31"' in response.data
    assert b'href="/students/admission-book" class="student-btn student-btn--secondary">Clear</a>' in response.data
    assert "Showing <strong>51\u201352</strong> of <strong>102</strong> admission record(s)".encode() in response.data
    assert b">Page <strong>2</strong> of <strong>3</strong></span>" in response.data
    assert b"#</th>" in response.data
    assert b">51</td>" in response.data
    assert b">52</td>" in response.data
    assert b"print_all=1" in response.data
    assert b"page=3" in response.data
    assert b"Generated: 16 Dec 2026 12:34" in response.data
    assert b"Official Student Admission Register" in response.data
    assert b"thead { display: table-header-group" in response.data
    assert b"@page { size: A4 landscape" in response.data
    admission_widths = [int(value) for value in re.findall(rb'<col style="width:(\d+)%">', response.data)]
    assert admission_widths == [4, 8, 13, 16, 7, 12, 8, 13, 12, 7]
    assert sum(admission_widths) == 100
    assert b'<th style="width:' not in response.data


@pytest.mark.parametrize(
    ('requested_size', 'expected_size'),
    [('100', 100), ('25', 25), ('75', 50), ('invalid', 50)],
)
def test_admission_book_honors_supported_page_sizes_and_defaults_invalid_values(
    client, db_session, monkeypatch, requested_size, expected_size
):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    captured = {}
    monkeypatch.setattr(students_routes, "get_db_connection", lambda: DummyConnection())

    class AdmissionBookServiceStub:
        def __init__(self, _connection):
            pass

        def get_admission_register_classes(self):
            return []

        def get_admission_register_page(self, **filters):
            captured['filters'] = filters
            return {
                'students': [], 'total': 0, 'page': 1,
                'per_page': filters['per_page'], 'pages': 1,
            }

    monkeypatch.setattr(students_routes, "StudentService", AdmissionBookServiceStub)
    query = f"?per_page={requested_size}"
    response = client.get('/students/admission-book' + query)

    assert response.status_code == 200
    assert captured['filters']['per_page'] == expected_size
    assert f'value="{expected_size}" selected'.encode() in response.data


def test_admission_book_invalid_date_keeps_other_filters_and_clears_date_range(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    captured = {}
    monkeypatch.setattr(students_routes, "get_db_connection", lambda: DummyConnection())

    class AdmissionBookServiceStub:
        def __init__(self, _connection):
            pass

        def get_admission_register_classes(self):
            return []

        def get_admission_register_page(self, **filters):
            captured["filters"] = filters
            return {"students": [], "total": 0, "page": 1, "per_page": 50, "pages": 1}

    monkeypatch.setattr(students_routes, "StudentService", AdmissionBookServiceStub)
    monkeypatch.setattr(students_routes, "render_template", lambda _template, **_context: "rendered")

    response = client.get(
        "/students/admission-book?q=Ada&class_filter=Grade+1&status=BLOCKED"
        "&start_date=not-a-date&end_date=2026-12-31"
    )

    assert response.status_code == 200
    assert captured["filters"] == {
        "query": "Ada", "class_filter": "Grade 1", "status_filter": "BLOCKED",
        "page": "1", "per_page": 50, "print_all": False,
    }
    with client.session_transaction() as session:
        assert session.get("_flashes")[-1] == (
            "error", "Enter valid admission dates to filter the register."
        )


def test_admission_book_print_route_uses_complete_filtered_result(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    captured = {}
    monkeypatch.setattr(students_routes, "get_db_connection", lambda: DummyConnection())
    actual_render_template = students_routes.render_template

    class AdmissionBookServiceStub:
        def __init__(self, _connection):
            pass

        def get_admission_register_classes(self):
            return []

        def get_admission_register_page(self, **filters):
            captured["filters"] = filters
            return {
                "students": [
                    {"AdmNo": "QA-001", "Date_Adm": "2020-01-03", "FName": "Ada", "SName": "Lovelace"},
                    {"AdmNo": "QA-051", "Date_Adm": "2021-01-03", "FName": "Grace", "SName": "Hopper"},
                ],
                "total": 51, "page": None, "per_page": None, "pages": 1,
            }

    monkeypatch.setattr(students_routes, "StudentService", AdmissionBookServiceStub)

    def capture_render(template, **context):
        captured["template"] = template
        captured["context"] = context
        return actual_render_template(template, **context)

    monkeypatch.setattr(students_routes, "render_template", capture_render)
    response = client.get(
        "/students/admission-book?q=Ada&class_filter=Grade+1&status=BLOCKED"
        "&start_date=2020-01-01&end_date=2026-12-31&print_all=1"
    )

    assert response.status_code == 200
    assert captured["filters"] == {
        "query": "Ada", "class_filter": "Grade 1", "status_filter": "BLOCKED",
        "start_date": "2020-01-01", "end_date": "2026-12-31", "page": "1",
        "per_page": 50, "print_all": True,
    }
    assert captured["context"]["total_records"] == 51
    assert captured["context"]["print_all"] is True
    assert b"Records:</strong> 51" in response.data
    assert b"window.print()" in response.data
    assert b"Showing" not in response.data
    assert b"Page 1 of 3" not in response.data
    assert b"print_all=1" not in response.data


def test_student_directory_route_keeps_filters_and_page_in_context(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    captured = {}
    monkeypatch.setattr(students_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(students_routes, "get_current_term_and_year", lambda: (None, 2026))

    class DirectoryServiceStub:
        def __init__(self, _connection):
            self.calls = []

        def get_students_list(self, **filters):
            captured["filters"] = filters
            return {"students": [], "total": 101, "page": 3, "per_page": 50, "pages": 3}

        def get_classes(self, academic_year=None):
            self.calls.append(("classes", academic_year))
            return []

        def get_academic_year_options(self):
            return [
                {"year": 2026, "name": "2026", "is_current": 1},
                {"year": 2025, "name": "2025", "is_current": 0},
            ]

        def get_transport_routes(self):
            self.calls.append("routes")
            return []

    monkeypatch.setattr(students_routes, "StudentService", DirectoryServiceStub)
    monkeypatch.setattr(students_routes, "render_template", lambda template, **context: captured.update(context) or "rendered")

    response = client.get(
        "/students?q=Ada&class_filter=Grade+7+A&status=Blocked&route_id=8"
        "&gender=f&category=transport&academic_year=2025"
        "&start_date=2026-01-01&end_date=2026-12-31&page=3"
    )

    assert response.status_code == 200
    assert captured["filters"] == {
        "query": "Ada",
        "class_filter": "Grade 7 A",
        "status_filter": "Blocked",
        "gender_filter": "F",
        "category_filter": "Transport",
        "route_filter": 8,
        "start_date": "2026-01-01",
        "end_date": "2026-12-31",
        "academic_year_filter": 2025,
        "year_cur": 2026,
        "page": 3,
        "per_page": 50,
    }
    assert captured["page"] == 3
    assert captured["pages"] == 3
    assert captured["total_students"] == 101
    assert captured["print_all"] is False
    assert captured["academic_year_filter"] == 2025
    assert captured["academic_year_options"][1]["year"] == 2025


@pytest.mark.parametrize(
    ("date_query",),
    [
        ("start_date=not-a-date&end_date=2026-12-31",),
        ("start_date=2026-12-31&end_date=2026-01-01",),
    ],
)
def test_student_directory_clears_invalid_date_range_and_preserves_other_filters(
    client, db_session, monkeypatch, date_query,
):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    captured = {}
    monkeypatch.setattr(students_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(students_routes, "get_current_term_and_year", lambda: (None, 2026))

    class DirectoryServiceStub:
        def __init__(self, _connection):
            pass

        def get_students_list(self, **filters):
            captured["filters"] = filters
            return {"students": [], "total": 0, "page": 1, "per_page": 50, "pages": 1}

        def get_classes(self, academic_year=None):
            return []

        def get_academic_year_options(self):
            return []

        def get_transport_routes(self):
            return []

    monkeypatch.setattr(students_routes, "StudentService", DirectoryServiceStub)

    response = client.get(f"/students?q=Ada&category=Boarding&{date_query}")

    assert response.status_code == 200
    assert captured["filters"]["query"] == "Ada"
    assert captured["filters"]["category_filter"] == "Boarding"
    assert captured["filters"]["start_date"] is None
    assert captured["filters"]["end_date"] is None
    assert b"Enter a valid admission date range" in response.data
    assert b'name="start_date"' in response.data
    assert b'name="end_date"' in response.data
    assert b"not-a-date" not in response.data
    assert b"value=\"2026-12-31\"" not in response.data


def test_student_directory_ignores_unsupported_gender_and_category_filters(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    captured = {}
    monkeypatch.setattr(students_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(students_routes, "get_current_term_and_year", lambda: (None, 2026))

    class DirectoryServiceStub:
        def __init__(self, _connection):
            pass

        def get_students_list(self, **filters):
            captured["filters"] = filters
            return {"students": [], "total": 0, "page": 1, "per_page": 50, "pages": 1}

        def get_classes(self, academic_year=None):
            return []

        def get_academic_year_options(self):
            return [{"year": 2026, "name": "2026", "is_current": 1}]

        def get_transport_routes(self):
            return []

    monkeypatch.setattr(students_routes, "StudentService", DirectoryServiceStub)

    response = client.get("/students?gender=all&category=unknown&academic_year=not-a-year")

    assert response.status_code == 200
    assert b"No student records found" in response.data
    assert captured["filters"]["gender_filter"] is None
    assert captured["filters"]["category_filter"] is None
    assert captured["filters"]["academic_year_filter"] is None


def test_student_directory_print_route_requests_all_filtered_records(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    captured = {}
    monkeypatch.setattr(students_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(students_routes, "get_current_term_and_year", lambda: (None, 2026))

    class DirectoryServiceStub:
        def __init__(self, _connection):
            self.lookups = []

        def get_students_list(self, **filters):
            captured["filters"] = filters
            return {"students": [], "total": 1200, "page": None, "per_page": None, "pages": 1}

        def get_classes(self, academic_year=None):
            self.lookups.append("classes")
            return []

        def get_academic_year_options(self):
            return [{"year": 2026, "name": "2026", "is_current": 1}]

        def get_transport_routes(self):
            self.lookups.append("routes")
            return []

    monkeypatch.setattr(students_routes, "StudentService", DirectoryServiceStub)
    monkeypatch.setattr(students_routes, "render_template", lambda template, **context: captured.update(context) or "rendered")

    response = client.get(
        "/students?q=Ada&class_filter=Grade+7+A&gender=F&category=Transport"
        "&academic_year=2025&print_all=1&page=99"
    )

    assert response.status_code == 200
    assert captured["filters"]["query"] == "Ada"
    assert captured["filters"]["class_filter"] == "Grade 7 A"
    assert captured["filters"]["gender_filter"] == "F"
    assert captured["filters"]["category_filter"] == "Transport"
    assert captured["filters"]["academic_year_filter"] == 2025
    assert captured["filters"]["page"] is None
    assert captured["filters"]["per_page"] is None
    assert captured["print_all"] is True
    assert captured["total_students"] == 1200
    assert captured["classes"] == []
    assert captured["routes"] == []


def test_student_directory_renders_pagination_and_full_filtered_print_link(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(students_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(students_routes, "get_current_term_and_year", lambda: (None, 2026))

    class DirectoryServiceStub:
        def __init__(self, _connection):
            pass

        def get_students_list(self, **_filters):
            return {
                "students": [{
                    "AdmNo": "QA-7", "FName": "Ada", "MName": "M", "LName": "Lovelace",
                    "Gender": "F", "Status": "NO", "class_name": "Grade 7 A",
                    "route_name": None, "Date_Adm": None,
                }],
                "total": 101, "page": 2, "per_page": 50, "pages": 3,
            }

        def get_classes(self, academic_year=None):
            return [{"classID": 17, "display_name": "Grade 7 A"}]

        def get_academic_year_options(self):
            return [
                {"year": 2026, "name": "2026", "is_current": 1},
                {"year": 2025, "name": "2025", "is_current": 0},
            ]

        def get_transport_routes(self):
            return []

    monkeypatch.setattr(students_routes, "StudentService", DirectoryServiceStub)

    response = client.get(
        "/students?q=Ada&class_filter=Grade+7+A&status=Active&route_id=8"
        "&gender=F&category=Boarding&academic_year=2025"
        "&start_date=2026-01-01&end_date=2026-12-31&page=2"
    )

    assert response.status_code == 200
    assert b"Page 2 of 3" in response.data
    assert response.data.count(b'aria-label="Student directory pages"') == 2
    assert b'class="student-filter-grid student-filter-grid--primary"' in response.data
    assert b'class="student-filter-grid student-filter-grid--secondary"' in response.data
    assert b'id="admissionDateFrom"' in response.data and b'id="admissionDateTo"' in response.data
    assert b'<col class="student-col-name">' in response.data
    assert b'aria-label="More student directory actions"' in response.data
    assert b"Print Filtered List" in response.data
    assert b"Data Quality" in response.data
    assert b"Reset Filters" in response.data
    assert b"Search admission number, student, guardian, phone, or class" in response.data
    assert b"QA-7" in response.data
    assert b'id="selectAll" aria-label="Select all students"' in response.data
    assert b'class="student-select' in response.data
    assert b"Print Selected on This Page" in response.data
    assert b'aria-live="polite" aria-atomic="true"' in response.data
    assert b"master.indeterminate = selectedVisible > 0" in response.data
    assert b'href="/admit"' in response.data
    assert b'href="/students/admission-book"' in response.data
    assert b'href="/students/parents"' in response.data
    assert b'href="/admit/bulk"' in response.data
    assert b'href="/student/QA-7"' in response.data
    assert b'href="/student/QA-7/edit"' in response.data
    for column_label in (
        b"Adm No", b"Student Name", b"Gender", b"Class / Stream",
        b"Route", b"Date Adm", b"Status", b"Actions",
    ):
        assert column_label in response.data
    for preserved_filter in (
        b"q=Ada", b"class_filter=Grade+7+A", b"status=Active", b"route_id=8",
        b"gender=F", b"category=Boarding", b"academic_year=2025",
        b"start_date=2026-01-01", b"end_date=2026-12-31",
    ):
        assert response.data.count(preserved_filter) >= 3
    assert b"page=1" in response.data
    assert b"page=3" in response.data
    assert b"print_all=1" in response.data
    assert b'name="gender"' in response.data
    assert b'name="category"' in response.data
    assert b'name="academic_year"' in response.data
    for filter_name in (
        b'class_filter', b'status', b'route_id', b'gender', b'category', b'academic_year',
    ):
        select_start = response.data.index(b'<select name="' + filter_name + b'"')
        select_end = response.data.index(b'</select>', select_start)
        assert b'onchange=' not in response.data[select_start:select_end]
    assert b'<button type="submit" class="student-btn student-btn--primary">' in response.data
    assert b"gender=F" in response.data
    assert b"category=Boarding" in response.data
    assert b"academic_year=2025" in response.data

    with client.session_transaction() as session:
        session['is_admin'] = False
    non_admin_response = client.get('/students')

    assert non_admin_response.status_code == 200
    assert b"Data Quality" not in non_admin_response.data


def test_parents_register_route_forwards_filters_and_renders_print_register(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    captured = {}
    monkeypatch.setattr(students_routes, 'get_db_connection', lambda: DummyConnection())

    class ParentsRegisterServiceStub:
        def __init__(self, _connection):
            pass

        def get_parents_register(self, **filters):
            captured['filters'] = filters
            return {
                'parents': [{
                'pid': 19, 'pName': 'Jane Example', 'phone1': '+254700000000',
                'nationalID': '12345', 'email': 'jane@example.test',
                'hometown': 'Town', 'address': 'Town', 'regDate': '2026-01-02',
                'children': [{
                    'admno': 'QA-71', 'name': 'Alex Example',
                    'class_name': 'Grade 1 A', 'status': 'Active',
                }],
                }],
                'total': 101, 'page': filters['page'], 'pages': 3,
                'per_page': filters['per_page'],
            }

    monkeypatch.setattr(students_routes, 'StudentService', ParentsRegisterServiceStub)

    response = client.get(
        '/students/parents?q=Example&start_date=2026-01-01&end_date=2026-12-31'
    )

    assert response.status_code == 200
    assert captured['filters'] == {
        'query': 'Example', 'start_date': '2026-01-01', 'end_date': '2026-12-31',
        'page': 1, 'per_page': 50,
    }
    assert b'OFFICIAL PARENTS & GUARDIANS REGISTER' in response.data
    assert b'Filters Applied:' in response.data
    assert b'01 Jan 2026' in response.data
    assert b'31 Dec 2026' in response.data
    assert b'Jane Example' in response.data
    assert b'Alex Example (#QA-71)' in response.data
    assert b'href="/student/QA-71"' in response.data
    assert re.search(rb'href="/students/parents"[^>]*>\s*Reset\s*</a>', response.data)
    assert b'@page' in response.data
    assert b'size: A4 landscape' in response.data
    assert 'Showing 1–1 of 101 parent record(s)'.encode() in response.data
    assert b'page=2' in response.data
    assert b'print_all=1' in response.data


def test_parents_register_print_route_requests_full_filtered_register(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    captured = {}
    monkeypatch.setattr(students_routes, 'get_db_connection', lambda: DummyConnection())

    class ParentsRegisterServiceStub:
        def __init__(self, _connection):
            pass

        def get_parents_register(self, **filters):
            captured['filters'] = filters
            return {
                'parents': [], 'total': 0, 'page': None, 'pages': 1, 'per_page': None,
            }

    monkeypatch.setattr(students_routes, 'StudentService', ParentsRegisterServiceStub)

    response = client.get('/students/parents?q=Example&print_all=1')

    assert response.status_code == 200
    assert captured['filters'] == {
        'query': 'Example', 'start_date': None, 'end_date': None,
        'page': None, 'per_page': None,
    }
    assert b'window.print()' in response.data
    assert b'Total Records: 0' in response.data
    assert b'Parents register pages' not in response.data


def test_parents_register_rejects_invalid_date_range_and_resets_filters(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    captured = {}
    monkeypatch.setattr(students_routes, 'get_db_connection', lambda: DummyConnection())

    class ParentsRegisterServiceStub:
        def __init__(self, _connection):
            pass

        def get_parents_register(self, **filters):
            captured['filters'] = filters
            return {
                'parents': [], 'total': 0, 'page': filters['page'], 'pages': 1,
                'per_page': filters['per_page'],
            }

    monkeypatch.setattr(students_routes, 'StudentService', ParentsRegisterServiceStub)

    response = client.get('/students/parents?start_date=2026-12-31&end_date=2026-01-01')

    assert response.status_code == 200
    assert captured['filters']['start_date'] is None
    assert captured['filters']['end_date'] is None
    assert b'Enter a valid registration date range' in response.data


def test_student_data_quality_route_renders_admin_filtered_results(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    captured = {}
    monkeypatch.setattr(students_routes, 'get_db_connection', lambda: DummyConnection())

    class DataQualityServiceStub:
        def __init__(self, _connection):
            pass

        def get_student_data_quality(self, **filters):
            captured['filters'] = filters
            return {
                'students': [{
                    'AdmNo': 'QA-123', 'FName': 'Ada', 'SName': 'Example', 'Sex': 'F',
                    'blocked': '1', 'guardian_name': 'Guardian Example',
                    'guardian_phone': None, 'class_name': None,
                    'issues': [
                        'Missing guardian record or primary phone',
                        'Missing or unresolved class placement',
                        'Potential duplicate birth certificate',
                    ],
                    'duplicate_match_count': 1,
                    'duplicate_admission_numbers': ['QA-124'],
                }, {
                    'AdmNo': 'QA-125', 'FName': 'Sam', 'SName': 'Example', 'Sex': 'M',
                    'blocked': 'REVIEW', 'guardian_name': None,
                    'guardian_phone': None, 'class_name': None,
                    'issues': ['Missing gender'],
                    'duplicate_match_count': 0,
                    'duplicate_admission_numbers': [],
                }],
                'total': 101, 'page': 2, 'pages': 3,
                'issue_filter': filters['issue_filter'] or '', 'query': filters['query'] or '',
            }

    monkeypatch.setattr(students_routes, 'StudentService', DataQualityServiceStub)

    response = client.get('/students/data-quality?q=Ada&issue=guardian_contact&page=4')

    assert response.status_code == 200
    assert captured['filters'] == {
        'query': 'Ada', 'issue_filter': 'guardian_contact', 'page': 4, 'per_page': 50,
    }
    assert b'Student Data Quality' in response.data
    assert b'role="region" aria-label="Student data quality results table" tabindex="0"' in response.data
    assert b'focus-visible:outline-2 focus-visible:outline-blue-600' in response.data
    assert b'Guardian Example' in response.data
    assert b'Missing or unresolved class placement' in response.data
    assert b'Potential duplicate birth certificate (2 records)' in response.data
    assert b'student-badge--danger">Blocked</span>' in response.data
    assert b'student-badge--neutral">REVIEW</span>' in response.data
    assert b'Page 2 of 3' in response.data
    assert b'/students/data-quality?q=Ada&amp;issue=guardian_contact&amp;page=1' in response.data
    assert b'/students/data-quality?q=Ada&amp;issue=guardian_contact&amp;page=3' in response.data
    assert b'href="/student/QA-124"' in response.data
    assert b'/student/QA-123' in response.data
    assert b'/student/QA-123/edit' in response.data


def test_student_data_quality_route_denies_non_admin_before_database_access(client, db_session, monkeypatch):
    school = _create_school(db_session)
    with client.session_transaction() as session:
        session['userNo'] = 11
        session['school_id'] = school.id
        session['is_admin'] = False

    def unexpected_database_access():
        pytest.fail('The data-quality page must reject non-admins before opening a database connection.')

    monkeypatch.setattr(students_routes, 'get_db_connection', unexpected_database_access)

    response = client.get('/students/data-quality')

    assert response.status_code == 302


def test_bulk_admission_preview_flags_missing_required_values_and_normalizes_gender(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(students_routes, 'get_db_connection', lambda: DummyConnection())

    class BulkAdmissionPreviewServiceStub:
        def __init__(self, _connection):
            pass

        def get_classes(self):
            return [{'classID': 15, 'display_name': 'Grade 1 A'}]

        def get_transport_routes(self):
            return []

        def check_admno_exists(self, _admno):
            return False

        def get_parent_info_and_siblings_by_phone(self, _phone):
            return [], None

    monkeypatch.setattr(students_routes, 'StudentService', BulkAdmissionPreviewServiceStub)
    csv_content = (
        'AdmNo,FirstName,MiddleName,LastName,Gender,Category,Class,GuardianName,GuardianPhone,Route\n'
        'QA-101,Ada,,Lovelace,Female,Day,Grade 1 A,Grace Lovelace,0700000000,\n'
        'QA-102,,,,,,Unknown,,,\n'
        'qa-101,Augusta,,King,Female,Day,Grade 1 A,Grace Lovelace,0700000000,\n'
    )

    response = client.post(
        '/admit/bulk',
        data={'file': (io.BytesIO(csv_content.encode('utf-8')), 'students.csv')},
        content_type='multipart/form-data',
    )

    assert response.status_code == 200
    assert b'One row marked Ready' not in response.data
    assert b'Correct or remove rows marked "Error" before importing' in response.data
    assert b'Missing first name' in response.data
    assert b'Missing surname' in response.data
    assert b'Select gender' in response.data
    assert b'Select student category' in response.data
    assert b'Select a valid class' in response.data
    assert b'Enter primary guardian phone' in response.data
    assert b'value="F" selected' in response.data
    assert b'value="M" selected' not in response.data
    assert b'value="" disabled selected>Select gender</option>' in response.data
    assert b'value="" disabled selected>Select category</option>' in response.data
    assert b'Admission number is duplicated in this upload' in response.data
    assert b'name="source_row_number[]" value="2"' in response.data
    assert b'name="source_row_number[]" value="4"' in response.data


def test_bulk_admission_final_summary_includes_bounded_row_failure_details(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(students_routes, 'get_db_connection', lambda: DummyConnection())

    class BulkAdmissionFinalizeServiceStub:
        def __init__(self, _connection):
            self.bulk_import_row_errors = []

        def bulk_import_students(self, data, user_id=None):
            assert data['admno[]'] == ['QA-101', 'QA-102']
            assert data['source_row_number[]'] == ['2', '4']
            self.bulk_import_row_errors = [
                {'row': 2, 'admno': 'QA-102', 'reason': 'Admission number already exists'},
            ]
            return 1, 1

    monkeypatch.setattr(students_routes, 'StudentService', BulkAdmissionFinalizeServiceStub)
    response = client.post('/admit/bulk/process', data={
        'admno[]': ['QA-101', 'QA-102'],
        'fname[]': ['Ada', 'Grace'],
        'source_row_number[]': ['2', '4'],
    })

    assert response.status_code == 302
    assert response.headers['Location'].endswith('/students')
    with client.session_transaction() as session_state:
        flashes = session_state['_flashes']

    assert ('warning', 'Success: 1 students admitted. 1 skipped/failed.') in flashes
    assert ('warning', 'Import row details: Row 2 (QA-102): Admission number already exists') in flashes


def test_manual_admission_allows_blank_number_and_uses_service_generated_id(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(students_routes, "get_db_connection", lambda: DummyConnection())

    class AdmissionServiceStub:
        calls = []

        def __init__(self, _connection):
            self.school_id = school.id

        def get_class_details(self, class_id):
            assert class_id == 17
            return {"stream_code": "A", "academic_year_id": 2026}

        def check_admno_exists(self, _admno):
            return False

        def admit_student(self, student_data, _parent_data, class_id, academic_year_id):
            self.calls.append((student_data["admno"], class_id, academic_year_id))
            return student_data["admno"] or "2026006"

        def get_classes(self):
            return []

        def get_transport_routes(self):
            return []

    class StudentFeesStub:
        def __init__(self, _connection, school_id=None):
            self.school_id = school_id

        def get_student_groups(self, active_only=True):
            return []

    monkeypatch.setattr(students_routes, "StudentService", AdmissionServiceStub)
    monkeypatch.setattr(students_routes, "FeesService", StudentFeesStub)

    response = client.post(
        "/admit",
        data={
            "admno": "",
            "fname": "Jane",
            "lname": "Doe",
            "gender": "F",
            "category": "Day",
            "class_id": "17",
            "parent_phone": "0700000000",
        },
        follow_redirects=False,
    )

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/print_admission_form/2026006")
    assert AdmissionServiceStub.calls == [("", 17, 2026)]


def test_manual_admission_keeps_explicit_admission_number(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(students_routes, "get_db_connection", lambda: DummyConnection())

    class AdmissionServiceStub:
        def __init__(self, _connection):
            self.school_id = school.id

        def get_class_details(self, _class_id):
            return {"stream_code": "A", "academic_year_id": 2026}

        def check_admno_exists(self, _admno):
            return False

        def admit_student(self, student_data, _parent_data, _class_id, _academic_year_id):
            return student_data["admno"]

        def get_classes(self):
            return []

        def get_transport_routes(self):
            return []

    class StudentFeesStub:
        def __init__(self, _connection, school_id=None):
            self.school_id = school_id

        def get_student_groups(self, active_only=True):
            return []

    monkeypatch.setattr(students_routes, "StudentService", AdmissionServiceStub)
    monkeypatch.setattr(students_routes, "FeesService", StudentFeesStub)

    response = client.post(
        "/admit",
        data={
            "admno": "LEGACY-001",
            "fname": "Jane",
            "lname": "Doe",
            "gender": "F",
            "category": "Day",
            "class_id": "17",
            "parent_phone": "0700000000",
        },
        follow_redirects=False,
    )

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/print_admission_form/LEGACY-001")


def test_manual_admission_duplicate_keeps_submitted_values_and_selections(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(students_routes, "get_db_connection", lambda: DummyConnection())

    class AdmissionServiceStub:
        def __init__(self, _connection):
            self.school_id = school.id

        def get_class_details(self, class_id):
            assert class_id == 17
            return {"stream_code": "A", "academic_year_id": 2026}

        def check_admno_exists(self, _admno):
            return True

        def get_classes(self):
            return [{"classID": 17, "display_name": "Grade 1 - Stream A"}]

        def get_transport_routes(self):
            return [{"id": 3, "name": "Route 3", "amount": 1500}]

    class StudentFeesStub:
        def __init__(self, _connection, school_id=None):
            self.school_id = school_id

        def get_student_groups(self, active_only=True):
            return [{"id": 8, "name": "Scholarship"}]

    monkeypatch.setattr(students_routes, "StudentService", AdmissionServiceStub)
    monkeypatch.setattr(students_routes, "FeesService", StudentFeesStub)
    response = client.post('/admit', data={
        'admno': '2026001', 'birth_cert': 'BC-123', 'fname': 'Jane',
        'mname': 'Marie', 'lname': 'Doe', 'gender': 'F', 'dob': '2012-05-06',
        'religion': 'Islam', 'class_id': '17', 'category': 'Transport',
        'student_group_id': '8', 'route_id': '3', 'alt_contact': 'Aunt 0712345678',
        'parent_phone': '0711111111', 'parent_name': 'Guardian Doe',
        'parent_id_no': '12345678', 'parent_email': 'guardian@example.com',
        'residency': 'Bungoma', 'home_address': 'P.O. Box 10',
    })

    assert response.status_code == 200
    for value in (
        '2026001', 'BC-123', 'Jane', 'Marie', 'Doe', '2012-05-06',
        'Aunt 0712345678', '0711111111', 'Guardian Doe', '12345678',
        'guardian@example.com', 'Bungoma', 'P.O. Box 10',
    ):
        assert value.encode() in response.data
    assert re.search(rb'name="gender" value="F"[^>]*checked', response.data)
    for selection in (
        b'value="Islam" selected',
        b'value="17" selected',
        b'value="Transport" selected',
        b'value="8" selected',
        b'value="3" selected',
    ):
        assert selection in response.data
    assert b'Admission number 2026001 already exists!' in response.data


def test_student_edit_service_error_keeps_submitted_values_and_selections(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(students_routes, "get_db_connection", lambda: DummyConnection())

    class EditStudentServiceStub:
        def __init__(self, _connection):
            self.school_id = school.id

        def get_class_details(self, class_id):
            assert class_id == '12'
            return {'stream_code': 'B', 'academic_year_id': 2026}

        def update_student(self, *_args, **_kwargs):
            raise ValueError('Simulated validation error')

        def get_student_by_admno(self, admno):
            return {
                'AdmNo': admno, 'FName': 'Original', 'MName': 'Middle',
                'SName': 'Name', 'Sex': 'M', 'DoB': '2010-01-01',
                'Religion': 'Christianity', 'birth': 'BC-OLD', 'category': 'Day',
                'alt_contact': '', 'email': '', 'parent_phone': '0700000000',
                'parent_name': 'Old Guardian', 'parent_email': '', 'parent_id': '',
                'residency': '', 'home_address': '', 'notes': '',
            }

        def get_student_class_info(self, _admno):
            return {'classID': 10}

        def get_classes(self):
            return [
                {'classID': 10, 'display_name': 'Grade 1 A'},
                {'classID': 12, 'display_name': 'Grade 2 B'},
            ]

    monkeypatch.setattr(students_routes, 'StudentService', EditStudentServiceStub)
    response = client.post('/student/42/edit', data={
        'fname': 'Submitted', 'mname': 'New Middle', 'lname': 'New Surname',
        'gender': 'F', 'dob': '2011-02-03', 'birth_cert': 'BC-NEW',
        'religion': 'Islam', 'class_id': '12', 'category': 'Boarding',
        'alt_contact': 'Aunt 0712345678', 'email': 'student@example.com',
        'parent_phone': '0711111111', 'parent_name': 'New Guardian',
        'parent_email': 'guardian@example.com', 'parent_id_no': '12345678',
        'residency': 'Bungoma', 'home_address': 'P.O. Box 10', 'notes': 'Keep this note',
    })

    assert response.status_code == 200
    for value in (
        'Submitted', 'New Middle', 'New Surname', '2011-02-03', 'BC-NEW',
        'Aunt 0712345678', 'student@example.com', '0711111111', 'New Guardian',
        'guardian@example.com', '12345678', 'Bungoma', 'P.O. Box 10', 'Keep this note',
    ):
        assert value.encode() in response.data
    assert re.search(rb'name="gender" value="F"[^>]*checked', response.data)
    assert b'value="Islam" selected' in response.data
    assert b'value="12" selected' in response.data
    assert b'value="Boarding" selected' in response.data
    assert b'Error updating profile: Simulated validation error' in response.data


def test_student_edit_success_keeps_profile_redirect(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(students_routes, "get_db_connection", lambda: DummyConnection())
    captured = {}

    class EditStudentServiceStub:
        def __init__(self, _connection):
            self.school_id = school.id

        def get_class_details(self, class_id):
            return {'stream_code': 'A', 'academic_year_id': 2026}

        def update_student(self, admno, student_data, parent_data, class_id, year_id, changed_by=None):
            captured['call'] = (admno, class_id, year_id, changed_by)

    monkeypatch.setattr(students_routes, 'StudentService', EditStudentServiceStub)
    response = client.post('/student/42/edit', data={
        'fname': 'Ada', 'mname': '', 'lname': 'Lovelace', 'gender': 'F',
        'class_id': '12', 'category': 'Day', 'parent_phone': '0711111111',
    }, follow_redirects=False)

    assert response.status_code == 302
    assert response.headers['Location'].endswith('/student/42')
    assert captured['call'] == ('42', '12', 2026, 10)


def test_manual_admission_number_is_optional_in_form():
    template = (Path(__file__).resolve().parents[1] / "templates" / "student.html").read_text(encoding="utf-8")

    admission_input = template.split('id="admno"', 1)[0].rsplit("<input", 1)[-1]
    assert 'name="admno"' in admission_input
    assert "required" not in admission_input
    assert "leave blank to generate" in template


def test_student_service_searches_normalized_full_name_for_bursar_lookup():
    connection = FakeConnection([{"AdmNo": 1001, "FName": "Mary", "SName": "Wanjiku", "name": "Mary Wanjiku", "class_name": "Grade 1"}])
    service = students_services.StudentService(connection, school_id=7)

    rows = service.search_students("Mary  Wanjiku", limit=5)

    assert rows == [{"AdmNo": 1001, "FName": "Mary", "SName": "Wanjiku", "name": "Mary Wanjiku", "class_name": "Grade 1"}]
    assert "AS NAME" in connection.cursor_obj.executed_sql.upper()
    assert "CONCAT_WS" in connection.cursor_obj.executed_sql.upper()
    assert "REPLACE(LOWER" in connection.cursor_obj.executed_sql.upper()
    assert connection.cursor_obj.executed_params[1] == "%Mary  Wanjiku%"
    assert connection.cursor_obj.executed_params[2] == "%Mary  Wanjiku%"
    assert connection.cursor_obj.executed_params[3] == "%marywanjiku%"


def test_bursar_student_lookup_returns_safe_json_when_search_fails(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(students_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(students_routes, "StudentService", StudentServiceStub)
    monkeypatch.setattr(
        StudentServiceStub,
        "search_students",
        lambda self, query: (_ for _ in ()).throw(RuntimeError("database password exposed")),
    )

    response = client.get("/api/search_students_fees?q=Ada")

    assert response.status_code == 500
    assert response.json == {
        "success": False,
        "message": "Unable to search students. Please try again later.",
    }
    assert b"database password exposed" not in response.data


def test_subject_enrollment_preserves_success_redirect(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(students_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(students_routes, "StudentService", StudentServiceStub)
    monkeypatch.setattr(students_routes, "ClassManagementService", ClassServiceStub)

    response = client.post(
        "/admin/student/1001/subjects",
        data={"class_allocation_id": "22", "subject_ids": ["4"]},
        follow_redirects=False,
    )

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/admin/manage_classes")
    assert ClassServiceStub.last_instance.calls == [("enroll", 22, [4])]


def test_finance_manage_budgets_route_uses_service_methods(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(finance_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(finance_routes, "FinanceService", FinanceServiceStub)
    monkeypatch.setattr(finance_routes, "render_template", lambda template, **context: f"{template}:{len(context['budgets'])}:{len(context['accounts'])}")

    response = client.post(
        "/admin/finance/budgets",
        data={"account_id": "1", "amount": "120000.00", "fiscal_year": "2026"},
    )

    assert response.status_code == 200
    assert b"manage_budgets.html:1:1" in response.data
    assert FinanceServiceStub.last_instance.calls == [
        ("upsert_budget", 1, Decimal("120000.00"), 2026, 10),
        ("get_budgets",),
        ("get_accounts",),
    ]


def test_finance_payment_mode_receiving_accounts_route_configures_mapping(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(finance_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(finance_routes, "FinanceService", FinanceServiceStub)
    monkeypatch.setattr(
        finance_routes,
        "render_template",
        lambda template, **context: f"{template}:{len(context['mappings'])}:{len(context['accounts'])}:{','.join(context['payment_modes'])}",
    )

    response = client.post(
        "/admin/finance/payment-mode-accounts",
        data={"payment_mode": "MPESA", "account_id": "1", "is_active": "on"},
    )

    assert response.status_code == 200
    assert b"manage_payment_mode_receiving_accounts.html:1:1:CASH,MPESA,BANK_TRANSFER,CHEQUE" in response.data
    assert FinanceServiceStub.last_instance.calls == [
        ("configure_payment_mode_receiving_account", "MPESA", 1, 10, True, None, None, None),
        ("get_payment_mode_receiving_accounts",),
        ("get_accounts",),
    ]


def test_finance_payment_mode_accounts_route_forwards_account_chain(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(finance_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(finance_routes, "FinanceService", FinanceServiceStub)
    monkeypatch.setattr(finance_routes, "render_template", lambda _template, **_context: "ok")

    response = client.post(
        "/admin/finance/payment-mode-accounts",
        data={
            "payment_mode": "MPESA", "account_id": "1", "settlement_account_id": "2",
            "clearing_account_id": "3", "default_gl_account_id": "4", "is_active": "on",
        },
    )

    assert response.status_code == 200
    assert FinanceServiceStub.last_instance.calls == [
        ("configure_payment_mode_receiving_account", "MPESA", 1, 10, True, 2, 3, 4),
        ("get_payment_mode_receiving_accounts",),
        ("get_accounts",),
    ]


def test_fee_settlement_reconciliation_route_forwards_date_range(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(finance_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(finance_routes, "FinanceService", FinanceServiceStub)
    monkeypatch.setattr(
        finance_routes,
        "render_template",
        lambda template, **context: f"{template}:{context['start_date']}:{len(context['rows'])}",
    )

    response = client.get('/admin/finance/fee-settlement-reconciliation?start_date=2026-07-01&end_date=2026-07-31')

    assert response.status_code == 200
    assert response.data == b'fee_settlement_reconciliation.html:2026-07-01:1'
    assert FinanceServiceStub.last_instance.calls == [
        ('get_fee_settlement_reconciliation', '2026-07-01', '2026-07-31'),
    ]


def test_finance_cashier_sessions_route_opens_current_cashier_session(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(finance_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(finance_routes, "FinanceService", FinanceServiceStub)

    response = client.post("/admin/finance/cashier-sessions", data={"action": "open"})

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/admin/finance/cashier-sessions")
    assert FinanceServiceStub.last_instance.calls == [("open_cashier_session", 10, 10, Decimal("0"))]


def test_finance_cashier_sessions_page_shows_open_action_when_no_session_exists(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(finance_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(finance_routes, "FinanceService", FinanceServiceStub)

    response = client.get("/admin/finance/cashier-sessions")

    assert response.status_code == 200
    assert b"No cashier session is open" in response.data
    assert b"Open cashier session" in response.data
    assert b'name="action" value="open"' in response.data


def test_finance_cashier_sessions_page_shows_close_action_for_open_session(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(finance_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(finance_routes, "FinanceService", FinanceServiceStub)
    monkeypatch.setattr(
        FinanceServiceStub,
        "get_open_cashier_session",
        lambda self, _cashier_user_id: {"id": 7, "opened_at": "2026-08-08 08:00:00"},
    )

    response = client.get("/admin/finance/cashier-sessions")

    assert response.status_code == 200
    assert b"Actual cash counted" in response.data
    assert b'name="action" value="close"' in response.data
    assert b'name="session_id" value="7"' in response.data
    assert b"Close session" in response.data


def test_finance_cashier_sessions_route_closes_current_cashier_session(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(finance_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(finance_routes, "FinanceService", FinanceServiceStub)

    response = client.post(
        "/admin/finance/cashier-sessions",
        data={"action": "close", "session_id": "7", "actual_cash": "15000.00", "notes": "End of day count"},
    )

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/admin/finance/cashier-sessions")
    assert FinanceServiceStub.last_instance.calls == [
        ("close_cashier_session", 7, 10, Decimal("15000.00"), 10, "End of day count", ""),
    ]


def test_finance_cashier_sessions_route_configures_variance_threshold(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(finance_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(finance_routes, "FinanceService", FinanceServiceStub)

    response = client.post(
        "/admin/finance/cashier-sessions",
        data={"action": "configure_threshold", "variance_approval_threshold": "250.00"},
    )

    assert response.status_code == 302
    assert FinanceServiceStub.last_instance.calls == [
        ("configure_cashier_session_variance_threshold", Decimal("250.00"), 10),
    ]


def test_finance_cashier_sessions_route_reopens_with_reason(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(finance_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(finance_routes, "FinanceService", FinanceServiceStub)

    response = client.post(
        "/admin/finance/cashier-sessions",
        data={"action": "reopen", "session_id": "7", "reopen_reason": "Supervisor recount required."},
    )

    assert response.status_code == 302
    assert FinanceServiceStub.last_instance.calls == [
        ("reopen_cashier_session", 7, 10, "Supervisor recount required."),
    ]


def test_finance_cashier_session_report_forwards_filters(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(finance_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(finance_routes, "FinanceService", FinanceServiceStub)
    monkeypatch.setattr(
        finance_routes, "render_template",
        lambda template, **context: f"{template}:{context['status']}",
    )

    response = client.get('/admin/finance/reports/cashier-sessions?start_date=2026-07-01&end_date=2026-07-31&status=CLOSED')

    assert response.status_code == 200
    assert response.data == b'cashier_session_report.html:CLOSED'
    assert FinanceServiceStub.last_instance.calls == [
        ('get_cashier_session_register', '2026-07-01', '2026-07-31', 'CLOSED', None),
    ]


def test_finance_cashier_session_report_forwards_cashier_filter(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(finance_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(finance_routes, "FinanceService", FinanceServiceStub)
    monkeypatch.setattr(
        finance_routes, "render_template",
        lambda template, **context: f"{template}:{context['cashier_user_id']}",
    )

    response = client.get('/admin/finance/reports/cashier-sessions?cashier_user_id=14')

    assert response.status_code == 200
    assert response.data == b'cashier_session_report.html:14'
    assert FinanceServiceStub.last_instance.calls == [
        ('get_cashier_session_register', None, None, None, 14),
    ]


def test_cashier_session_report_template_preserves_cashier_filter():
    template = (Path(__file__).resolve().parents[1] / 'templates' / 'cashier_session_report.html').read_text(encoding='utf-8')

    assert 'name="cashier_user_id"' in template
    assert 'value="{{ cashier_user_id }}"' in template


def test_finance_authorize_voucher_route_passes_source_account_to_service(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(finance_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(finance_routes, "FinanceService", FinanceServiceStub)

    response = client.post(
        "/admin/finance/vouchers/17/authorize",
        data={"source_account_id": "21"},
    )

    assert response.status_code == 302
    assert FinanceServiceStub.last_instance.calls == [
        ("authorize_voucher", 17, 10, 21),
    ]


def test_finance_manage_vouchers_route_rejects_invalid_account_id_before_service_call(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(finance_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(finance_routes, "FinanceService", FinanceServiceStub)
    monkeypatch.setattr(finance_routes, "ProcurementService", ProcurementServiceStub)
    monkeypatch.setattr(finance_routes, "render_template", lambda template, **context: f"{template}:{len(context['vouchers'])}:{len(context['accounts'])}:{len(context['suppliers'])}:{len(context['pending_pos'])}")

    response = client.post(
        "/admin/finance/vouchers",
        data={"payee_name": "Vendor A", "amount": "1500.00", "account_id": "abc"},
    )

    assert response.status_code == 200
    assert b"manage_vouchers.html:1:1:1:1" in response.data
    assert all(call[0] != "create_voucher" for call in FinanceServiceStub.last_instance.calls)
    with client.session_transaction() as session:
        assert session.get("_flashes")[-1] == ("error", "account_id is required and must be a valid integer.")


def test_finance_manage_budgets_route_rejects_invalid_fiscal_year_before_service_call(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(finance_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(finance_routes, "FinanceService", FinanceServiceStub)
    monkeypatch.setattr(finance_routes, "render_template", lambda template, **context: f"{template}:{len(context['budgets'])}:{len(context['accounts'])}")

    response = client.post(
        "/admin/finance/budgets",
        data={"account_id": "1", "amount": "120000.00", "fiscal_year": "bad-year"},
    )

    assert response.status_code == 200
    assert b"manage_budgets.html:1:1" in response.data
    assert all(call[0] != "upsert_budget" for call in FinanceServiceStub.last_instance.calls)
    with client.session_transaction() as session:
        assert session.get("_flashes")[-1] == ("error", "fiscal_year is required and must be a valid integer.")


def test_finance_authorize_voucher_route_rejects_invalid_source_account_id(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(finance_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(finance_routes, "FinanceService", FinanceServiceStub)

    response = client.post(
        "/admin/finance/vouchers/17/authorize",
        data={"source_account_id": "not-a-number"},
    )

    assert response.status_code == 302
    assert FinanceServiceStub.last_instance.calls == []
    with client.session_transaction() as session:
        assert session.get("_flashes")[-1] == ("error", "source_account_id must be a valid integer.")


def test_fees_import_mpesa_route_rejects_invalid_file_type(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)

    response = client.post(
        "/api/fees/import-mpesa",
        data={"file": (io.BytesIO(b"not,csv"), "statement.txt")},
        content_type="multipart/form-data",
    )

    assert response.status_code == 400
    assert response.json == {"success": False, "message": "Invalid file format. Upload CSV"}


def test_fees_import_mpesa_route_rejects_csv_parse_errors_with_400(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)

    response = client.post(
        "/api/fees/import-mpesa",
        data={"file": (io.BytesIO(b"Receipt No,Paid In\nABC,not-a-number\n"), "statement.csv")},
        content_type="multipart/form-data",
    )

    assert response.status_code == 400
    assert response.json["success"] is False
    assert response.json["message"].startswith("Error parsing CSV:")


def test_fees_import_mpesa_route_maps_service_validation_to_400(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    FeesServiceStub.import_mpesa_error = fees_routes.FeesError("Transaction batch does not belong to the active school.")
    monkeypatch.setattr(fees_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(fees_routes, "FeesService", FeesServiceStub)

    response = client.post(
        "/api/fees/import-mpesa",
        data={"file": (io.BytesIO(b"Receipt No,Paid In,Details\nABC123,1500.00,Parent Payment\n"), "statement.csv")},
        content_type="multipart/form-data",
    )

    assert response.status_code == 400
    assert response.json == {"success": False, "message": "Transaction batch does not belong to the active school."}
    assert FeesServiceStub.last_instance.calls == [
        (
            "import_mpesa_statement",
            [{
                "transaction_no": "ABC123",
                "amount": Decimal("1500.00"),
                "sender_name": "Parent Payment",
                "sender_phone": "",
                "transaction_time": None,
            }],
        )
    ]

    FeesServiceStub.import_mpesa_error = None


def test_fees_assign_waiver_route_rejects_invalid_admno_before_service_call(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(fees_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(fees_routes, "FeesService", FeesServiceStub)

    response = client.post(
        "/fees/waiver/assign",
        data={"admno": "bad", "category_id": "2", "year_id": "2026", "term_id": "3"},
    )

    assert response.status_code == 302
    assert FeesServiceStub.last_instance.calls == []
    with client.session_transaction() as session:
        assert session.get("_flashes")[-1] == ("error", "admno is required and must be a valid integer.")


def test_fees_assign_waiver_route_forwards_selected_voteheads(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(fees_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(fees_routes, "FeesService", FeesServiceStub)

    response = client.post(
        "/fees/waiver/assign",
        data={
            "admno": "1001", "category_id": "2", "year_id": "2026", "term_id": "3",
            "votehead_ids": ["7", "8"],
        },
    )

    assert response.status_code == 302
    assert FeesServiceStub.last_instance.calls == [
        ("assign_waiver_to_student", 1001, 2, 2026, 3, 10, [7, 8]),
    ]


def test_fees_assign_waiver_route_forwards_group_assignment(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(fees_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(fees_routes, "FeesService", FeesServiceStub)

    response = client.post(
        "/fees/waiver/assign",
        data={
            "student_group_id": "3", "category_id": "2", "year_id": "2026", "term_id": "3",
            "votehead_ids": ["7", "8"],
        },
    )

    assert response.status_code == 302
    assert FeesServiceStub.last_instance.calls == [
        ("assign_waiver_to_student_group", 3, 2, 2026, 3, 10, [7, 8]),
    ]


def test_fees_collect_route_rejects_invalid_amount_before_service_call(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(fees_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(fees_routes, "FeesService", FeesServiceStub)
    monkeypatch.setattr(fees_routes, "ClassManagementService", ClassServiceStub)
    monkeypatch.setattr(fees_routes, "render_template", lambda template, **context: f"{template}:{len(context['years'])}:{len(context['terms'])}")

    response = client.post(
        "/admin/fees/collect",
        data={"admno": "1001", "amount": "bad", "mode": "CASH", "year_id": "2026", "term_id": "3"},
    )

    assert response.status_code == 200
    assert b"collect_fees.html:1:1" in response.data
    assert all(call[0] != "record_payment" for call in FeesServiceStub.last_instance.calls)
    with client.session_transaction() as session:
        assert session.get("_flashes")[-1] == ("error", "amount must be a valid number.")


def test_collect_fees_template_declares_accessible_cashier_shortcuts():
    template = (Path(__file__).resolve().parents[1] / 'templates' / 'collect_fees.html').read_text(encoding='utf-8')

    assert 'aria-keyshortcuts="Control+K"' in template
    assert 'aria-keyshortcuts="F9 Control+P"' in template
    assert 'aria-keyshortcuts="Control+Shift+P"' in template
    assert 'aria-keyshortcuts="Control+N"' in template
    assert 'aria-keyshortcuts="Escape"' in template
    assert "event.key.toLowerCase() === 'p' && event.shiftKey" in template
    assert "event.key.toLowerCase() === 'p' && !event.shiftKey" in template


def test_collect_fees_template_previews_manual_allocations_before_priority_remainder():
    template = (Path(__file__).resolve().parents[1] / 'templates' / 'collect_fees.html').read_text(encoding='utf-8')

    assert "manualAmounts = new Map(" in template
    assert "const manualDeduction = Math.min(manualAmount, item.amount, pool);" in template
    assert "const remainingOutstanding = item.amount - manualDeduction;" in template
    assert "priorityDeduction = Math.min(pool, remainingOutstanding);" in template
    assert "addEventListener('input', refreshProjectedPreview)" in template


def test_collect_fees_template_validates_manual_allocation_limits_before_posting():
    template = (Path(__file__).resolve().parents[1] / 'templates' / 'collect_fees.html').read_text(encoding='utf-8')

    assert 'id="manualAllocationError"' in template
    assert "function getManualAllocationError(receiptAmount)" in template
    assert "return 'A manual allocation cannot exceed that votehead outstanding balance.';" in template
    assert "return 'Manual allocations cannot exceed the receipt amount.';" in template
    assert "const manualAllocationMessage = showManualAllocationError(payload.amount);" in template


def test_collect_fees_template_shows_posted_allocations_in_receipt_preview():
    template = (Path(__file__).resolve().parents[1] / 'templates' / 'collect_fees.html').read_text(encoding='utf-8')

    assert 'id="m_allocationSection"' in template
    assert 'id="m_allocationList"' in template
    assert "(data.allocations || []).forEach(allocation =>" in template
    assert "allocationSection.classList.toggle('hidden', !allocationList.children.length);" in template


def test_collect_fees_ledger_renders_credit_notes_as_credits():
    template = (Path(__file__).resolve().parents[1] / 'templates' / 'collect_fees.html').read_text(encoding='utf-8')

    assert "entry.type === 'PAYMENT' || entry.type === 'CREDIT'" in template
    assert "entry.type === 'ADJUSTMENT' && (entry.description || '').startsWith('CREDIT NOTE:')" in template


def test_collect_fees_term_summary_shows_auditable_movement_categories():
    template = (Path(__file__).resolve().parents[1] / 'templates' / 'collect_fees.html').read_text(encoding='utf-8')

    for heading in ('Debits', 'Credits', 'Waivers', 'Refunds'):
        assert f'>{heading}</th>' in template
    for field in ('row.debits', 'row.credits', 'row.waivers', 'row.refunds'):
        assert f'formatCurrency({field})' in template


def test_fee_refund_templates_expose_required_audit_fields_and_entry_points():
    template_root = Path(__file__).resolve().parents[1] / 'templates'
    refund_template = (template_root / 'manage_fee_refunds.html').read_text(encoding='utf-8')
    dashboard_template = (template_root / 'fees_dashboard.html').read_text(encoding='utf-8')
    collect_template = (template_root / 'collect_fees.html').read_text(encoding='utf-8')

    for field in ('admno', 'votehead_id', 'amount', 'refund_method', 'refund_reference', 'reason'):
        assert f'name="{field}"' in refund_template
    assert "url_for('fees.manage_fee_refunds')" in dashboard_template
    assert "url_for('fees.manage_fee_refunds')" in collect_template


def test_collect_fees_template_uses_category_replacement_preflight_before_posting():
    template = (Path(__file__).resolve().parents[1] / 'templates' / 'collect_fees.html').read_text(encoding='utf-8')

    assert 'id="openCategoryCorrection"' in template
    assert 'id="categoryCorrectionModal"' in template
    assert 'id="categoryCorrectionClass"' in template
    assert '/api/fees/category-change-preflight?admno=${encodeURIComponent(activeStudentContext.admno)}' in template
    assert "document.getElementById('yearId').value" in template
    assert 'classInfo.academic_year_id' in template
    assert '/replace-category-invoice' in template
    assert 'new URLSearchParams(new FormData(form))' in template


def test_collect_fees_template_posts_individual_standard_and_manual_invoices():
    template = (Path(__file__).resolve().parents[1] / 'templates' / 'collect_fees.html').read_text(encoding='utf-8')

    assert 'id="openIndividualInvoice"' in template
    assert 'id="individualInvoiceModal"' in template
    assert 'name="invoice_mode" value="STANDARD"' in template
    assert 'name="invoice_mode" value="MANUAL"' in template
    assert 'id="individualInvoiceVotehead"' in template
    assert '/admin/fees/student/${activeStudentContext.admno}/invoice' in template


def test_collect_fees_template_renders_selected_student_finance_timeline():
    template = (Path(__file__).resolve().parents[1] / 'templates' / 'collect_fees.html').read_text(encoding='utf-8')

    assert 'id="financeTimelineCard"' in template
    assert 'id="financeTimelineList"' in template
    assert 'function renderFinanceTimeline(admno)' in template
    assert '/api/fees/timeline?admno=${encodeURIComponent(admno)}&limit=50' in template


def test_fee_structure_templates_use_blueprint_qualified_endpoints():
    template_root = Path(__file__).resolve().parents[1] / 'templates'
    template_names = (
        'manage_fee_structures.html',
        'fee_structure_overview.html',
        'create_yearly_fee_structure.html',
        'edit_fee_structure.html',
        'fee_structure_card.html',
        'bulk_invoice.html',
        'bulk_debit_term.html',
        'fees_dashboard.html',
        'fee_receipts_register.html',
        'base.html',
        'admin_rollup.html',
        'bulk_post_fees.html',
        'edit_fee_receipt.html',
        'index.html',
        'manage_student_groups.html',
        'manage_voteheads.html',
        'payment_reallocation.html',
        'print_fee_receipt.html',
        'student_profile.html',
    )
    unqualified_endpoints = (
        'fees_dashboard', 'manage_fee_structures', 'fee_structures_overview',
        'create_yearly_fee_structure_route', 'fee_structure_card',
        'edit_fee_structure', 'copy_fee_structure', 'fee_structure_download',
        'bulk_invoice', 'bulk_debit_term',
        'collect_fees', 'manage_voteheads', 'manage_student_groups',
        'reallocate_fee_payment', 'bulk_post_fees', 'fee_receipts_register',
        'admin_fees_rollup', 'fees_collection_report', 'fee_balances_report',
        'print_fee_receipt', 'edit_fee_receipt',
    )

    for template_name in template_names:
        template = (template_root / template_name).read_text(encoding='utf-8')
        for endpoint in unqualified_endpoints:
            assert f"url_for('{endpoint}'" not in template


def test_receipts_register_links_completed_receipts_to_audited_transfer_form():
    register_template = (Path(__file__).resolve().parents[1] / 'templates' / 'fee_receipts_register.html').read_text(encoding='utf-8')
    transfer_template = (Path(__file__).resolve().parents[1] / 'templates' / 'payment_reallocation.html').read_text(encoding='utf-8')

    assert "url_for('fees.reallocate_fee_payment', reference_no=record.reference_number, from_admno=record.admno)" in register_template
    assert 'title="Transfer receipt"' in register_template
    assert "request.args.get('reference_no', '')" in transfer_template
    assert "request.args.get('from_admno', '')" in transfer_template


def test_collect_fees_template_reports_unexpected_post_response_safely():
    template = (Path(__file__).resolve().parents[1] / 'templates' / 'collect_fees.html').read_text(encoding='utf-8')

    assert "'X-CSRFToken': document.querySelector('#paymentForm input[name=\"csrf_token\"]').value" in template
    assert 'const responseText = await res.text();' in template
    assert 'The server returned an unexpected response (${res.status}). Please try again later.' in template


def test_fees_workspaces_link_to_cashier_setup_controls():
    template_root = Path(__file__).resolve().parents[1] / 'templates'
    endpoint_references = (
        "url_for('finance.manage_payment_mode_receiving_accounts')",
        "url_for('finance.manage_cashier_sessions')",
    )

    for template_name in ('collect_fees.html', 'fees_dashboard.html'):
        template = (template_root / template_name).read_text(encoding='utf-8')
        for endpoint_reference in endpoint_references:
            assert endpoint_reference in template


def test_fee_structure_download_returns_pdf_attachment(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(fees_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(fees_routes, "FeesService", FeesServiceStub)
    monkeypatch.setattr(fees_routes, "ClassManagementService", ClassServiceStub)
    monkeypatch.setattr(
        fees_routes,
        "_build_fee_structure_card_context",
        lambda *_args: {"year_id": 2026, "data": {}, "terms": [], "years": [], "class_groups": {}, "all_classes": [],
                        "group_code": "Grade 7-9", "class_id": None, "category": "Day", "selected_label": "Grade 7-9", "is_locked": False},
    )
    monkeypatch.setattr(fees_routes, "render_template", lambda template, **context: f"{template}:{context['is_pdf']}")
    monkeypatch.setattr(fees_routes, "_render_fee_structure_pdf", lambda html, base_url: b"%PDF-test")

    response = client.get('/admin/fees/structures/download?year_id=2026&group_code=Grade%207-9&category=Day')

    assert response.status_code == 200
    assert response.data == b"%PDF-test"
    assert response.headers['Content-Type'] == 'application/pdf'
    assert response.headers['Content-Disposition'] == 'attachment; filename=fee-structure-2026.pdf'


def test_bulk_invoice_forwards_standard_and_votehead_specific_requests(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(fees_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(fees_routes, "FeesService", FeesServiceStub)
    monkeypatch.setattr(fees_routes, "ClassManagementService", ClassServiceStub)

    standard_response = client.post('/admin/fees/invoice', data={
        'class_ids': ['14', '15'], 'year_id': '2026', 'term_id': '3',
    })
    standard_call = next(call for call in FeesServiceStub.last_instance.calls if call[0] == 'bulk_invoice_classes')

    assert standard_response.status_code == 200
    assert standard_call == (
        'bulk_invoice_classes', [14, 15], 2026, 3, 10, None, None, None, None, None
    )

    specific_response = client.post('/admin/fees/invoice', data={
        'class_ids': ['14'], 'year_id': '2026', 'term_id': '3',
        'specific_votehead_id': '4', 'specific_amount': '1250.50',
    })
    specific_call = next(call for call in FeesServiceStub.last_instance.calls if call[0] == 'bulk_invoice_classes')

    assert specific_response.status_code == 200
    assert specific_call == (
        'bulk_invoice_classes', [14], 2026, 3, 10, 4, Decimal('1250.50'),
        None, None, None,
    )


def test_bulk_invoice_forwards_sponsor_category_and_stream_filters(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(fees_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(fees_routes, "FeesService", FeesServiceStub)
    monkeypatch.setattr(fees_routes, "ClassManagementService", ClassServiceStub)

    response = client.post('/admin/fees/invoice', data={
        'class_ids': ['14'], 'year_id': '2026', 'term_id': '3',
        'sponsor_id': '8', 'student_category': 'Day', 'stream_code': 'A',
    })
    invoice_call = next(
        call for call in FeesServiceStub.last_instance.calls
        if call[0] == 'bulk_invoice_classes'
    )

    assert response.status_code == 200
    assert invoice_call == (
        'bulk_invoice_classes', [14], 2026, 3, 10, None, None, 8, 'Day', 'A'
    )


def test_bulk_invoice_rejects_incomplete_votehead_selection_without_posting(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(fees_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(fees_routes, "FeesService", FeesServiceStub)
    monkeypatch.setattr(fees_routes, "ClassManagementService", ClassServiceStub)

    response = client.post('/admin/fees/invoice', data={
        'class_ids': ['14'], 'year_id': '2026', 'term_id': '3', 'specific_votehead_id': '4',
    })

    assert response.status_code == 200
    assert not any(call[0] == 'bulk_invoice_classes' for call in FeesServiceStub.last_instance.calls)
    assert b'Select both a votehead and amount for votehead-specific invoicing.' in response.data


def test_individual_invoice_route_posts_standard_and_manual_modes(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(fees_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(fees_routes, "FeesService", FeesServiceStub)

    standard_response = client.post('/admin/fees/student/1001/invoice', data={
        'year_id': '2026', 'term_id': '3', 'invoice_mode': 'STANDARD',
    })
    assert standard_response.status_code == 200
    assert standard_response.json == {'success': True, 'ledger_ids': [91]}
    assert FeesServiceStub.last_instance.calls == [
        ('get_student_fee_structure', '1001', 3),
        ('invoice_student', '1001', 2026, 3, 81, 10, None),
    ]

    manual_response = client.post('/admin/fees/student/1001/invoice', data={
        'year_id': '2026', 'term_id': '3', 'invoice_mode': 'MANUAL',
        'votehead_id': '4', 'amount': '1250.50',
    })
    assert manual_response.status_code == 200
    assert FeesServiceStub.last_instance.calls == [
        ('invoice_student', '1001', 2026, 3, 0, 10, [{'votehead_id': 4, 'amount': Decimal('1250.50')}]),
    ]


def test_bulk_debit_requires_classes_before_posting(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(fees_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(fees_routes, "FeesService", FeesServiceStub)
    monkeypatch.setattr(fees_routes, "ClassManagementService", ClassServiceStub)

    response = client.post('/admin/fees/bulk_debit', data={'year_id': '2026', 'term_id': '3'}, follow_redirects=True)

    assert response.status_code == 200
    assert not any(call[0] == 'bulk_invoice_classes' for call in FeesServiceStub.last_instance.calls)
    assert b'Select at least one class.' in response.data


def test_receipt_lifecycle_report_includes_audit_correlation_and_replacement_links():
    template = (Path(__file__).resolve().parents[1] / 'templates' / 'receipt_lifecycle_report.html').read_text(encoding='utf-8')

    assert 'record.replacement_payment_id' in template
    assert 'record.replacement_receipt_no' in template
    assert 'record.replacement_reference_number' in template
    assert 'record.correlation_id' in template
    assert 'Transfer Source' in template
    assert 'Transfer Destination' in template
    assert 'record.transfer.from_admno if record.transfer else' in template
    assert 'record.transfer.to_admno if record.transfer else' in template
    assert 'colspan="11"' in template
    assert 'name="academic_year_id"' in template
    assert 'name="term_id"' in template


def test_reallocation_report_includes_period_selectors():
    template = (Path(__file__).resolve().parents[1] / 'templates' / 'fee_reallocation_report.html').read_text(encoding='utf-8')

    assert 'name="academic_year_id"' in template
    assert 'name="term_id"' in template
    assert '{% if not academic_year_id %}disabled{% endif %}' in template


def test_invoice_replacement_report_includes_period_selectors():
    template = (Path(__file__).resolve().parents[1] / 'templates' / 'fee_invoice_replacement_report.html').read_text(encoding='utf-8')

    assert 'name="academic_year_id"' in template
    assert 'name="term_id"' in template
    assert '{% if not academic_year_id %}disabled{% endif %}' in template


def test_fee_ledger_summary_report_includes_period_selectors():
    template = (Path(__file__).resolve().parents[1] / 'templates' / 'fee_ledger_summary_report.html').read_text(encoding='utf-8')

    assert 'name="academic_year_id"' in template
    assert 'name="term_id"' in template
    assert '{% if not academic_year_id %}disabled{% endif %}' in template


def test_fee_revenue_analysis_report_includes_period_selectors():
    template = (Path(__file__).resolve().parents[1] / 'templates' / 'fee_revenue_analysis_report.html').read_text(encoding='utf-8')

    assert 'name="academic_year_id"' in template
    assert 'name="term_id"' in template
    assert '{% if not academic_year_id %}disabled{% endif %}' in template


def test_fee_waiver_report_includes_period_selectors():
    template = (Path(__file__).resolve().parents[1] / 'templates' / 'fee_waiver_report.html').read_text(encoding='utf-8')

    assert 'name="academic_year_id"' in template
    assert 'name="term_id"' in template
    assert '{% if not academic_year_id %}disabled{% endif %}' in template


def test_fees_collect_route_forwards_manual_allocations_for_ajax_post(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(fees_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(fees_routes, "FeesService", FeesServiceStub)
    monkeypatch.setattr(fees_routes, "ClassManagementService", ClassServiceStub)

    response = client.post(
        "/admin/fees/collect",
        json={
            "admno": 1001,
            "amount": "1500.00",
            "mode": "MPESA",
            "reference": " QWE123 ",
            "bank": "",
            "date": "2026-04-03",
            "year_id": 2026,
            "term_id": 3,
            "allocation_mode": "MANUAL",
            "manual_allocations": [{"votehead_id": 4, "amount": "1000.00"}],
        },
    )

    assert response.status_code == 200
    assert response.json == {
        "success": True,
        "message": "Payment received. Receipt No: RCP-2026-00077",
        "receipt_no": "RCP-2026-00077",
        "payment_id": 77,
        "balance": 250.0,
        "allocations": [{"votehead_id": 4, "amount": 1000.0}],
    }
    assert FeesServiceStub.last_instance.calls == [
        (
            "record_payment", 1001, Decimal("1500.00"), "MPESA", "QWE123", "", "2026-04-03",
            2026, 3, 10, "MANUAL", [{"votehead_id": 4, "amount": "1000.00"}],
        )
    ]


def test_fees_collect_route_hides_unexpected_posting_errors(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(fees_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(fees_routes, "FeesService", FeesServiceStub)
    monkeypatch.setattr(fees_routes, "ClassManagementService", ClassServiceStub)
    FeesServiceStub.record_payment_error = RuntimeError("database password exposed")

    response = client.post(
        "/admin/fees/collect",
        json={
            "admno": 1001,
            "amount": "1500.00",
            "mode": "CASH",
            "reference": "RCP-001",
            "date": "2026-08-07",
            "year_id": 2026,
            "term_id": 3,
        },
    )

    assert response.status_code == 500
    assert response.json == {
        "success": False,
        "message": "Unable to post the payment. Please try again later.",
    }
    FeesServiceStub.record_payment_error = None


def test_fees_collect_route_hides_workspace_initialization_traceback(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(fees_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(fees_routes, "FeesService", FeesServiceStub)
    monkeypatch.setattr(fees_routes, "ClassManagementService", ClassServiceStub)
    monkeypatch.setattr(ClassServiceStub, "get_all_academic_years_error", RuntimeError("database password exposed"), raising=False)

    response = client.get("/admin/fees/collect")

    assert response.status_code == 500
    assert response.data == b"Unable to load the bursar workspace. Please try again later."
    assert b"database password exposed" not in response.data
    assert b"Traceback" not in response.data


def test_fees_student_context_returns_ledger_outstanding_voteheads(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(fees_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(fees_routes, "FeesService", FeesServiceStub)
    monkeypatch.setattr(fees_routes, "ClassManagementService", ClassServiceStub)
    monkeypatch.setattr(students_services, "StudentService", StudentServiceStub)
    monkeypatch.setattr(ClassServiceStub, "get_active_classes", lambda _self: [
        {"classID": 17, "display_name": "Grade 7 A", "academic_year_id": 2026, "stream_code": "A"},
        {"classID": 18, "display_name": "Grade 7 B", "academic_year_id": 2026, "stream_code": "B"},
    ])

    response = client.get("/api/fees/student-context?admno=1001")

    assert response.status_code == 200
    assert response.json["success"] is True
    assert response.json["admno"] == 1001
    assert response.json["stream"] == "A"
    assert response.json["class_id"] == 17
    assert response.json["available_classes"][1]["classID"] == 18
    assert response.json["student_group"] == "Scholarship"
    assert response.json["student_group_id"] == 3
    assert response.json["available_student_groups"] == [
        {"id": 3, "name": "Scholarship"}, {"id": 7, "name": "Boarding Support"}
    ]
    assert response.json["outstanding_balance"] == 850.0
    assert response.json["structure_items"] == [
        {"votehead_id": 4, "votehead_name": "Tuition", "amount": 1500.0, "priority": 1}
    ]
    assert response.json["outstanding_voteheads"] == [
        {"votehead_id": 4, "votehead_name": "Tuition", "amount": 850.0, "priority": 1}
    ]
    assert response.json["financial_alerts"] == []
    assert response.json["term_summary"] == {
        "charges": 1500.0,
        "debits": 0.0,
        "payments": 650.0,
        "credits": 0.0,
        "net_due": 850.0,
        "opening_balance": 0.0,
    }
    assert response.json["term_invoices"] == [
        {"reference_no": "INV-1001-2026-3", "issued_on": "2026-01-15", "amount": 1500.0, "item_count": 1}
    ]
    assert ("get_outstanding_voteheads", 1001) in FeesServiceStub.last_instance.calls


def test_fees_duplicate_payment_preflight_returns_tenant_scoped_result(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(fees_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(fees_routes, "FeesService", FeesServiceStub)

    clear_response = client.get("/api/fees/payment-duplicate?mode=mpesa&reference=QWE123")

    assert clear_response.status_code == 200
    assert clear_response.json == {"duplicate": False}
    assert FeesServiceStub.last_instance.calls == [("find_duplicate_payment", "MPESA", "QWE123")]

    FeesServiceStub.duplicate_payment = {
        "id": 77,
        "admno": 1001,
        "amount": Decimal("1500.00"),
        "payment_date": "2026-07-30",
        "receipt_no": "RCP-2026-00077",
    }
    duplicate_response = client.get("/api/fees/payment-duplicate?mode=MPESA&reference=QWE123")

    assert duplicate_response.status_code == 200
    assert duplicate_response.json == {
        "duplicate": True,
        "payment": {
            "id": 77,
            "admno": 1001,
            "amount": 1500.0,
            "payment_date": "2026-07-30",
            "receipt_no": "RCP-2026-00077",
        },
    }
    FeesServiceStub.duplicate_payment = None


def test_fees_allocation_template_api_loads_and_saves_for_admin(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(fees_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(fees_routes, "FeesService", FeesServiceStub)
    FeesServiceStub.allocation_templates = [{"id": 4, "name": "Tuition First", "items": []}]

    get_response = client.get("/api/fees/allocation-templates")
    post_response = client.post(
        "/api/fees/allocation-templates",
        json={"name": "Boarding Split", "allocations": [{"votehead_id": 4, "amount": 1000}]},
    )

    assert get_response.status_code == 200
    assert get_response.json == {"templates": [{"id": 4, "name": "Tuition First", "items": []}]}
    assert post_response.status_code == 201
    assert post_response.json == {
        "success": True,
        "template": {"id": 9, "name": "Boarding Split", "items": [{"votehead_id": 4, "amount": 1000}]},
    }
    assert FeesServiceStub.last_instance.calls == [
        ("create_allocation_template", "Boarding Split", [{"votehead_id": 4, "amount": 1000}], 10),
    ]
    FeesServiceStub.allocation_templates = []


def test_fees_allocation_template_api_blocks_non_admin_save(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    with client.session_transaction() as session:
        session["is_admin"] = False

    response = client.post(
        "/api/fees/allocation-templates",
        json={"name": "Boarding Split", "allocations": [{"votehead_id": 4, "amount": 1000}]},
    )

    assert response.status_code == 403
    assert response.json == {"success": False, "message": "Administrator access is required."}


def test_fees_student_context_returns_blocked_credit_alerts(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(fees_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(fees_routes, "FeesService", FeesServiceStub)
    monkeypatch.setattr(fees_routes, "ClassManagementService", ClassServiceStub)
    monkeypatch.setattr(students_services, "StudentService", StudentServiceStub)
    monkeypatch.setattr(
        StudentServiceStub,
        "get_student_by_admno",
        lambda self, admno: {"AdmNo": admno, "FName": "Ada", "SName": "Lovelace", "blocked": "YES"},
    )
    monkeypatch.setattr(FeesServiceStub, "get_student_balance", lambda self, admno: Decimal("-250.00"))

    response = client.get("/api/fees/student-context?admno=1001")

    assert response.status_code == 200
    assert response.json["financial_alerts"] == [
        {
            "code": "BLOCKED_ACCOUNT",
            "severity": "warning",
            "message": "This student account is blocked. Confirm the account status before posting.",
        },
        {
            "code": "CREDIT_BALANCE",
            "severity": "info",
            "message": "This student has a credit balance of KES 250.00.",
        },
    ]


def test_fees_student_context_hides_internal_errors(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(fees_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(fees_routes, "FeesService", FeesServiceStub)
    monkeypatch.setattr(fees_routes, "ClassManagementService", ClassServiceStub)
    monkeypatch.setattr(students_services, "StudentService", StudentServiceStub)
    monkeypatch.setattr(
        FeesServiceStub,
        "get_student_balance",
        lambda self, admno: (_ for _ in ()).throw(RuntimeError("database password exposed")),
    )

    response = client.get("/api/fees/student-context?admno=1001")

    assert response.status_code == 500
    assert response.json == {
        "success": False,
        "message": "Unable to load the student financial context. Please try again later.",
    }


def test_fees_bulk_post_route_reports_malformed_rows_explicitly(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(fees_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(fees_routes, "FeesService", FeesServiceStub)

    response = client.post(
        "/admin/fees/bulk_post",
        data={
            "file": (
                io.BytesIO(
                    b"admno,amount,mode,reference,bank,date,year_id,term_id\n"
                    b"1001,1500.00,CASH,REF-1,Equity,2026-04-03,2026,2\n"
                    b"1002,bad,CASH,REF-2,Equity,2026-04-03,2026,2\n"
                ),
                "bulk-post.csv",
            )
        },
        content_type="multipart/form-data",
    )

    assert response.status_code == 302
    assert FeesServiceStub.last_instance.calls == [
        (
            "record_payment", 1001, Decimal("1500.00"), "CASH", "REF-1", "Equity", "2026-04-03",
            2026, 2, 10, "AUTOMATIC", None,
        ),
    ]
    with client.session_transaction() as session:
        flashes = session.get("_flashes")
        assert ("success", "Bulk posting complete. Posted: 1") in flashes
        assert any(
            category == "error" and "Bulk posting encountered 1 row error(s). Row 3: amount must be a valid number." in message
            for category, message in flashes
        )


def test_transport_manage_buses_route_rejects_invalid_capacity_before_service_call(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(transport_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(transport_routes, "TransportService", TransportServiceStub)
    monkeypatch.setattr(transport_routes, "render_template", lambda template, **context: f"{template}:{len(context['buses'])}")

    response = client.post(
        "/fleet/buses",
        data={"reg_no": "KAA 123A", "model": "Isuzu", "capacity": "bad", "current_mileage": "12000", "driver_name": "Jane"},
    )

    assert response.status_code == 200
    assert b"manage_buses.html:1" in response.data
    assert TransportServiceStub.last_instance.calls == [("get_buses",), ("get_transport_staff",)]
    with client.session_transaction() as session:
        assert session.get("_flashes")[-1] == ("error", "capacity is required and must be a valid integer.")


def test_transport_delete_bus_route_maps_service_validation_to_flash(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    TransportServiceStub.delete_bus_error = ValueError("Bus not found for the active school.")
    monkeypatch.setattr(transport_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(transport_routes, "TransportService", TransportServiceStub)

    response = client.post("/fleet/delete_bus/99")

    assert response.status_code == 302
    assert TransportServiceStub.last_instance.calls == [("delete_bus", 99)]
    with client.session_transaction() as session:
        assert session.get("_flashes")[-1] == ("error", "Bus not found for the active school.")

    TransportServiceStub.delete_bus_error = None


@pytest.mark.parametrize(
    ("path", "expected_text"),
    [
        ("/fleet/fleet_dashboard", b"Fleet Management Dashboard"),
        ("/fleet/buses", b"Manage School Buses"),
        ("/fleet/record_service", b"Record Bus Service"),
        ("/fleet/service_register", b"Service Register"),
        ("/fleet/issue_fuel", b"Issue Fuel Voucher"),
        ("/fuel/voucher_register", b"Fuel Voucher & Invoice Register"),
        ("/fleet/service_reminders", b"Upcoming Service Reminders"),
    ],
)
def test_transport_core_pages_render_without_template_errors(client, db_session, monkeypatch, path, expected_text):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(transport_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(transport_routes, "TransportService", TransportServiceStub)

    response = client.get(path)

    assert response.status_code == 200
    assert expected_text in response.data


def test_procurement_create_requisition_route_rejects_invalid_department_id_before_service_call(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(procurement_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(procurement_routes, "ProcurementService", ProcurementServiceStub)
    monkeypatch.setattr(procurement_routes, "render_template", lambda template, **context: f"{template}:{len(context['depts'])}:{len(context['academic_years'])}")

    response = client.post(
        "/admin/procurement/requisition/create",
        data={"department_id": "bad", "description[]": ["Printer"], "quantity[]": ["2"], "price[]": ["45000"], "justification": "Office"},
    )

    assert response.status_code == 200
    assert b"create_requisition.html:1:1" in response.data
    assert all(call[0] != "create_requisition" for call in ProcurementServiceStub.last_instance.calls)
    with client.session_transaction() as session:
        assert session.get("_flashes")[-1] == ("error", "department_id is required and must be a valid integer.")


def test_procurement_convert_requisition_route_rejects_invalid_supplier_id(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(procurement_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(procurement_routes, "ProcurementService", ProcurementServiceStub)

    response = client.post(
        "/admin/procurement/requisition/12/convert",
        data={"supplier_id": "bad"},
    )

    assert response.status_code == 302
    assert ProcurementServiceStub.last_instance.calls == []
    with client.session_transaction() as session:
        assert session.get("_flashes")[-1] == ("error", "supplier_id is required and must be a valid integer.")


def test_procurement_manage_budgets_route_rejects_invalid_amount_before_service_call(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(procurement_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(procurement_routes, "ProcurementService", ProcurementServiceStub)
    monkeypatch.setattr(procurement_routes, "render_template", lambda template, **context: f"{template}:{len(context['budgets'])}:{len(context['departments'])}:{len(context['academic_years'])}:{context['current_year_id']}")

    response = client.post(
        "/admin/procurement/budgets",
        data={"department_id": "2", "category": "General", "allocated_amount": "bad"},
    )

    assert response.status_code == 200
    assert b"procurement_budgets.html:1:1:1:2026" in response.data
    assert all(call[0] != "set_budget" for call in ProcurementServiceStub.last_instance.calls)
    with client.session_transaction() as session:
        assert session.get("_flashes")[-1] == ("error", "allocated_amount must be a valid number.")


def test_procurement_po_payment_route_rejects_invalid_source_account_id(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(procurement_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(procurement_routes, "ProcurementService", ProcurementServiceStub)

    response = client.post(
        "/admin/procurement/po/44/pay",
        data={"amount": "2500.00", "payment_mode": "BANK", "reference_no": "BANK-1", "payment_date": "2026-04-01", "source_account_id": "bad"},
    )

    assert response.status_code == 302
    assert ProcurementServiceStub.last_instance.calls == []
    with client.session_transaction() as session:
        assert session.get("_flashes")[-1] == ("error", "source_account_id is required and must be a valid integer.")


def test_class_create_route_rejects_invalid_academic_year_before_service_call(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(classes_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(classes_routes, "ClassManagementService", ClassServiceStub)
    monkeypatch.setattr(classes_routes, "render_template", lambda template, **context: f"{template}:{len(context['years'])}:{len(context['groups'])}:{len(context['streams'])}")

    response = client.post(
        "/admin/classes/create",
        data={"academic_year_id": "bad", "class_group_code": "Grade 7-9", "stream_code": "A", "class_name": "Grade 7"},
    )

    assert response.status_code == 200
    assert b"create_class.html:1:1:1" in response.data
    assert all(call[0] != "create_class" for call in ClassServiceStub.last_instance.calls)
    with client.session_transaction() as session:
        assert session.get("_flashes")[-1] == ("error", "Error creating class: academic_year_id is required and must be a valid integer.")


def test_manage_academic_years_route_lists_years_for_school(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(classes_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(classes_routes, "ClassManagementService", ClassServiceStub)

    response = client.get("/admin/academic-years")

    assert response.status_code == 200
    assert b"Academic Years" in response.data
    assert b"globally unique" in response.data
    assert b"2026" in response.data
    assert ClassServiceStub.last_instance.calls == [("get_all_academic_years",)]


def test_get_classes_by_year_route_returns_current_roster_count(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(classes_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(classes_routes, "ClassManagementService", ClassServiceStub)

    response = client.get("/admin/get-classes-by-year?year_id=2026")

    assert response.status_code == 200
    assert response.get_json() == {
        "success": True,
        "classes": [{
            "classID": 14, "display_name": "Grade 7 A",
            "class_group_code": "Grade 7-9", "stream_code": "A",
            "current_student_count": 28,
        }],
    }
    assert ClassServiceStub.last_instance.calls == [("get_classes_by_year", 2026)]


def test_get_students_by_class_route_returns_school_scoped_current_roster(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(classes_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(classes_routes, "ClassManagementService", ClassServiceStub)

    response = client.get("/admin/get-students-by-class?class_id=14")

    assert response.status_code == 200
    assert response.get_json() == {
        "success": True,
        "students": [{"student_id": "A-1001", "full_name": "Ada Lovelace"}],
    }
    assert ClassServiceStub.last_instance.calls == [("get_current_students_in_class", 14)]


@pytest.mark.parametrize("class_id", ["", "bad", "1.5"])
def test_get_students_by_class_route_rejects_invalid_class_id(client, db_session, monkeypatch, class_id):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    ClassServiceStub.last_instance = None
    monkeypatch.setattr(classes_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(classes_routes, "ClassManagementService", ClassServiceStub)

    response = client.get(f"/admin/get-students-by-class?class_id={class_id}")

    assert response.status_code == 400
    assert ClassServiceStub.last_instance is None


def test_get_students_by_class_route_is_admin_only(client, db_session, monkeypatch):
    school = _create_school(db_session)
    with client.session_transaction() as session:
        session["userNo"] = 11
        session["school_id"] = school.id
        session["is_admin"] = False
        session["is_super_admin"] = False
    ClassServiceStub.last_instance = None
    monkeypatch.setattr(classes_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(classes_routes, "ClassManagementService", ClassServiceStub)

    response = client.get("/admin/get-students-by-class?class_id=14")

    assert response.status_code == 302
    assert ClassServiceStub.last_instance is None


def test_class_promotion_page_exposes_whole_class_and_selected_student_modes(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(classes_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(classes_routes, "ClassManagementService", ClassServiceStub)

    response = client.get("/admin/classes/promote")

    assert response.status_code == 200
    assert b"Entire source class" in response.data
    assert b"Selected students" in response.data
    assert b"Repeat grade" in response.data
    assert b'name="progression_type" value="PROMOTION"' in response.data
    assert b'name="progression_type" value="REPETITION"' in response.data
    assert b'href="/admin/manage_classes"' in response.data
    assert b"get-students-by-class" in response.data
    assert b"student_ids" in response.data
    assert b"Student count reflects current school-scoped allocations" in response.data


def test_class_promote_route_forwards_selected_alphanumeric_students(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    class TrackingConnection(DummyConnection):
        def __init__(self):
            self.closed = False

        def close(self):
            self.closed = True

    connection = TrackingConnection()
    monkeypatch.setattr(classes_routes, "get_db_connection", lambda: connection)
    monkeypatch.setattr(classes_routes, "ClassManagementService", ClassServiceStub)

    response = client.post("/admin/classes/promote", data={
        "old_class_id": "14",
        "new_class_id": "15",
        "promotion_scope": "selected",
        "student_ids": ["A-1001", "A-1002"],
        "notes": "Individual progression review",
    })

    assert response.status_code == 302
    assert connection.closed is True
    assert ClassServiceStub.last_instance.calls == [(
        "promote_students", 14, 15, 10, "Individual progression review", ["A-1001", "A-1002"], "PROMOTION",
    )]


def test_class_promote_route_forwards_grade_repetition_decision(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(classes_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(classes_routes, "ClassManagementService", ClassServiceStub)

    response = client.post("/admin/classes/promote", data={
        "old_class_id": "14",
        "new_class_id": "15",
        "promotion_scope": "selected",
        "progression_type": "REPETITION",
        "student_ids": ["A-1001"],
        "notes": "Academic review",
    })

    assert response.status_code == 302
    assert ClassServiceStub.last_instance.calls == [(
        "promote_students", 14, 15, 10, "Academic review", ["A-1001"], "REPETITION",
    )]


def test_class_promote_route_rejects_unknown_scope_without_promoting_whole_class(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(classes_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(classes_routes, "ClassManagementService", ClassServiceStub)

    response = client.post("/admin/classes/promote", data={
        "old_class_id": "14",
        "new_class_id": "15",
        "promotion_scope": "unexpected",
    })

    assert response.status_code == 200
    assert b"Promotion failed: Choose whether to promote the entire source class or selected students." in response.data
    assert not any(call[0] == "promote_students" for call in ClassServiceStub.last_instance.calls)


@pytest.mark.parametrize("year_id", ["bad", "1.5"])
def test_get_classes_by_year_route_rejects_non_integer_year_id(client, db_session, monkeypatch, year_id):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    ClassServiceStub.last_instance = None
    monkeypatch.setattr(classes_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(classes_routes, "ClassManagementService", ClassServiceStub)

    response = client.get(f"/admin/get-classes-by-year?year_id={year_id}")

    assert response.status_code == 400
    assert response.get_json() == {
        "success": False,
        "error": "year_id is required and must be a valid integer.",
    }
    assert ClassServiceStub.last_instance is None


def test_manage_academic_years_route_creates_year_from_admin_form(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(classes_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(classes_routes, "ClassManagementService", ClassServiceStub)

    response = client.post(
        "/admin/academic-years",
        data={
            "year": "2027",
            "name": "2027-2028",
            "start_date": "2027-01-05",
            "end_date": "2027-12-10",
            "is_current": "on",
        },
        follow_redirects=False,
    )

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/admin/academic-years")
    assert ClassServiceStub.last_instance.calls == [
        ("create_academic_year", 2027, "2027-2028", "2027-01-05", "2027-12-10", True)
    ]


def test_set_current_academic_year_route_uses_service_and_preserves_redirect(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(classes_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(classes_routes, "ClassManagementService", ClassServiceStub)

    response = client.post(
        "/admin/academic-years/17/set-current",
        follow_redirects=False,
    )

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/admin/academic-years")
    assert ClassServiceStub.last_instance.calls == [("set_current_academic_year", 17)]


def test_class_manage_streams_route_rejects_invalid_stream_id_before_service_call(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(classes_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(classes_routes, "ClassManagementService", ClassServiceStub)
    monkeypatch.setattr(classes_routes, "render_template", lambda template, **context: f"{template}:{len(context['streams'])}")

    response = client.post(
        "/admin/manage_streams",
        data={"action": "toggle", "stream_id": "bad"},
    )

    assert response.status_code == 200
    assert b"manage_streams.html:1" in response.data
    assert all(call[0] != "toggle_stream" for call in ClassServiceStub.last_instance.calls)
    with client.session_transaction() as session:
        assert session.get("_flashes")[-1] == ("error", "stream_id is required and must be a valid integer.")


def test_exams_create_route_rejects_invalid_academic_year_before_service_call(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(exams_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(exams_routes, "ExamManagementService", ExamServiceStub)
    monkeypatch.setattr(exams_routes, "ClassManagementService", ClassServiceStub)
    monkeypatch.setattr(exams_routes, "render_template", lambda template, **context: f"{template}:{len(context['years'])}:{len(context['classes'])}")

    response = client.post(
        "/admin/exams/create",
        data={"name": "Midterm", "academic_year_id": "bad", "term": "2", "class_ids": ["14"]},
    )

    assert response.status_code == 200
    assert b"create_exam.html:1:1" in response.data
    assert all(call[0] != "create_exam_series" for call in ExamServiceStub.last_instance.calls)
    with client.session_transaction() as session:
        assert session.get("_flashes")[-1] == ("error", "academic_year_id is required and must be a valid integer.")


def test_exams_create_route_passes_participating_classes_to_template(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(exams_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(exams_routes, "ExamManagementService", ExamServiceStub)
    monkeypatch.setattr(exams_routes, "ClassManagementService", ClassServiceStub)
    template_context = {}

    def capture_template(template, **context):
        template_context.update(context)
        return template

    monkeypatch.setattr(exams_routes, "render_template", capture_template)

    response = client.get("/admin/exams/create")

    assert response.status_code == 200
    assert response.data == b"create_exam.html"
    assert template_context["classes"] == [{
        "classID": 14,
        "display_name": "Grade 7 A",
        "stream_code": "A",
        "academic_year_id": 2026,
        "class_group_code": "Grade 7-9",
        "class_group": "Grade 7-9",
        "grading_scale_id": 3,
    }]
    assert len(template_context["years"]) == 1


def test_exams_create_route_requires_participating_class_before_service_call(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(exams_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(exams_routes, "ExamManagementService", ExamServiceStub)
    monkeypatch.setattr(exams_routes, "ClassManagementService", ClassServiceStub)
    monkeypatch.setattr(
        exams_routes,
        "render_template",
        lambda template, **context: f"{template}:{len(context['classes'])}",
    )

    response = client.post(
        "/admin/exams/create",
        data={"name": "Midterm", "academic_year_id": "2026", "term": "2"},
    )

    assert response.status_code == 200
    assert b"create_exam.html:1" in response.data
    assert all(call[0] != "create_exam_series" for call in ExamServiceStub.last_instance.calls)
    with client.session_transaction() as session:
        assert session.get("_flashes")[-1] == ("error", "Select at least one participating class.")


def test_exams_edit_route_updates_name_and_classes(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(exams_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(exams_routes, "ExamManagementService", ExamServiceStub)
    monkeypatch.setattr(exams_routes, "ClassManagementService", ClassServiceStub)

    response = client.post(
        "/admin/exams/4/edit",
        data={"name": "Updated Midterm", "class_ids": ["14"]},
    )

    assert response.status_code == 302
    assert ("update_exam_series", 4, "Updated Midterm", [14]) in ExamServiceStub.last_instance.calls
    with client.session_transaction() as session:
        assert session.get("_flashes")[-1] == ("success", "Exam series updated.")


def test_exams_edit_route_redirects_for_locked_series(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(ExamServiceStub, "locked", True)
    monkeypatch.setattr(exams_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(exams_routes, "ExamManagementService", ExamServiceStub)
    monkeypatch.setattr(exams_routes, "ClassManagementService", ClassServiceStub)

    response = client.get("/admin/exams/4/edit")

    assert response.status_code == 302
    assert all(call[0] != "update_exam_series" for call in ExamServiceStub.last_instance.calls)
    with client.session_transaction() as session:
        assert session.get("_flashes")[-1] == ("error", "Unlock the exam series before editing it.")


def test_inventory_manage_uniform_items_route_rejects_invalid_price_before_service_call(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(inventory_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(inventory_routes, "InventoryService", InventoryServiceStub)
    monkeypatch.setattr(inventory_routes, "render_template", lambda template, **context: f"{template}:{len(context['prices'])}:{len(context['class_groups'])}")

    response = client.post(
        "/manage_uniform_items",
        data={"item_name": "Blazer", "class_group": "Grade 1-3", "price": "bad"},
    )

    assert response.status_code == 302
    assert all(call[0] != "update_price" for call in InventoryServiceStub.last_instance.calls)
    with client.session_transaction() as session:
        assert session.get("_flashes")[-1] == ("error", "Error: price must be a valid number.")


def test_inventory_manage_uniform_items_route_updates_configured_price(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(inventory_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(inventory_routes, "InventoryService", InventoryServiceStub)

    response = client.post(
        "/manage_uniform_items",
        data={"item_name": "Blazer", "class_group": "Grade 1-3", "price": "1350.50"},
    )

    assert response.status_code == 200
    assert b"Manage Uniform Prices" in response.data
    assert ("update_price", "Blazer", "Grade 1-3", Decimal("1350.50")) in InventoryServiceStub.last_instance.calls


def test_inventory_manage_uniform_items_price_error_returns_to_price_manager(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(inventory_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(inventory_routes, "InventoryService", InventoryServiceStub)
    monkeypatch.setattr(InventoryServiceStub, "update_price_error", ValueError("Price row no longer exists."))

    response = client.post(
        "/manage_uniform_items",
        data={"item_name": "Blazer", "class_group": "Grade 1-3", "price": "1350.50"},
    )

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/manage_uniform_items")
    with client.session_transaction() as session:
        assert session.get("_flashes")[-1] == ("error", "Error: Price row no longer exists.")


def test_inventory_manage_uniform_items_route_adds_missing_class_group_price(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(inventory_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(inventory_routes, "InventoryService", InventoryServiceStub)

    response = client.post(
        "/manage_uniform_items",
        data={
            "action": "add_price", "item_name": "Blazer",
            "class_group": "Grade 4-6", "price": "900.50",
        },
    )

    assert response.status_code == 200
    assert b"Manage Uniform Prices" in response.data
    assert ("add_uniform_price", "Blazer", "Grade 4-6", Decimal("900.50")) in InventoryServiceStub.last_instance.calls


def test_inventory_manage_uniform_prices_renders_add_control_for_missing_group(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(inventory_routes, "get_db_connection", lambda: DummyConnection())

    class PartialUniformPricesServiceStub(InventoryServiceStub):
        def get_all_prices(self):
            return [{"item_name": "Blazer", "class_group": "Grade 1-3", "price": Decimal("1200.00")}]

        def get_class_groups(self):
            return [
                {"code": "G1-3", "name": "Grade 1-3"},
                {"code": "G4-6", "name": "Grade 4-6"},
            ]

    monkeypatch.setattr(inventory_routes, "InventoryService", PartialUniformPricesServiceStub)

    response = client.get("/manage_uniform_items")

    assert response.status_code == 200
    assert b"Not configured" not in response.data
    assert b'name="action" value="add_price"' in response.data
    assert b'name="item_name" value="Blazer"' in response.data
    assert b'name="class_group" value="Grade 4-6"' in response.data
    assert b"Add price" in response.data


@pytest.mark.parametrize(
    ("price", "message"),
    [
        ("NaN", "price must be a finite number."),
        ("Infinity", "price must be a finite number."),
        ("1.001", "price must use no more than two decimal places."),
    ],
)
def test_inventory_manage_uniform_items_rejects_non_money_prices(client, db_session, monkeypatch, price, message):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(inventory_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(inventory_routes, "InventoryService", InventoryServiceStub)
    monkeypatch.setattr(inventory_routes, "render_template", lambda template, **context: "rendered")

    response = client.post(
        "/manage_uniform_items",
        data={"item_name": "Blazer", "class_group": "Grade 1-3", "price": price},
    )

    assert response.status_code == 302
    assert all(call[0] != "update_price" for call in InventoryServiceStub.last_instance.calls)
    with client.session_transaction() as session:
        assert session.get("_flashes")[-1] == ("error", f"Error: {message}")


def test_inventory_manage_stock_route_rejects_invalid_quantity_before_service_call(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(inventory_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(inventory_routes, "InventoryService", InventoryServiceStub)
    monkeypatch.setattr(inventory_routes, "render_template", lambda template, **context: f"{template}:{len(context['items'])}")

    response = client.post(
        "/manage_stock",
        data={"action": "add_stock", "item_name": "Blazer", "quantity": "bad", "supplier": "Acme", "purchase_ref": "PO-1"},
    )

    assert response.status_code == 200
    assert b"manage_stock.html:1" in response.data
    assert all(call[0] != "adjust_stock" for call in InventoryServiceStub.last_instance.calls)
    with client.session_transaction() as session:
        assert session.get("_flashes")[-1] == ("error", "quantity is required and must be a valid integer.")


def test_inventory_manage_stock_get_renders_blueprint_endpoint_links(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(inventory_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(inventory_routes, "InventoryService", InventoryServiceStub)

    response = client.get("/manage_stock")

    assert response.status_code == 200
    assert b'href="/admin/procurement"' in response.data
    assert b'href="/stock_ledger"' in response.data
    assert b'href="/print_stock_levels"' in response.data
    assert response.data.count(b'action="/manage_stock"') == 2


def test_students_enroll_subjects_route_rejects_invalid_class_allocation_before_service_call(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(students_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(students_routes, "StudentService", StudentServiceStub)
    monkeypatch.setattr(students_routes, "ClassManagementService", ClassServiceStub)

    response = client.post(
        "/admin/student/1001/subjects",
        data={"class_allocation_id": "bad", "subject_ids": ["4", "5"]},
    )

    assert response.status_code == 302
    assert ClassServiceStub.last_instance.calls == []
    with client.session_transaction() as session:
        assert session.get("_flashes")[-1] == ("error", "Error enrolling student: class_allocation_id must be a valid integer.")


def test_farm_record_production_route_rejects_invalid_quantity_before_service_call(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(farm_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(farm_routes, "FarmManagementService", FarmServiceStub)

    response = client.post(
        "/farm/production",
        data={"activity_id": "3", "quantity": "bad", "spoilage": "0", "internal": "0", "notes": "Morning yield"},
    )

    assert response.status_code == 302
    assert FarmServiceStub.last_instance.calls == []
    with client.session_transaction() as session:
        assert session.get("_flashes")[-1] == ("error", "Error: quantity must be a valid number.")


def test_exams_save_mark_route_passes_payload_to_service(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(exams_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(exams_routes, "ExamManagementService", ExamServiceStub)

    response = client.post(
        "/api/exams/5/save-mark",
        json={"student_id": "1001", "subject_id": 12, "mark": 71, "is_absent": False, "remarks": "steady"},
    )

    assert response.status_code == 200
    assert response.json == {
        "success": True, "grade": "B", "remarks": "Good",
        "ct_remarks": "Consistent", "p_remarks": "Keep improving",
    }
    assert ExamServiceStub.last_instance.calls == [
        (5, "1001", 12, 71, False, "steady", "", ""),
        ("get_mark_feedback", 5, "1001", 12, 71, False),
    ]


def test_exams_save_mark_route_passes_all_remarks_to_service(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(exams_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(exams_routes, "ExamManagementService", ExamServiceStub)

    response = client.post(
        "/api/exams/5/save-mark",
        json={
            "student_id": "1001", "subject_id": 12, "mark": 71,
            "remarks": "steady", "ct_remarks": "Good effort",
            "p_remarks": "Keep it up",
        },
    )

    assert response.status_code == 200
    assert ExamServiceStub.last_instance.calls[0] == (
        5, "1001", 12, 71, False, "steady", "Good effort", "Keep it up"
    )
    assert ExamServiceStub.last_instance.calls[1][0] == "get_mark_feedback"


def test_exams_save_mark_route_rejects_malformed_payload(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(exams_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(exams_routes, "ExamManagementService", ExamServiceStub)

    response = client.post(
        "/api/exams/5/save-mark",
        json={"subject_id": 12, "mark": 71},
    )

    assert response.status_code == 400
    assert response.json == {"success": False, "message": "student_id is required."}


def test_exams_save_mark_route_maps_service_validation_to_400(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    ExamServiceStub.save_mark_error = ValueError("Student, subject, and exam assignment do not match for the active school.")
    monkeypatch.setattr(exams_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(exams_routes, "ExamManagementService", ExamServiceStub)

    response = client.post(
        "/api/exams/5/save-mark",
        json={"student_id": "1001", "subject_id": 12, "mark": 71},
    )

    assert response.status_code == 400
    assert response.json == {"success": False, "message": "Student, subject, and exam assignment do not match for the active school."}
    assert ExamServiceStub.last_instance.calls == [
        (5, "1001", 12, 71, False, "", "", "")
    ]

    ExamServiceStub.save_mark_error = None


def test_exams_save_mark_route_rejects_invalid_subject_id_before_service_call(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(exams_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(exams_routes, "ExamManagementService", ExamServiceStub)

    response = client.post(
        "/api/exams/5/save-mark",
        json={"student_id": "1001", "subject_id": "bad", "mark": 71},
    )

    assert response.status_code == 400
    assert response.json == {"success": False, "message": "subject_id is required and must be a valid integer."}
    assert ExamServiceStub.last_instance.calls == []


def test_exams_marks_csv_import_uses_atomic_bulk_service(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(exams_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(exams_routes, "ExamManagementService", ExamServiceStub)

    response = client.post(
        "/admin/exams/5/class/14/subject/12/marks.csv",
        data={
            "file": (
                io.BytesIO(
                    b"student_id,student_name,mark,is_absent,remarks,ct_remarks,p_remarks\n"
                    b"1001,Ada Lovelace,71,false,steady,Good effort,Keep it up\n"
                ),
                "marks.csv",
            )
        },
        content_type="multipart/form-data",
    )

    assert response.status_code == 302
    calls = ExamServiceStub.last_instance.calls
    assert ("get_exam_class_info", 5, 14) in calls
    assert ("get_exam_subject", 5, 14, 12) in calls
    bulk_call = next(call for call in calls if call[0] == "save_marks_bulk")
    assert bulk_call[1] == 5
    assert bulk_call[2] == [{
        "student_id": "1001",
        "subject_id": 12,
        "mark": "71",
        "is_absent": False,
        "remarks": "steady",
        "ct_remarks": "Good effort",
        "p_remarks": "Keep it up",
    }]


def test_exams_marks_csv_import_accepts_excel_semicolon_bom_headers(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(exams_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(exams_routes, "ExamManagementService", ExamServiceStub)
    csv_text = (
        "Student ID;Student Name;Score;Is Absent;Subject Remarks;"
        "Class Teacher Remarks;Head Teacher Remarks\r\n"
        "1001;Ada Lovelace;71;FALSE;steady;Good effort;Keep it up\r\n"
    )

    response = client.post(
        "/admin/exams/5/class/14/subject/12/marks.csv",
        data={"file": (io.BytesIO(b"\xef\xbb\xbf" + csv_text.encode("utf-8")), "marks.csv")},
        content_type="multipart/form-data",
    )

    assert response.status_code == 302
    bulk_call = next(
        call for call in ExamServiceStub.last_instance.calls
        if call[0] == "save_marks_bulk"
    )
    assert bulk_call[2] == [{
        "student_id": "1001",
        "subject_id": 12,
        "mark": "71",
        "is_absent": False,
        "remarks": "steady",
        "ct_remarks": "Good effort",
        "p_remarks": "Keep it up",
    }]


def test_exams_marks_csv_import_accepts_utf16_excel_export(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(exams_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(exams_routes, "ExamManagementService", ExamServiceStub)
    csv_bytes = (
        "student_id,mark,is_absent\r\n1001,40,FALSE\r\n"
    ).encode("utf-16")

    response = client.post(
        "/admin/exams/5/class/14/subject/12/marks.csv",
        data={"file": (io.BytesIO(csv_bytes), "marks.csv")},
        content_type="multipart/form-data",
    )

    assert response.status_code == 302
    bulk_call = next(
        call for call in ExamServiceStub.last_instance.calls
        if call[0] == "save_marks_bulk"
    )
    assert bulk_call[2][0]["mark"] == "40"
    assert bulk_call[2][0]["is_absent"] is False


def test_exams_marks_csv_import_reports_invalid_physical_row_and_does_not_save(
    client, db_session, monkeypatch
):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(exams_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(exams_routes, "ExamManagementService", ExamServiceStub)

    response = client.post(
        "/admin/exams/5/class/14/subject/12/marks.csv",
        data={
            "file": (
                io.BytesIO(
                    b"student_id,mark,is_absent\n"
                    b"1001,not-a-score,false\n"
                ),
                "marks.csv",
            )
        },
        content_type="multipart/form-data",
    )

    assert response.status_code == 302
    assert not any(
        call[0] == "save_marks_bulk"
        for call in ExamServiceStub.last_instance.calls
    )
    with client.session_transaction() as session:
        assert "CSV row 2 has an invalid score." in str(session.get("_flashes"))


def test_exams_marks_template_exports_current_class_subject_roster(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(exams_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(exams_routes, "ExamManagementService", ExamServiceStub)

    response = client.get(
        "/admin/exams/5/class/14/subject/12/marks-template.csv"
    )

    assert response.status_code == 200
    assert response.mimetype == "text/csv"
    assert response.headers["Content-Disposition"].startswith("attachment;")
    contents = response.get_data(as_text=True)
    assert "student_id,student_name,mark,is_absent" in contents
    assert "1001,Ada Lovelace,,false" in contents


def test_exams_subject_status_api_returns_service_subject_list(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(exams_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(exams_routes, "ExamManagementService", ExamServiceStub)

    response = client.get("/api/exams/5/class/14/subjects-status")

    assert response.status_code == 200
    assert response.json == {
        "success": True,
        "subjects": [{
            "id": 12, "name": "Mathematics", "is_complete": False,
            "student_count": 1, "entered_count": 0,
            "status_text": "0/1 entered", "uses_components": False,
        }],
    }


def test_component_marks_route_builds_scoped_page_context(
    client, db_session, monkeypatch
):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    captured = {}
    monkeypatch.setattr(exams_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(exams_routes, "ExamManagementService", ExamServiceStub)

    def render_template(template_name, **context):
        captured["template_name"] = template_name
        captured.update(context)
        return "rendered"

    monkeypatch.setattr(exams_routes, "render_template", render_template)

    response = client.get(
        "/admin/exams/5/class/14/subject/12/component-marks"
    )

    assert response.status_code == 200
    assert captured["template_name"] == "exam_component_marks.html"
    assert captured["class_info"]["classID"] == 14
    assert captured["subject"]["id"] == 12
    assert captured["components"][0]["id"] == 21
    assert captured["students"][0]["AdmNo"] == "1001"


def test_component_marks_page_template_renders_for_real_flask_route(
    client, db_session, monkeypatch
):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(exams_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(exams_routes, "ExamManagementService", ExamServiceStub)

    response = client.get(
        "/admin/exams/5/class/14/subject/12/component-marks"
    )

    assert response.status_code == 200
    assert b"Assessment Component Marks" in response.data
    assert b"CAT" in response.data


def test_component_marks_api_passes_path_scope_and_actor_to_service(
    client, db_session, monkeypatch
):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(exams_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(exams_routes, "ExamManagementService", ExamServiceStub)

    response = client.post(
        "/api/exams/5/class/14/subject/12/component-marks",
        json={"marks": [{
            "student_id": "1001", "component_id": 21,
            "mark": "16.5", "is_absent": False,
        }]},
    )

    assert response.status_code == 200
    assert response.json == {"success": True, "saved_count": 1}
    call = ExamServiceStub.last_instance.calls[0]
    assert call[:4] == (
        "save_exam_component_marks_bulk", 5, 14, 12,
    )
    assert call[4][0]["component_id"] == 21


def test_exam_bundle_route_saves_configured_exam_weights(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(exams_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(exams_routes, "ExamManagementService", ExamServiceStub)

    response = client.post(
        "/admin/exams/bundles",
        data={
            "name": "Term Results",
            "calculation_method": "weighted",
            "ranking_metric": "percentage",
            "ranking_scope": "class",
            "ranking_style": "competition",
            "exam_id": ["5", "6"],
            "weight_5": "60",
            "weight_6": "40",
            "tie_breaker_key": ["total_points", "", ""],
            "tie_breaker_direction": ["desc", "desc", "desc"],
        },
    )

    assert response.status_code == 302
    call = ExamServiceStub.last_instance.calls[0]
    assert call[0] == "save_exam_bundle"
    assert call[1][6] == [
        {"exam_id": "5", "weight_percent": "60"},
        {"exam_id": "6", "weight_percent": "40"},
    ]
    assert call[2]["ranking_tie_breakers"] == [
        {"key": "total_points", "direction": "desc"}
    ]


def test_exam_bundle_page_template_renders_in_flask(
    client, db_session, monkeypatch
):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(exams_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(exams_routes, "ExamManagementService", ExamServiceStub)

    response = client.get("/admin/exams/bundles")

    assert response.status_code == 200
    assert b"Create bundle" in response.data
    assert b"Configured bundles" in response.data


def test_component_workbook_template_download_route(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(exams_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(exams_routes, "ExamManagementService", ExamServiceStub)

    response = client.get(
        "/admin/exams/5/class/14/component-marks-template.xlsx"
    )

    assert response.status_code == 200
    assert response.mimetype == (
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    assert response.headers["Content-Disposition"].endswith(
        "exam-5-class-14-component-marks.xlsx"
    )


def test_component_workbook_route_supports_validation_only_dry_run(
    client, db_session, monkeypatch
):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(exams_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(exams_routes, "ExamManagementService", ExamServiceStub)

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "MTH - 12"
    sheet.append([
        "student_id", "student_name", "mark_21", "absent_21",
        "remarks_21", "server_calculated_total",
        "server_calculated_percentage",
    ])
    sheet.append(["1001", "Ada Lovelace", 10, "FALSE", "", "", ""])
    output = io.BytesIO()
    workbook.save(output)
    workbook.close()

    response = client.post(
        "/admin/exams/5/class/14/component-marks-import",
        data={
            "mode": "validate",
            "file": (io.BytesIO(output.getvalue()), "marks.xlsx"),
        },
        content_type="multipart/form-data",
    )

    assert response.status_code == 200
    assert b"All workbook checks passed" in response.data
    assert b"No marks were changed" in response.data
    assert not any(
        call[0] == "save_exam_workbook_component_marks"
        for call in ExamServiceStub.last_instance.calls
    )


def test_component_workbook_apply_mode_saves_validated_rows(
    client, db_session, monkeypatch
):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(exams_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(exams_routes, "ExamManagementService", ExamServiceStub)

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "MTH - 12"
    sheet.append([
        "student_id", "student_name", "mark_21", "absent_21",
        "remarks_21", "server_calculated_total",
        "server_calculated_percentage",
    ])
    sheet.append(["1001", "Ada Lovelace", 0, "FALSE", "", "=C2", "=C2/20*100"])
    output = io.BytesIO()
    workbook.save(output)
    workbook.close()

    response = client.post(
        "/admin/exams/5/class/14/component-marks-import",
        data={
            "mode": "apply",
            "file": (io.BytesIO(output.getvalue()), "marks.xlsx"),
        },
        content_type="multipart/form-data",
    )

    assert response.status_code == 302
    call = next(
        call for call in ExamServiceStub.last_instance.calls
        if call[0] == "save_exam_workbook_component_marks"
    )
    assert call[3][0]["mark"] == 0
    assert call[3][0]["is_absent"] is False
    assert len(call[5]) == 64


def test_exam_completion_page_renders_accessible_subject_status(
    client, db_session, monkeypatch
):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    captured = {}
    monkeypatch.setattr(exams_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(exams_routes, "ExamManagementService", ExamServiceStub)

    def render_template(template_name, **context):
        captured["template_name"] = template_name
        captured.update(context)
        return "rendered"

    monkeypatch.setattr(exams_routes, "render_template", render_template)

    response = client.get("/admin/exams/5/completion")

    assert response.status_code == 200
    assert captured["template_name"] == "exam_marks_completion.html"
    assert captured["class_rows"][0]["subjects"][0]["id"] == 12


def test_reasoned_remark_override_route_passes_actor_and_reason(
    client, db_session, monkeypatch
):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(exams_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(exams_routes, "ExamManagementService", ExamServiceStub)

    response = client.post(
        "/api/exams/5/override-subject-remark",
        json={
            "student_id": "1001",
            "subject_id": 12,
            "remarks": "Excellent progress",
            "reason": "Approved after moderation",
        },
    )

    assert response.status_code == 200
    assert response.json["success"] is True
    call = ExamServiceStub.last_instance.calls[0]
    assert call == (
        "override_exam_subject_remark", 5, "1001", 12,
        "Excellent progress", "Approved after moderation", 10,
    )


def test_exam_tabulation_route_supplies_classes_and_selected_tabulation(
    client, db_session, monkeypatch
):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    captured = {}
    monkeypatch.setattr(exams_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(exams_routes, "ExamManagementService", ExamServiceStub)

    def render_template(template_name, **context):
        captured["template_name"] = template_name
        captured.update(context)
        return "rendered"

    monkeypatch.setattr(exams_routes, "render_template", render_template)

    response = client.get("/admin/exams/5/tabulation?class_id=14")

    assert response.status_code == 200
    assert captured["template_name"] == "exam_tabulation.html"
    assert captured["classes"] == [{"classID": 14, "display_name": "Grade 7 A"}]
    assert captured["class_id"] == 14
    assert captured["class_info"]["classID"] == 14
    assert captured["tabulation_data"]["subject_stats"] == []


def test_exam_grading_route_parses_aligned_grade_form_rows(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(exams_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(exams_routes, "ExamManagementService", ExamServiceStub)

    response = client.post(
        "/admin/grading-scales/2/save-grades",
        data={
            "grade[]": ["A", "B"],
            "min_mark[]": ["80", "60"],
            "max_mark[]": ["100", "79.99"],
            "points[]": ["4", "3"],
            "remarks[]": ["Excellent", "Good"],
            "class_teacher_remarks[]": ["Excellent", "Good"],
            "principal_remarks[]": ["Excellent", "Good"],
        },
    )

    assert response.status_code == 302
    call = ExamServiceStub.last_instance.calls[0]
    assert call[0] == "save_grading_details"
    assert call[1] == 2
    assert [row["grade"] for row in call[2]] == ["A", "B"]
    assert [row["points"] for row in call[2]] == ["4", "3"]


def test_grading_assignment_get_renders_template_with_assigned_scale_context(
    client, db_session, monkeypatch
):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(exams_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(exams_routes, "ExamManagementService", ExamServiceStub)
    monkeypatch.setattr(exams_routes, "ClassManagementService", ClassServiceStub)

    response = client.get("/admin/grading-scales/assign")

    assert response.status_code == 200
    assert b"Assign Grading Scales" in response.data
    assert b"Grade 7 A" in response.data
    assert b'name="scale_14"' in response.data


def test_grading_assignment_post_parses_scale_class_fields_and_clear_value(
    client, db_session, monkeypatch
):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(exams_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(exams_routes, "ExamManagementService", ExamServiceStub)

    response = client.post(
        "/admin/grading-scales/save-assignments",
        data={"scale_14": "3", "scale_18": ""},
    )

    assert response.status_code == 302
    assert ExamServiceStub.last_instance.calls == [
        ("assign_scales_to_classes", {14: 3, 18: None})
    ]


def test_exam_analytics_dashboard_selects_exam_and_renders_school_overview(
    client, db_session, monkeypatch
):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(exams_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(exams_routes, "ExamManagementService", ExamServiceStub)

    response = client.get("/admin/exams/analytics?exam_id=5")

    assert response.status_code == 200
    assert b"Grade Analytics" in response.data
    assert b"Midterm" in response.data
    assert b"School grade distribution" in response.data


def test_exam_analytics_csv_export_is_audited_and_formula_safe(
    client, db_session, monkeypatch
):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    audit_events = []

    class AuditConnection(DummyConnection):
        begin_calls = 0
        commit_calls = 0

        def begin(self):
            self.begin_calls += 1

        def cursor(self):
            return None

        def commit(self):
            self.commit_calls += 1

    connection = AuditConnection()
    monkeypatch.setattr(exams_routes, "get_db_connection", lambda: connection)
    monkeypatch.setattr(exams_routes, "ExamManagementService", ExamServiceStub)
    monkeypatch.setattr(
        exams_routes,
        "get_current_school_id",
        lambda: school.id,
    )
    monkeypatch.setattr(
        exams_routes,
        "record_exam_event",
        lambda *args, **kwargs: audit_events.append((args, kwargs)),
    )
    monkeypatch.setattr(
        ExamServiceStub,
        "get_exam_analytics_overview",
        lambda _self, _exam_id: {
            "top_students": [{
                "rank": 1,
                "name": '=HYPERLINK("https://example.invalid","Learner")',
                "admno": "1001",
                "class_name": "Grade 7 A",
                "numeric_subjects": 1,
                "average": 99,
            }],
            "classes": [],
            "subject_stats": [],
            "stream_comparisons": [],
        },
    )

    response = client.get(
        "/admin/exams/analytics/export.csv?exam_id=5&view=top_students"
    )

    assert response.status_code == 200
    assert response.mimetype == "text/csv"
    exported_rows = list(csv.reader(io.StringIO(response.data.decode("utf-8-sig"))))
    assert exported_rows[1][1].startswith("'=")
    assert connection.begin_calls == connection.commit_calls == 1
    assert audit_events[0][1]["new_values"] == {
        "format": "csv", "view": "top_students",
    }


def test_exam_analytics_csv_rejects_unsupported_view(client, db_session):
    school = _create_school(db_session)
    _login_admin(client, school.id)

    response = client.get(
        "/admin/exams/analytics/export.csv?exam_id=5&view=arbitrary"
    )

    assert response.status_code == 400


def test_class_marksheet_csv_export_preserves_mark_states_and_audits(
    client, db_session, monkeypatch
):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    audit_events = []

    class AuditConnection(DummyConnection):
        def begin(self):
            pass

        def cursor(self):
            return None

        def commit(self):
            pass

        def rollback(self):
            pass

    monkeypatch.setattr(
        exams_routes, "get_db_connection", lambda: AuditConnection()
    )
    monkeypatch.setattr(exams_routes, "ExamManagementService", ExamServiceStub)
    monkeypatch.setattr(
        exams_routes, "get_current_school_id", lambda: school.id
    )
    monkeypatch.setattr(
        exams_routes,
        "record_exam_event",
        lambda *args, **kwargs: audit_events.append((args, kwargs)),
    )
    monkeypatch.setattr(
        ExamServiceStub,
        "get_class_tabulation",
        lambda *_args: {
            "subjects": [{"id": 12, "code": "MAT", "name": "Mathematics"}],
            "tabulation": [{
                "name": "=HYPERLINK(\"bad\")",
                "admno": "1001",
                "total": 0,
                "average": 0,
                "rank": 1,
                "marks": [{
                    "subject_id": 12,
                    "state": "absent",
                    "mark": None,
                    "grade": "-",
                }],
            }],
        },
    )

    response = client.get(
        "/admin/exams/5/class/14/reports.csv"
    )

    assert response.status_code == 200
    rows = list(csv.reader(io.StringIO(response.data.decode("utf-8-sig"))))
    assert rows[1][0].startswith("'=")
    assert rows[1][5] == "absent"
    assert rows[1][6] == ""
    assert audit_events[0][1]["new_values"] == {"format": "csv"}


def test_marks_entry_template_has_score_width_and_keyboard_navigation():
    template_path = Path(__file__).parents[1] / "templates" / "marks_entry.html"
    template = template_path.read_text(encoding="utf-8")

    assert "min-w-[1360px] table-fixed" in template
    assert "w-40" in template
    assert "e.key !== 'ArrowDown'" in template
    assert "e.key !== 'ArrowUp'" in template
    assert "nextInput.focus()" in template


def test_student_subject_update_route_uses_service_layer(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(students_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(students_routes, "ClassManagementService", ClassServiceStub)

    response = client.post(
        "/api/student/subjects/update",
        json={"allocation_id": 22, "subject_ids": [3, 5, 8]},
    )

    assert response.status_code == 200
    assert response.json == {"success": True, "message": "Student subjects updated successfully"}
    assert ClassServiceStub.last_instance.calls == [("replace_student_subject_enrollments", 22, [3, 5, 8])]


def test_student_subject_update_route_rejects_malformed_payload(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(students_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(students_routes, "ClassManagementService", ClassServiceStub)

    response = client.post(
        "/api/student/subjects/update",
        json={"subject_ids": [3, 5, 8]},
    )

    assert response.status_code == 400
    assert response.json == {"success": False, "message": "allocation_id is required."}


def test_student_subject_update_route_maps_service_validation_to_400(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    ClassServiceStub.replace_student_subjects_error = ValueError("Class allocation not found for the active school.")
    monkeypatch.setattr(students_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(students_routes, "ClassManagementService", ClassServiceStub)

    response = client.post(
        "/api/student/subjects/update",
        json={"allocation_id": 999, "subject_ids": [3, 5, 8]},
    )

    assert response.status_code == 400
    assert response.json == {"success": False, "message": "Class allocation not found for the active school."}
    assert ClassServiceStub.last_instance.calls == [("replace_student_subject_enrollments", 999, [3, 5, 8])]


def test_student_subject_update_route_rejects_invalid_allocation_id_before_service_call(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(students_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(students_routes, "ClassManagementService", ClassServiceStub)

    response = client.post(
        "/api/student/subjects/update",
        json={"allocation_id": "bad", "subject_ids": [3, 5, 8]},
    )

    assert response.status_code == 400
    assert response.json == {"success": False, "message": "allocation_id must be a valid integer."}
    assert ClassServiceStub.last_instance.calls == []

    ClassServiceStub.replace_student_subjects_error = None


def test_remove_student_route_maps_service_validation_to_400(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    ClassServiceStub.allocate_students_error = None
    ClassServiceStub.replace_student_subjects_error = None
    monkeypatch.setattr(students_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(students_routes, "ClassManagementService", ClassServiceStub)
    ClassServiceStub.last_instance = None
    ClassServiceStub.allocate_students_error = None
    ClassServiceStub.replace_student_subjects_error = None

    original_remove = getattr(ClassServiceStub, 'remove_student_from_class', None)

    def _raise_remove(self, allocation_id):
        self.calls.append(("remove_student_from_class", allocation_id))
        raise ValueError("Class allocation not found for the active school.")

    ClassServiceStub.remove_student_from_class = _raise_remove
    try:
        response = client.post("/api/class/remove-student/999")
    finally:
        if original_remove is None:
            delattr(ClassServiceStub, 'remove_student_from_class')
        else:
            ClassServiceStub.remove_student_from_class = original_remove

    assert response.status_code == 400
    assert response.json == {"success": False, "message": "Class allocation not found for the active school."}
    assert ClassServiceStub.last_instance.calls == [("remove_student_from_class", 999)]


def test_class_add_students_route_uses_service_layer(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(students_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(students_routes, "ClassManagementService", ClassServiceStub)

    response = client.post(
        "/api/class/14/add-students",
        json={"student_ids": ["1001", "1002"]},
    )

    assert response.status_code == 200
    assert response.json == {"success": True, "message": "Successfully added 2 students"}
    assert ClassServiceStub.last_instance.calls == [
        ("allocate_students_to_class", 14, [1001, 1002], None, 10),
    ]


def test_class_add_students_route_rejects_malformed_payload(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(students_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(students_routes, "ClassManagementService", ClassServiceStub)

    response = client.post(
        "/api/class/14/add-students",
        json={"student_ids": "1001"},
    )

    assert response.status_code == 400
    assert response.json == {"success": False, "message": "student_ids must be a non-empty list."}


def test_class_add_students_route_maps_service_validation_to_400(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    ClassServiceStub.allocate_students_error = ValueError("One or more students do not belong to the active school.")
    monkeypatch.setattr(students_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(students_routes, "ClassManagementService", ClassServiceStub)

    response = client.post(
        "/api/class/14/add-students",
        json={"student_ids": ["1001", "9999"]},
    )

    assert response.status_code == 400
    assert response.json == {"success": False, "message": "One or more students do not belong to the active school."}
    assert ClassServiceStub.last_instance.calls == [
        ("allocate_students_to_class", 14, [1001, 9999], None, 10),
    ]

    ClassServiceStub.allocate_students_error = None


def test_class_assign_teacher_route_uses_service_layer(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(classes_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(classes_routes, "ClassManagementService", ClassServiceStub)

    response = client.post(
        "/api/class/14/assign-teacher",
        json={"teacher_id": 9, "subject_id": 4, "is_class_teacher": True},
    )

    assert response.status_code == 200
    assert response.json == {"success": True, "message": "Teacher assigned successfully"}
    assert ClassServiceStub.last_instance.calls == [
        ("get_class_academic_year_id", 14),
        ("set_class_teacher", 14, 9, 2026),
        ("allocate_teacher_to_class_subject", 9, 14, 4, 2026),
    ]


def test_class_update_subjects_route_rejects_malformed_payload(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(classes_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(classes_routes, "ClassManagementService", ClassServiceStub)

    response = client.post(
        "/api/class/14/update-subjects",
        json={"subject_ids": "4"},
    )

    assert response.status_code == 400
    assert response.json == {"success": False, "message": "subject_ids must be a list."}


def test_class_update_subjects_route_maps_service_validation_to_400(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    ClassServiceStub.allocate_subjects_error = ValueError("One or more subjects do not belong to the active school.")
    monkeypatch.setattr(classes_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(classes_routes, "ClassManagementService", ClassServiceStub)

    response = client.post(
        "/api/class/14/update-subjects",
        json={"subject_ids": [4, 5]},
    )

    assert response.status_code == 400
    assert response.json == {"success": False, "message": "One or more subjects do not belong to the active school."}
    assert ClassServiceStub.last_instance.calls == [("allocate_subjects_to_class", 14, [4, 5], True)]

    ClassServiceStub.allocate_subjects_error = None


def test_class_update_subjects_route_rejects_invalid_subject_id_before_service_call(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(classes_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(classes_routes, "ClassManagementService", ClassServiceStub)

    response = client.post(
        "/api/class/14/update-subjects",
        json={"subject_ids": ["bad"]},
    )

    assert response.status_code == 400
    assert response.json == {"success": False, "message": "subject_id is required and must be a valid integer."}
    assert ClassServiceStub.last_instance.calls == []


def test_class_assign_teacher_route_rejects_malformed_payload(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(classes_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(classes_routes, "ClassManagementService", ClassServiceStub)

    response = client.post(
        "/api/class/14/assign-teacher",
        json={"subject_id": 4},
    )

    assert response.status_code == 400
    assert response.json == {"success": False, "message": "teacher_id is required."}


def test_class_assign_teacher_route_maps_service_validation_to_400(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    ClassServiceStub.set_class_teacher_error = ValueError("Teacher not found for the active school.")
    monkeypatch.setattr(classes_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(classes_routes, "ClassManagementService", ClassServiceStub)

    response = client.post(
        "/api/class/14/assign-teacher",
        json={"teacher_id": 9, "is_class_teacher": True},
    )

    assert response.status_code == 400
    assert response.json == {"success": False, "message": "Teacher not found for the active school."}
    assert ClassServiceStub.last_instance.calls == [
        ("get_class_academic_year_id", 14),
        ("set_class_teacher", 14, 9, 2026),
    ]

    ClassServiceStub.set_class_teacher_error = None


def test_class_assign_teacher_route_rejects_invalid_teacher_id_before_service_call(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(classes_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(classes_routes, "ClassManagementService", ClassServiceStub)

    response = client.post(
        "/api/class/14/assign-teacher",
        json={"teacher_id": "bad", "subject_id": 4},
    )

    assert response.status_code == 400
    assert response.json == {"success": False, "message": "teacher_id is required and must be a valid integer."}
    assert ClassServiceStub.last_instance.calls == []


def test_class_batch_enroll_route_rejects_malformed_payload(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(classes_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(classes_routes, "ClassManagementService", ClassServiceStub)

    response = client.post(
        "/api/class/14/batch-enroll-subjects",
        json={"subject_ids": "4"},
    )

    assert response.status_code == 400
    assert response.json == {"success": False, "message": "subject_ids must be a list when provided."}


def test_class_batch_enroll_route_maps_service_validation_to_400(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    ClassServiceStub.batch_enroll_error = ValueError("One or more subjects are not allocated to the student's class.")
    monkeypatch.setattr(classes_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(classes_routes, "ClassManagementService", ClassServiceStub)

    response = client.post(
        "/api/class/14/batch-enroll-subjects",
        json={"subject_ids": [4]},
    )

    assert response.status_code == 400
    assert response.json == {"success": False, "message": "One or more subjects are not allocated to the student's class."}
    assert ClassServiceStub.last_instance.calls == [("enroll_all_students_in_class_subjects", 14, [4])]

    ClassServiceStub.batch_enroll_error = None


def test_class_batch_enroll_route_rejects_invalid_subject_id_before_service_call(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(classes_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(classes_routes, "ClassManagementService", ClassServiceStub)

    response = client.post(
        "/api/class/14/batch-enroll-subjects",
        json={"subject_ids": ["bad"]},
    )

    assert response.status_code == 400
    assert response.json == {"success": False, "message": "subject_id is required and must be a valid integer."}
    assert ClassServiceStub.last_instance.calls == []


def test_inventory_manage_uniform_items_route_uses_service_reference_methods(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(inventory_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(inventory_routes, "InventoryService", InventoryServiceStub)
    actual_render_template = inventory_routes.render_template
    captured_context = {}

    def capture_render(template, **context):
        captured_context.update(context)
        return actual_render_template(template, **context)

    monkeypatch.setattr(inventory_routes, "render_template", capture_render)

    response = client.get("/manage_uniform_items")

    assert response.status_code == 200
    assert b"Manage Uniform Prices" in response.data
    assert b"Blazer" in response.data
    assert b"Grade 1-3" in response.data
    assert captured_context["prices"][("Blazer", "Grade 1-3")] == Decimal("1200.00")
    assert captured_context["uniform_items"] == ["Blazer"]
    assert InventoryServiceStub.last_instance.calls == [
        ("get_all_prices",),
        ("get_class_groups",),
    ]


def test_profile_uniform_action_opens_selected_student_issuance_form(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(inventory_routes, "get_db_connection", lambda: DummyConnection())

    class SelectedStudentInventoryServiceStub:
        last_instance = None

        def __init__(self, _connection):
            self.calls = []
            SelectedStudentInventoryServiceStub.last_instance = self

        def get_student_by_admno(self, admno):
            self.calls.append(("get_student_by_admno", admno))
            return {
                "AdmNo": admno, "FName": "Ada", "MName": "M", "SName": "Lovelace",
                "class_group": "Grade 1-3", "display_name": "Grade 1 A",
            }

        def get_uniform_issuance_items(self, class_group):
            self.calls.append(("get_uniform_issuance_items", class_group))
            return [
                {"item_name": "Blazer", "price": Decimal("1200.00"), "item_id": 11, "current_stock": 8},
                {"item_name": "Tie", "price": Decimal("300.00"), "item_id": None, "current_stock": 0},
                {"item_name": "Girls Dress", "price": Decimal("1200.00"), "item_id": 12, "current_stock": 0},
            ]

        def get_current_term(self):
            self.calls.append(("get_current_term",))
            return {"year": 2026, "term_number": 3}

    monkeypatch.setattr(inventory_routes, "InventoryService", SelectedStudentInventoryServiceStub)

    response = client.get("/issue_uniform?admno=QA-123")

    assert response.status_code == 200
    assert b"Issuing Uniform for Ada M Lovelace (Grade 1 A)" in response.data
    assert b'name="admno" value="QA-123"' in response.data
    assert b'name="year" value="2026"' in response.data
    assert b'name="term" value="3"' in response.data
    assert b"Blazer" in response.data
    assert b">8</td>" in response.data
    assert b'name="quantity_Blazer"' in response.data
    assert b'data-item-id="11"' in response.data
    assert b'data-item-name="Blazer"' in response.data
    assert b'max="8" step="1"' in response.data
    assert b'name="quantity_Tie"' in response.data
    tie_input = response.data.split(b'name="quantity_Tie"', 1)[1].split(b'>', 1)[0]
    assert b'max="0"' in tie_input
    assert b'step="1"' in tie_input
    assert b'disabled' in tie_input
    assert b'title="No inventory record exists for this item in the active school. Record stock before issuing it"' in tie_input
    assert b'Inventory setup required' in response.data
    zero_stock_input = response.data.split(b'name="quantity_Girls Dress"', 1)[1].split(b'>', 1)[0]
    assert b'max="0"' in zero_stock_input
    assert b'disabled' in zero_stock_input
    assert b'title="No stock is available for this item"' in zero_stock_input
    assert b'item_name: input.dataset.itemName' in response.data
    assert b'item_id: input.dataset.itemId || null' in response.data
    assert b'price: input.dataset.price' in response.data
    assert b'fetch("/submit_issuance"' in response.data
    assert b'total: totalCell.textContent.trim()' in response.data
    assert SelectedStudentInventoryServiceStub.last_instance.calls == [
        ("get_student_by_admno", "QA-123"),
        ("get_uniform_issuance_items", "Grade 1-3"),
        ("get_current_term",),
    ]


@pytest.mark.parametrize(
    ("student", "catalog", "expected_message"),
    [
        (None, None, "student 26007 was not found in the active school"),
        ({"AdmNo": "26007", "class_group": None}, None, "no current class group"),
        ({"AdmNo": "26007", "class_group": "Grade 1-3"}, [], "no uniform items are configured"),
    ],
)
def test_uniform_issuance_page_explains_when_student_or_catalog_cannot_load(
    client, db_session, monkeypatch, student, catalog, expected_message,
):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(inventory_routes, "get_db_connection", lambda: DummyConnection())

    class IncompleteIssuanceServiceStub:
        def __init__(self, _connection):
            self.catalog_calls = []

        def get_student_by_admno(self, admno):
            assert admno == "26007"
            return student

        def get_uniform_issuance_items(self, class_group):
            self.catalog_calls.append(class_group)
            return catalog

        def get_current_term(self):
            return {"year": 2026, "term_number": 1}

    monkeypatch.setattr(inventory_routes, "InventoryService", IncompleteIssuanceServiceStub)

    response = client.get("/issue_uniform?admno=26007")

    assert response.status_code == 200
    assert expected_message.encode() in response.data.lower()
    assert b'id="issuanceForm"' not in response.data
    assert b'name="admno" value="26007"' in response.data
    if catalog == []:
        assert b'href="/manage_uniform_items"' in response.data
    else:
        assert b'href="/manage_uniform_items"' not in response.data


def test_uniform_issuance_page_hides_price_manager_shortcut_from_non_admins(client, db_session, monkeypatch):
    school = _create_school(db_session)
    with client.session_transaction() as session:
        session['userNo'] = 11
        session['school_id'] = school.id
        session['is_admin'] = False
    monkeypatch.setattr(inventory_routes, "get_db_connection", lambda: DummyConnection())

    class EmptyCatalogServiceStub:
        def __init__(self, _connection):
            pass

        def get_student_by_admno(self, admno):
            return {"AdmNo": admno, "FName": "Ada", "class_group": "Grade 1-3"}

        def get_uniform_issuance_items(self, _class_group):
            return []

        def get_current_term(self):
            return {"year": 2026, "term_number": 1}

    monkeypatch.setattr(inventory_routes, "InventoryService", EmptyCatalogServiceStub)

    response = client.get("/issue_uniform?admno=26007")

    assert response.status_code == 200
    assert b"No uniform items are configured" in response.data
    assert b'href="/manage_uniform_items"' not in response.data


def test_inventory_submit_issuance_route_rejects_malformed_payload(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(inventory_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(inventory_routes, "InventoryService", InventoryServiceStub)

    response = client.post(
        "/submit_issuance",
        json={"admno": "", "items": []},
    )

    assert response.status_code == 400
    assert response.json == {"success": False, "message": "Student admission number is required."}


def test_uniform_issuance_page_submits_csrf_token_and_endpoint_rejects_missing_token(
    app, client, db_session, monkeypatch,
):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setitem(app.config, "WTF_CSRF_ENABLED", True)
    monkeypatch.setattr(inventory_routes, "get_db_connection", lambda: DummyConnection())

    class IssuancePageServiceStub:
        def __init__(self, _connection):
            pass

        def get_current_term(self):
            return {"year": 2026, "term_number": 1}

    monkeypatch.setattr(inventory_routes, "InventoryService", IssuancePageServiceStub)

    form_response = client.get("/issue_uniform")
    assert form_response.status_code == 200
    assert b'name="csrf_token" value="' in form_response.data
    assert b"'X-CSRFToken': formData.get('csrf_token')" in form_response.data

    payload = {"admno": "", "items": []}
    rejected = client.post("/submit_issuance", json=payload)
    assert rejected.status_code == 400
    assert rejected.json is None
    assert b"The CSRF token is missing" in rejected.data

    token = form_response.data.split(b'name="csrf_token" value="', 1)[1].split(b'"', 1)[0].decode()
    accepted = client.post(
        "/submit_issuance",
        json=payload,
        headers={"X-CSRFToken": token},
    )
    assert accepted.status_code == 400
    assert accepted.json == {"success": False, "message": "Student admission number is required."}


def test_inventory_submit_issuance_route_maps_service_validation_to_400(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    InventoryServiceStub.process_issuance_error = ValueError("Student not found for the active school.")
    monkeypatch.setattr(inventory_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(inventory_routes, "InventoryService", InventoryServiceStub)

    response = client.post(
        "/submit_issuance",
        json={"admno": "9999", "items": [{"item_name": "Blazer", "quantity": 1, "price": 1200, "total": 1200}]},
    )

    assert response.status_code == 400
    assert response.json == {"success": False, "message": "Student not found for the active school."}
    assert InventoryServiceStub.last_instance.calls[0][0] == "process_issuance"

    InventoryServiceStub.process_issuance_error = None


def test_inventory_delete_uniform_item_route_rejects_malformed_payload(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(inventory_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(inventory_routes, "InventoryService", InventoryServiceStub)

    response = client.post(
        "/admin/delete_uniform_item",
        json={},
    )

    assert response.status_code == 400
    assert response.json == {"success": False, "message": "item_name is required."}


def test_inventory_delete_uniform_item_route_maps_service_validation_to_400(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    InventoryServiceStub.delete_item_error = ValueError("Item not found for the active school.")
    monkeypatch.setattr(inventory_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(inventory_routes, "InventoryService", InventoryServiceStub)

    response = client.post(
        "/admin/delete_uniform_item",
        json={"item_name": "Blazer"},
    )

    assert response.status_code == 400
    assert response.json == {"success": False, "message": "Item not found for the active school."}
    assert InventoryServiceStub.last_instance.calls == [("delete_uniform_item", "Blazer")]

    InventoryServiceStub.delete_item_error = None


def test_procurement_po_payment_route_passes_source_account_to_service(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(procurement_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(procurement_routes, "ProcurementService", ProcurementServiceStub)

    response = client.post(
        "/admin/procurement/po/44/pay",
        data={
            "amount": "2500.00",
            "payment_mode": "BANK",
            "reference_no": "BANK-1",
            "payment_date": "2026-04-01",
            "source_account_id": "9",
        },
    )

    assert response.status_code == 302
    assert ProcurementServiceStub.last_instance.calls == [
        ("record_po_payment", 44, Decimal("2500.00"), "BANK", "BANK-1", "2026-04-01", 10, 9),
    ]


def test_procurement_edit_purchase_order_route_uses_service_layer(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(procurement_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(procurement_routes, "ProcurementService", ProcurementServiceStub)

    response = client.post(
        "/admin/procurement/po/12/edit",
        data={
            "supplier_id": "4",
            "order_date": "2026-04-02",
            "notes": "Updated quantities",
            "item_id[]": ["1", ""],
            "item_description[]": ["Desk", "Chalk"],
            "item_qty[]": ["3", "5"],
            "item_price[]": ["1200", "150"],
        },
    )

    assert response.status_code == 302
    assert ProcurementServiceStub.last_instance.calls == [
        (
            "update_purchase_order",
            12,
            4,
            "2026-04-02",
            [
                {"item_id": 1, "description": "Desk", "quantity": 3.0, "unit_price": 1200.0},
                {"item_id": None, "description": "Chalk", "quantity": 5.0, "unit_price": 150.0},
            ],
            "Updated quantities",
        ),
    ]


def test_fees_statement_route_rejects_invalid_admno_before_service_call(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(fees_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(fees_routes, "FeesService", FeesServiceStub)

    response = client.get("/api/fees/statement?admno=bad")

    assert response.status_code == 400
    assert response.json == {"success": False, "message": "admno is required and must be a valid integer."}
    assert FeesServiceStub.last_instance.calls == []


def test_fees_statement_summary_route_returns_tenant_service_summary(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(fees_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(fees_routes, "FeesService", FeesServiceStub)

    response = client.get("/api/fees/statement-summary?admno=1001&year_id=4")

    assert response.status_code == 200
    assert response.json[0]["academic_year"] == 2026
    assert FeesServiceStub.last_instance.calls == [("get_student_statement_summary", 1001, 4)]


def test_finance_timeline_route_forwards_validated_request_to_tenant_service(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(fees_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(fees_routes, "FeesService", FeesServiceStub)

    response = client.get("/api/fees/timeline?admno=1001&limit=25")

    assert response.status_code == 200
    assert response.json[0]["event_title"] == "Payment received"
    assert FeesServiceStub.last_instance.calls == [("get_student_finance_timeline", 1001, 25)]


def test_revoke_waiver_route_records_reason_with_current_user(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(fees_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(fees_routes, "FeesService", FeesServiceStub)

    response = client.post("/fees/waiver/44/revoke", data={"reason": "Award withdrawn"})

    assert response.status_code == 302
    assert FeesServiceStub.last_instance.calls == [("revoke_waiver", 44, "Award withdrawn", 10)]


def test_fee_waiver_report_forwards_filters_to_service(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(fees_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(fees_routes, "FeesService", FeesServiceStub)
    monkeypatch.setattr(fees_routes, "ClassManagementService", ClassServiceStub)
    monkeypatch.setattr(
        fees_routes, "render_template",
        lambda template, **context: f"{template}:{context['status']}",
    )

    response = client.get('/admin/fees/reports/waivers?start_date=2026-07-01&end_date=2026-07-31&status=ACTIVE&academic_year_id=2026&term_id=3')

    assert response.status_code == 200
    assert response.data == b'fee_waiver_report.html:ACTIVE'
    assert FeesServiceStub.last_instance.calls == [
        ('get_terms_for_academic_year', 2026),
        ('get_waiver_register', '2026-07-01', '2026-07-31', 'ACTIVE', 2026, 3),
    ]


def test_fee_waiver_report_exports_csv(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(fees_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(fees_routes, "FeesService", FeesServiceStub)
    monkeypatch.setattr(fees_routes, "ClassManagementService", ClassServiceStub)
    monkeypatch.setattr(
        FeesServiceStub,
        "get_waiver_register",
        lambda _self, *_args: [{"admno": 101, "status": "ACTIVE", "waiver_amount": "500"}],
    )

    response = client.get('/admin/fees/reports/waivers?export=csv')

    assert response.status_code == 200
    assert response.headers['Content-Type'].startswith('text/csv')
    assert b'Fee Waiver Register' in response.data
    assert b'101' in response.data


def test_fee_waiver_report_rejects_term_without_academic_year(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(fees_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(fees_routes, "FeesService", FeesServiceStub)

    response = client.get('/admin/fees/reports/waivers?term_id=3')

    assert response.status_code == 400


def test_fee_revenue_analysis_report_forwards_dates(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(fees_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(fees_routes, "FeesService", FeesServiceStub)
    monkeypatch.setattr(fees_routes, "ClassManagementService", ClassServiceStub)
    monkeypatch.setattr(
        fees_routes, "render_template",
        lambda template, **context: f"{template}:{context['start_date']}",
    )

    response = client.get('/admin/fees/reports/revenue-analysis?start_date=2026-07-01&end_date=2026-07-31&academic_year_id=2026&term_id=3')

    assert response.status_code == 200
    assert response.data == b'fee_revenue_analysis_report.html:2026-07-01'
    assert FeesServiceStub.last_instance.calls == [
        ('get_terms_for_academic_year', 2026),
        ('get_fee_revenue_analysis', '2026-07-01', '2026-07-31', 2026, 3),
    ]


def test_fee_revenue_analysis_report_exports_csv(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(fees_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(fees_routes, "FeesService", FeesServiceStub)
    monkeypatch.setattr(fees_routes, "ClassManagementService", ClassServiceStub)
    monkeypatch.setattr(FeesServiceStub, "get_fee_revenue_analysis", lambda _self, *_args: [{"votehead_name": "Tuition", "invoiced_amount": "1000"}])

    response = client.get('/admin/fees/reports/revenue-analysis?start_date=2026-07-01&end_date=2026-07-31&export=csv')

    assert response.status_code == 200
    assert response.headers['Content-Type'].startswith('text/csv')
    assert b'Fee Revenue Analysis\r\nvotehead_name,finance_account_code,finance_account_name,invoiced_amount' in response.data
    assert b'Tuition,,,1000' in response.data


def test_fee_revenue_analysis_report_rejects_term_without_academic_year(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(fees_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(fees_routes, "FeesService", FeesServiceStub)

    response = client.get('/admin/fees/reports/revenue-analysis?term_id=3')

    assert response.status_code == 400


def test_fee_ledger_summary_report_forwards_dates(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(fees_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(fees_routes, "FeesService", FeesServiceStub)
    monkeypatch.setattr(fees_routes, "ClassManagementService", ClassServiceStub)
    monkeypatch.setattr(
        fees_routes, "render_template",
        lambda template, **context: f"{template}:{context['end_date']}",
    )

    response = client.get('/admin/fees/reports/ledger-summary?start_date=2026-07-01&end_date=2026-07-31&academic_year_id=2026&term_id=3')

    assert response.status_code == 200
    assert response.data == b'fee_ledger_summary_report.html:2026-07-31'
    assert FeesServiceStub.last_instance.calls == [
        ('get_terms_for_academic_year', 2026),
        ('get_fee_ledger_summary', '2026-07-01', '2026-07-31', 2026, 3),
    ]


def test_fee_ledger_summary_report_exports_csv(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(fees_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(fees_routes, "FeesService", FeesServiceStub)
    monkeypatch.setattr(fees_routes, "ClassManagementService", ClassServiceStub)
    monkeypatch.setattr(FeesServiceStub, "get_fee_ledger_summary", lambda _self, *_args: [{"academic_year": 2026, "term_number": 1, "net_movement": "200"}])

    response = client.get('/admin/fees/reports/ledger-summary?start_date=2026-07-01&end_date=2026-07-31&export=csv')

    assert response.status_code == 200
    assert response.headers['Content-Type'].startswith('text/csv')
    assert b'Fee Ledger Summary\r\nacademic_year,term_number,charges' in response.data
    assert b'2026,1' in response.data


def test_fee_balances_report_forwards_tenant_validated_filters(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(fees_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(fees_routes, "FeesService", FeesServiceStub)
    monkeypatch.setattr(fees_routes, "ClassManagementService", ClassServiceStub)
    monkeypatch.setattr(fees_routes, "render_template", lambda template, **context: f"{template}:{context['stream']}")

    response = client.get('/admin/fees/reports/balances?academic_year_id=2026&class_id=14&stream=a')

    assert response.status_code == 200
    assert response.data == b'report_fee_balances.html:A'
    assert FeesServiceStub.last_instance.calls == [
        ('get_distinct_stream_codes',),
        ('get_sponsors', False),
        ('get_fee_balances_report', 2026, 14, 'A', None),
    ]


def test_fee_balances_report_rejects_class_outside_tenant(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(fees_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(fees_routes, "FeesService", FeesServiceStub)
    monkeypatch.setattr(fees_routes, "ClassManagementService", ClassServiceStub)

    response = client.get('/admin/fees/reports/balances?class_id=999')

    assert response.status_code == 400
    assert FeesServiceStub.last_instance.calls == [
        ('get_distinct_stream_codes',),
        ('get_sponsors', False),
    ]


def test_fee_ledger_summary_report_rejects_term_without_academic_year(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(fees_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(fees_routes, "FeesService", FeesServiceStub)

    response = client.get('/admin/fees/reports/ledger-summary?term_id=3')

    assert response.status_code == 400


def test_fee_arrears_aging_report_loads_receivables_class_summary(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(fees_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(fees_routes, "FeesService", FeesServiceStub)
    monkeypatch.setattr(
        fees_routes, "render_template",
        lambda template, **context: f"{template}:{len(context['class_summary'])}",
    )

    response = client.get('/admin/fees/reports/aging')

    assert response.status_code == 200
    assert response.data == b'fees_aging_report.html:0'
    assert FeesServiceStub.last_instance.calls == [
        ('get_arrears_aging_report',), ('get_receivables_class_summary',),
    ]


def test_receipt_lifecycle_report_passes_audit_filters_to_service(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(fees_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(fees_routes, "FeesService", FeesServiceStub)
    monkeypatch.setattr(fees_routes, "ClassManagementService", ClassServiceStub)
    monkeypatch.setattr(fees_routes, "render_template", lambda template, **context: f"{template}:{context['event_type']}")

    response = client.get("/admin/fees/reports/receipt-lifecycle?start_date=2026-07-01&end_date=2026-07-31&event_type=CANCELLED&academic_year_id=2026&term_id=3")

    assert response.status_code == 200
    assert b"receipt_lifecycle_report.html:CANCELLED" in response.data
    assert FeesServiceStub.last_instance.calls == [
        ("get_terms_for_academic_year", 2026),
        ("get_receipt_lifecycle_register", "2026-07-01", "2026-07-31", "CANCELLED", 2026, 3),
    ]


def test_receipt_lifecycle_report_exports_csv(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(fees_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(fees_routes, "FeesService", FeesServiceStub)
    monkeypatch.setattr(fees_routes, "ClassManagementService", ClassServiceStub)
    monkeypatch.setattr(FeesServiceStub, "get_receipt_lifecycle_register", lambda _self, *_args: [{"event_type": "TRANSFERRED", "receipt_no": "RCP-1", "snapshot_json": '{"from_admno": 101, "to_admno": 202}'}])

    response = client.get('/admin/fees/reports/receipt-lifecycle?export=csv')

    assert response.status_code == 200
    assert response.headers['Content-Type'].startswith('text/csv')
    assert b'Receipt Lifecycle Audit Register' in response.data
    assert b'RCP-1' in response.data
    assert b'101,202,TRANSFERRED' in response.data


def test_receipt_lifecycle_report_rejects_term_without_academic_year(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(fees_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(fees_routes, "FeesService", FeesServiceStub)

    response = client.get('/admin/fees/reports/receipt-lifecycle?term_id=3')

    assert response.status_code == 400


def test_receipt_lifecycle_report_exposes_transfer_students_from_immutable_snapshot(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(fees_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(fees_routes, "FeesService", FeesServiceStub)
    monkeypatch.setattr(fees_routes, "ClassManagementService", ClassServiceStub)
    monkeypatch.setattr(
        FeesServiceStub,
        "get_receipt_lifecycle_register",
        lambda _self, *_args: [{"event_type": "TRANSFERRED", "snapshot_json": '{"from_admno": 101, "to_admno": 202}'}],
    )
    captured_context = {}
    monkeypatch.setattr(
        fees_routes,
        "render_template",
        lambda _template, **context: captured_context.update(context) or "ok",
    )

    response = client.get("/admin/fees/reports/receipt-lifecycle")

    assert response.status_code == 200
    assert captured_context["records"][0]["transfer"] == {"from_admno": 101, "to_admno": 202}


def test_sponsor_management_filters_and_renders_student_allocation_controls(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(fees_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(fees_routes, "FeesService", FeesServiceStub)
    monkeypatch.setattr(fees_routes, "ClassManagementService", ClassServiceStub)
    monkeypatch.setattr(FeesServiceStub, "sponsor_rows", [
        {"id": 7, "name": "Sponsor A", "is_active": True},
    ])
    monkeypatch.setattr(FeesServiceStub, "sponsor_student_rows", [{
        "AdmNo": "A-1", "FName": "Ada", "SName": "Student", "category": "Day",
        "sponsor_id": 7, "sponsor_name": "Sponsor A", "class_id": 14,
        "class_name": "Grade 7 A", "stream_code": "A",
    }])

    response = client.get(
        "/admin/fees/sponsors?sponsor_id=7&class_id=14&stream=a&search=Ada"
    )

    assert response.status_code == 200
    assert b"Sponsor Management" in response.data
    assert b"Assign / reassign to Sponsor A" in response.data
    assert b"Grade 7 A" in response.data
    assert FeesServiceStub.last_instance.calls[2] == (
        "get_sponsor_student_directory", 7, 14, "A", "Ada", False, 500,
    )


def test_sponsor_management_posts_bulk_reassignment_and_removal(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(fees_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(fees_routes, "FeesService", FeesServiceStub)
    monkeypatch.setattr(fees_routes, "ClassManagementService", ClassServiceStub)

    response = client.post(
        "/admin/fees/sponsors",
        data={
            "action": "bulk_assign",
            "admnos": ["A-1", "A-2"],
            "sponsor_id": "remove",
            "sponsor_id_filter": "unassigned",
            "class_id": "14",
            "stream": "A",
            "search": "Ada",
        },
    )

    assert response.status_code == 302
    assert response.headers["Location"].endswith(
        "/admin/fees/sponsors?sponsor_id=unassigned&class_id=14&stream=A&search=Ada"
    )
    assert FeesServiceStub.last_instance.calls == [
        ("assign_students_sponsor", ["A-1", "A-2"], None),
    ]


def test_sponsor_management_can_apply_to_all_students_matching_class_and_stream(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(fees_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(fees_routes, "FeesService", FeesServiceStub)
    monkeypatch.setattr(fees_routes, "ClassManagementService", ClassServiceStub)
    monkeypatch.setattr(FeesServiceStub, "sponsor_student_rows", [
        {"AdmNo": "A-1"}, {"AdmNo": "A-2"},
    ])

    response = client.post(
        "/admin/fees/sponsors",
        data={
            "action": "bulk_assign",
            "apply_scope": "all_matching",
            "sponsor_id": "7",
            "class_id": "14",
            "stream": "A",
        },
    )

    assert response.status_code == 302
    assert FeesServiceStub.last_instance.calls == [
        ("get_sponsor_student_directory", None, 14, "A", "", False, None),
        ("assign_students_sponsor", ["A-1", "A-2"], 7),
    ]


def test_sponsor_management_requires_filters_for_apply_to_all(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(fees_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(fees_routes, "FeesService", FeesServiceStub)
    monkeypatch.setattr(fees_routes, "ClassManagementService", ClassServiceStub)

    response = client.post(
        "/admin/fees/sponsors",
        data={
            "action": "bulk_assign",
            "apply_scope": "all_matching",
            "sponsor_id": "7",
        },
    )

    assert response.status_code == 302
    assert FeesServiceStub.last_instance.calls == []


def test_sponsor_invoice_register_filters_by_sponsor_and_term(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(fees_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(fees_routes, "FeesService", FeesServiceStub)
    monkeypatch.setattr(fees_routes, "ClassManagementService", ClassServiceStub)
    monkeypatch.setattr(FeesServiceStub, "sponsor_rows", [
        {"id": 7, "name": "Sponsor A", "is_active": True},
    ])

    response = client.get(
        "/admin/fees/sponsors/invoices?sponsor_id=7&year_id=2026&term_id=3"
    )

    assert response.status_code == 200
    assert b"Term billing is the source of charges" in response.data
    assert FeesServiceStub.last_instance.calls[-1] == (
        "get_sponsor_invoices", 7, 2026, 3,
    )


def test_sponsored_student_report_exports_filtered_roster(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(fees_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(fees_routes, "FeesService", FeesServiceStub)
    monkeypatch.setattr(fees_routes, "ClassManagementService", ClassServiceStub)
    monkeypatch.setattr(FeesServiceStub, "sponsor_rows", [
        {"id": 7, "name": "Sponsor A", "is_active": True},
    ])
    monkeypatch.setattr(FeesServiceStub, "sponsor_student_rows", [{
        "AdmNo": "A-1", "FName": "Ada", "SName": "Student", "category": "Day",
        "sponsor_id": 7, "sponsor_name": "Sponsor A", "class_id": 14,
        "class_name": "Grade 7 A", "stream_code": "A",
    }])

    response = client.get(
        "/admin/fees/reports/sponsored-students?sponsor_id=7&class_id=14&stream=a&search=Ada&export=csv"
    )

    assert response.status_code == 200
    assert response.headers["Content-Type"].startswith("text/csv")
    assert b"Sponsor A" in response.data
    assert b"A-1,Ada,Student,Grade 7 A,A,Sponsor A,Day" in response.data
    assert FeesServiceStub.last_instance.calls[-1] == (
        "get_sponsor_student_directory", 7, 14, "A", "Ada", False, None,
    )


def test_reallocation_report_passes_period_filters_to_service(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(fees_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(fees_routes, "FeesService", FeesServiceStub)
    monkeypatch.setattr(fees_routes, "ClassManagementService", ClassServiceStub)
    monkeypatch.setattr(fees_routes, "render_template", lambda template, **context: f"{template}:{context['start_date']}")

    response = client.get("/admin/fees/reports/reallocations?start_date=2026-07-01&end_date=2026-07-31&academic_year_id=2026&term_id=3")

    assert response.status_code == 200
    assert b"fee_reallocation_report.html:2026-07-01" in response.data
    assert FeesServiceStub.last_instance.calls == [
        ("get_terms_for_academic_year", 2026),
        ("get_reallocation_register", "2026-07-01", "2026-07-31", 2026, 3),
    ]


def test_reallocation_report_exports_csv(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(fees_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(fees_routes, "FeesService", FeesServiceStub)
    monkeypatch.setattr(fees_routes, "ClassManagementService", ClassServiceStub)
    monkeypatch.setattr(FeesServiceStub, "get_reallocation_register", lambda _self, *_args: [{"receipt_no": "RCP-2", "original_admno": 101, "new_admno": 202}])

    response = client.get('/admin/fees/reports/reallocations?export=csv')

    assert response.status_code == 200
    assert response.headers['Content-Type'].startswith('text/csv')
    assert b'Fee Payment Reallocation Register' in response.data
    assert b'RCP-2' in response.data


def test_reallocation_report_rejects_term_without_academic_year(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(fees_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(fees_routes, "FeesService", FeesServiceStub)

    response = client.get('/admin/fees/reports/reallocations?term_id=3')

    assert response.status_code == 400


def test_invoice_replacement_report_passes_period_filters_to_service(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(fees_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(fees_routes, "FeesService", FeesServiceStub)
    monkeypatch.setattr(fees_routes, "ClassManagementService", ClassServiceStub)
    monkeypatch.setattr(fees_routes, "render_template", lambda template, **context: f"{template}:{context['start_date']}")

    response = client.get("/admin/fees/reports/invoice-replacements?start_date=2026-07-01&end_date=2026-07-31&academic_year_id=2026&term_id=3")

    assert response.status_code == 200
    assert b"fee_invoice_replacement_report.html:2026-07-01" in response.data
    assert FeesServiceStub.last_instance.calls == [
        ("get_terms_for_academic_year", 2026),
        ("get_invoice_replacement_register", "2026-07-01", "2026-07-31", 2026, 3),
    ]


def test_invoice_replacement_report_exports_csv(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(fees_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(fees_routes, "FeesService", FeesServiceStub)
    monkeypatch.setattr(fees_routes, "ClassManagementService", ClassServiceStub)
    monkeypatch.setattr(
        FeesServiceStub,
        "get_invoice_replacement_register",
        lambda _self, *_args: [{"admno": 101, "replacement_invoice_reference": "INV-REP-1"}],
    )

    response = client.get('/admin/fees/reports/invoice-replacements?export=csv')

    assert response.status_code == 200
    assert response.headers['Content-Type'].startswith('text/csv')
    assert b'Category Invoice Replacement Register' in response.data
    assert b'INV-REP-1' in response.data


def test_invoice_replacement_report_rejects_term_without_academic_year(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(fees_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(fees_routes, "FeesService", FeesServiceStub)

    response = client.get('/admin/fees/reports/invoice-replacements?term_id=3')

    assert response.status_code == 400


def test_collection_report_loads_completed_and_status_summaries(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(fees_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(fees_routes, "FeesService", FeesServiceStub)
    monkeypatch.setattr(fees_routes, "ClassManagementService", ClassServiceStub)
    monkeypatch.setattr(fees_routes, "render_template", lambda template, **context: f"{template}:{len(context['status_data'])}")

    response = client.get("/admin/fees/reports/collection?start_date=2026-07-01&end_date=2026-07-31")

    assert response.status_code == 200
    assert b"fees_collection_report.html:0" in response.data
    assert FeesServiceStub.last_instance.calls == [
        ("get_collection_summary", "2026-07-01", "2026-07-31", None),
        ("get_collection_status_summary", "2026-07-01", "2026-07-31", None),
        ("get_collection_category_summary", "2026-07-01", "2026-07-31", None),
        ("get_collection_class_summary", "2026-07-01", "2026-07-31", None),
        ("get_collection_votehead_summary", "2026-07-01", "2026-07-31", None),
    ]


def test_collection_report_exports_filtered_csv(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(fees_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(fees_routes, "FeesService", FeesServiceStub)
    monkeypatch.setattr(fees_routes, "ClassManagementService", ClassServiceStub)
    monkeypatch.setattr(
        FeesServiceStub,
        "get_collection_summary",
        lambda _self, *_args, **_kwargs: [{"payment_mode": "CASH", "count": 2, "total_amount": "1500.00"}],
    )

    response = client.get('/admin/fees/reports/collection?start_date=2026-07-01&end_date=2026-07-31&export=csv')

    assert response.status_code == 200
    assert response.headers['Content-Type'].startswith('text/csv')
    assert 'attachment; filename="fee-collections-2026-07-01-to-2026-07-31.csv"' == response.headers['Content-Disposition']
    assert b'Collections by Payment Mode\r\npayment_mode,count,total_amount\r\nCASH,2,1500.00' in response.data
    assert b'Collections by Votehead' in response.data


def test_collection_report_forwards_selected_payment_mode_to_every_summary(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(fees_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(fees_routes, "FeesService", FeesServiceStub)
    monkeypatch.setattr(fees_routes, "ClassManagementService", ClassServiceStub)
    monkeypatch.setattr(fees_routes, "render_template", lambda template, **context: f"{template}:{context['payment_mode']}")

    response = client.get("/admin/fees/reports/collection?start_date=2026-07-01&end_date=2026-07-31&payment_mode=mpesa")

    assert response.status_code == 200
    assert response.data == b"fees_collection_report.html:MPESA"
    assert FeesServiceStub.last_instance.calls == [
        ("get_collection_summary", "2026-07-01", "2026-07-31", "MPESA"),
        ("get_collection_status_summary", "2026-07-01", "2026-07-31", "MPESA"),
        ("get_collection_category_summary", "2026-07-01", "2026-07-31", "MPESA"),
        ("get_collection_class_summary", "2026-07-01", "2026-07-31", "MPESA"),
        ("get_collection_votehead_summary", "2026-07-01", "2026-07-31", "MPESA"),
    ]


def test_collection_report_forwards_validated_current_class_and_stream_to_every_summary(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(fees_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(fees_routes, "FeesService", FeesServiceStub)
    monkeypatch.setattr(fees_routes, "ClassManagementService", ClassServiceStub)
    monkeypatch.setattr(fees_routes, "render_template", lambda template, **context: f"{template}:{context['class_id']}:{context['stream']}")

    response = client.get("/admin/fees/reports/collection?start_date=2026-07-01&end_date=2026-07-31&class_id=14&stream=a")

    assert response.status_code == 200
    assert response.data == b"fees_collection_report.html:14:A"
    assert FeesServiceStub.last_instance.calls == [
        ("get_collection_summary", "2026-07-01", "2026-07-31", None, 14, "A"),
        ("get_collection_status_summary", "2026-07-01", "2026-07-31", None, 14, "A"),
        ("get_collection_category_summary", "2026-07-01", "2026-07-31", None, 14, "A"),
        ("get_collection_class_summary", "2026-07-01", "2026-07-31", None, 14, "A"),
        ("get_collection_votehead_summary", "2026-07-01", "2026-07-31", None, 14, "A"),
    ]


def test_collection_report_rejects_class_filter_outside_active_tenant(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(fees_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(fees_routes, "FeesService", FeesServiceStub)
    monkeypatch.setattr(fees_routes, "ClassManagementService", ClassServiceStub)

    response = client.get("/admin/fees/reports/collection?class_id=999")

    assert response.status_code == 400
    assert FeesServiceStub.last_instance.calls == []


def test_collection_report_forwards_validated_cashier_to_every_summary(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(fees_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(fees_routes, "FeesService", FeesServiceStub)
    monkeypatch.setattr(fees_routes, "ClassManagementService", ClassServiceStub)
    monkeypatch.setattr(fees_routes, "render_template", lambda template, **context: f"{template}:{context['cashier_user_id']}")

    response = client.get("/admin/fees/reports/collection?start_date=2026-07-01&end_date=2026-07-31&cashier_user_id=24")

    assert response.status_code == 200
    assert response.data == b"fees_collection_report.html:24"
    assert FeesServiceStub.last_instance.calls == [
        ("get_collection_summary", "2026-07-01", "2026-07-31", None, 24),
        ("get_collection_status_summary", "2026-07-01", "2026-07-31", None, 24),
        ("get_collection_category_summary", "2026-07-01", "2026-07-31", None, 24),
        ("get_collection_class_summary", "2026-07-01", "2026-07-31", None, 24),
        ("get_collection_votehead_summary", "2026-07-01", "2026-07-31", None, 24),
    ]


def test_collection_report_rejects_cashier_filter_outside_active_tenant(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(fees_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(fees_routes, "FeesService", FeesServiceStub)
    monkeypatch.setattr(fees_routes, "ClassManagementService", ClassServiceStub)

    response = client.get("/admin/fees/reports/collection?cashier_user_id=999")

    assert response.status_code == 400
    assert FeesServiceStub.last_instance.calls == []


def test_collection_report_forwards_validated_category_to_every_summary(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(fees_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(fees_routes, "FeesService", FeesServiceStub)
    monkeypatch.setattr(fees_routes, "ClassManagementService", ClassServiceStub)
    monkeypatch.setattr(fees_routes, "render_template", lambda template, **context: f"{template}:{context['category']}")

    response = client.get("/admin/fees/reports/collection?start_date=2026-07-01&end_date=2026-07-31&category=Boarding")

    assert response.status_code == 200
    assert response.data == b"fees_collection_report.html:Boarding"
    assert FeesServiceStub.last_instance.calls == [
        ("get_collection_summary", "2026-07-01", "2026-07-31", None, "Boarding"),
        ("get_collection_status_summary", "2026-07-01", "2026-07-31", None, "Boarding"),
        ("get_collection_category_summary", "2026-07-01", "2026-07-31", None, "Boarding"),
        ("get_collection_class_summary", "2026-07-01", "2026-07-31", None, "Boarding"),
        ("get_collection_votehead_summary", "2026-07-01", "2026-07-31", None, "Boarding"),
    ]


def test_collection_report_rejects_category_filter_outside_active_tenant(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(fees_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(fees_routes, "FeesService", FeesServiceStub)
    monkeypatch.setattr(fees_routes, "ClassManagementService", ClassServiceStub)

    response = client.get("/admin/fees/reports/collection?category=External")

    assert response.status_code == 400
    assert FeesServiceStub.last_instance.calls == []


def test_collection_report_forwards_validated_votehead_to_every_summary(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(fees_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(fees_routes, "FeesService", FeesServiceStub)
    monkeypatch.setattr(fees_routes, "ClassManagementService", ClassServiceStub)
    monkeypatch.setattr(fees_routes, "render_template", lambda template, **context: f"{template}:{context['votehead_id']}")

    response = client.get("/admin/fees/reports/collection?start_date=2026-07-01&end_date=2026-07-31&votehead_id=4")

    assert response.status_code == 200
    assert response.data == b"fees_collection_report.html:4"
    assert FeesServiceStub.last_instance.calls == [
        ("get_collection_summary", "2026-07-01", "2026-07-31", None, 4),
        ("get_collection_status_summary", "2026-07-01", "2026-07-31", None, 4),
        ("get_collection_category_summary", "2026-07-01", "2026-07-31", None, 4),
        ("get_collection_class_summary", "2026-07-01", "2026-07-31", None, 4),
        ("get_collection_votehead_summary", "2026-07-01", "2026-07-31", None, 4),
    ]


def test_collection_report_rejects_votehead_filter_outside_active_tenant(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(fees_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(fees_routes, "FeesService", FeesServiceStub)
    monkeypatch.setattr(fees_routes, "ClassManagementService", ClassServiceStub)

    response = client.get("/admin/fees/reports/collection?votehead_id=999")

    assert response.status_code == 400
    assert FeesServiceStub.last_instance.calls == []


def test_collection_report_forwards_selected_payment_status_to_every_summary(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(fees_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(fees_routes, "FeesService", FeesServiceStub)
    monkeypatch.setattr(fees_routes, "ClassManagementService", ClassServiceStub)
    monkeypatch.setattr(fees_routes, "render_template", lambda template, **context: f"{template}:{context['payment_status']}")

    response = client.get("/admin/fees/reports/collection?start_date=2026-07-01&end_date=2026-07-31&payment_status=cancelled")

    assert response.status_code == 200
    assert response.data == b"fees_collection_report.html:CANCELLED"
    assert FeesServiceStub.last_instance.calls == [
        ("get_collection_summary", "2026-07-01", "2026-07-31", None, "CANCELLED"),
        ("get_collection_status_summary", "2026-07-01", "2026-07-31", None, "CANCELLED"),
        ("get_collection_category_summary", "2026-07-01", "2026-07-31", None, "CANCELLED"),
        ("get_collection_class_summary", "2026-07-01", "2026-07-31", None, "CANCELLED"),
        ("get_collection_votehead_summary", "2026-07-01", "2026-07-31", None, "CANCELLED"),
    ]


def test_collection_report_rejects_unsupported_payment_status(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(fees_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(fees_routes, "FeesService", FeesServiceStub)
    monkeypatch.setattr(fees_routes, "ClassManagementService", ClassServiceStub)

    response = client.get("/admin/fees/reports/collection?payment_status=transferred")

    assert response.status_code == 400


def test_collection_report_template_preserves_selected_payment_mode():
    template = (Path(__file__).resolve().parents[1] / 'templates' / 'fees_collection_report.html').read_text(encoding='utf-8')

    assert 'name="payment_mode"' in template
    assert '{% if payment_mode == mode %}selected{% endif %}' in template
    assert 'name="class_id"' in template
    assert 'name="stream"' in template
    assert 'name="cashier_user_id"' in template
    assert 'name="category"' in template
    assert 'name="votehead_id"' in template
    assert 'name="payment_status"' in template


def test_replace_category_invoice_route_forwards_audited_request(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(fees_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(fees_routes, "FeesService", FeesServiceStub)

    response = client.post("/admin/fees/student/1001/replace-category-invoice", data={
        "year_id": "4", "term_id": "3", "category": "Boarding", "student_group_id": "7",
        "new_class_id": "18",
        "reason": "Boarding correction",
    })

    assert response.status_code == 200
    assert response.json["replacement_reference"] == "INV-REP-test"
    assert FeesServiceStub.last_instance.calls == [("replace_category_invoice", {
        "admno": "1001", "year_id": 4, "term_id": 3, "new_category": "Boarding",
        "new_student_group_id": 7, "new_class_id": 18, "reason": "Boarding correction", "user_id": 10,
    })]


def test_fee_receipts_register_route_rejects_invalid_admno_filter(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(fees_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(fees_routes, "FeesService", FeesServiceStub)
    monkeypatch.setattr(fees_routes, "render_template", lambda template, **context: f"{template}:{len(context['records'])}")

    response = client.get("/admin/fees/receipts?admno=bad")

    assert response.status_code == 200
    assert b"fee_receipts_register.html:0" in response.data
    assert FeesServiceStub.last_instance.calls == []
    with client.session_transaction() as session:
        assert session.get("_flashes")[-1] == ("error", "admno must be a valid integer.")


def test_fee_receipts_register_forwards_lifecycle_event_filter(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(fees_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(fees_routes, "FeesService", FeesServiceStub)
    monkeypatch.setattr(fees_routes, "ClassManagementService", ClassServiceStub)
    monkeypatch.setattr(fees_routes, "render_template", lambda template, **context: f"{template}:{len(context['records'])}")

    response = client.get("/admin/fees/receipts?status=COMPLETED&lifecycle_event=ARCHIVED")

    assert response.status_code == 200
    assert FeesServiceStub.last_instance.calls == [
        ("get_receipts_register", None, None, None, None, None, "COMPLETED", "ARCHIVED", None, None, None),
    ]


def test_fee_receipts_register_exports_filtered_csv(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(fees_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(fees_routes, "FeesService", FeesServiceStub)
    monkeypatch.setattr(fees_routes, "ClassManagementService", ClassServiceStub)
    monkeypatch.setattr(
        FeesServiceStub,
        "get_receipts_register",
        lambda _self, *_args: [{"receipt_no": "RCP-1", "admno": 101, "amount": "500"}],
    )

    response = client.get('/admin/fees/receipts?status=COMPLETED&export=csv')

    assert response.status_code == 200
    assert response.headers['Content-Type'].startswith('text/csv')
    assert b'Fee Receipts Register' in response.data
    assert b'RCP-1' in response.data


def test_fee_receipts_register_forwards_cashier_filter(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(fees_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(fees_routes, "FeesService", FeesServiceStub)
    monkeypatch.setattr(fees_routes, "ClassManagementService", ClassServiceStub)
    monkeypatch.setattr(fees_routes, "render_template", lambda template, **context: f"{template}:{context['filters']['cashier_user_id']}")

    response = client.get('/admin/fees/receipts?cashier_user_id=14')

    assert response.status_code == 200
    assert response.data == b'fee_receipts_register.html:14'
    assert FeesServiceStub.last_instance.calls == [
        ("get_receipts_register", None, None, None, None, None, None, None, 14, None, None),
    ]


def test_fee_receipts_register_forwards_ledger_period_filters(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(fees_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(fees_routes, "FeesService", FeesServiceStub)
    monkeypatch.setattr(fees_routes, "ClassManagementService", ClassServiceStub)
    monkeypatch.setattr(fees_routes, "render_template", lambda _template, **_context: "ok")

    response = client.get('/admin/fees/receipts?academic_year_id=2026&term_id=3')

    assert response.status_code == 200
    assert FeesServiceStub.last_instance.calls == [
        ("get_terms_for_academic_year", 2026),
        ("get_receipts_register", None, None, None, None, None, None, None, None, 2026, 3),
    ]


def test_fee_receipts_register_rejects_term_without_tenant_year(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(fees_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(fees_routes, "FeesService", FeesServiceStub)

    response = client.get('/admin/fees/receipts?term_id=3')

    assert response.status_code == 400
    assert FeesServiceStub.last_instance.calls == []


def test_fee_receipts_register_rejects_academic_year_outside_tenant(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(fees_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(fees_routes, "FeesService", FeesServiceStub)
    monkeypatch.setattr(fees_routes, "ClassManagementService", ClassServiceStub)

    response = client.get('/admin/fees/receipts?academic_year_id=2025')

    assert response.status_code == 400
    assert FeesServiceStub.last_instance.calls == []


def test_fee_receipts_register_rejects_term_outside_selected_year(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(fees_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(fees_routes, "FeesService", FeesServiceStub)
    monkeypatch.setattr(fees_routes, "ClassManagementService", ClassServiceStub)
    monkeypatch.setattr(FeesServiceStub, "get_terms_for_academic_year", lambda _self, _year_id: [])

    response = client.get('/admin/fees/receipts?academic_year_id=2026&term_id=3')

    assert response.status_code == 400
    assert FeesServiceStub.last_instance.calls == []


def test_fee_receipts_register_template_preserves_cashier_filter():
    template = (Path(__file__).resolve().parents[1] / 'templates' / 'fee_receipts_register.html').read_text(encoding='utf-8')

    assert 'name="cashier_user_id"' in template
    assert 'value="{{ filters.cashier_user_id }}"' in template
    assert 'name="academic_year_id"' in template
    assert 'name="term_id"' in template
    assert '{% if not academic_year_id %}disabled{% endif %}' in template


def test_fee_receipts_register_route_hides_unexpected_error_and_closes_connection(client, db_session, monkeypatch):
    class TrackingConnection(DummyConnection):
        closed = False

        def close(self):
            self.closed = True

    school = _create_school(db_session)
    _login_admin(client, school.id)
    connection = TrackingConnection()
    monkeypatch.setattr(fees_routes, "get_db_connection", lambda: connection)
    monkeypatch.setattr(fees_routes, "FeesService", FeesServiceStub)
    monkeypatch.setattr(fees_routes, "ClassManagementService", ClassServiceStub)
    monkeypatch.setattr(
        FeesServiceStub,
        "get_receipts_register",
        lambda _self, *_args: (_ for _ in ()).throw(RuntimeError("database password exposed")),
    )
    monkeypatch.setattr(fees_routes, "render_template", lambda template, **context: f"{template}:{len(context['records'])}")

    response = client.get("/admin/fees/receipts")

    assert response.status_code == 200
    assert response.data == b"fee_receipts_register.html:0"
    assert connection.closed is True
    with client.session_transaction() as session:
        assert session.get("_flashes")[-1] == ("error", "Receipt register could not be loaded. Please try again later.")


def test_edit_fee_receipt_route_hides_unexpected_error_and_closes_connection(client, db_session, monkeypatch):
    class TrackingConnection(DummyConnection):
        closed = False

        def close(self):
            self.closed = True

    school = _create_school(db_session)
    _login_admin(client, school.id)
    connection = TrackingConnection()
    monkeypatch.setattr(fees_routes, "get_db_connection", lambda: connection)
    monkeypatch.setattr(fees_routes, "FeesService", FeesServiceStub)
    monkeypatch.setattr(
        FeesServiceStub,
        "get_receipt_details",
        lambda _self, _payment_id: (_ for _ in ()).throw(RuntimeError("database password exposed")),
    )

    response = client.get("/admin/fees/receipt/77/edit")

    assert response.status_code == 302
    assert connection.closed is True
    with client.session_transaction() as session:
        assert session.get("_flashes")[-1] == ("error", "Receipt could not be updated. Please try again later.")


def test_receipt_lifecycle_route_loads_receipt_and_events(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(fees_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(fees_routes, "FeesService", FeesServiceStub)
    monkeypatch.setattr(fees_routes, "render_template", lambda template, **context: f"{template}:{context['receipt']['receipt_no']}:{len(context['events'])}")

    response = client.get("/admin/fees/receipt/77/lifecycle")

    assert response.status_code == 200
    assert b"fee_receipt_lifecycle.html:RCP-2026-00077:1" in response.data
    assert FeesServiceStub.last_instance.calls == [("get_receipt_details", 77), ("get_receipt_lifecycle", 77)]


def test_receipt_lifecycle_route_exposes_transfer_students_from_immutable_snapshot(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(fees_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(fees_routes, "FeesService", FeesServiceStub)
    monkeypatch.setattr(
        FeesServiceStub,
        "get_receipt_lifecycle",
        lambda _self, _payment_id: [{"event_type": "TRANSFERRED", "snapshot_json": '{"from_admno": 101, "to_admno": 202}'}],
    )
    captured_context = {}
    monkeypatch.setattr(
        fees_routes,
        "render_template",
        lambda _template, **context: captured_context.update(context) or "ok",
    )

    response = client.get("/admin/fees/receipt/77/lifecycle")

    assert response.status_code == 200
    assert captured_context["events"][0]["transfer"] == {"from_admno": 101, "to_admno": 202}


def test_receipt_lifecycle_template_shows_transfer_source_and_destination():
    template = (Path(__file__).resolve().parents[1] / 'templates' / 'fee_receipt_lifecycle.html').read_text(encoding='utf-8')

    assert 'Transferred from admission #{{ event.transfer.from_admno }} to admission #{{ event.transfer.to_admno }}' in template


def test_repost_fee_receipt_route_posts_new_reference(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(fees_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(fees_routes, "FeesService", FeesServiceStub)

    response = client.post("/admin/fees/receipt/77/repost", data={"reference": "MPESA-NEW", "posting_date": "2026-07-31"})

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/admin/fees/receipt/88")
    assert FeesServiceStub.last_instance.calls == [("repost_cancelled_receipt", 77, "MPESA-NEW", "2026-07-31", 10)]


def test_print_fee_receipt_route_records_lifecycle_event(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(fees_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(fees_routes, "FeesService", FeesServiceStub)
    monkeypatch.setattr(fees_routes, "render_template", lambda template, **context: f"{template}:{context['receipt']['receipt_no']}")

    response = client.get("/admin/fees/receipt/77")

    assert response.status_code == 200
    assert b"print_fee_receipt.html:RCP-2026-00077" in response.data
    assert FeesServiceStub.last_instance.calls == [("get_receipt_details", 77), ("record_receipt_print", 77, 10)]


def test_print_fee_receipt_route_hides_unexpected_rendering_error(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(fees_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(fees_routes, "FeesService", FeesServiceStub)
    monkeypatch.setattr(
        FeesServiceStub,
        "get_receipt_details",
        lambda _self, _payment_id: (_ for _ in ()).throw(RuntimeError("database password exposed")),
    )

    response = client.get("/admin/fees/receipt/77")

    assert response.status_code == 302
    assert b"database password exposed" not in response.data
    with client.session_transaction() as session:
        assert session.get("_flashes")[-1] == ("error", "Receipt could not be rendered. Please try again later.")


def test_archive_fee_receipt_route_records_reason(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(fees_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(fees_routes, "FeesService", FeesServiceStub)

    response = client.post("/admin/fees/receipt/77/archive", data={"reason": "End of year retention"})

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/admin/fees/receipt/77/lifecycle")
    assert FeesServiceStub.last_instance.calls == [("archive_receipt", 77, "End of year retention", 10)]


def test_fee_adjustment_route_posts_typed_adjustment(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(fees_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(fees_routes, "FeesService", FeesServiceStub)
    monkeypatch.setattr(fees_routes, "ClassManagementService", ClassServiceStub)

    response = client.post("/admin/fees/adjustments", data={
        "admno": "1001", "adjustment_type": "CREDIT", "votehead_id": "4", "amount": "250.00",
        "year_id": "2026", "term_id": "3", "effective_date": "2026-07-31",
        "reason": "Approved correction", "supporting_reference": "CASE-42",
    })

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/admin/fees/adjustments")
    assert FeesServiceStub.last_instance.calls == [
        ("create_account_adjustment", 1001, "CREDIT", 4, Decimal("250.00"), 2026, 3, "2026-07-31", "Approved correction", "CASE-42", 10),
    ]


def test_fee_refund_route_posts_audited_credit_limited_refund(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(fees_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(fees_routes, "FeesService", FeesServiceStub)
    monkeypatch.setattr(fees_routes, "ClassManagementService", ClassServiceStub)

    response = client.post("/admin/fees/refunds", data={
        "admno": "1001", "votehead_id": "4", "amount": "250.00", "year_id": "2026",
        "term_id": "3", "effective_date": "2026-07-31", "refund_method": "MPESA",
        "refund_reference": "MPS-REF-42", "reason": "Approved overpayment refund",
    })

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/admin/fees/refunds")
    assert FeesServiceStub.last_instance.calls == [
        ("create_fee_refund", 1001, 4, Decimal("250.00"), 2026, 3, "2026-07-31", "MPESA", "MPS-REF-42", "Approved overpayment refund", 10),
    ]


def test_procurement_dashboard_route_rejects_invalid_supplier_filter(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    monkeypatch.setattr(procurement_routes, "get_db_connection", lambda: DummyConnection())
    monkeypatch.setattr(procurement_routes, "ProcurementService", ProcurementServiceStub)
    monkeypatch.setattr(procurement_routes, "render_template", lambda template, **context: f"{template}:{len(context['pos'])}:{len(context['suppliers'])}")

    response = client.get("/admin/procurement?supplier_id=bad")

    assert response.status_code == 200
    assert b"procurement_dashboard.html:0:1" in response.data
    assert ProcurementServiceStub.last_instance.calls == [
        ("get_suppliers", False),
        ("get_purchase_order_status_counts",),
    ]
    with client.session_transaction() as session:
        assert session.get("_flashes")[-1] == ("error", "supplier_id must be a valid integer.")


def test_student_profile_loads_attendance_for_selected_school_and_preserves_tab_filters(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)
    captured = {}
    actual_render_template = students_routes.render_template
    monkeypatch.setattr(students_routes, "get_db_connection", lambda: DummyConnection())

    class ProfileStudentService:
        def __init__(self, _connection):
            self.school_id = school.id

        def get_student_by_admno(self, admno):
            return {
                "AdmNo": admno, "FName": "Ada", "MName": "", "SName": "Lovelace",
                "LName": "Lovelace", "Sex": "X", "route_id": None, "blocked": "TRUE",
                "Date_Adm": "2026-01-03 11:00:00", "DoB": "2014-05-06", "category": "-", "thisYear": 2026,
                "class_name": "-", "class_group": "-", "stream": "-",
                "transport_info": "-", "parent_name": None, "parent_phone": None,
                "parent_id": None, "parent_email": None, "pName": None, "phone1": None,
                    "nationalID": "0", "email": None, "hometown": None, "home_address": None,
                "full_name": "Ada Lovelace",
            }

        def get_student_class_info(self, _admno):
            return {"classID": 17, "class_name": "-", "class_group": "-", "stream": "-"}

        def get_student_academic_history(self, _admno):
            return [{
                "thisYear": 2026, "AllcDate": "2026-02-01", "class_name": "Grade 7 A",
                "class_group": "Grade 7-9",
            }]

        def get_uniform_history(self, _admno):
            captured.setdefault("uniform_history_calls", []).append(_admno)
            return [{"receipt_no": "UNI-QA-1", "issued_on": "2026-03-01", "total": 1200}]

        def get_enrolled_subjects(self, _admno):
            return [{"subject_name": "Mathematics", "subject_code": "MAT", "enrollment_date": "2026-03-10"}]

        def get_fee_summary(self, _admno):
            captured.setdefault("fee_summary_calls", []).append(_admno)
            return {"total_billed": 0, "total_paid": 0, "current_balance": 0}

        def get_payment_history(self, _admno):
            captured.setdefault("payment_history_calls", []).append(_admno)
            return [{
                "rcptno": "RCP-QA-1", "date_of_payment": "2026-02-15", "amount_paid": 500,
                "payment_mode": None, "status": "COMPLETED", "fncYear": 2026,
            }]

        def get_exam_summaries(self, _admno):
            return [
                {
                    'exam_id': 8, 'exam_name': 'Term 1', 'term': 1,
                    'academic_year': 2026, 'mean_mark': 80,
                },
                {
                    'exam_id': 9, 'exam_name': 'Term 2', 'term': 2,
                    'academic_year': 2026, 'mean_mark': 50,
                },
            ]

        def get_student_status_history(self, admno, limit=10):
            captured.setdefault('status_history_calls', []).append((admno, limit))
            return [{
                'previous_status': 'ACTIVE', 'new_status': 'BLOCKED',
                'reason': 'Status reviewed by school administrator.',
                'changed_by': 10, 'effective_at': '2026-04-01 09:30:00',
            }]

    class ProfileFeesService:
        def __init__(self, _connection, school_id=None):
            assert school_id == school.id

        def get_student_statement_summary(self, _admno):
            captured.setdefault("statement_summary_calls", []).append(_admno)
            return []

    class ProfileExamService:
        def __init__(self, _connection, school_id):
            assert school_id == school.id

        def get_class_grading_scale_id(self, _class_id):
            return None

        def get_grade_for_mark(self, _mark, _scale_id):
            return {'grade': 'A'}

    class ProfileExamAccessService:
        def __init__(self, _connection, school_id, user_id):
            captured['report_access_scope'] = (school_id, user_id)

        def get_student_report_exam_ids(self, student_id, exam_ids):
            captured['report_access_lookup'] = (student_id, exam_ids)
            return {8}

    class ProfileAttendanceService:
        def __init__(self, _connection, school_id=None):
            captured["attendance_school_id"] = school_id

        def get_student_attendance(self, student_id, start_date=None, end_date=None, limit=30):
            captured["attendance_query"] = (student_id, start_date, end_date, limit)
            return {
                "counts": {"present": 4, "absent": 1, "late": 0, "excused": 0},
                "total_records": 5,
                "records": [{
                    "attendance_date": "2026-04-12", "class_name": "Grade 7 A",
                    "status": "absent", "remarks": "",
                }],
            }

    class ProfileIDCardService:
        def __init__(self, _connection, school_id):
            self.school_id = school_id

        def permissions_for_user(self, _user_id):
            return set()

        def expire_due_cards(self, **_kwargs):
            return 0

        def list_student_cards(self, _admno):
            return []

    monkeypatch.setattr(students_routes, "StudentService", ProfileStudentService)
    monkeypatch.setattr(students_routes, "FeesService", ProfileFeesService)
    monkeypatch.setattr(students_routes, "ExamManagementService", ProfileExamService)
    monkeypatch.setattr(students_routes, "ExamAccessService", ProfileExamAccessService)
    monkeypatch.setattr(students_routes, "AttendanceService", ProfileAttendanceService)
    monkeypatch.setattr(students_routes, "_student_id_card_service", ProfileIDCardService)
    monkeypatch.setattr(students_routes, "_student_document_service", lambda *_: type(
        "NoDocumentGrants", (), {
            "school_id": school.id,
            "permissions_for_user": lambda self, _user_id: set(),
            "current_photo": lambda self, _admno: None,
            "list_documents": lambda self, _admno: [],
            "get_categories": lambda self: [],
        }
    )())

    def capture_rendered_profile(template, **context):
        captured.update({"template": template, "context": context})
        return actual_render_template(template, **context)

    monkeypatch.setattr(students_routes, "render_template", capture_rendered_profile)

    response = client.get(
        "/student/QA-123?profile_tab=attendance&attendance_start_date=2026-04-01"
        "&attendance_end_date=2026-04-30"
    )

    assert response.status_code == 200
    assert captured["attendance_school_id"] == school.id
    assert captured["attendance_query"] == ("QA-123", "2026-04-01", "2026-04-30", 30)
    assert captured["template"] == "student_profile.html"
    assert captured["context"]["active_profile_tab"] == "attendance"
    assert f"Generated on: {students_services.format_admission_register_date(captured['context']['now'])}" in response.get_data(as_text=True)
    assert captured["context"]["can_manage_student_status"] is True
    assert captured["context"]["status_history"][0]["changed_by"] == 10
    assert captured["status_history_calls"] == [("QA-123", 10)]
    assert captured["context"]["attendance_data"]["total_records"] == 5
    assert [event["source"] for event in captured["context"]["activity_timeline"][:2]] == [
        "Attendance", "Student Status",
    ]
    assert b'data-active-profile-tab="attendance"' in response.data
    assert b'@media print' in response.data
    assert b'.print-hide, .tab-content' in response.data
    assert b'.print-student-sheet' in response.data
    assert b'OFFICIAL STUDENT CUMULATIVE RECORD SHEET' in response.data
    assert b'SCHOOL MANAGEMENT SYSTEM</h1>' not in response.data
    assert b'FINANCIAL SUMMARY STATEMENT' in response.data
    assert b"03 Jan 2026" in response.data
    assert b"06 May 2014" in response.data
    assert b'class="student-overview-grid"' in response.data
    assert b"KES 0.00" in response.data
    assert b"Unassigned" in response.data
    assert b"Not recorded" in response.data
    assert b"National ID</span>" in response.data
    assert b'font-mono font-bold text-gray-800">0</span>' in response.data
    assert re.search(rb'Gender:</td>\s*<td[^>]*>X</td>', response.data)
    assert re.search(rb'Category:</td>\s*<td[^>]*>Not recorded</td>', response.data)
    assert b"Transport route</dt><dd>Not recorded" in response.data
    assert b"(-)" not in response.data
    assert b'student-badge student-badge--danger">Blocked</span>' in response.data
    assert b"Activate Student Record" in response.data
    assert b"data-label=\"Mode\">Not recorded</td>" in response.data
    assert b"data-label=\"Mode\">Cash</td>" not in response.data
    assert b'data-profile-tab="activity"' in response.data
    assert b"url.searchParams.set('profile_tab', tabId)" in response.data
    assert b"window.history.replaceState" in response.data
    assert b"window.addEventListener('popstate'" in response.data
    for panel_id in (
        b'tab-overview', b'tab-activity', b'tab-academic', b'tab-attendance',
        b'tab-fees', b'tab-uniform', b'tab-subjects', b'tab-exams',
    ):
        assert b'id="' + panel_id + b'"' in response.data
    assert b'id="tab-activity"' in response.data
    assert b"Student Activity Timeline" in response.data
    assert b"Attendance marked: Absent" in response.data
    assert "Status changed: Active" in response.get_data(as_text=True)
    assert b"Subject enrolled: Mathematics" in response.data
    assert b"Open fee statement" in response.data
    assert b'href="/receipt/UNI-QA-1"' in response.data
    assert b"Open Attendance" in response.data
    assert b"Open academic history" in response.data
    assert b"Fee Statement" in response.data
    assert b'id="tab-attendance"' in response.data
    assert b'href="/student/QA-123/statement"' in response.data
    assert b'href="/print_admission_form/QA-123"' in response.data
    assert b'href="/student/QA-123/edit"' in response.data
    assert b'href="/issue_uniform?admno=QA-123"' in response.data
    assert b'href="/admin/exams/8/student/QA-123/report"' in response.data
    assert b'href="/admin/exams/9/student/QA-123/report"' in response.data
    assert b"View report card" in response.data
    assert b"Recorded Attendance" in response.data
    assert b"Counts include saved entries only" in response.data
    assert b'name="reason"' in response.data
    assert b"Student Status History" in response.data
    assert b"Status reviewed by school administrator." in response.data

    with client.session_transaction() as session:
        session["is_admin"] = False
        session["is_super_admin"] = False
    monkeypatch.setattr(
        tenancy,
        "get_user_allowed_modules",
        lambda _user_id, _school_id: {"students"},
    )
    captured.pop("attendance_school_id")

    non_admin_response = client.get("/student/QA-123?profile_tab=attendance")

    assert non_admin_response.status_code == 200
    assert "attendance_school_id" not in captured
    assert captured["report_access_scope"] == (school.id, 10)
    assert captured["report_access_lookup"] == ("QA-123", [8, 9])
    assert captured["context"]["can_view_attendance"] is False
    assert captured["context"]["can_manage_student_status"] is False
    assert captured["context"]["can_view_fees"] is False
    assert captured["context"]["can_view_uniforms"] is False
    assert captured["fee_summary_calls"] == ["QA-123"]
    assert captured["payment_history_calls"] == ["QA-123"]
    assert captured["statement_summary_calls"] == ["QA-123"]
    assert captured["uniform_history_calls"] == ["QA-123"]
    assert len(captured["status_history_calls"]) == 1
    assert all(
        event["source"] not in {"Attendance", "Student Status"}
        for event in captured["context"]["activity_timeline"]
    )
    assert captured["context"]["active_profile_tab"] == "overview"
    assert b'data-profile-tab="attendance"' not in non_admin_response.data
    assert b'data-profile-tab="fees"' not in non_admin_response.data
    assert b'data-profile-tab="uniform"' not in non_admin_response.data
    assert b'id="tab-attendance"' not in non_admin_response.data
    assert b'id="tab-fees"' not in non_admin_response.data
    assert b'id="tab-uniform"' not in non_admin_response.data
    assert b'href="/student/QA-123/edit"' not in non_admin_response.data
    assert b'href="/print_admission_form/QA-123"' in non_admin_response.data
    assert b'Edit Profile' not in non_admin_response.data
    assert b"Attendance marked: Absent" not in non_admin_response.data
    assert "Status changed: Active" in response.get_data(as_text=True)
    assert b"Fee payment recorded" not in non_admin_response.data
    assert b"FINANCIAL SUMMARY STATEMENT" not in non_admin_response.data
    assert b'OFFICIAL STUDENT CUMULATIVE RECORD SHEET' in non_admin_response.data
    assert b'href="/student/QA-123/statement"' not in non_admin_response.data
    assert b'href="/issue_uniform?admno=QA-123"' not in non_admin_response.data
    assert b'href="/admin/exams/8/student/QA-123/report"' in non_admin_response.data
    assert b'href="/admin/exams/9/student/QA-123/report"' not in non_admin_response.data
    assert b'name="reason"' not in non_admin_response.data
    assert b"Student Status History" not in non_admin_response.data

    restricted_statement_response = client.get("/student/QA-123/statement")
    assert restricted_statement_response.status_code == 302
    assert restricted_statement_response.location.endswith("/student/QA-123")

    monkeypatch.setattr(
        tenancy,
        "get_user_allowed_modules",
        lambda _user_id, _school_id: {"students", "fees"},
    )
    fees_only_response = client.get("/student/QA-123?profile_tab=fees")

    assert fees_only_response.status_code == 200
    assert b'data-active-profile-tab="fees"' in fees_only_response.data
    assert b'data-profile-tab="fees"' in fees_only_response.data
    assert b'id="tab-fees"' in fees_only_response.data
    assert b'data-profile-tab="uniform"' not in fees_only_response.data
    assert b'id="tab-uniform"' not in fees_only_response.data
    assert b'href="/student/QA-123/statement"' in fees_only_response.data
    assert b'href="/issue_uniform?admno=QA-123"' not in fees_only_response.data
    assert captured["fee_summary_calls"] == ["QA-123", "QA-123"]
    assert captured["payment_history_calls"] == ["QA-123", "QA-123"]
    assert captured["statement_summary_calls"] == ["QA-123", "QA-123"]
    assert captured["uniform_history_calls"] == ["QA-123"]

    fees_statement_response = client.get("/student/QA-123/statement")
    assert fees_statement_response.status_code == 302
    assert fees_statement_response.location.endswith("/admin/fees/student/QA-123/statement")

    monkeypatch.setattr(
        tenancy,
        "get_user_allowed_modules",
        lambda _user_id, _school_id: {"students", "inventory_uniform"},
    )
    uniforms_only_response = client.get("/student/QA-123?profile_tab=uniform")

    assert uniforms_only_response.status_code == 200
    assert b'data-active-profile-tab="uniform"' in uniforms_only_response.data
    assert b'data-profile-tab="uniform"' in uniforms_only_response.data
    assert b'id="tab-uniform"' in uniforms_only_response.data
    assert b'href="/issue_uniform?admno=QA-123"' in uniforms_only_response.data
    assert b'data-profile-tab="fees"' not in uniforms_only_response.data
    assert b'id="tab-fees"' not in uniforms_only_response.data
    assert b'href="/student/QA-123/statement"' not in uniforms_only_response.data
    assert b"FINANCIAL SUMMARY STATEMENT" not in uniforms_only_response.data
    assert captured["fee_summary_calls"] == ["QA-123", "QA-123"]
    assert captured["payment_history_calls"] == ["QA-123", "QA-123"]
    assert captured["statement_summary_calls"] == ["QA-123", "QA-123"]
    assert captured["uniform_history_calls"] == ["QA-123", "QA-123"]

    uniform_statement_response = client.get("/student/QA-123/statement")
    assert uniform_statement_response.status_code == 302
    assert uniform_statement_response.location.endswith("/student/QA-123")


def test_student_status_route_requires_reason_before_database_access(client, db_session, monkeypatch):
    school = _create_school(db_session)
    _login_admin(client, school.id)

    def unexpected_database_access():
        pytest.fail('A blank status-change reason must be rejected before database access.')

    monkeypatch.setattr(students_routes, 'get_db_connection', unexpected_database_access)
    response = client.post('/student/QA-123/toggle_status', data={'reason': '   '})

    assert response.status_code == 302
    assert response.location.endswith('/student/QA-123')
    with client.session_transaction() as session:
        assert session.get('_flashes')[-1] == (
            'error', 'Enter a reason before changing the student status.'
        )


def test_student_status_route_denies_non_admin_before_database_access(client, db_session, monkeypatch):
    school = _create_school(db_session)
    with client.session_transaction() as session:
        session['userNo'] = 11
        session['school_id'] = school.id
        session['is_admin'] = False

    def unexpected_database_access():
        pytest.fail('Non-admins must not reach the student status mutation route.')

    monkeypatch.setattr(students_routes, 'get_db_connection', unexpected_database_access)
    response = client.post(
        '/student/QA-123/toggle_status',
        data={'reason': 'Routine status review.'},
    )

    assert response.status_code == 302


def test_student_profile_attendance_date_range_validation():
    assert students_routes._parse_optional_attendance_period("", "") == (None, None, None)
    assert students_routes._parse_optional_attendance_period("2026-04-01", "") == (
        None, None, "Choose both a start date and an end date."
    )
    assert students_routes._parse_optional_attendance_period("not-a-date", "2026-04-30")[2] == (
        "Enter valid attendance dates in YYYY-MM-DD format."
    )
    assert students_routes._parse_optional_attendance_period("2026-05-01", "2026-04-30")[2] == (
        "The attendance start date must be on or before the end date."
    )
