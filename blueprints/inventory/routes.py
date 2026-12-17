from flask import Blueprint, render_template, request, redirect, url_for, flash, session, g, jsonify
from core.permissions import admin_required, login_required
from core.db import get_db_connection
from blueprints.inventory.services import InventoryService
from blueprints.classes.services import ClassManagementService
from datetime import datetime
from decimal import Decimal, InvalidOperation

inventory_bp = Blueprint('inventory', __name__)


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


def _parse_money(value, field_name, default=0):
    try:
        amount = Decimal(str(value if value not in (None, '') else default).strip())
    except (InvalidOperation, TypeError, ValueError):
        raise ValueError(f"{field_name} must be a valid number.")
    if not amount.is_finite():
        raise ValueError(f"{field_name} must be a finite number.")
    if amount.as_tuple().exponent < -2:
        raise ValueError(f"{field_name} must use no more than two decimal places.")
    return amount

@inventory_bp.route('/admin/add_uniform_item', methods=['POST'])
@login_required
@admin_required
def add_uniform_item():
    connection = get_db_connection(); service = InventoryService(connection)
    try:
        service.add_uniform_item(_required_text(request.form.get('item_name'), 'item_name'), request.form.getlist('class_groups[]'))
        flash("Item added.", "success")
    except ValueError as e: flash(str(e), "error")
    except Exception as e: flash(str(e), "error")
    finally: connection.close()
    return redirect(request.referrer or url_for('index'))

@inventory_bp.route('/admin/delete_uniform_item', methods=['POST'])
@login_required
@admin_required
def delete_uniform_item():
    connection = get_db_connection(); service = InventoryService(connection)
    try:
        data = request.get_json(silent=True) or {}
        if not data.get('item_name'):
            return jsonify({'success': False, 'message': 'item_name is required.'}), 400
        service.delete_uniform_item(data.get('item_name'))
        return jsonify({'success': True})
    except ValueError as e: return jsonify({'success': False, 'message': str(e)}), 400
    except Exception as e: return jsonify({'success': False, 'message': str(e)}), 500
    finally: connection.close()

@inventory_bp.route('/manage_uniform_items', methods=['GET', 'POST'])
@login_required
@admin_required
def manage_uniform_items():
    connection = get_db_connection(); service = InventoryService(connection)
    try:
        if request.method == 'POST':
            item_name = request.form.get('item_name')
            class_group = request.form.get('class_group')
            price = _parse_money(request.form.get('price', 0), 'price')
            if price < 0:
                raise ValueError('price must be zero or greater.')
            if request.form.get('action') == 'add_price':
                service.add_uniform_price(item_name, class_group, price)
                flash(f"Price configured for {item_name} ({class_group}).", "success")
            else:
                service.update_price(item_name, class_group, price)
                flash(f"Price updated for {item_name} ({class_group}).", "success")

        price_rows = service.get_all_prices()
        class_groups = service.get_class_groups()
        uniform_items = sorted({
            row['item_name'] for row in price_rows
            if row.get('item_name')
        }, key=str.casefold)
        prices = {
            (row['item_name'], row['class_group']): row.get('price')
            for row in price_rows
            if row.get('item_name') and row.get('class_group')
        }

        return render_template(
            'manage_prices.html',
            prices=prices,
            class_groups=class_groups,
            uniform_items=uniform_items,
        )
    except ValueError as e:
        flash(f"Error: {str(e)}", "error")
        return redirect(url_for('inventory.manage_uniform_items'))
    except Exception as e:
        flash(f"Error: {str(e)}", "error")
        return redirect(url_for('inventory.manage_uniform_items'))
    finally: connection.close()

