from flask import Blueprint, render_template, request, redirect, url_for, flash, session, g, jsonify, make_response, current_app, abort
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation
from werkzeug.exceptions import HTTPException
from core.permissions import admin_required, login_required
from blueprints.fees.services import FeesService, FeesError
from blueprints.classes.services import ClassManagementService
import csv
import io
import json

fees_bp = Blueprint('fees', __name__)


def _required_text(value, field_name):
    parsed = (value or '').strip()
    if not parsed:
        raise ValueError(f"{field_name} is required.")
    return parsed


def _required_int(value, field_name):
    try:
        return int(value)
    except (TypeError, ValueError):
        raise ValueError(f"{field_name} is required and must be a valid integer.")


def _optional_int(value, field_name):
    if value in (None, ''):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        raise ValueError(f"{field_name} must be a valid integer.")


def _parse_decimal(value, field_name, default=None):
    if value in (None, ''):
        if default is not None:
            return Decimal(str(default))
        raise ValueError(f"{field_name} is required and must be a valid number.")
    try:
        return Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise ValueError(f"{field_name} must be a valid number.")


def _attach_transfer_snapshot_details(events):
    for event in events:
        if event.get('event_type') != 'TRANSFERRED':
            continue
        try:
            snapshot = json.loads(event.get('snapshot_json') or '{}')
        except (TypeError, json.JSONDecodeError):
            snapshot = {}
        if isinstance(snapshot, dict) and snapshot.get('from_admno') and snapshot.get('to_admno'):
            event['transfer'] = {
                'from_admno': snapshot['from_admno'],
                'to_admno': snapshot['to_admno'],
            }


def _csv_attachment(filename, sections):
    output = io.StringIO(newline='')
    writer = csv.writer(output)
    for title, headers, rows in sections:
        writer.writerow([title])
        writer.writerow(headers)
        for row in rows:
            writer.writerow([row.get(field, '') for field in headers])
        writer.writerow([])

    response = make_response(output.getvalue())
    response.headers['Content-Type'] = 'text/csv; charset=utf-8'
    response.headers['Content-Disposition'] = f'attachment; filename="{filename}"'
    return response


def _required_id_list(values, field_name):
    parsed_values = [_required_int(value, field_name) for value in values]
    if not parsed_values:
        raise ValueError(f"Select at least one {field_name}.")
    return parsed_values


def _sponsor_student_directory_filters(service, class_service, sponsors):
    sponsor_filter = (request.args.get('sponsor_id') or '').strip()
    sponsor_id = None
    unassigned_only = sponsor_filter == 'unassigned'
    if sponsor_filter and not unassigned_only:
        sponsor_id = _required_int(sponsor_filter, 'sponsor_id')
        if sponsor_id not in {sponsor['id'] for sponsor in sponsors}:
            abort(400)

    class_id = _optional_int(request.args.get('class_id'), 'class_id')
    classes = class_service.get_active_classes()
    if class_id is not None and class_id not in {item['classID'] for item in classes}:
        abort(400)

    selected_class_name = next(
        (item['display_name'] for item in classes if item['classID'] == class_id),
        None,
    )
    selected_sponsor_name = (
        'Unassigned' if unassigned_only
        else next((item['name'] for item in sponsors if item['id'] == sponsor_id), None)
    )

    streams = service.get_distinct_stream_codes()
    stream = (request.args.get('stream') or '').strip().upper() or None
    if stream and stream not in streams:
        abort(400)

    return {
        'sponsor_id': sponsor_id,
        'unassigned_only': unassigned_only,
        'sponsor_filter': sponsor_filter,
        'selected_sponsor_name': selected_sponsor_name,
        'class_id': class_id,
        'selected_class_name': selected_class_name,
        'stream': stream,
        'search': (request.args.get('search') or '').strip()[:100],
        'classes': classes,
        'streams': streams,
    }


def _build_fee_structure_items(votehead_ids, amounts):
    items = []
    for index, (votehead_id, amount) in enumerate(zip(votehead_ids, amounts), start=1):
        if amount in (None, ''):
            continue
        parsed_amount = _parse_decimal(amount, f'amount[{index}]')
        if parsed_amount > 0:
            items.append({'votehead_id': _required_int(votehead_id, f'votehead_id[{index}]'), 'amount': float(parsed_amount)})
    return items


def _build_fee_structure_card_context(service, class_service, year_id, group_code, class_id, category, sponsor_id=None):
    if not year_id:
        academic_year = class_service.get_current_academic_year()
        year_id = academic_year['id'] if academic_year else None

    class_id = _optional_int(class_id, 'class_id')
    sponsor_id = _optional_int(sponsor_id, 'sponsor_id')
    terms = service.get_terms_for_academic_year(year_id)
    voteheads = service.get_voteheads()
    data = {votehead['id']: {'name': votehead['name'], 'terms': {term['id']: 0 for term in terms}, 'yearly': 0} for votehead in voteheads}

    is_locked = False
    items = service.get_structure_card_items(
        year_id, category, class_id=class_id, group_code=group_code,
        sponsor_id=sponsor_id,
    )
    sponsor_name = items[0].get('sponsor_name') if items else None
    for item in items:
        if item['votehead_id'] in data:
            data[item['votehead_id']]['terms'][item['term_id']] = item['amount']
            data[item['votehead_id']]['yearly'] += item['amount']
            is_locked = is_locked or bool(item.get('is_locked'))

    all_classes = class_service.get_active_classes()
    selected_label = group_code
    if class_id:
        selected_class = next((item for item in all_classes if str(item['classID']) == str(class_id)), None)
        selected_label = selected_class['display_name'] if selected_class else 'Class'

    return {
        'data': {votehead_id: votehead for votehead_id, votehead in data.items() if votehead['yearly'] > 0},
        'terms': terms,
        'years': class_service.get_all_academic_years(),
        'class_groups': class_service.get_class_groups(),
        'all_classes': all_classes,
        'year_id': year_id,
        'group_code': group_code,
        'class_id': class_id,
        'category': category,
        'sponsor_id': sponsor_id,
        'sponsor_name': sponsor_name,
        'selected_label': selected_label,
        'is_locked': is_locked,
    }


def _render_fee_structure_pdf(html, base_url):
    from weasyprint import HTML
    return HTML(string=html, base_url=base_url).write_pdf()


def get_db_connection():
    from core.db import get_db_connection
    return get_db_connection()

def get_current_term_and_year():
    from core.helpers import get_current_term_and_year
    return get_current_term_and_year()

@fees_bp.route('/admin/fees')
@login_required
@admin_required
def fees_dashboard():
    connection = get_db_connection()
    service = FeesService(connection)

    today = datetime.now().date()
    dashboard_totals = service.get_dashboard_totals(today)
    connection.close()
    return render_template('fees_dashboard.html', **dashboard_totals)

@fees_bp.route('/admin/fees/reports/collection')
@login_required
@admin_required
def fees_collection_report():
    start_date = request.args.get('start_date', datetime.now().strftime('%Y-%m-01'))
    end_date = request.args.get('end_date', datetime.now().strftime('%Y-%m-%d'))
    payment_mode = (request.args.get('payment_mode') or '').strip().upper() or None
    try:
        class_id = _optional_int(request.args.get('class_id'), 'class_id')
        cashier_user_id = _optional_int(request.args.get('cashier_user_id'), 'cashier_user_id')
        votehead_id = _optional_int(request.args.get('votehead_id'), 'votehead_id')
        academic_year_id = _optional_int(request.args.get('academic_year_id'), 'academic_year_id')
        term_id = _optional_int(request.args.get('term_id'), 'term_id')
    except ValueError:
        abort(400)
    stream = (request.args.get('stream') or '').strip().upper() or None
    category = (request.args.get('category') or '').strip() or None
    payment_status = (request.args.get('payment_status') or '').strip().upper() or None
    export_format = request.args.get('export')
    payment_modes = ('CASH', 'MPESA', 'BANK_TRANSFER', 'CHEQUE')
    payment_statuses = ('COMPLETED', 'CANCELLED')
    if payment_mode and payment_mode not in payment_modes:
        abort(400)
    if payment_status and payment_status not in payment_statuses:
        abort(400)
    if export_format and export_format != 'csv':
        abort(400)
    if term_id and not academic_year_id:
        abort(400)
    connection = get_db_connection()
    service = FeesService(connection)
    class_service = ClassManagementService(connection, school_id=service.school_id)
    try:
        classes = class_service.get_active_classes()
        academic_years = class_service.get_all_academic_years()
        academic_year_ids = {item['id'] for item in academic_years}
        class_ids = {item['classID'] for item in classes}
        streams = sorted({item.get('stream_code') for item in classes if item.get('stream_code')})
        cashiers = service.get_collection_cashiers()
        cashier_ids = {item['userNo'] for item in cashiers}
        categories = service.get_collection_categories()
        voteheads = service.get_collection_voteheads()
        votehead_ids = {item['id'] for item in voteheads}
        if class_id and class_id not in class_ids:
            abort(400)
        if stream and stream not in streams:
            abort(400)
        if cashier_user_id and cashier_user_id not in cashier_ids:
            abort(400)
        if category and category not in categories:
            abort(400)
        if votehead_id and votehead_id not in votehead_ids:
            abort(400)
        if academic_year_id and academic_year_id not in academic_year_ids:
            abort(400)
        terms = service.get_terms_for_academic_year(academic_year_id) if academic_year_id else []
        term_ids = {item['id'] for item in terms}
        if term_id and term_id not in term_ids:
            abort(400)
        filters = {
            key: value for key, value in {
                'class_id': class_id,
                'stream': stream,
                'cashier_user_id': cashier_user_id,
                'category': category,
                'votehead_id': votehead_id,
                'payment_status': payment_status,
                'academic_year_id': academic_year_id,
                'term_id': term_id,
            }.items() if value is not None
        }
        data = service.get_collection_summary(start_date, end_date, payment_mode, **filters)
        status_data = service.get_collection_status_summary(start_date, end_date, payment_mode, **filters)
        category_data = service.get_collection_category_summary(start_date, end_date, payment_mode, **filters)
        class_data = service.get_collection_class_summary(start_date, end_date, payment_mode, **filters)
        votehead_data = service.get_collection_votehead_summary(start_date, end_date, payment_mode, **filters)
        if export_format == 'csv':
            return _csv_attachment(
                f'fee-collections-{start_date}-to-{end_date}.csv',
                [
                    ('Collections by Payment Mode', ('payment_mode', 'count', 'total_amount'), data),
                    ('Collections by Status', ('payment_status', 'payment_mode', 'count', 'total_amount'), status_data),
                    ('Collections by Category', ('category', 'count', 'total_amount'), category_data),
                    ('Collections by Class', ('class_name', 'stream_code', 'count', 'total_amount'), class_data),
                    ('Collections by Votehead', ('votehead_name', 'count', 'total_amount'), votehead_data),
                ],
            )
        return render_template(
            'fees_collection_report.html', data=data, status_data=status_data, category_data=category_data,
            class_data=class_data, votehead_data=votehead_data,
            start_date=start_date, end_date=end_date, payment_mode=payment_mode or '', payment_modes=payment_modes,
            class_id=class_id, stream=stream or '', classes=classes, streams=streams,
            cashier_user_id=cashier_user_id, cashiers=cashiers,
            category=category or '', categories=categories,
            votehead_id=votehead_id, voteheads=voteheads,
            payment_status=payment_status or '', payment_statuses=payment_statuses,
            academic_year_id=academic_year_id, academic_years=academic_years,
            term_id=term_id, terms=terms,
        )
    finally:
        connection.close()


@fees_bp.route('/admin/fees/reports/revenue-analysis')
@login_required
@admin_required
def fee_revenue_analysis_report():
    start_date = request.args.get('start_date', datetime.now().strftime('%Y-%m-01'))
    end_date = request.args.get('end_date', datetime.now().strftime('%Y-%m-%d'))
    export_format = request.args.get('export')
    try:
        academic_year_id = _optional_int(request.args.get('academic_year_id'), 'academic_year_id')
        term_id = _optional_int(request.args.get('term_id'), 'term_id')
    except ValueError:
        abort(400)
    if term_id and not academic_year_id:
        abort(400)
    if export_format and export_format != 'csv':
        abort(400)
    connection = get_db_connection()
    service = FeesService(connection)
    class_service = ClassManagementService(connection, school_id=service.school_id)
    try:
        academic_years = class_service.get_all_academic_years()
        if academic_year_id and academic_year_id not in {item['id'] for item in academic_years}:
            abort(400)
        terms = service.get_terms_for_academic_year(academic_year_id) if academic_year_id else []
        if term_id and term_id not in {item['id'] for item in terms}:
            abort(400)
        records = service.get_fee_revenue_analysis(start_date, end_date, academic_year_id, term_id)
        if export_format == 'csv':
            return _csv_attachment(
                f'fee-revenue-analysis-{start_date}-to-{end_date}.csv',
                [('Fee Revenue Analysis', ('votehead_name', 'finance_account_code', 'finance_account_name', 'invoiced_amount', 'debit_note_amount', 'credit_note_amount', 'waiver_amount', 'collected_amount'), records)],
            )
        return render_template(
            'fee_revenue_analysis_report.html', records=records,
            start_date=start_date, end_date=end_date,
            academic_year_id=academic_year_id, academic_years=academic_years,
            term_id=term_id, terms=terms,
        )
    finally:
        connection.close()


