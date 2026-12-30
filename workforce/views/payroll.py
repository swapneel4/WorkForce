from datetime import date
from html import escape

import streamlit as st

from workforce.database.hr_records import payroll_coverage
from workforce.domain import manages_hr, paise
from workforce.ui.components import cards, choose, csv_download, employee_label, heading, rupees, save, table


COMPONENTS = {
    'basic': 'Basic salary', 'hra': 'HRA', 'allowances': 'Allowances',
    'pf': 'Provident fund', 'tax': 'Tax deduction', 'other': 'Other deductions',
}


def show_workspace(store, today, actor):
    leader = manages_hr(actor)
    heading('Payroll', 'Company pay runs, salary register and payslips.' if leader
            else 'View and download your monthly payslips.')
    show(store, today, None if leader else actor['id'])


def payslip_html(row):
    lines = {**COMPONENTS, 'gross': 'Gross salary', 'deductions': 'Total deductions', 'net': 'Net salary'}
    breakdown = ''.join(f'<tr><th scope="row">{label}</th><td>{rupees(row[key])}</td></tr>'
                        for key, label in lines.items())
    month = date.fromisoformat(row['period'] + '-01').strftime('%B %Y')
    status = f"Completed · Paid on {row['paid_on']}" if row['paid_on'] else 'Pending payment'
    return f'''<!doctype html>
<html lang="en"><meta charset="utf-8"><title>WorkForce payslip · {month}</title>
<style>
body{{max-width:680px;margin:52px auto;padding:0 24px;font:16px system-ui;color:#17243a}}
h1{{margin:.35em 0}} p{{color:#485b77}} table{{width:100%;border-collapse:collapse;margin-top:24px}}
th,td{{text-align:left;border-bottom:1px solid #dce4ef;padding:11px}} td{{text-align:right}}
tr:last-child{{background:#eaf2ff;font-weight:bold}} @media print{{body{{margin:0 auto}}}}
</style>
<body><strong>WorkForce</strong><h1>Payslip for {month}</h1>
<p>{escape(row['employee_name'])} · WF-{row['employee_id']:04d} · {escape(row['department_name'])}</p>
<p>{escape(status)}</p><table><thead><tr><th>Component</th><th>Amount</th></tr></thead>
<tbody>{breakdown}</tbody></table></body></html>'''


def editor(store, employees, period, today, selected=None):
    if not employees:
        st.info('Add an employee in HRMS before generating payroll.')
        return
    with st.expander('Prepare or update a payslip', expanded=st.session_state.get('payroll_open_section') == 'editor',
                     icon=':material/receipt_long:'):
        employee = choose('Employee for payroll', employees, employee_label, key='prepare_payroll_employee', selected=selected)
        existing = store.one('SELECT * FROM payroll WHERE employee_id = ? AND period = ?', (employee, period))
        if existing and existing['paid_on']:
            st.info('This payslip is completed. Reopen it for correction to edit the amounts.')
            return
        row = existing or {}
        if existing:
            st.caption('Status · Pending payment')
        st.caption('Enter the salary components and deductions for this pay period in rupees.')
        with st.form(f'payroll_form_{employee}_{period}'):
            first = st.columns(3)
            second = st.columns(3)
            amounts = [column.number_input(label, min_value=0.0, max_value=10_000_000.0,
                                           value=row.get(key, 0) / 100, step=100.0, format='%.2f')
                       for column, (key, label) in zip(first + second, COMPONENTS.items())]
            saved = st.form_submit_button('Save payslip changes' if existing else 'Generate payslip', type='primary')
            completed = existing is not None and st.form_submit_button('Save and mark as completed', icon=':material/check_circle:')
            if saved or completed:
                paid_on = today if completed else None
                message = 'Payslip saved and marked as completed.' if completed else 'Payslip saved.'
                save(lambda: store.add_payroll(employee, period, tuple(map(paise, amounts)), paid_on=paid_on), message)


def payslips(store, rows, manager_access, today, selected=None):
    if not rows:
        return
    show_details = not manager_access or st.session_state.get('payroll_open_section') == 'payslip'
    with st.expander('View or download payslip', expanded=show_details, icon=':material/download:'):
        row = rows[0]
        if manager_access:
            slip_id = choose('Payslip', rows,
                             lambda row: f"{row['employee_name']} · WF-{row['employee_id']:04d} · {row['status']}",
                             key=f"view_payroll_{row['period']}", selected=selected, placeholder='Choose a payslip')
            if slip_id is None:
                return
            row = next(item for item in rows if item['id'] == slip_id)
        if row['paid_on']:
            st.success(f"Completed · Paid on {row['paid_on']}")
        else:
            st.caption('Pending payment')
            if manager_access and st.button('Mark as completed', key=f"complete_payslip_{row['id']}",
                                            type='primary', icon=':material/check_circle:'):
                save(lambda: store.complete_payroll(row['id'], row['period'], today), 'Payroll marked as completed.')
        left, middle, right = st.columns(3)
        left.metric('Gross pay', rupees(row['gross']))
        middle.metric('Deductions', rupees(row['deductions']))
        right.metric('Net pay', rupees(row['net']))
        table([{'item': label, 'amount': rupees(row[field])} for field, label in COMPONENTS.items()],
              {'item': 'Salary component', 'amount': 'Amount'})
        st.download_button('Download printable payslip', payslip_html(row).encode('utf-8'),
                           f"payslip-WF-{row['employee_id']:04d}-{row['period']}.html", 'text/html',
                           icon=':material/download:', on_click='ignore')