@inventory_bp.route('/admin/term_dates', methods=['GET', 'POST'])
@login_required
@admin_required
def manage_term_dates():
    connection = get_db_connection(); service = InventoryService(connection)
    try:
        if request.method == 'POST':
            action = request.form.get('action')
            if action == 'add':
                service.add_term_date(
                    request.form.get('term_number'),
                    request.form.get('year'),
                    request.form.get('start_date'),
                    request.form.get('end_date')
                )
                flash("Term dates added.", "success")
            elif action == 'delete':
                service.delete_term_date(request.form.get('term_id'))
                flash("Term deleted.", "success")

        terms = service.get_all_term_dates()
        return render_template('manage_term_dates.html', term_dates=terms, now=datetime.now())
    finally: connection.close()

@inventory_bp.route('/manage_stock', methods=['GET', 'POST'])
@login_required
def manage_stock():
    connection = get_db_connection(); service = InventoryService(connection)
    if request.method == 'POST':
        action = request.form.get('action')
        try:
            if action == 'add_stock':
                service.adjust_stock(request.form.get('item_name'), _required_int(request.form.get('quantity', 0), 'quantity'), 'PURCHASE', session['userNo'], f"Purchased from {request.form.get('supplier', '')}", request.form.get('purchase_ref', ''))
            elif action == 'adjust_stock':
                service.adjust_stock(request.form.get('item_name'), _required_int(request.form.get('new_quantity', 0), 'new_quantity'), 'ADJUSTMENT', session['userNo'], request.form.get('reason', ''))
            flash("Stock updated.", "success")
        except ValueError as e: flash(str(e), "error")
        except Exception as e: flash(str(e), "error")

    items = service.get_stock_levels()
    connection.close()
    return render_template('manage_stock.html', items=items)

@inventory_bp.route('/stock_report')
@login_required
def stock_report():
    connection = get_db_connection(); service = InventoryService(connection)
    movements = service.get_stock_movements(request.args.get('start_date'), request.args.get('end_date'))
    connection.close()
    return render_template('stock_report.html', movements=movements)

@inventory_bp.route('/print_stock_levels')
@login_required
def print_stock_levels():
    connection = get_db_connection(); service = InventoryService(connection)
    items = service.get_stock_levels()
    connection.close()
    return render_template('print_stock_levels.html', items=items, now=datetime.now())

@inventory_bp.route('/stock_ledger')
@login_required
def stock_ledger():
    connection = get_db_connection(); service = InventoryService(connection)
    item_name = request.args.get('item_name')
    ledger_data = service.get_stock_ledger(item_name, request.args.get('date_from'), request.args.get('date_to')) if item_name else []

    # Calculate running balance
    running_balance = 0
    for row in ledger_data:
        if row['movement_type'] == 'ISSUANCE': running_balance -= row['quantity']
        elif row['movement_type'] in ('PURCHASE', 'RETURN'): running_balance += row['quantity']
        elif row['movement_type'] == 'ADJUSTMENT': running_balance = row['new_stock']
        row['running_balance'] = running_balance

    items = service.get_item_name_options()
    connection.close()
    return render_template('stock_ledger.html', items=items, ledger_data=ledger_data, selected_item=item_name)

@inventory_bp.route('/issue_uniform', methods=['GET', 'POST'])
@login_required
def issue_uniform():
    connection = get_db_connection(); service = InventoryService(connection)
    try:
        # Check for search by AdmNo
        admno = (request.args.get('admno') or '').strip()
        student = service.get_student_by_admno(admno) if admno else None

        # Get items for issuance
        items = []
        issuance_error = None
        show_price_manager_link = False
        if admno and not student:
            issuance_error = (
                f"Student {admno} was not found in the active school. "
                "Check the admission number and selected school."
            )
        if student:
            class_group = str(student.get('class_group') or '').strip()
            if not class_group:
                issuance_error = (
                    "This student has no current class group in the active school. "
                    "Assign the student to a class before issuing uniforms."
                )
            else:
                items = service.get_uniform_issuance_items(class_group)
                if not items:
                    show_price_manager_link = True
                    issuance_error = (
                        f"No uniform items are configured for the {class_group} class group. "
                        "Check this school's uniform prices."
                    )
                for item in items:
                    item['stock'] = item.get('current_stock', 0)
                    item['inventory_configured'] = bool(item.get('item_id'))

        # Get term info
        term_info = service.get_current_term()

        student_name = ' '.join(
            str(student.get(part) or '').strip()
            for part in ('FName', 'MName', 'SName')
            if str(student.get(part) or '').strip()
        ) if student else ''
        return render_template(
            'issue_form.html',
            student=student,
            items=items,
            issuance_error=issuance_error,
            show_price_manager_link=show_price_manager_link,
            term_info=term_info,
            student_name=student_name,
            class_name=(student.get('display_name') or '') if student else '',
            admno=(student.get('AdmNo') or admno) if student else admno,
            year=term_info.get('year') if term_info else '',
            term=term_info.get('term_number') if term_info else '',
        )
    finally: connection.close()