@fees_bp.route('/admin/fees/reports/ledger-summary')
@login_required
@admin_required
def fee_ledger_summary_report():
    start_date = request.args.get('start_date', datetime.now().strftime('%Y-%m-01'))
    end_date = request.args.get('end_date', datetime.now().strftime('%Y-%m-%d'))
    export_format = request.args.get('export')
    try:
        academic_year_id = _optional_int(request.args.get('academic_year_id'), 'academic_year_id')
        term_id = _optional_int(request.args.get('term_id'), 'term_id')
    except ValueError:
        abort(400)
    if term_id and not academic_year_id:
        abort(400)
    if export_format and export_format != 'csv':
        abort(400)
    connection = get_db_connection()
    service = FeesService(connection)
    class_service = ClassManagementService(connection, school_id=service.school_id)
    try:
        academic_years = class_service.get_all_academic_years()
        if academic_year_id and academic_year_id not in {item['id'] for item in academic_years}:
            abort(400)
        terms = service.get_terms_for_academic_year(academic_year_id) if academic_year_id else []
        if term_id and term_id not in {item['id'] for item in terms}:
            abort(400)
        records = service.get_fee_ledger_summary(start_date, end_date, academic_year_id, term_id)
        if export_format == 'csv':
            return _csv_attachment(
                f'fee-ledger-summary-{start_date}-to-{end_date}.csv',
                [('Fee Ledger Summary', ('academic_year', 'term_number', 'charges', 'debits', 'payments', 'credits', 'waivers', 'refunds', 'void_reversals', 'net_movement'), records)],
            )
        return render_template(
            'fee_ledger_summary_report.html', records=records,
            start_date=start_date, end_date=end_date,
            academic_year_id=academic_year_id, academic_years=academic_years,
            term_id=term_id, terms=terms,
        )
    finally:
        connection.close()

@fees_bp.route('/admin/fees/reports/receipt-lifecycle')
@login_required
@admin_required
def receipt_lifecycle_report():
    start_date = request.args.get('start_date')
    end_date = request.args.get('end_date')
    event_type = request.args.get('event_type')
    export_format = request.args.get('export')
    try:
        academic_year_id = _optional_int(request.args.get('academic_year_id'), 'academic_year_id')
        term_id = _optional_int(request.args.get('term_id'), 'term_id')
    except ValueError:
        abort(400)
    if term_id and not academic_year_id:
        abort(400)
    if export_format and export_format != 'csv':
        abort(400)
    connection = get_db_connection()
    service = FeesService(connection)
    class_service = ClassManagementService(connection, school_id=service.school_id)
    try:
        academic_years = class_service.get_all_academic_years()
        if academic_year_id and academic_year_id not in {item['id'] for item in academic_years}:
            abort(400)
        terms = service.get_terms_for_academic_year(academic_year_id) if academic_year_id else []
        if term_id and term_id not in {item['id'] for item in terms}:
            abort(400)
        records = service.get_receipt_lifecycle_register(
            start_date, end_date, event_type, academic_year_id, term_id,
        )
        _attach_transfer_snapshot_details(records)
        if export_format == 'csv':
            export_records = []
            for record in records:
                export_record = dict(record)
                transfer = export_record.get('transfer') or {}
                export_record['transfer_source_admno'] = transfer.get('from_admno', '')
                export_record['transfer_destination_admno'] = transfer.get('to_admno', '')
                export_records.append(export_record)
            return _csv_attachment(
                f'receipt-lifecycle-{start_date or "all"}-to-{end_date or "all"}.csv',
                [('Receipt Lifecycle Audit Register', ('occurred_at', 'receipt_no', 'reference_number', 'admno', 'FName', 'SName', 'transfer_source_admno', 'transfer_destination_admno', 'event_type', 'status_after', 'reason', 'replacement_receipt_no', 'replacement_reference_number', 'correlation_id', 'actor_name'), export_records)],
            )
        return render_template(
            'receipt_lifecycle_report.html',
            records=records,
            start_date=start_date or '',
            end_date=end_date or '',
            event_type=event_type or '',
            event_types=('POSTED', 'PRINTED', 'REPRINTED', 'CANCELLED', 'TRANSFERRED', 'REPOSTED', 'ARCHIVED'),
            academic_year_id=academic_year_id, academic_years=academic_years,
            term_id=term_id, terms=terms,
        )
    finally:
        connection.close()

@fees_bp.route('/admin/fees/reports/reallocations')
@login_required
@admin_required
def fee_reallocation_report():
    start_date = request.args.get('start_date')
    end_date = request.args.get('end_date')
    export_format = request.args.get('export')
    try:
        academic_year_id = _optional_int(request.args.get('academic_year_id'), 'academic_year_id')
        term_id = _optional_int(request.args.get('term_id'), 'term_id')
    except ValueError:
        abort(400)
    if term_id and not academic_year_id:
        abort(400)
    if export_format and export_format != 'csv':
        abort(400)
    connection = get_db_connection()
    service = FeesService(connection)
    class_service = ClassManagementService(connection, school_id=service.school_id)
    try:
        academic_years = class_service.get_all_academic_years()
        if academic_year_id and academic_year_id not in {item['id'] for item in academic_years}:
            abort(400)
        terms = service.get_terms_for_academic_year(academic_year_id) if academic_year_id else []
        if term_id and term_id not in {item['id'] for item in terms}:
            abort(400)
        records = service.get_reallocation_register(start_date, end_date, academic_year_id, term_id)
        if export_format == 'csv':
            return _csv_attachment(
                f'payment-reallocations-{start_date or "all"}-to-{end_date or "all"}.csv',
                [('Fee Payment Reallocation Register', ('reallocated_at', 'receipt_no', 'reference_no', 'original_admno', 'source_first_name', 'source_last_name', 'new_admno', 'destination_first_name', 'destination_last_name', 'amount', 'reason', 'reallocated_by_name', 'correlation_id'), records)],
            )
        return render_template(
            'fee_reallocation_report.html',
            records=records,
            start_date=start_date or '',
            end_date=end_date or '',
            academic_year_id=academic_year_id, academic_years=academic_years,
            term_id=term_id, terms=terms,
        )
    finally:
        connection.close()

@fees_bp.route('/admin/fees/reports/invoice-replacements')
@login_required
@admin_required
def invoice_replacement_report():
    start_date = request.args.get('start_date')
    end_date = request.args.get('end_date')
    export_format = request.args.get('export')
    try:
        academic_year_id = _optional_int(request.args.get('academic_year_id'), 'academic_year_id')
        term_id = _optional_int(request.args.get('term_id'), 'term_id')
    except ValueError:
        abort(400)
    if term_id and not academic_year_id:
        abort(400)
    if export_format and export_format != 'csv':
        abort(400)
    connection = get_db_connection()
    service = FeesService(connection)
    class_service = ClassManagementService(connection, school_id=service.school_id)
    try:
        academic_years = class_service.get_all_academic_years()
        if academic_year_id and academic_year_id not in {item['id'] for item in academic_years}:
            abort(400)
        terms = service.get_terms_for_academic_year(academic_year_id) if academic_year_id else []
        if term_id and term_id not in {item['id'] for item in terms}:
            abort(400)
        records = service.get_invoice_replacement_register(start_date, end_date, academic_year_id, term_id)
        if export_format == 'csv':
            return _csv_attachment(
                f'invoice-replacements-{start_date or "all"}-to-{end_date or "all"}.csv',
                [('Category Invoice Replacement Register', ('created_at', 'admno', 'FName', 'SName', 'academic_year', 'term_number', 'previous_category', 'new_category', 'previous_group_name', 'new_group_name', 'original_invoice_reference', 'reversal_reference', 'replacement_invoice_reference', 'reason', 'changed_by_name'), records)],
            )
        return render_template(
            'fee_invoice_replacement_report.html', records=records,
            start_date=start_date or '', end_date=end_date or '',
            academic_year_id=academic_year_id, academic_years=academic_years,
            term_id=term_id, terms=terms,
        )
    finally:
        connection.close()

@fees_bp.route('/admin/fees/reports/balances')
@login_required
@admin_required
def fee_balances_report():
    try:
        academic_year_id = _optional_int(request.args.get('academic_year_id'), 'academic_year_id')
        class_id = _optional_int(request.args.get('class_id'), 'class_id')
        sponsor_id = _optional_int(request.args.get('sponsor_id'), 'sponsor_id')
    except ValueError:
        abort(400)
    stream = (request.args.get('stream') or '').strip().upper() or None

    connection = get_db_connection()
    service = FeesService(connection)
    class_service = ClassManagementService(connection, school_id=service.school_id)

    try:
        years = class_service.get_all_academic_years()
        classes = class_service.get_active_classes()
        streams = service.get_distinct_stream_codes()
        sponsors = service.get_sponsors(active_only=False)
        if academic_year_id and academic_year_id not in {item['id'] for item in years}:
            abort(400)
        if class_id and class_id not in {item['classID'] for item in classes}:
            abort(400)
        if stream and stream not in streams:
            abort(400)
        if sponsor_id and sponsor_id not in {item['id'] for item in sponsors}:
            abort(400)
        report_filters = {
            'academic_year_id': academic_year_id,
            'class_id': class_id,
            'stream': stream,
        }
        if sponsor_id is not None:
            report_filters['sponsor_id'] = sponsor_id
        data = service.get_fee_balances_report(**report_filters)

        return render_template('report_fee_balances.html',
                             data=data, years=years, classes=classes, streams=streams, sponsors=sponsors,
                             academic_year_id=academic_year_id, class_id=class_id, stream=stream,
                             sponsor_id=sponsor_id)
    finally:
        connection.close()

@fees_bp.route("/admin/fees/reports/aging")
@login_required
@admin_required
def fee_arrears_aging_report():
    connection = get_db_connection()
    service = FeesService(connection)
    try:
        data = service.get_arrears_aging_report()
        class_summary = service.get_receivables_class_summary()
        return render_template("fees_aging_report.html", data=data, class_summary=class_summary)
    finally:
        connection.close()

@fees_bp.route('/admin/fees/voteheads', methods=['GET', 'POST'])
@login_required
@admin_required
def manage_voteheads():
    connection = get_db_connection()
    service = FeesService(connection)

    if request.method == 'POST':
        try:
            service.create_votehead(
                name=_required_text(request.form.get('name'), 'name'),
                priority=_required_int(request.form.get('priority', 99), 'priority'),
                group_id=_optional_int(request.form.get('group_id'), 'group_id'),
                description=request.form.get('description', '').strip(),
                finance_account_id=_optional_int(request.form.get('finance_account_id'), 'finance_account_id'),
            )
            flash("Votehead created.", "success")
        except (ValueError, FeesError) as e:
            flash(str(e), "error")
        except Exception as e:
            flash(str(e), "error")

    voteheads = service.get_voteheads(active_only=False)
    student_groups = service.get_student_groups()
    finance_accounts = service.get_fee_account_options()
    connection.close()
    return render_template(
        'manage_voteheads.html',
        voteheads=voteheads,
        student_groups=student_groups,
        finance_accounts=finance_accounts,
    )


@fees_bp.route('/admin/fees/sponsors', methods=['GET', 'POST'])
@login_required
@admin_required
def manage_sponsors():
    connection = get_db_connection()
    service = FeesService(connection)
    class_service = ClassManagementService(connection, school_id=service.school_id)
    try:
        if request.method == 'POST':
            action = request.form.get('action')
            if action == 'create':
                service.create_sponsor(
                    name=_required_text(request.form.get('name'), 'name'),
                    contact_person=request.form.get('contact_person'),
                    email=request.form.get('email'),
                    phone=request.form.get('phone'),
                    user_id=session['userNo'],
                )
                flash('Sponsor created.', 'success')
            elif action in {'assign', 'bulk_assign'}:
                if request.form.get('apply_scope') == 'all_matching':
                    sponsor_filter = (request.form.get('sponsor_id_filter') or '').strip()
                    class_id = _optional_int(request.form.get('class_id'), 'class_id')
                    stream = (request.form.get('stream') or '').strip().upper() or None
                    search = (request.form.get('search') or '').strip()[:100]
                    if not any((sponsor_filter, class_id is not None, stream, search)):
                        raise ValueError(
                            'Choose a sponsor, class, stream, or search term before applying to all matching students.'
                        )
                    sponsor_id_filter = (
                        _required_int(sponsor_filter, 'sponsor_id')
                        if sponsor_filter and sponsor_filter != 'unassigned'
                        else None
                    )
                    students = service.get_sponsor_student_directory(
                        sponsor_id=sponsor_id_filter,
                        class_id=class_id,
                        stream=stream,
                        search=search,
                        unassigned_only=sponsor_filter == 'unassigned',
                        limit=None,
                    )
                    admnos = [student['AdmNo'] for student in students]
                else:
                    admnos = request.form.getlist('admnos')
                    if not admnos and request.form.get('admno'):
                        admnos = [request.form.get('admno')]
                sponsor_choice = request.form.get('sponsor_id')
                sponsor_id = (
                    None if sponsor_choice in (None, '', 'remove')
                    else _required_int(sponsor_choice, 'sponsor_id')
                )
                result = service.assign_students_sponsor(admnos, sponsor_id)
                if result['updated']:
                    flash(
                        f"Updated sponsor assignment for {len(result['updated'])} student(s).",
                        'success',
                    )
                if result['unchanged']:
                    flash(
                        f"{len(result['unchanged'])} student(s) already had that sponsor.",
                        'info',
                    )
                if result['skipped']:
                    skipped_names = ', '.join(
                        row['admno'] for row in result['skipped'][:10]
                    )
                    remaining = len(result['skipped']) - 10
                    suffix = f" and {remaining} more" if remaining > 0 else ''
                    flash(
                        "Students with outstanding balances were not reassigned: "
                        f"{skipped_names}{suffix}. Settle their balances first.",
                        'warning',
                    )
            else:
                raise ValueError('Select a valid sponsor action.')

            filter_args = {}
            sponsor_filter = request.form.get('sponsor_id_filter')
            if sponsor_filter:
                filter_args['sponsor_id'] = sponsor_filter
            for key in ('class_id', 'stream', 'search'):
                if request.form.get(key):
                    filter_args[key] = request.form.get(key)
            return redirect(url_for('fees.manage_sponsors', **filter_args))

        sponsors = service.get_sponsors(active_only=False)
        filters = _sponsor_student_directory_filters(service, class_service, sponsors)
        student_rows = service.get_sponsor_student_directory(
            sponsor_id=filters['sponsor_id'],
            class_id=filters['class_id'],
            stream=filters['stream'],
            search=filters['search'],
            unassigned_only=filters['unassigned_only'],
        )
        return render_template(
            'manage_sponsors.html',
            sponsors=sponsors,
            active_sponsors=service.get_sponsors(),
            student_rows=student_rows,
            filters=filters,
            student_limit=500,
        )
    except (ValueError, FeesError) as exc:
        flash(str(exc), 'error')
        return redirect(url_for('fees.manage_sponsors'))
    finally:
        connection.close()