def show(store, today, employee_scope):
    manager_access = employee_scope is None
    focus = st.session_state.pop('payroll_focus', {}) if manager_access else {}
    day = st.date_input('Select any date in the pay month', focus.get('month', today.replace(day=1)), key='payroll_period')
    period = day.strftime('%Y-%m')
    rows = store.all('''
        SELECT * FROM payroll WHERE period = ? AND (? IS NULL OR employee_id = ?)
        ORDER BY employee_name, employee_id
    ''', (period, employee_scope, employee_scope))
    if not manager_access:
        if not rows:
            st.info('You have no payslip for this month.')
        payslips(store, rows, manager_access, today)
        return
    rows = [{**row, 'status': 'Completed' if row['paid_on'] else 'Pending'} for row in rows]
    paid = [row for row in rows if row['paid_on']]
    missing = [row for row in payroll_coverage(store, day.replace(day=1)) if row['status'] == 'Missing']
    cards([
        ('Gross payroll', rupees(sum(row['gross'] for row in rows), True), f'{len(rows)} payslips', '₹'),
        ('Net payroll', rupees(sum(row['net'] for row in rows), True), 'After all deductions', '↗'),
        ('Payments pending', len(rows) - len(paid), f'{len(paid)} completed', '✓'),
        ('Missing payslips', len(missing), 'Active employees in this period', '▤'),
    ])
    st.caption(f"Total deductions · {rupees(sum(row['deductions'] for row in rows), True)}  |  "
               f"Paid to date · {rupees(sum(row['net'] for row in paid), True)}")
    if missing:
        with st.expander('Employees missing a payslip', icon=':material/receipt_long:'):
            table(missing, {'name': 'Employee', 'department': 'Department'}, 'All eligible employees have payslips.')
    st.subheader(f"Salary register · {day.strftime('%B %Y')}", anchor=False)
    pending = {row['id']: f"{row['employee_name']} · WF-{row['employee_id']:04d}" for row in rows if row['paid_on'] is None}
    if pending:
        employee, action = st.columns([2, 1], vertical_alignment='bottom')
        selected = employee.selectbox('Employee with pending payroll', list(pending), index=None,
                                     format_func=pending.__getitem__, placeholder='Choose an employee',
                                     key=f'pending_payroll_{period}')
        if action.button('Mark as completed', key='complete_payroll', type='primary',
                         icon=':material/check_circle:', disabled=selected is None):
            save(lambda: store.complete_payroll(selected, period, today), 'Payroll marked as completed.')
    elif rows:
        st.caption('All payslips for this month are completed.')

    components = {'basic': 'Basic', 'hra': 'HRA', 'allowances': 'Allowances', 'gross': 'Gross',
                  'deductions': 'Deductions', 'net': 'Net'}
    display = [{**row, **{key: rupees(row[key]) for key in components}} for row in rows]
    table(display, {'employee_name': 'Employee', 'department_name': 'Department', **components,
                    'status': 'Status', 'paid_on': 'Paid on'},
          'No payslips have been generated for this month.')
    csv_download('Export salary register', [
        {'Employee ID': f"WF-{row['employee_id']:04d}", 'Employee': row['employee_name'],
         'Department': row['department_name'], 'Period': period,
         **{f'{label} (INR)': row[key] / 100 for key, label in {**components, **COMPONENTS}.items()},
         'Status': row['status'], 'Paid on': row['paid_on']} for row in rows
    ], f'workforce-payroll-{period}.csv')
    if paid:
        with st.expander('Correct completed payroll', icon=':material/history:'):
            selected = choose('Completed payroll entry', paid, lambda row: f"{row['employee_name']} · WF-{row['employee_id']:04d}",
                              key=f'reopen_payroll_{period}', placeholder='Choose a payslip')
            if st.button('Reopen for correction', key='reopen_payroll', disabled=selected is None):
                row = next(item for item in paid if item['id'] == selected)
                save(lambda: store.reopen_payroll(selected, period, row['paid_on']),
                     f"Payroll reopened · WF-{row['employee_id']:04d} · {period} · prior payment date {row['paid_on']}.")
    editor(store, store.employees(), period, today, selected=focus.get('employee_id'))
    payslips(store, rows, manager_access, today, selected=focus.get('payslip_id'))