@inventory_bp.route('/submit_issuance', methods=['POST'])
@login_required
def submit_issuance():
    connection = get_db_connection(); service = InventoryService(connection)
    try:
        data = request.get_json(silent=True) or {}
        admno = (data.get('admno') or '').strip()
        items = data.get('items')
        if not admno:
            return jsonify({'success': False, 'message': 'Student admission number is required.'}), 400
        if not isinstance(items, list) or not items:
            return jsonify({'success': False, 'message': 'At least one issuance item is required.'}), 400
        receipt_no = f"UNI-{datetime.now().strftime('%m%d%H%M')}-{admno[-2:]}" # Simple generated ref, adjust logic as needed
        total_amount = 0

        success = service.process_issuance(admno, items, session['userNo'], receipt_no, total_amount)
        if success:
            return jsonify({'success': True, 'receipt_no': receipt_no})
        return jsonify({'success': False, 'message': "Failed to process issuance"})
    except ValueError as e:
        return jsonify({'success': False, 'message': str(e)}), 400
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)}), 500
    finally: connection.close()

@inventory_bp.route('/receipt/<receipt_no>')
@login_required
def receipt(receipt_no):
    connection = get_db_connection(); service = InventoryService(connection)
    try:
        receipt_data = service.get_receipt_details(receipt_no)
        if not receipt_data:
            flash("Receipt not found.", "error")
            return redirect(url_for('inventory.manage_stock'))
        return render_template('receipt.html', receipt=receipt_data)
    finally: connection.close()

@inventory_bp.route('/print_receipt/<receipt_no>')
@login_required
def print_receipt(receipt_no):
    connection = get_db_connection(); service = InventoryService(connection)
    try:
        receipt_data = service.get_receipt_details(receipt_no)
        if not receipt_data:
            flash("Receipt not found.", "error")
            return redirect(url_for('inventory.manage_stock'))
        return render_template('print_receipt.html', receipt=receipt_data, now=datetime.now())
    finally: connection.close()

# Uniform Reports
@inventory_bp.route('/reports/issued_summary')
@login_required
def report_issued_summary():
    connection = get_db_connection(); service = InventoryService(connection)
    try:
        start_date = request.args.get('start_date')
        end_date = request.args.get('end_date')
        report_data = service.get_issued_summary(start_date, end_date)
        return render_template('report_issued_summary.html', items=report_data, start_date=start_date, end_date=end_date)
    finally: connection.close()

@inventory_bp.route('/reports/item_totals')
@login_required
def items_totals_report():
    connection = get_db_connection(); service = InventoryService(connection)
    try:
        start_date = request.args.get('start_date')
        end_date = request.args.get('end_date')
        report_data = service.get_items_totals(start_date, end_date)
        return render_template('report_item_totals.html', items=report_data, start_date=start_date, end_date=end_date)
    finally: connection.close()

@inventory_bp.route('/reports/receipts_register')
@login_required
def receipts_register_report():
    connection = get_db_connection(); service = InventoryService(connection)
    try:
        start_date = request.args.get('start_date')
        end_date = request.args.get('end_date')
        report_data = service.get_receipts_register(start_date, end_date)
        return render_template('report_receipts_register.html', receipts=report_data, start_date=start_date, end_date=end_date)
    finally: connection.close()