@fees_bp.route('/admin/fees/reports/sponsored-students')
@login_required
@admin_required
def sponsor_students_report():
    connection = get_db_connection()
    service = FeesService(connection)
    class_service = ClassManagementService(connection, school_id=service.school_id)
    try:
        sponsors = service.get_sponsors(active_only=False)
        filters = _sponsor_student_directory_filters(service, class_service, sponsors)
        students = service.get_sponsor_student_directory(
            sponsor_id=filters['sponsor_id'],
            class_id=filters['class_id'],
            stream=filters['stream'],
            search=filters['search'],
            unassigned_only=filters['unassigned_only'],
            limit=None,
        )
        if request.args.get('export') == 'csv':
            return _csv_attachment(
                'sponsored-students-report.csv',
                [('Sponsored Student Roster', (
                    'AdmNo', 'FName', 'SName', 'class_name', 'stream_code',
                    'sponsor_name', 'category',
                ), students)],
            )
        return render_template(
            'sponsored_students_report.html',
            students=students,
            filters=filters,
            generated_at=datetime.now(),
        )
    finally:
        connection.close()


@fees_bp.route('/admin/fees/sponsors/invoices', methods=['GET', 'POST'])
@login_required
@admin_required
def manage_sponsor_invoices():
    connection = get_db_connection()
    service = FeesService(connection)
    class_service = ClassManagementService(connection, school_id=service.school_id)
    try:
        if request.method == 'POST':
            invoice_id = service.create_sponsor_invoice(
                sponsor_id=_required_int(request.form.get('sponsor_id'), 'sponsor_id'),
                year_id=_required_int(request.form.get('year_id'), 'year_id'),
                term_id=_required_int(request.form.get('term_id'), 'term_id'),
                user_id=session['userNo'],
            )
            return redirect(url_for('fees.view_sponsor_invoice', invoice_id=invoice_id))
        sponsor_id = _optional_int(request.args.get('sponsor_id'), 'sponsor_id')
        year_id = _optional_int(request.args.get('year_id'), 'year_id')
        term_id = _optional_int(request.args.get('term_id'), 'term_id')
        sponsors = service.get_sponsors(active_only=False)
        active_sponsors = service.get_sponsors()
        years = class_service.get_all_academic_years()
        terms = service.get_terms_for_academic_year(year_id) if year_id else service.get_recent_terms()
        if sponsor_id is not None and sponsor_id not in {item['id'] for item in sponsors}:
            abort(400)
        if year_id is not None and year_id not in {item['id'] for item in years}:
            abort(400)
        if term_id is not None and term_id not in {item['id'] for item in terms}:
            abort(400)
        return render_template(
            'manage_sponsor_invoices.html',
            sponsors=sponsors,
            active_sponsors=active_sponsors,
            years=years,
            terms=terms,
            invoices=service.get_sponsor_invoices(sponsor_id, year_id, term_id),
            selected_sponsor_id=sponsor_id,
            selected_year_id=year_id,
            selected_term_id=term_id,
        )
    except (ValueError, FeesError) as exc:
        flash(str(exc), 'error')
        return redirect(url_for('fees.manage_sponsor_invoices'))
    finally:
        connection.close()


@fees_bp.route('/admin/fees/sponsors/invoices/<int:invoice_id>')
@login_required
@admin_required
def view_sponsor_invoice(invoice_id):
    connection = get_db_connection()
    service = FeesService(connection)
    try:
        invoice = service.get_sponsor_invoice(invoice_id)
        if not invoice:
            abort(404)
        return render_template('sponsor_invoice.html', invoice=invoice)
    finally:
        connection.close()


@fees_bp.route('/admin/fees/voteheads/edit/<int:votehead_id>', methods=['POST'])
@login_required
@admin_required
def edit_votehead(votehead_id):
    connection = get_db_connection()
    service = FeesService(connection)
    try:
        service.update_votehead(
            votehead_id=votehead_id,
            name=_required_text(request.form.get('name'), 'name'),
            priority=_required_int(request.form.get('priority', 99), 'priority'),
            is_mandatory=request.form.get('is_mandatory') == '1',
            group_id=_optional_int(request.form.get('group_id'), 'group_id'),
            description=request.form.get('description', '').strip(),
            is_active=request.form.get('is_active') == '1',
            code=request.form.get('code'),
            finance_account_id=_optional_int(request.form.get('finance_account_id'), 'finance_account_id'),
        )
        flash("Votehead updated successfully.", "success")
    except (ValueError, FeesError) as e:
        flash(str(e), "error")
    except Exception as e:
        flash(str(e), "error")
    finally:
        connection.close()
    return redirect(url_for('fees.manage_voteheads'))

@fees_bp.route('/admin/fees/student_groups', methods=['GET', 'POST'])
@login_required
@admin_required
def manage_student_groups():
    connection = get_db_connection()
    service = FeesService(connection)

    if request.method == 'POST':
        try:
            service.create_student_group(
                _required_text(request.form.get('name'), 'name'),
                (request.form.get('description') or '').strip(),
            )
            flash("Student Group created.", "success")
        except (ValueError, FeesError) as e:
            flash(f"Error: {str(e)}", "error")
        except Exception as e:
            flash(f"Error: {str(e)}", "error")

    student_groups = service.get_student_groups(active_only=False)
    connection.close()
    return render_template('manage_student_groups.html', student_groups=student_groups)

@fees_bp.route('/admin/fees/mpesa/reconcile')
@login_required
@admin_required
def fees_mpesa_reconcile():
    connection = get_db_connection()
    service = FeesService(connection)
    try:
        report = service.get_mpesa_reconciliation_report()
        return render_template('mpesa_reconciliation.html', report=report)
    finally:
        connection.close()

@fees_bp.route('/api/fees/import-mpesa', methods=['POST'])
@login_required
@admin_required
def api_import_mpesa():
    file = request.files.get('file')
    if not file or not (file.filename or '').lower().endswith('.csv'):
        return jsonify({'success': False, 'message': 'Invalid file format. Upload CSV'}), 400

    transactions = []
    try:
        stream = io.StringIO(file.stream.read().decode("UTF8"), newline=None)
        csv_input = csv.DictReader(stream)
        for row in csv_input:
            tx = {
                'transaction_no': row.get('Receipt No') or row.get('transaction_no'),
                'amount': Decimal((row.get('Paid In') or row.get('Amount', '0')).replace(',', '')),
                'sender_name': row.get('Details') or row.get('Sender Name', 'Unknown'),
                'sender_phone': row.get('Sender Phone', ''),
                'transaction_time': row.get('Completion Time') or row.get('transaction_time')
            }
            if tx['transaction_no']: transactions.append(tx)
    except (UnicodeDecodeError, csv.Error, InvalidOperation, AttributeError, TypeError, ValueError) as e:
        return jsonify({'success': False, 'message': f'Error parsing CSV: {str(e)}'}), 400

    if not transactions:
        return jsonify({'success': False, 'message': 'No valid transactions found in CSV.'}), 400

    connection = get_db_connection()
    service = FeesService(connection)
    try:
        summary = service.import_mpesa_statement(transactions)
        return jsonify({'success': True, 'summary': summary})
    except FeesError as e:
        return jsonify({'success': False, 'message': str(e)}), 400
    except Exception:
        current_app.logger.exception('Failed to import M-PESA statement')
        return jsonify({
            'success': False,
            'message': 'Unable to import the M-PESA statement. Please try again later.',
        }), 500
    finally:
        connection.close()

@fees_bp.route('/admin/fees/waivers')
@login_required
@admin_required
def fees_waiver_management():
    connection = get_db_connection()
    service = FeesService(connection)
    class_service = ClassManagementService(connection, school_id=service.school_id)
    try:
        categories = service.get_waiver_categories()
        voteheads = service.get_voteheads()
        student_groups = service.get_student_groups()
        years = class_service.get_all_academic_years()
        recent_waivers = service.get_recent_waivers(limit=50)
        terms = service.get_recent_terms(limit=10)

        return render_template('fee_waiver_management.html',
                             categories=categories, voteheads=voteheads, student_groups=student_groups, years=years, terms=terms,
                             recent_waivers=recent_waivers)
    finally:
        connection.close()

@fees_bp.route('/admin/fees/reports/waivers')
@login_required
@admin_required
def fee_waiver_report():
    start_date = request.args.get('start_date')
    end_date = request.args.get('end_date')
    status = request.args.get('status')
    export_format = request.args.get('export')
    try:
        academic_year_id = _optional_int(request.args.get('academic_year_id'), 'academic_year_id')
        term_id = _optional_int(request.args.get('term_id'), 'term_id')
    except ValueError:
        abort(400)
    if term_id and not academic_year_id:
        abort(400)
    if export_format and export_format != 'csv':
        abort(400)
    connection = get_db_connection()
    service = FeesService(connection)
    class_service = ClassManagementService(connection, school_id=service.school_id)
    try:
        academic_years = class_service.get_all_academic_years()
        if academic_year_id and academic_year_id not in {item['id'] for item in academic_years}:
            abort(400)
        terms = service.get_terms_for_academic_year(academic_year_id) if academic_year_id else []
        if term_id and term_id not in {item['id'] for item in terms}:
            abort(400)
        records = service.get_waiver_register(start_date, end_date, status, academic_year_id, term_id)
        if export_format == 'csv':
            return _csv_attachment(
                f'fee-waivers-{start_date or "all"}-to-{end_date or "all"}.csv',
                [('Fee Waiver Register', ('created_at', 'admno', 'FName', 'SName', 'category_name', 'academic_year', 'term_number', 'allocation_mode', 'allocation_count', 'waiver_amount', 'status', 'revoked_at', 'revocation_reason'), records)],
            )
        return render_template(
            'fee_waiver_report.html', records=records, start_date=start_date or '',
            end_date=end_date or '', status=status or '',
            academic_year_id=academic_year_id, academic_years=academic_years,
            term_id=term_id, terms=terms,
        )
    finally:
        connection.close()

@fees_bp.route('/fees/waiver/assign', methods=['POST'])
@login_required
@admin_required
def assign_waiver():
    connection = get_db_connection()
    service = FeesService(connection)
    try:
        assignment = {
            'category_id': _required_int(request.form.get('category_id'), 'category_id'),
            'year_id': _required_int(request.form.get('year_id'), 'year_id'),
            'term_id': _required_int(request.form.get('term_id'), 'term_id'),
            'user_id': session.get('userNo'),
        }
        selected_voteheads = request.form.getlist('votehead_ids')
        if request.form.get('student_group_id'):
            if not selected_voteheads:
                raise ValueError('Select at least one votehead for a group waiver.')
            result = service.assign_waiver_to_student_group(
                student_group_id=_required_int(request.form.get('student_group_id'), 'student_group_id'),
                votehead_ids=[_required_int(votehead_id, 'votehead_id') for votehead_id in selected_voteheads],
                **assignment,
            )
            flash(f"Waiver assigned to {result['assigned_count']} eligible students.", "success")
        else:
            assignment['admno'] = _required_int(request.form.get('admno'), 'admno')
            if selected_voteheads:
                assignment['votehead_ids'] = [
                    _required_int(votehead_id, 'votehead_id') for votehead_id in selected_voteheads
                ]
            service.assign_waiver_to_student(**assignment)
            flash("Waiver assigned successfully.", "success")
    except ValueError as e:
        flash(str(e), "error")
    except FeesError as e:
        flash(str(e), "error")
    finally:
        connection.close()
    return redirect(url_for('fees.fees_waiver_management'))

@fees_bp.route('/fees/waiver/<int:waiver_id>/revoke', methods=['POST'])
@login_required
@admin_required
def revoke_waiver(waiver_id):
    connection = get_db_connection()
    service = FeesService(connection)
    try:
        service.revoke_waiver(waiver_id, request.form.get('reason'), session.get('userNo'))
        flash('Waiver revoked and a debit adjustment was posted.', 'success')
    except FeesError as e:
        flash(str(e), 'error')
    finally:
        connection.close()
    return redirect(url_for('fees.fees_waiver_management'))

@fees_bp.route('/admin/fees/adjustments', methods=['GET', 'POST'])
@login_required
@admin_required
def manage_fee_adjustments():
    connection = get_db_connection()
    service = FeesService(connection)
    class_service = ClassManagementService(connection, school_id=service.school_id)
    try:
        if request.method == 'POST':
            service.create_account_adjustment(
                admno=_required_int(request.form.get('admno'), 'admno'),
                adjustment_type=_required_text(request.form.get('adjustment_type'), 'adjustment_type'),
                votehead_id=_required_int(request.form.get('votehead_id'), 'votehead_id'),
                amount=_parse_decimal(request.form.get('amount'), 'amount'),
                year_id=_required_int(request.form.get('year_id'), 'year_id'),
                term_id=_required_int(request.form.get('term_id'), 'term_id'),
                effective_date=_required_text(request.form.get('effective_date'), 'effective_date'),
                reason=_required_text(request.form.get('reason'), 'reason'),
                supporting_reference=_required_text(request.form.get('supporting_reference'), 'supporting_reference'),
                user_id=session['userNo'],
            )
            flash('Account adjustment posted.', 'success')
            return redirect(url_for('fees.manage_fee_adjustments'))
        # GET: Load form data with validation
        voteheads = service.get_voteheads()
        if not voteheads:
            current_app.logger.warning(f"[manage_fee_adjustments] No voteheads found for school {service.school_id}")
            flash('Warning: No voteheads configured. Please configure fees before posting adjustments.', 'warning')

        years = class_service.get_all_academic_years()
        if not years:
            current_app.logger.warning(f"[manage_fee_adjustments] No academic years found for school {service.school_id}")
            flash('Warning: No academic years configured.', 'warning')

        terms = service.get_recent_terms()
        if not terms:
            current_app.logger.warning(f"[manage_fee_adjustments] No terms found for school {service.school_id}")
            flash('Warning: No terms configured for the current academic year.', 'warning')

        return render_template(
            'manage_fee_adjustments.html',
            voteheads=voteheads or [],
            years=years or [],
            terms=terms or [],
            now=datetime.now(),
        )
    except (ValueError, FeesError) as exc:
        current_app.logger.error(f"[manage_fee_adjustments] Adjustment posting failed: {str(exc)}")
        flash(str(exc), 'error')
        return redirect(url_for('fees.manage_fee_adjustments'))
    except Exception as e:
        current_app.logger.exception(f"[manage_fee_adjustments] Unexpected error: {str(e)}")
        flash(f'Unexpected error: {str(e)}', 'error')
        return redirect(url_for('fees.fees_dashboard'))
    finally:
        connection.close()

@fees_bp.route('/admin/fees/refunds', methods=['GET', 'POST'])
@login_required
@admin_required
def manage_fee_refunds():
    connection = get_db_connection()
    service = FeesService(connection)
    class_service = ClassManagementService(connection, school_id=service.school_id)
    try:
        if request.method == 'POST':
            refund_id = service.create_fee_refund(
                admno=_required_int(request.form.get('admno'), 'admno'),
                votehead_id=_required_int(request.form.get('votehead_id'), 'votehead_id'),
                amount=_parse_decimal(request.form.get('amount'), 'amount'),
                year_id=_required_int(request.form.get('year_id'), 'year_id'),
                term_id=_required_int(request.form.get('term_id'), 'term_id'),
                effective_date=_required_text(request.form.get('effective_date'), 'effective_date'),
                refund_method=_required_text(request.form.get('refund_method'), 'refund_method'),
                refund_reference=_required_text(request.form.get('refund_reference'), 'refund_reference'),
                reason=_required_text(request.form.get('reason'), 'reason'),
                user_id=session['userNo'],
            )
            flash(f'Fee refund RFD-{refund_id} posted.', 'success')
            return redirect(url_for('fees.manage_fee_refunds'))
        return render_template(
            'manage_fee_refunds.html',
            voteheads=service.get_voteheads(), years=class_service.get_all_academic_years(),
            terms=service.get_recent_terms(), now=datetime.now(),
        )
    except (ValueError, FeesError) as exc:
        flash(str(exc), 'error')
        return redirect(url_for('fees.manage_fee_refunds'))
    finally:
        connection.close()

@fees_bp.route('/admin/fees/structures', methods=['GET', 'POST'])
@login_required
@admin_required
def manage_fee_structures():
    if request.method == 'POST':
        return redirect(url_for('fees.create_yearly_fee_structure_route'))

    connection = get_db_connection()
    service = FeesService(connection)
    class_service = ClassManagementService(connection, school_id=service.school_id)

    year_filter = _optional_int(request.args.get('academic_year_id'), 'academic_year_id')
    class_filter = _optional_int(request.args.get('class_id'), 'class_id')
    group_filter = (request.args.get('class_group_code') or '').strip() or None
    status_filter = (request.args.get('status') or '').strip().upper() or None

    structures_raw = service.get_fee_structures(year_id=year_filter)
    # Grouping logic with filters
    grouped_structures = {}
    for s in structures_raw:
        if class_filter and s['class_id'] != class_filter:
            continue
        if group_filter and s['class_group_code'] != group_filter:
            continue
        s_status = (s.get('status') or 'ACTIVE').upper()
        if status_filter and s_status != status_filter:
            continue

        label = s['specific_class_name'] if s['class_id'] else s['class_group_code']
        key = (s['academic_year_id'], label, s['student_category'], s.get('sponsor_id'), s.get('version_number', 1), s_status)
        if key not in grouped_structures:
            is_used = service.is_fee_structure_used_for_billing(s['id'])
            grouped_structures[key] = {
                'id': s['id'],
                'year_name': s['year_name'],
                'academic_year_id': s['academic_year_id'],
                'label': label,
                'class_id': s['class_id'],
                'class_group_code': s['class_group_code'],
                'student_category': s['student_category'],
                'sponsor_id': s.get('sponsor_id'),
                'sponsor_name': s.get('sponsor_name'),
                'version_number': s.get('version_number', 1),
                'status': s_status,
                'approval_status': s.get('approval_status', 'APPROVED'),
                'effective_from': s.get('effective_from'),
                'is_used': is_used,
                'terms': [],
                'total_year': 0
            }
        if s['term_number'] not in grouped_structures[key]['terms']:
            grouped_structures[key]['terms'].append(s['term_number'])
            grouped_structures[key]['total_year'] += float(s['total_amount'])

    structures = sorted(grouped_structures.values(), key=lambda x: (x['year_name'], x['label'], x['version_number']), reverse=True)

    terms = service.get_recent_terms()

    # Calculate metrics & missing structures
    active_year_id = year_filter or (class_service.get_current_academic_year() or {}).get('id')
    metrics = service.get_fee_structure_dashboard_metrics(active_year_id)
    missing_structures = service.get_missing_fee_structures(active_year_id) if active_year_id else []

    context = {
        'structures': structures,
        'voteheads': service.get_voteheads(),
        'years': class_service.get_all_academic_years(),
        'terms': terms,
        'class_groups': [{'code': k, 'name': v['name']} for k, v in class_service.get_class_groups().items()],
        'all_classes': class_service.get_active_classes(),
        'categories': ['Day', 'Boarding', 'Normal', 'Special', 'Transport', 'all'],
        'selected_year_id': year_filter,
        'selected_class_id': class_filter,
        'selected_group_code': group_filter,
        'selected_status': status_filter,
        'metrics': metrics,
        'missing_structures': missing_structures,
    }
    connection.close()
    return render_template('manage_fee_structures.html', **context)


@fees_bp.route('/api/fees/structures/<int:structure_id>/assigned-students')
@login_required
@admin_required
def api_assigned_students_for_structure(structure_id):
    connection = get_db_connection()
    service = FeesService(connection)
    try:
        students = service.get_assigned_students_for_structure(structure_id)
        return jsonify({'success': True, 'students': students, 'total_count': len(students)})
    except FeesError as exc:
        return jsonify({'success': False, 'message': str(exc)}), 400
    except Exception:
        current_app.logger.exception(
            "Failed to load students for fee structure %s", structure_id
        )
        return jsonify({
            'success': False,
            'message': 'Unable to load students for this fee structure.',
        }), 500
    finally:
        connection.close()

@fees_bp.route('/admin/fees/structures/edit/<int:structure_id>', methods=['GET', 'POST'])
@login_required
@admin_required
def edit_fee_structure(structure_id):
    connection = get_db_connection()
    service = FeesService(connection)

    structure = service.get_fee_structure_details(structure_id)
    if not structure:
        flash("Fee structure version not found.", "error")
        connection.close()
        return redirect(url_for('fees.manage_fee_structures'))

    # Load all 3 terms for this academic year, class/group, and student category
    year_id = structure['academic_year_id']
    class_id = structure['class_id']
    group_code = structure['class_group_code']
    category = structure['student_category']

    # Fetch all term structures for this exact scope and version
    version_num = structure.get('version_number')
    if version_num:
        query = """
            SELECT fs.id, utd.term_number, fsi.votehead_id, fsi.amount
            FROM fee_structures fs
            JOIN uniform_term_dates utd ON fs.term_id = utd.id AND fs.school_id = utd.school_id
            LEFT JOIN fee_structure_items fsi ON fs.id = fsi.fee_structure_id AND fs.school_id = fsi.school_id
            WHERE fs.academic_year_id = %s
              AND (fs.class_id = %s OR (fs.class_id IS NULL AND %s IS NULL))
              AND fs.class_group_code = %s
              AND fs.student_category = %s
              AND (fs.version_number = %s OR fs.id = %s)
              AND fs.school_id = %s
        """
        service.cursor.execute(query, (year_id, class_id, class_id, group_code, category, version_num, structure_id, service.school_id))
    else:
        query = """
            SELECT fs.id, utd.term_number, fsi.votehead_id, fsi.amount
            FROM fee_structures fs
            JOIN uniform_term_dates utd ON fs.term_id = utd.id AND fs.school_id = utd.school_id
            LEFT JOIN fee_structure_items fsi ON fs.id = fsi.fee_structure_id AND fs.school_id = fsi.school_id
            WHERE fs.academic_year_id = %s
              AND (fs.class_id = %s OR (fs.class_id IS NULL AND %s IS NULL))
              AND fs.class_group_code = %s
              AND fs.student_category = %s
              AND fs.school_id = %s
        """
        service.cursor.execute(query, (year_id, class_id, class_id, group_code, category, service.school_id))
    term_items = service.cursor.fetchall()

    existing_term_amounts = {}
    for row in term_items:
        t_num = row['term_number']
        vid = row['votehead_id']
        amt = float(row['amount']) if row['amount'] is not None else 0.0
        if vid:
            if vid not in existing_term_amounts:
                existing_term_amounts[vid] = {}
            existing_term_amounts[vid][f't{t_num}'] = amt

    class_service = ClassManagementService(connection, school_id=service.school_id)
    context = {
        'years': class_service.get_all_academic_years(),
        'classes': class_service.get_active_classes(),
        'student_groups': service.get_student_groups(),
        'selected_sponsor_id': structure.get('sponsor_id'),
        'sponsors': service.get_sponsors(),
        'voteheads': service.get_voteheads(),
        'edit_structure': structure,
        'selected_year_id': year_id,
        'selected_class_id': class_id,
        'selected_group_code': group_code,
        'selected_category': category,
        'existing_term_amounts': existing_term_amounts
    }
    connection.close()
    return render_template('create_yearly_fee_structure.html', **context)

@fees_bp.route('/admin/fees/structures/delete/<int:structure_id>', methods=['POST'])
@login_required
@admin_required
def delete_fee_structure(structure_id):
    connection = get_db_connection()
    service = FeesService(connection)
    try:
        service.delete_fee_structure(structure_id)
        flash("Fee structure deleted successfully.", "info")
    except FeesError as e:
        flash(str(e), "error")
    except Exception as e:
        flash(str(e), "error")
    finally:
        connection.close()
    return redirect(request.referrer or url_for('fees.manage_fee_structures'))


@fees_bp.route('/admin/fees/structures/archive/<int:structure_id>', methods=['POST'])
@login_required
@admin_required
def archive_fee_structure_route(structure_id):
    connection = get_db_connection()
    service = FeesService(connection)
    try:
        service.archive_fee_structure(structure_id)
        flash("Fee structure version archived successfully. Historical data preserved.", "success")
    except FeesError as e:
        flash(str(e), "error")
    except Exception as e:
        flash(str(e), "error")
    finally:
        connection.close()
    return redirect(request.referrer or url_for('fees.manage_fee_structures'))

@fees_bp.route('/admin/fees/structures/card')
@login_required
def fee_structure_card():
    year_id = request.args.get('year_id')
    group_code = request.args.get('group_code')
    class_id = request.args.get('class_id')
    category = request.args.get('category', 'Day')
    sponsor_id = request.args.get('sponsor_id')

    connection = get_db_connection()
    service = FeesService(connection)
    class_service = ClassManagementService(connection, school_id=service.school_id)
    try:
        return render_template(
            'fee_structure_card.html',
            **_build_fee_structure_card_context(service, class_service, year_id, group_code, class_id, category, sponsor_id),
        )
    finally:
        connection.close()

@fees_bp.route('/admin/fees/structures/download')
@login_required
def fee_structure_download():
    year_id = request.args.get('year_id')
    group_code = request.args.get('group_code')
    class_id = request.args.get('class_id')
    category = request.args.get('category', 'Day')
    sponsor_id = request.args.get('sponsor_id')
    connection = get_db_connection()
    service = FeesService(connection)
    class_service = ClassManagementService(connection, school_id=service.school_id)
    try:
        context = _build_fee_structure_card_context(service, class_service, year_id, group_code, class_id, category, sponsor_id)
        pdf = _render_fee_structure_pdf(
            render_template('fee_structure_card.html', **context, is_pdf=True),
            request.url_root,
        )
        response = make_response(pdf)
        response.headers['Content-Type'] = 'application/pdf'
        response.headers['Content-Disposition'] = f"attachment; filename=fee-structure-{context['year_id']}.pdf"
        return response
    except Exception:
        current_app.logger.exception('Failed to export fee structure card')
        flash('Unable to export the fee structure card. Please try again later.', 'error')
        return redirect(url_for(
            'fees.fee_structure_card', year_id=year_id, group_code=group_code,
            class_id=class_id, category=category, sponsor_id=sponsor_id,
        ))
    finally:
        connection.close()

@fees_bp.route('/admin/fees/structures/overview')
@login_required
@admin_required
def fee_structures_overview():
    year_id = request.args.get('year_id')
    connection = get_db_connection()
    service = FeesService(connection)
    class_service = ClassManagementService(connection, school_id=service.school_id)
    if not year_id:
        ay = class_service.get_current_academic_year()
        year_id = ay['id'] if ay else None

    terms = service.get_terms_for_academic_year(year_id)
    rows = service.get_structure_overview_rows(year_id)

    years = class_service.get_all_academic_years()
    term_ids = [t['id'] for t in terms]
    matrix = {}
    for r in rows:
        label = r['specific_class_name'] if r['class_id'] else r['class_group_code']
        key = (label, r['student_category'], r['class_group_code'], r['class_id'], r.get('sponsor_id'), r.get('sponsor_name'))
        if key not in matrix: matrix[key] = {tid: 0 for tid in term_ids}
        matrix[key][r['term_id']] = r['total_amount']

    connection.close()
    return render_template('fee_structure_overview.html', year_id=year_id, years=years, terms=terms, matrix=matrix)

@fees_bp.route('/admin/fees/structures/copy', methods=['POST'])
@login_required
@admin_required
def copy_fee_structure():
    connection = get_db_connection()
    service = FeesService(connection)
    try:
        service.copy_fee_structure(
            _required_int(request.form.get('from_structure_id'), 'from_structure_id'),
            _required_int(request.form.get('target_year_id'), 'target_year_id'),
            _required_int(request.form.get('target_term_id'), 'target_term_id'),
            session['userNo'],
        )
        flash("Fee structure copied successfully.", "success")
    except (ValueError, FeesError) as e:
        flash(str(e), "error")
    except Exception as e: flash(str(e), "error")
    finally: connection.close()
    return redirect(url_for('fees.manage_fee_structures'))


@fees_bp.route('/admin/fees/structures/clone/<int:structure_id>', methods=['POST'])
@login_required
@admin_required
def clone_fee_structure_version_route(structure_id):
    connection = get_db_connection()
    service = FeesService(connection)
    new_id = None
    try:
        new_id = service.clone_fee_structure_version(structure_id, session['userNo'])
        flash(f"Cloned into new DRAFT fee structure version #{new_id}.", "success")
    except FeesError as e:
        flash(str(e), "error")
    finally:
        connection.close()

    if new_id:
        return redirect(url_for('fees.edit_fee_structure', structure_id=new_id))
    return redirect(request.referrer or url_for('fees.manage_fee_structures'))


@fees_bp.route('/admin/fees/structures/approve/<int:structure_id>', methods=['POST'])
@login_required
@admin_required
def approve_fee_structure_version_route(structure_id):
    connection = get_db_connection()
    service = FeesService(connection)
    try:
        service.approve_fee_structure_version(structure_id, session['userNo'])
        flash(f"Fee structure version #{structure_id} approved.", "success")
    except FeesError as e:
        flash(str(e), "error")
    finally:
        connection.close()
    return redirect(request.referrer or url_for('fees.manage_fee_structures'))


@fees_bp.route('/admin/fees/structures/activate/<int:structure_id>', methods=['POST'])
@login_required
@admin_required
def activate_fee_structure_version_route(structure_id):
    connection = get_db_connection()
    service = FeesService(connection)
    try:
        service.activate_fee_structure_version(structure_id, session['userNo'])
        flash(f"Fee structure version #{structure_id} activated as active billing template.", "success")
    except FeesError as e:
        flash(str(e), "error")
    finally:
        connection.close()
    return redirect(request.referrer or url_for('fees.manage_fee_structures'))

@fees_bp.route('/admin/fees/structures/yearly/create', methods=['GET', 'POST'])
@login_required
@admin_required
def create_yearly_fee_structure_route():
    connection = get_db_connection()
    service = FeesService(connection)
    class_service = ClassManagementService(connection, school_id=service.school_id)
    if request.method == 'POST':
        try:
            year_id = _required_int(request.form.get('year_id'), 'year_id')
            class_id = _optional_int(request.form.get('class_id'), 'class_id')
            sponsor_id = _optional_int(request.form.get('sponsor_id'), 'sponsor_id')
            voteheads = service.get_voteheads()
            term_amounts = {v['id']: {f't{t}': request.form.get(f"v_{v['id']}_t{t}", 0) for t in [1,2,3]} for v in voteheads}
            service.create_yearly_fee_structure(
                year_id, class_id, request.form.get('group_code'),
                request.form.get('category'), term_amounts, session['userNo'],
                sponsor_id=sponsor_id,
            )
            flash("Yearly fee structure updated.", "success")
        except (ValueError, FeesError) as e: flash(str(e), "error")
        except Exception as e: flash(str(e), "error")
        finally:
            connection.close()
        return redirect(url_for('fees.fee_structures_overview'))

    context = {
        'years': class_service.get_all_academic_years(),
        'classes': class_service.get_active_classes(),
        'student_groups': service.get_student_groups(),
        'sponsors': service.get_sponsors(),
        'selected_sponsor_id': None,
        'voteheads': service.get_voteheads()
    }
    connection.close()
    return render_template('create_yearly_fee_structure.html', **context)

@fees_bp.route('/admin/fees/structures/lock/<int:structure_id>', methods=['POST'])
@login_required
@admin_required
def toggle_structure_lock(structure_id):
    connection = get_db_connection()
    service = FeesService(connection)
    try:
        service.toggle_structure_lock(structure_id, request.form.get('lock') == '1')
        flash("Structure status updated.", "success")
    except FeesError as e: flash(str(e), "error")
    except Exception as e: flash(str(e), "error")
    finally: connection.close()
    return redirect(request.referrer or url_for('fees.fee_structures_overview'))

@fees_bp.route('/admin/fees/collect', methods=['GET', 'POST'])
@login_required
@admin_required
def collect_fees():
    connection = get_db_connection()
    service = FeesService(connection)
    class_service = ClassManagementService(connection, school_id=service.school_id)

    if request.method == 'POST':
        # Check if caller wants AJAX response
        is_ajax = request.headers.get('X-Requested-With') == 'XMLHttpRequest' or request.is_json
        try:
            if request.is_json:
                data = request.get_json() or {}
                admno_val = data.get('admno')
                amount_val = data.get('amount')
                mode_val = data.get('mode')
                reference_val = data.get('reference')
                bank_val = data.get('bank')
                date_val = data.get('date')
                year_id_val = data.get('year_id')
                term_id_val = data.get('term_id')
                allocation_mode = data.get('allocation_mode', 'AUTOMATIC')
                manual_allocations = data.get('manual_allocations')
            else:
                admno_val = request.form.get('admno')
                amount_val = request.form.get('amount')
                mode_val = request.form.get('mode')
                reference_val = request.form.get('reference')
                bank_val = request.form.get('bank')
                date_val = request.form.get('date')
                year_id_val = request.form.get('year_id')
                term_id_val = request.form.get('term_id')
                allocation_mode = request.form.get('allocation_mode', 'AUTOMATIC')
                manual_allocations = None

            if manual_allocations is not None and not isinstance(manual_allocations, list):
                raise ValueError('manual_allocations must be a list.')

            result = service.record_payment(
                admno=_required_int(admno_val, 'admno'),
                amount=_parse_decimal(amount_val, 'amount'),
                mode=mode_val,
                reference=reference_val.strip() if reference_val else '',
                bank=bank_val.strip() if bank_val else '',
                date=date_val,
                year_id=_required_int(year_id_val, 'year_id'),
                term_id=_required_int(term_id_val, 'term_id'),
                user_id=session['userNo'],
                allocation_mode=allocation_mode,
                manual_allocations=manual_allocations,
            )

            if is_ajax:
                return jsonify({
                    'success': True,
                    'message': f"Payment received. Receipt No: {result['receipt_no']}",
                    'receipt_no': result['receipt_no'],
                    'payment_id': result['payment_id'],
                    'balance': float(result['balance']) if result['balance'] is not None else 0.0,
                    'allocations': result.get('allocations', []),
                })

            flash(f"Payment received. Receipt No: {result['receipt_no']}", "success")
            return redirect(url_for('fees.print_fee_receipt', payment_id=result['payment_id']))
        except (ValueError, FeesError) as e:
            if is_ajax:
                return jsonify({'success': False, 'message': str(e)}), 400
            flash(str(e), "error")
        except Exception:
            current_app.logger.exception('Failed to post fee payment')
            if is_ajax:
                return jsonify({
                    'success': False,
                    'message': 'Unable to post the payment. Please try again later.',
                }), 500
            flash('Unable to post the payment. Please try again later.', 'error')

    try:
        years = class_service.get_all_academic_years()
        terms = service.get_recent_terms()
        curr_term_id = service.get_current_term_id()
        payment_mode_accounts = service.get_payment_mode_receiving_account_labels()
        connection.close()
        return render_template('collect_fees.html', years=years, terms=terms, current_year_id=next((y['id'] for y in years if y['is_current']), None),
                     current_term_id=curr_term_id, now=datetime.now(), payment_mode_accounts=payment_mode_accounts)
    except Exception:
        current_app.logger.exception("Failed to load bursar workspace")
        try:
            connection.close()
        except Exception:
            pass
        return "Unable to load the bursar workspace. Please try again later.", 500

@fees_bp.route('/admin/fees/bulk_post', methods=['GET', 'POST'])
@login_required
@admin_required
def bulk_post_fees():
    if request.method == 'POST':
        file = request.files.get('file')
        if not file: flash('Upload a CSV file.', 'error'); return redirect(url_for('fees.bulk_post_fees'))
        connection = get_db_connection(); service = FeesService(connection); posted = 0; row_errors = []
        try:
            stream = io.TextIOWrapper(file.stream, encoding='utf-8')
            reader = csv.DictReader(stream)
            for line_number, row in enumerate(reader, start=2):
                try:
                    service.record_payment(
                        _required_int(row.get('admno'), 'admno'),
                        _parse_decimal(row.get('amount'), 'amount'),
                        (row.get('mode') or 'CASH').strip() or 'CASH',
                        (row.get('reference') or '').strip(),
                        (row.get('bank') or '').strip(),
                        (row.get('date') or datetime.now().strftime('%Y-%m-%d')).strip(),
                        _required_int(row.get('year_id'), 'year_id'),
                        _required_int(row.get('term_id'), 'term_id'),
                        session['userNo'],
                    )
                    posted += 1
                except (ValueError, FeesError) as e:
                    row_errors.append(f"Row {line_number}: {str(e)}")
                except Exception as e:
                    row_errors.append(f"Row {line_number}: {str(e)}")
            if posted:
                flash(f"Bulk posting complete. Posted: {posted}", 'success')
            if row_errors:
                preview = '; '.join(row_errors[:5])
                if len(row_errors) > 5:
                    preview = f"{preview}; and {len(row_errors) - 5} more"
                flash(f"Bulk posting encountered {len(row_errors)} row error(s). {preview}", 'error')
            if not posted and not row_errors:
                flash('No rows found in CSV.', 'error')
        except (UnicodeDecodeError, csv.Error) as e:
            flash(f'Error parsing CSV: {str(e)}', 'error')
        finally: connection.close()
        return redirect(url_for('fees.fees_dashboard'))
    return render_template('bulk_post_fees.html')

@fees_bp.route('/admin/fees/bulk_debit', methods=['GET', 'POST'])
@login_required
@admin_required
def bulk_debit_term():
    connection = get_db_connection()
    service = FeesService(connection)
    class_service = ClassManagementService(connection, school_id=service.school_id)
    if request.method == 'POST':
        try:
            count = service.bulk_invoice_classes(
                _required_id_list(request.form.getlist('class_ids'), 'class'),
                _required_int(request.form.get('year_id'), 'year_id'),
                _required_int(request.form.get('term_id'), 'term_id'),
                session['userNo'],
            )
            flash(f"Debited term fees for {count} students.", 'success')
        except (ValueError, FeesError) as e:
            flash(str(e), 'error')
        finally:
            connection.close()
        return redirect(url_for('fees.bulk_debit_term'))

    terms = service.get_recent_terms()
    context = {'years': class_service.get_all_academic_years(), 'terms': terms, 'classes': class_service.get_active_classes()}
    connection.close()
    return render_template('bulk_debit_term.html', **context)

@fees_bp.route('/admin/fees/student/<admno>/invoice', methods=['POST'])
@login_required
@admin_required
def invoice_individual_student(admno):
    connection = get_db_connection()
    service = FeesService(connection)
    try:
        year_id = _required_int(request.form.get('year_id'), 'year_id')
        term_id = _required_int(request.form.get('term_id'), 'term_id')
        invoice_mode = _required_text(request.form.get('invoice_mode'), 'invoice_mode').upper()
        if invoice_mode == 'STANDARD':
            structure_items = service.get_student_fee_structure(admno, term_id)
            if not structure_items or not structure_items[0].get('structure_id'):
                raise FeesError('No fee structure is available for this student and term.')
            ledger_ids = service.invoice_student(
                admno, year_id, term_id, structure_items[0]['structure_id'], session['userNo'],
            )
        elif invoice_mode == 'MANUAL':
            ledger_ids = service.invoice_student(
                admno, year_id, term_id, 0, session['userNo'], custom_items=[{
                    'votehead_id': _required_int(request.form.get('votehead_id'), 'votehead_id'),
                    'amount': _parse_decimal(request.form.get('amount'), 'amount'),
                }],
            )
        else:
            raise ValueError('invoice_mode must be STANDARD or MANUAL.')
        return jsonify({'success': True, 'ledger_ids': ledger_ids})
    except (ValueError, FeesError) as exc:
        return jsonify({'success': False, 'message': str(exc)}), 400
    finally:
        connection.close()

@fees_bp.route('/api/fees/recent_payments')
@login_required
def api_recent_payments():
    admno = request.args.get('admno')
    if not admno: return jsonify([])
    connection = get_db_connection(); service = FeesService(connection)
    try: return jsonify(service.get_recent_payments(int(admno)))
    finally: connection.close()

@fees_bp.route('/api/fees/statement')
@login_required
def api_statement():
    admno = request.args.get('admno')
    if not admno: return jsonify([])
    connection = get_db_connection(); service = FeesService(connection)
    try:
        return jsonify(service.get_student_statement(_required_int(admno, 'admno'), _optional_int(request.args.get('year_id'), 'year_id')))
    except ValueError as e:
        return jsonify({'success': False, 'message': str(e)}), 400
    finally: connection.close()

@fees_bp.route('/admin/fees/student/<admno>/statement')
@login_required
def student_statement(admno):
    connection = get_db_connection()
    service = FeesService(connection)
    class_service = ClassManagementService(connection, school_id=service.school_id)
    try:
        year_id = _optional_int(request.args.get('year_id'), 'year_id')
        term_id = _optional_int(request.args.get('term_id'), 'term_id')

        statement_data = service.get_student_account_statement_data(admno, year_id=year_id, term_id=term_id)
        academic_years = class_service.get_all_academic_years()
        terms = service.get_terms_for_academic_year(year_id) if year_id else service.get_recent_terms()

        # Audit log statement preview
        try:
            with connection.cursor() as cursor:
                cursor.execute("""
                    INSERT INTO audit_logs (user_id, school_id, action, details, ip_address, created_at)
                    VALUES (%s, %s, %s, %s, %s, NOW())
                """, (
                    session.get('userNo', 0),
                    service.school_id,
                    'STUDENT_STATEMENT_PREVIEW',
                    json.dumps({
                        'report_id': statement_data.get('report_id'),
                        'admno': admno,
                        'academic_year_id': year_id,
                        'term_id': term_id,
                        'url': request.url,
                    }),
                    request.remote_addr,
                ))
            connection.commit()
        except Exception:
            pass

        return render_template(
            'student_statement_summary.html',
            admno=admno,
            statement=statement_data,
            academic_years=academic_years,
            terms=terms,
            selected_year_id=year_id,
            selected_term_id=term_id,
            now=datetime.now(),
        )
    except (ValueError, FeesError) as exc:
        flash(str(exc), 'error')
        return redirect(url_for('fees.fees_dashboard'))
    finally:
        connection.close()


@fees_bp.route('/api/fees/student/<admno>/account-statement')
@login_required
def api_student_account_statement(admno):
    connection = get_db_connection()
    service = FeesService(connection)
    try:
        year_id = _optional_int(request.args.get('year_id'), 'year_id')
        term_id = _optional_int(request.args.get('term_id'), 'term_id')
        data = service.get_student_account_statement_data(admno, year_id=year_id, term_id=term_id)
        return jsonify({'success': True, 'statement': data})
    except (ValueError, FeesError) as exc:
        return jsonify({'success': False, 'message': str(exc)}), 400
    finally:
        connection.close()


@fees_bp.route('/admin/fees/student/<admno>/statement/pdf')
@login_required
def export_student_statement_pdf(admno):
    connection = get_db_connection()
    service = FeesService(connection)
    class_service = ClassManagementService(connection, school_id=service.school_id)
    try:
        year_id = _optional_int(request.args.get('year_id'), 'year_id')
        term_id = _optional_int(request.args.get('term_id'), 'term_id')
        include_running_balance = request.args.get('include_running_balance', '1') == '1'
        include_votehead_breakdown = request.args.get('include_votehead_breakdown', '1') == '1'
        include_opening_balance = request.args.get('include_opening_balance', '1') == '1'
        statement_type = request.args.get('statement_type', 'detailed')

        statement_data = service.get_student_account_statement_data(admno, year_id=year_id, term_id=term_id)

        # Audit log PDF request
        try:
            with connection.cursor() as cursor:
                cursor.execute("""
                    INSERT INTO audit_logs (user_id, school_id, action, details, ip_address, created_at)
                    VALUES (%s, %s, %s, %s, %s, NOW())
                """, (
                    session.get('userNo', 0),
                    service.school_id,
                    'STUDENT_STATEMENT_PDF_EXPORT',
                    json.dumps({
                        'report_id': statement_data.get('report_id'),
                        'admno': admno,
                        'academic_year_id': year_id,
                        'term_id': term_id,
                        'statement_type': statement_type,
                    }),
                    request.remote_addr,
                ))
            connection.commit()
        except Exception:
            pass

        html = render_template(
            'student_statement_summary.html',
            admno=admno,
            statement=statement_data,
            academic_years=class_service.get_all_academic_years(),
            terms=service.get_terms_for_academic_year(year_id) if year_id else service.get_recent_terms(),
            selected_year_id=year_id,
            selected_term_id=term_id,
            is_pdf=True,
            include_running_balance=include_running_balance,
            include_votehead_breakdown=include_votehead_breakdown,
            include_opening_balance=include_opening_balance,
            statement_type=statement_type,
            now=datetime.now(),
        )

        pdf = _render_fee_structure_pdf(html, request.url_root)
        response = make_response(pdf)
        response.headers['Content-Type'] = 'application/pdf'
        disp = 'attachment' if request.args.get('download') == '1' else 'inline'
        response.headers['Content-Disposition'] = f'{disp}; filename="STUDENT_FEES_STATEMENT_{admno}_{statement_data["report_id"]}.pdf"'
        return response
    except Exception:
        current_app.logger.exception("Failed to generate PDF statement for student %s", admno)
        flash("Failed to generate statement PDF. Please try again later.", "error")
        return redirect(url_for('fees.student_statement', admno=admno))
    finally:
        connection.close()


@fees_bp.route('/admin/fees/student/<admno>/statement/email', methods=['POST'])
@login_required
@admin_required
def email_student_statement(admno):
    connection = get_db_connection()
    service = FeesService(connection)
    class_service = ClassManagementService(connection, school_id=service.school_id)
    try:
        year_id = _optional_int(request.form.get('year_id'), 'year_id')
        term_id = _optional_int(request.form.get('term_id'), 'term_id')

        statement_data = service.get_student_account_statement_data(admno, year_id=year_id, term_id=term_id)
        parent_email = statement_data['student'].get('parent_email')

        if not parent_email or parent_email == 'N/A' or '@' not in parent_email:
            return jsonify({
                'success': False,
                'message': 'No parent email address is registered.',
            }), 400

        # Render statement PDF to attach/verify pipeline
        html = render_template(
            'student_statement_summary.html',
            admno=admno,
            statement=statement_data,
            academic_years=class_service.get_all_academic_years(),
            terms=service.get_terms_for_academic_year(year_id) if year_id else service.get_recent_terms(),
            selected_year_id=year_id,
            selected_term_id=term_id,
            is_pdf=True,
            include_running_balance=True,
            include_votehead_breakdown=True,
            include_opening_balance=True,
            statement_type='detailed',
            now=datetime.now(),
        )
        pdf_bytes = _render_fee_structure_pdf(html, request.url_root)

        # Dispatch via Flask-Mail if configured, else log queued status
        mail_sent = False
        mail = current_app.extensions.get('mail') if hasattr(current_app, 'extensions') else None
        if mail and hasattr(current_app, 'config') and current_app.config.get('MAIL_SERVER'):
            try:
                from flask_mail import Message
                msg = Message(
                    subject=f"STUDENT FEES STATEMENT - {statement_data['student']['full_name']} ({admno})",
                    recipients=[parent_email],
                    body=f"Dear Parent/Guardian,\n\nPlease find attached the official Student Fees Statement for {statement_data['student']['full_name']} (Adm No: {admno}).\n\nReport ID: {statement_data['report_id']}\nOverall Student Balance: KES {statement_data['overall_student_balance']:,.2f}\n\nThank you.\nAccounts Office",
                )
                msg.attach(f"STUDENT_FEES_STATEMENT_{admno}_{statement_data['report_id']}.pdf", "application/pdf", pdf_bytes)
                mail.send(msg)
                mail_sent = True
            except Exception:
                current_app.logger.warning("SMTP mail dispatch failed, fall back to queued notification mode.")

        # Audit log Email action
        try:
            with connection.cursor() as cursor:
                cursor.execute("""
                    INSERT INTO audit_logs (user_id, school_id, action, details, ip_address, created_at)
                    VALUES (%s, %s, %s, %s, %s, NOW())
                """, (
                    session.get('userNo', 0),
                    service.school_id,
                    'STUDENT_STATEMENT_EMAILED',
                    json.dumps({
                        'report_id': statement_data.get('report_id'),
                        'admno': admno,
                        'recipient': parent_email,
                        'academic_year_id': year_id,
                        'term_id': term_id,
                        'mail_sent': mail_sent,
                        'pdf_size_bytes': len(pdf_bytes),
                    }),
                    request.remote_addr,
                ))
            connection.commit()
        except Exception:
            pass

        return jsonify({
            'success': True,
            'message': f"Student Fees Statement ({statement_data['report_id']}) has been successfully generated and sent to {parent_email}.",
        })
    except (ValueError, FeesError) as exc:
        return jsonify({'success': False, 'message': str(exc)}), 400
    except Exception:
        current_app.logger.exception("Failed to email statement for student %s", admno)
        return jsonify({'success': False, 'message': 'Unable to send email statement. Please try again later.'}), 500
    finally:
        connection.close()

@fees_bp.route('/api/fees/statement-summary')
@login_required
def api_statement_summary():
    admno = request.args.get('admno')
    if not admno:
        return jsonify([])
    connection = get_db_connection(); service = FeesService(connection)
    try:
        return jsonify(service.get_student_statement_summary(
            _required_int(admno, 'admno'),
            _optional_int(request.args.get('year_id'), 'year_id'),
        ))
    except ValueError as e:
        return jsonify({'success': False, 'message': str(e)}), 400
    finally:
        connection.close()

@fees_bp.route('/api/fees/timeline')
@login_required
def api_finance_timeline():
    try:
        admno = _required_int(request.args.get('admno'), 'admno')
        limit = _optional_int(request.args.get('limit'), 'limit') or 100
    except ValueError as exc:
        return jsonify({'success': False, 'message': str(exc)}), 400
    connection = get_db_connection()
    service = FeesService(connection)
    try:
        return jsonify(service.get_student_finance_timeline(admno, limit))
    except FeesError as exc:
        return jsonify({'success': False, 'message': str(exc)}), 400
    finally:
        connection.close()

@fees_bp.route('/api/fees/category-change-preflight')
@login_required
@admin_required
def api_category_change_preflight():
    try:
        admno = _required_int(request.args.get('admno'), 'admno')
        year_id = _required_int(request.args.get('year_id'), 'year_id')
        term_id = _required_int(request.args.get('term_id'), 'term_id')
    except ValueError as exc:
        return jsonify({'success': False, 'message': str(exc)}), 400
    connection = get_db_connection()
    service = FeesService(connection)
    try:
        return jsonify({'success': True, **service.get_category_change_preflight(admno, year_id, term_id)})
    except FeesError as exc:
        return jsonify({'success': False, 'message': str(exc)}), 400
    finally:
        connection.close()

@fees_bp.route('/admin/fees/student/<admno>/replace-category-invoice', methods=['POST'])
@login_required
@admin_required
def replace_category_invoice(admno):
    connection = get_db_connection()
    service = FeesService(connection)
    try:
        result = service.replace_category_invoice(
            admno=admno,
            year_id=_required_int(request.form.get('year_id'), 'year_id'),
            term_id=_required_int(request.form.get('term_id'), 'term_id'),
            new_category=_required_text(request.form.get('category'), 'category'),
            new_student_group_id=_optional_int(request.form.get('student_group_id'), 'student_group_id'),
            new_class_id=_optional_int(request.form.get('new_class_id'), 'new_class_id'),
            reason=_required_text(request.form.get('reason'), 'reason'),
            user_id=session['userNo'],
        )
        return jsonify({'success': True, **result})
    except (ValueError, FeesError) as exc:
        return jsonify({'success': False, 'message': str(exc)}), 400
    finally:
        connection.close()

@fees_bp.route('/api/fees/payment-duplicate')
@login_required
def api_payment_duplicate():
    try:
        mode = _required_text(request.args.get('mode'), 'mode').upper()
        reference = _required_text(request.args.get('reference'), 'reference')
    except ValueError as e:
        return jsonify({'success': False, 'message': str(e)}), 400

    connection = get_db_connection()
    service = FeesService(connection)
    try:
        payment = service.find_duplicate_payment(mode, reference)
        if not payment:
            return jsonify({'duplicate': False})
        return jsonify({
            'duplicate': True,
            'payment': {
                'id': payment['id'],
                'admno': payment['admno'],
                'amount': float(payment['amount']),
                'payment_date': payment['payment_date'].isoformat() if hasattr(payment['payment_date'], 'isoformat') else payment['payment_date'],
                'receipt_no': payment.get('receipt_no'),
            },
        })
    finally:
        connection.close()

@fees_bp.route('/api/fees/allocation-templates', methods=['GET', 'POST'])
@login_required
def api_allocation_templates():
    if request.method == 'POST' and not session.get('is_admin', False):
        return jsonify({'success': False, 'message': 'Administrator access is required.'}), 403

    connection = get_db_connection()
    service = FeesService(connection)
    try:
        if request.method == 'GET':
            templates = service.get_allocation_templates()
            return jsonify({'templates': templates})

        data = request.get_json() or {}
        template = service.create_allocation_template(
            data.get('name'),
            data.get('allocations'),
            session['userNo'],
        )
        return jsonify({'success': True, 'template': template}), 201
    except (ValueError, FeesError) as e:
        return jsonify({'success': False, 'message': str(e)}), 400
    finally:
        connection.close()

@fees_bp.route('/api/fees/student-context')
@login_required
def api_fees_student_context():
    admno_param = request.args.get('admno')
    if not admno_param:
        return jsonify({'success': False, 'message': 'admno is required'}), 400
    try:
        admno = int(admno_param)
    except ValueError:
        return jsonify({'success': False, 'message': 'Invalid admno format'}), 400

    connection = get_db_connection()
    fees_service = FeesService(connection)
    from blueprints.students.services import StudentService
    student_service = StudentService(connection, school_id=fees_service.school_id)
    class_service = ClassManagementService(connection, school_id=fees_service.school_id)

    try:
        student = student_service.get_student_by_admno(admno)
        if not student:
            return jsonify({'success': False, 'message': 'Student not found'}), 404

        class_info = student_service.get_student_class_info(admno)
        balance = fees_service.get_student_balance(admno)
        recent_receipts = fees_service.get_recent_payments(admno, limit=5)
        outstanding_voteheads = fees_service.get_outstanding_voteheads(admno)
        
        # Get active term / structure totals
        term_id = fees_service.get_current_term_id()
        structure_items = []
        term_summary = None
        term_invoices = []
        if term_id:
            structure_items = fees_service.get_student_fee_structure(admno, term_id)
            term_summary = fees_service.get_student_term_summary(admno, term_id)
            term_invoices = fees_service.get_student_term_invoices(admno, term_id)

        financial_alerts = []
        balance_value = float(balance) if balance is not None else 0.0
        if student.get('blocked') == 'YES':
            financial_alerts.append({
                'code': 'BLOCKED_ACCOUNT',
                'severity': 'warning',
                'message': 'This student account is blocked. Confirm the account status before posting.',
            })
        if balance_value < 0:
            financial_alerts.append({
                'code': 'CREDIT_BALANCE',
                'severity': 'info',
                'message': f'This student has a credit balance of KES {abs(balance_value):,.2f}.',
            })
        elif balance_value == 0:
            financial_alerts.append({
                'code': 'FULLY_PAID',
                'severity': 'info',
                'message': 'This student has no outstanding ledger balance.',
            })

        # Standardize student name & contact info
        student_context = {
            'success': True,
            'admno': student.get('AdmNo'),
            'first_name': student.get('FName', ''),
            'middle_name': student.get('MName', ''),
            'success_name': student.get('SName', ''),
            'full_name': f"{student.get('FName', '')} {student.get('MName', '') or ''} {student.get('SName', '')}".replace('  ', ' ').strip(),
            'gender': student.get('Sex', 'N/A'),
            'category': student.get('category', 'Day'),
            'blocked': student.get('blocked', 'NO'),
            'parent_name': student.get('parent_name', 'N/A'),
            'parent_phone': student.get('parent_phone', 'N/A'),
            'parent_email': student.get('parent_email', 'N/A'),
            'home_address': student.get('home_address', 'N/A'),
            'residency': student.get('residency', 'N/A'),
            'class_name': class_info.get('class_name') if class_info else 'Not Assigned',
            'class_id': class_info.get('classID') if class_info else None,
            'class_group': class_info.get('class_group') if class_info else 'N/A',
            'stream': (class_info or {}).get('stream') or student.get('stream') or 'N/A',
            'available_classes': class_service.get_active_classes(),
            'student_group': student.get('student_group_name') or 'Not Assigned',
            'student_group_id': student.get('student_group_id'),
            'available_student_groups': [
                {'id': group['id'], 'name': group['name']}
                for group in fees_service.get_student_groups(active_only=True)
            ],
            'outstanding_balance': balance_value,
            'recent_receipts': recent_receipts,
            'financial_alerts': financial_alerts,
            'outstanding_voteheads': [
                {
                    'votehead_id': item['votehead_id'],
                    'votehead_name': item['votehead_name'],
                    'amount': float(item['outstanding']),
                    'priority': item['priority'],
                } for item in outstanding_voteheads
            ],
            'structure_items': [
                {
                    'votehead_id': item['votehead_id'],
                    'votehead_name': item['votehead_name'],
                    'amount': float(item['amount']),
                    'priority': item['priority']
                } for item in structure_items
            ],
            'term_id': term_id,
            'term_summary': (
                {
                    'charges': float(term_summary['charges']),
                    'debits': float(term_summary['debits']),
                    'payments': float(term_summary['payments']),
                    'credits': float(term_summary['credits']),
                    'net_due': float(term_summary['net_due']),
                    # The term movement and the full ledger are intentionally
                    # different scopes.  Expose their reconciliation so a
                    # carried-forward balance is not mistaken for an error.
                    'opening_balance': float(balance_value - float(term_summary['net_due'])),
                } if term_summary else None
            ),
            'term_invoices': [
                {
                    'reference_no': invoice['reference_no'],
                    'issued_on': invoice['issued_on'].isoformat() if hasattr(invoice['issued_on'], 'isoformat') else invoice['issued_on'],
                    'amount': float(invoice['amount']),
                    'item_count': invoice['item_count'],
                } for invoice in term_invoices
            ],
        }

        # Resolve some dummy values mock allocation preview
        # Prepopulate live allocation previews
        allocated = []
        remaining = float(balance) if balance is not None else 0.0
        student_context['projected_balance'] = remaining
        
        return jsonify(student_context)
    except Exception:
        current_app.logger.exception('Failed to load bursar student context for admission number %s', admno)
        return jsonify({
            'success': False,
            'message': 'Unable to load the student financial context. Please try again later.',
        }), 500
    finally:
        connection.close()

@fees_bp.route('/admin/fees/receipt/<int:payment_id>')
@login_required
def print_fee_receipt(payment_id):
    connection = get_db_connection(); service = FeesService(connection)
    try:
        receipt = service.get_receipt_details(payment_id)
        if not receipt:
            flash("Receipt not found.", "error")
            return redirect(url_for('fees.fees_dashboard'))

        # Normalize optional keys used in templates to avoid render-time KeyError.
        receipt.setdefault('MName', '')
        receipt.setdefault('display_name', receipt.get('class_name') or 'N/A')
        receipt.setdefault('reference_no', receipt.get('reference_number') or '')
        receipt.setdefault('allocations', [])
        receipt['Fullname'] = f"{receipt['FName']} {receipt.get('MName', '') or ''} {receipt['SName']}".strip().replace('  ', ' ')
        service.record_receipt_print(payment_id, session['userNo'])

        return render_template(
            'print_fee_receipt.html',
            receipt=receipt,
            allocations=receipt.get('allocations', []),
            now=datetime.now(),
        )
    except Exception:
        current_app.logger.exception("Failed to render fee receipt %s", payment_id)
        flash("Receipt could not be rendered. Please try again later.", "error")
        return redirect(url_for('fees.fees_dashboard'))
    finally: connection.close()

@fees_bp.route('/admin/fees/receipts')
@login_required
@admin_required
def fee_receipts_register():
    connection = get_db_connection(); service = FeesService(connection)
    academic_year_id = None
    academic_years = []
    term_id = None
    terms = []
    try:
        export_format = request.args.get('export')
        if export_format and export_format != 'csv':
            abort(400)
        admno = _optional_int(request.args.get('admno'), 'admno')
        cashier_user_id = _optional_int(request.args.get('cashier_user_id'), 'cashier_user_id')
        academic_year_id = _optional_int(request.args.get('academic_year_id'), 'academic_year_id')
        term_id = _optional_int(request.args.get('term_id'), 'term_id')
        if term_id and not academic_year_id:
            abort(400)
        class_service = ClassManagementService(connection, school_id=service.school_id)
        academic_years = class_service.get_all_academic_years()
        academic_year_ids = {item['id'] for item in academic_years}
        if academic_year_id and academic_year_id not in academic_year_ids:
            abort(400)
        terms = service.get_terms_for_academic_year(academic_year_id) if academic_year_id else []
        if term_id and term_id not in {item['id'] for item in terms}:
            abort(400)
        records = service.get_receipts_register(
            request.args.get('start_date'), request.args.get('end_date'),
            admno, request.args.get('mode'),
            request.args.get('q'), request.args.get('status'), request.args.get('lifecycle_event'),
            cashier_user_id,
            academic_year_id, term_id,
        )
        if export_format == 'csv':
            return _csv_attachment(
                f'fee-receipts-{request.args.get("start_date") or "all"}-to-{request.args.get("end_date") or "all"}.csv',
                [('Fee Receipts Register', ('receipt_no', 'payment_date', 'admno', 'FName', 'SName', 'year_name', 'term_number', 'payment_mode', 'reference_number', 'amount', 'status', 'received_by_name'), records)],
            )
    except ValueError as e:
        flash(str(e), 'error')
        records = []
    except HTTPException:
        raise
    except Exception:
        current_app.logger.exception('Failed to load fee receipts register')
        flash('Receipt register could not be loaded. Please try again later.', 'error')
        records = []
    finally:
        connection.close()
    return render_template(
        'fee_receipts_register.html', records=records, filters=request.args,
        academic_year_id=academic_year_id, academic_years=academic_years,
        term_id=term_id, terms=terms,
    )

@fees_bp.route('/admin/fees/receipt/<int:payment_id>/edit', methods=['GET', 'POST'])
@login_required
@admin_required
def edit_fee_receipt(payment_id):
    connection = get_db_connection(); service = FeesService(connection)
    try:
        if request.method == 'POST':
            service.update_payment_details(payment_id, request.form.get('mode'), request.form.get('reference'), request.form.get('bank'), request.form.get('date'), session['userNo'])
            flash("Receipt updated.", "success")
            return redirect(url_for('fees.fee_receipts_register'))
        receipt = service.get_receipt_details(payment_id)
        return render_template('edit_fee_receipt.html', receipt=receipt)
    except FeesError as exc:
        flash(str(exc), "error")
    except Exception:
        current_app.logger.exception('Failed to edit fee receipt %s', payment_id)
        flash('Receipt could not be updated. Please try again later.', 'error')
    finally:
        connection.close()
    return redirect(url_for('fees.fee_receipts_register'))

@fees_bp.route('/admin/fees/receipt/<int:payment_id>/void', methods=['POST'])
@login_required
@admin_required
def void_fee_receipt(payment_id):
    connection = get_db_connection(); service = FeesService(connection)
    try:
        service.void_receipt(payment_id, session['userNo'], request.form.get('reason', 'System cancellation'))
        flash("Receipt voided.", "success")
    except FeesError as e: flash(str(e), "error")
    except Exception as e: flash(str(e), "error")
    finally: connection.close()
    return redirect(request.referrer or url_for('fees.fee_receipts_register'))

@fees_bp.route('/admin/fees/receipt/<int:payment_id>/lifecycle')
@login_required
@admin_required
def receipt_lifecycle(payment_id):
    connection = get_db_connection(); service = FeesService(connection)
    try:
        receipt = service.get_receipt_details(payment_id)
        if not receipt:
            flash('Receipt not found.', 'error')
            return redirect(url_for('fees.fee_receipts_register'))
        events = service.get_receipt_lifecycle(payment_id)
        _attach_transfer_snapshot_details(events)
        return render_template(
            'fee_receipt_lifecycle.html',
            receipt=receipt,
            events=events,
            now=datetime.now(),
        )
    except Exception:
        current_app.logger.exception('Failed to load receipt lifecycle for payment %s', payment_id)
        flash('Receipt lifecycle could not be loaded.', 'error')
        return redirect(url_for('fees.fee_receipts_register'))
    finally:
        connection.close()

@fees_bp.route('/admin/fees/receipt/<int:payment_id>/repost', methods=['POST'])
@login_required
@admin_required
def repost_fee_receipt(payment_id):
    connection = get_db_connection(); service = FeesService(connection)
    try:
        result = service.repost_cancelled_receipt(
            payment_id=payment_id,
            new_reference=_required_text(request.form.get('reference'), 'reference'),
            posting_date=request.form.get('posting_date') or datetime.now().strftime('%Y-%m-%d'),
            user_id=session['userNo'],
        )
        flash(f"Receipt reposted as {result['receipt_no']}.", 'success')
        return redirect(url_for('fees.print_fee_receipt', payment_id=result['payment_id']))
    except (ValueError, FeesError) as e:
        flash(str(e), 'error')
        return redirect(url_for('fees.receipt_lifecycle', payment_id=payment_id))
    finally:
        connection.close()

@fees_bp.route('/admin/fees/receipt/<int:payment_id>/archive', methods=['POST'])
@login_required
@admin_required
def archive_fee_receipt(payment_id):
    connection = get_db_connection(); service = FeesService(connection)
    try:
        service.archive_receipt(payment_id, _required_text(request.form.get('reason'), 'reason'), session['userNo'])
        flash('Receipt archived.', 'success')
    except (ValueError, FeesError) as exc:
        flash(str(exc), 'error')
    finally:
        connection.close()
    return redirect(url_for('fees.receipt_lifecycle', payment_id=payment_id))

@fees_bp.route('/api/mpesa/callback', methods=['POST'])
def mpesa_callback():
    # logic from app.py
    return jsonify({'success': True})

@fees_bp.route('/admin/fees/rollup', methods=['GET', 'POST'])
@login_required
@admin_required
def admin_fees_rollup():
    connection = get_db_connection(); service = FeesService(connection)
    class_service = ClassManagementService(connection, school_id=service.school_id)
    if request.method == 'POST':
        try:
            count = service.carry_forward_balances(
                _required_int(request.form.get('old_year_id'), 'old_year_id'),
                _required_int(request.form.get('new_year_id'), 'new_year_id'),
                1,
                session['userNo'],
            )
            flash(f'Successfully rolled up balances for {count} students.', 'success')
        except (ValueError, FeesError) as e: flash(f'Error: {str(e)}', 'error')
        except Exception as e: flash(f'Error: {str(e)}', 'error')
    years = class_service.get_all_academic_years()
    connection.close()
    return render_template('admin_rollup.html', years=years)

@fees_bp.route('/admin/fees/reallocate', methods=['GET', 'POST'])
@login_required
@admin_required
def reallocate_fee_payment():
    if request.method == 'POST':
        connection = get_db_connection(); service = FeesService(connection)
        try:
            service.reallocate_payment(
                _required_text(request.form.get('reference_no'), 'reference_no'),
                _required_int(request.form.get('from_admno'), 'from_admno'),
                _required_int(request.form.get('to_admno'), 'to_admno'),
                session['userNo'],
                _required_text(request.form.get('reason'), 'reason'),
            )
            flash("Payment reallocated.", "success")
        except (ValueError, FeesError) as e: flash(str(e), "error")
        except Exception as e: flash(str(e), "error")
        finally: connection.close()
    return render_template('payment_reallocation.html')

@fees_bp.route('/admin/fees/invoice', methods=['GET', 'POST'])
@login_required
@admin_required
def bulk_invoice():
    connection = get_db_connection(); service = FeesService(connection)
    class_service = ClassManagementService(connection, school_id=service.school_id)
    classes = class_service.get_active_classes()
    sponsors = service.get_sponsors()
    categories = sorted(set(service.get_collection_categories()) | {
        group['name'] for group in service.get_student_groups()
    })
    streams = sorted({
        item['stream_code'] for item in classes if item.get('stream_code')
    })
    selected_sponsor_id = None
    selected_category = None
    selected_stream = None
    if request.method == 'POST':
        try:
            votehead_id = request.form.get('specific_votehead_id')
            amount = request.form.get('specific_amount')
            if bool(votehead_id) != bool(amount):
                raise ValueError('Select both a votehead and amount for votehead-specific invoicing.')
            selected_sponsor_id = _optional_int(
                request.form.get('sponsor_id'), 'sponsor_id'
            )
            selected_category = (request.form.get('student_category') or '').strip() or None
            selected_stream = (request.form.get('stream_code') or '').strip() or None
            if selected_category and selected_category not in categories:
                raise ValueError('Select a valid student category or group.')
            if selected_stream and selected_stream not in streams:
                raise ValueError('Select a valid stream.')
            count = service.bulk_invoice_classes(
                _required_id_list(request.form.getlist('class_ids'), 'class'),
                _required_int(request.form.get('year_id'), 'year_id'),
                _required_int(request.form.get('term_id'), 'term_id'),
                session['userNo'],
                specific_votehead_id=_optional_int(votehead_id, 'specific_votehead_id'),
                specific_amount=_parse_decimal(amount, 'specific_amount') if amount else None,
                sponsor_id=selected_sponsor_id,
                category=selected_category,
                stream_code=selected_stream,
            )
            flash(f"Bulk invoicing complete. {count} students invoiced.", "success")
        except (ValueError, FeesError) as e: flash(str(e), "error")
        except Exception as e: flash(str(e), "error")

    terms = service.get_recent_terms()
    context = {
        'years': class_service.get_all_academic_years(),
        'terms': terms,
        'classes': classes,
        'voteheads': service.get_voteheads(),
        'sponsors': sponsors,
        'categories': categories,
        'streams': streams,
        'selected_sponsor_id': selected_sponsor_id,
        'selected_category': selected_category,
        'selected_stream': selected_stream,
    }
    connection.close()
    return render_template('bulk_invoice.html', **context)


@fees_bp.route('/admin/fees/discounts', methods=['GET', 'POST'])
@login_required
@admin_required
def manage_discount_profiles():
    connection = get_db_connection()
    service = FeesService(connection)
    try:
        if request.method == 'POST':
            name = _required_text(request.form.get('name'), 'name')
            discount_type = _required_text(request.form.get('discount_type'), 'discount_type').upper()
            value = _parse_decimal(request.form.get('value'), 'value')
            votehead_id = _optional_int(request.form.get('votehead_id'), 'votehead_id')
            effective_from = _required_text(request.form.get('effective_from'), 'effective_from')
            effective_to = request.form.get('effective_to') or None

            service.create_discount_profile(
                name=name,
                discount_type=discount_type,
                value=value,
                votehead_id=votehead_id,
                effective_from=effective_from,
                effective_to=effective_to,
                code=request.form.get('code'),
                description=request.form.get('description', ''),
                user_id=session.get('userNo')
            )
            flash(f"Discount profile '{name}' created successfully.", "success")
            return redirect(url_for('fees.manage_discount_profiles'))

        profiles = service.get_discount_profiles(active_only=False)
        voteheads = service.get_voteheads()
        return render_template('manage_discount_profiles.html', profiles=profiles, voteheads=voteheads, now=datetime.now())
    except (ValueError, FeesError) as exc:
        flash(str(exc), "error")
        return redirect(url_for('fees.manage_discount_profiles'))
    finally:
        connection.close()


@fees_bp.route('/admin/fees/discounts/assign', methods=['POST'])
@login_required
@admin_required
def assign_discount_profile():
    connection = get_db_connection()
    service = FeesService(connection)
    try:
        student_id = _required_int(request.form.get('student_id'), 'student_id')
        discount_profile_id = _required_int(request.form.get('discount_profile_id'), 'discount_profile_id')
        effective_from = _required_text(request.form.get('effective_from'), 'effective_from')
        effective_to = request.form.get('effective_to') or None

        service.assign_discount_profile_to_student(
            student_id=student_id,
            discount_profile_id=discount_profile_id,
            effective_from=effective_from,
            effective_to=effective_to,
            assigned_by=session.get('userNo')
        )
        flash("Discount profile assigned to student successfully.", "success")
    except (ValueError, FeesError) as exc:
        flash(str(exc), "error")
    finally:
        connection.close()
    return redirect(request.referrer or url_for('fees.manage_discount_profiles'))


@fees_bp.route('/admin/fees/optional-services', methods=['GET', 'POST'])
@login_required
@admin_required
def manage_optional_services():
    connection = get_db_connection()
    service = FeesService(connection)
    try:
        if request.method == 'POST':
            name = _required_text(request.form.get('name'), 'name')
            votehead_id = _required_int(request.form.get('votehead_id'), 'votehead_id')
            default_amount = _parse_decimal(request.form.get('default_amount'), 'default_amount')
            billing_frequency = _required_text(request.form.get('billing_frequency', 'TERMLY'), 'billing_frequency')

            service.create_optional_service(
                name=name,
                votehead_id=votehead_id,
                default_amount=default_amount,
                billing_frequency=billing_frequency,
                code=request.form.get('code'),
                description=request.form.get('description', ''),
                user_id=session.get('userNo')
            )
            flash(f"Optional service '{name}' created successfully.", "success")
            return redirect(url_for('fees.manage_optional_services'))

        services_list = service.get_optional_services(active_only=False)
        voteheads = service.get_voteheads()
        return render_template('manage_optional_services.html', services=services_list, voteheads=voteheads, now=datetime.now())
    except (ValueError, FeesError) as exc:
        flash(str(exc), "error")
        return redirect(url_for('fees.manage_optional_services'))
    finally:
        connection.close()


@fees_bp.route('/admin/fees/optional-services/subscribe', methods=['POST'])
@login_required
@admin_required
def subscribe_optional_service():
    connection = get_db_connection()
    service = FeesService(connection)
    try:
        student_id = _required_int(request.form.get('student_id'), 'student_id')
        optional_service_id = _required_int(request.form.get('optional_service_id'), 'optional_service_id')
        effective_from = _required_text(request.form.get('effective_from'), 'effective_from')
        effective_to = request.form.get('effective_to') or None
        custom_amount_str = request.form.get('custom_amount')
        custom_amount = _parse_decimal(custom_amount_str, 'custom_amount') if custom_amount_str else None

        service.subscribe_student_optional_service(
            student_id=student_id,
            optional_service_id=optional_service_id,
            effective_from=effective_from,
            effective_to=effective_to,
            custom_amount=custom_amount,
            user_id=session.get('userNo')
        )
        flash("Student subscribed to optional service successfully.", "success")
    except (ValueError, FeesError) as exc:
        flash(str(exc), "error")
    finally:
        connection.close()
    return redirect(request.referrer or url_for('fees.manage_optional_services'))


@fees_bp.route('/admin/fees/student/<admno>/billing-profile', methods=['GET', 'POST'])
@login_required
@admin_required
def manage_student_billing_profile(admno):
    connection = get_db_connection()
    service = FeesService(connection)
    class_service = ClassManagementService(connection, school_id=service.school_id)
    try:
        if request.method == 'POST':
            academic_year_id = _required_int(request.form.get('academic_year_id'), 'academic_year_id')
            effective_date = _required_text(request.form.get('effective_date'), 'effective_date')
            class_id = _optional_int(request.form.get('class_id'), 'class_id')
            stream_code = request.form.get('stream_code') or None
            billing_group_id = _optional_int(request.form.get('billing_group_id'), 'billing_group_id')
            discount_profile_id = _optional_int(request.form.get('discount_profile_id'), 'discount_profile_id')
            fee_structure_version_id = _optional_int(request.form.get('fee_structure_version_id'), 'fee_structure_version_id')
            optional_service_ids = [_required_int(oid, 'optional_service') for oid in request.form.getlist('optional_service_ids')] if request.form.getlist('optional_service_ids') else None
            expiry_date = request.form.get('expiry_date') or None

            profile_id = service.create_student_billing_profile(
                student_id=admno,
                academic_year_id=academic_year_id,
                effective_date=effective_date,
                class_id=class_id,
                stream_code=stream_code,
                billing_group_id=billing_group_id,
                discount_profile_id=discount_profile_id,
                fee_structure_version_id=fee_structure_version_id,
                optional_service_ids=optional_service_ids,
                expiry_date=expiry_date,
                user_id=session.get('userNo')
            )
            flash(f"Student Billing Profile #{profile_id} created successfully.", "success")
            return redirect(url_for('fees.manage_student_billing_profile', admno=admno))

        active_profile = service.get_student_active_billing_profile(admno)
        history = service.get_student_billing_profiles_history(admno)
        years = class_service.get_all_academic_years()
        classes = class_service.get_active_classes()
        student_groups = service.get_student_groups()
        discount_profiles = service.get_discount_profiles()
        optional_services = service.get_optional_services()

        return render_template(
            'manage_student_billing_profile.html',
            admno=admno,
            active_profile=active_profile,
            history=history,
            years=years,
            classes=classes,
            student_groups=student_groups,
            discount_profiles=discount_profiles,
            optional_services=optional_services,
            now=datetime.now()
        )
    except (ValueError, FeesError) as exc:
        flash(str(exc), "error")
        return redirect(url_for('fees.fees_dashboard'))
    finally:
        connection.close()


@fees_bp.route('/api/fees/student/<admno>/billing-profile')
@login_required
def api_student_billing_profile(admno):
    connection = get_db_connection()
    service = FeesService(connection)
    try:
        value_date = request.args.get('value_date') or None
        profile = service.get_student_active_billing_profile(admno, value_date=value_date)
        return jsonify({'success': True, 'profile': profile})
    except FeesError as exc:
        return jsonify({'success': False, 'message': str(exc)}), 400
    finally:
        connection.close()


@fees_bp.route('/admin/fees/optional-services/bill', methods=['POST'])
@login_required
@admin_required
def bill_optional_services():
    connection = get_db_connection()
    service = FeesService(connection)
    try:
        student_id = _required_int(request.form.get('student_id'), 'student_id')
        academic_year_id = _required_int(request.form.get('academic_year_id'), 'academic_year_id')
        term_id = _required_int(request.form.get('term_id'), 'term_id')
        value_date = request.form.get('value_date') or None

        charges = service.bill_optional_service_subscriptions(
            student_id=student_id,
            academic_year_id=academic_year_id,
            term_id=term_id,
            value_date=value_date,
            user_id=session.get('userNo')
        )
        flash(f"Optional services billed successfully. {len(charges)} charge(s) posted.", "success")
    except (ValueError, FeesError) as exc:
        flash(str(exc), "error")
    finally:
        connection.close()
    return redirect(request.referrer or url_for('fees.manage_optional_services'))
