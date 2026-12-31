import streamlit as st

from workforce.database import payroll as data
from workforce.domain import manages_hr
from workforce.services.payroll_documents import payment_lines, payslip_html, payslip_pdf
from workforce.services.reporting import recent_months
from workforce.ui.components import cards, chart, choose, csv_download, heading, rupees, save, table
from workforce.views.payroll_prepare import bulk_generate, editor, payment_inputs, preparation_queue


_AMOUNTS = {'gross': 'Gross pay', 'deductions': 'Deductions', 'net': 'Net pay'}
_REGISTER = {'employee_name': 'Employee', 'department_name': 'Department', **_AMOUNTS,
             'status': 'Status', 'paid_on': 'Payment date', 'payment_method': 'Method', 'payment_reference': 'Reference'}
_AUDIT = {**data.COMPONENTS, **_AMOUNTS, 'paid_on': 'Payment date', 'payment_method': 'Payment method',
          'payment_reference': 'Payment reference'}


def _label(row):
    return f"{row['employee_name']} · WF-{row['employee_id']:04d} · {row['status']}"


def register_export(rows, period, *, key):
    payload = [{'Employee ID': f"WF-{row['employee_id']:04d}", 'Pay month': period,
                **{label: row[field] for field, label in _REGISTER.items() if field not in _AMOUNTS},
                **{f'{label} (INR)': row[field] / 100 for field, label in (data.COMPONENTS | _AMOUNTS).items()},
                'Pending net (INR)': row['net'] / 100 if row['paid_on'] is None else 0}
               for row in rows]
    csv_download('Export salary register', payload, f'workforce-payroll-{period}.csv', key=key)


def change_history(store, row):
    records = data.history(store, row['id'])
    with st.expander('Payslip correction and payment history', icon=':material/history:'):
        table(records, {'saved_at': 'Saved at', 'actor': 'Changed by', 'action': 'Action', 'reason': 'Reason'},
              'New payslip actions will appear here.')
        selected = choose('History entry', records, lambda record: f"{record['action']} · {record['saved_at']} · #{record['id']}",
                          key=f"payroll_history_{row['id']}", placeholder='Choose an entry to compare values')
        if selected is None:
            return
        entry = next(record for record in records if record['id'] == selected)
        before, after = entry['previous'], entry['current']
        change_rows = []
        for field, label in _AUDIT.items():
            if before.get(field) == after.get(field):
                continue
            values = [snapshot.get(field) for snapshot in (before, after)]
            values = [rupees(value) if isinstance(value, int) else value or '—' for value in values]
            change_rows.append({'field': label, 'before': values[0], 'after': values[1]})
        if change_rows:
            table(change_rows, {'field': 'Field', 'before': 'Previous value', 'after': 'Saved value'})


def payment_action(store, actor, today, row):
    if row['paid_on']:
        with st.expander('Correct completed payroll', icon=':material/history:'):
            with st.form(f"reopen_payroll_{row['id']}_{row['version']}"):
                reason = st.text_area('Reason for reopening', max_chars=250)
                if st.form_submit_button('Reopen for correction'):
                    save(lambda: store.reopen_payroll(row['id'], row['period'], row['paid_on'], actor_id=actor['id'],
                                                      expected_version=row['version'], reason=reason),
                         f"Payroll reopened · WF-{row['employee_id']:04d} · {row['period']}.")
        return
    with st.form(f"complete_payslip_{row['id']}_{row['version']}"):
        paid_on, method, reference = payment_inputs(today)
        if st.form_submit_button('Mark as completed', type='primary', icon=':material/check_circle:'):
            save(lambda: store.complete_payroll(row['id'], row['period'], paid_on, actor_id=actor['id'],
                                               expected_version=row['version'], method=method, reference=reference),
                 f"Payroll marked as completed · WF-{row['employee_id']:04d} · {row['period']}.")


def payslip_preview(store, actor, today, row):
    lines = payment_lines(row)
    if row['paid_on']:
        st.success(lines[0])
        if len(lines) > 1:
            st.text(' · '.join(lines[1:]))
    else:
        st.caption(lines[0])
    if manages_hr(actor):
        payment_action(store, actor, today, row)
    for column, (field, label) in zip(st.columns(3), _AMOUNTS.items()):
        column.metric(label, rupees(row[field]))
    table([{'item': label, 'amount': rupees(row[field])} for field, label in data.COMPONENTS.items()],
          {'item': 'Salary component', 'amount': 'Amount'})
    filename = f"payslip-WF-{row['employee_id']:04d}-{row['period']}"
    pdf, html = st.columns(2)
    pdf.download_button('Download payslip PDF', payslip_pdf(row), f'{filename}.pdf', 'application/pdf',
                        icon=':material/download:', on_click='ignore')
    html.download_button('Download printable HTML', payslip_html(row).encode('utf-8'), f'{filename}.html', 'text/html',
                         on_click='ignore')


def register(store, actor, month, today, rows, selected=None):
    period = month.strftime('%Y-%m')
    search, department, status_column = st.columns([2, 1, 1], vertical_alignment='bottom')
    query = search.text_input('Find a payslip', placeholder='Employee name or WF-ID', max_chars=100).strip().casefold()
    dept = department.selectbox('Register department', sorted({row['department_name'] for row in rows}),
                                index=None, placeholder='All departments')
    status = status_column.selectbox('Payment status', ['Pending', 'Completed'], index=None, placeholder='All statuses')
    visible = [row for row in rows if (dept is None or row['department_name'] == dept)
               and (status is None or row['status'] == status) and query in _label(row).casefold()]
    table([{**row, **{field: rupees(row[field]) for field in _AMOUNTS}} for row in visible], _REGISTER,
          'No payslips match this month and filter selection.')
    register_export(visible, period, key='payroll_register_download')
    if not visible:
        return
    with st.expander('View or download payslip', expanded=st.session_state.get('payroll_open_section') == 'payslip',
                     icon=':material/receipt_long:'):
        payslip_id = choose('Payslip', visible, _label, key=f'view_payroll_{period}', selected=selected,
                           placeholder='Choose a payslip')
        row = next((item for item in visible if item['id'] == payslip_id), None)
        if row is not None:
            payslip_preview(store, actor, today, row)
    if row is not None:
        change_history(store, row)


def reports(store, month, rows):
    timeline = recent_months(month, 6)
    since, until = timeline[0].strftime('%Y-%m'), month.strftime('%Y-%m')
    departments = store.all('''
        SELECT DISTINCT department_name FROM payroll WHERE period BETWEEN ? AND ? ORDER BY department_name
    ''', (since, until))
    selected = st.selectbox('Report department', [row['department_name'] for row in departments],
                            index=None, placeholder='All departments')
    totals = store.all('''
        SELECT period, COUNT(*) AS slips, COUNT(paid_on) AS completed, SUM(gross) AS gross,
               SUM(deductions) AS deductions, SUM(net) AS net,
               SUM(CASE WHEN paid_on IS NULL THEN net ELSE 0 END) AS pending_net
        FROM payroll WHERE period BETWEEN ? AND ? AND (? IS NULL OR department_name = ?)
        GROUP BY period ORDER BY period
    ''', (since, until, selected, selected))
    chart([{'Month': row['period'], 'Net pay (INR)': row['net'] / 100} for row in totals], 'Month', 'Net pay (INR)')
    fields = {**_AMOUNTS, 'pending_net': 'Pending net pay'}
    columns = {'period': 'Month', 'slips': 'Payslips', 'completed': 'Completed'}
    table([{**row, **{field: rupees(row[field]) for field in fields}} for row in totals], {**columns, **fields},
          'No payroll totals for this report period.')
    csv_download('Export monthly payroll totals',
                 [{**{label: row[field] for field, label in columns.items()},
                   **{f'{label} (INR)': row[field] / 100 for field, label in fields.items()}} for row in totals],
                 f'workforce-payroll-totals-{until}.csv')
    month_rows = [row for row in rows if selected is None or row['department_name'] == selected]
    register_export(month_rows, until, key='payroll_report_register_download')


def show_workspace(store, today, actor):
    leader = manages_hr(actor)
    heading('Payroll', 'Prepare monthly payroll, record payments and compare payroll totals.' if leader
            else 'View and download your monthly payslips.')
    focus = st.session_state.pop('payroll_focus', {}) if leader else {}
    month = st.date_input('Pay month', focus.get('month', today.replace(day=1)), key='payroll_period').replace(day=1)
    period = month.strftime('%Y-%m')
    scope = None if leader else actor['id']
    rows = store.all('''
        SELECT * FROM payroll WHERE period = ? AND (? IS NULL OR employee_id = ?) ORDER BY employee_name, employee_id
    ''', (period, scope, scope))
    if not leader:
        if rows:
            payslip_preview(store, actor, today, rows[0])
        else:
            st.info('You have no payslip for this month.')
        return
    rows = [{**row, 'status': 'Completed' if row['paid_on'] else 'Pending'} for row in rows]
    paid = [row for row in rows if row['paid_on']]
    pending = [row for row in rows if not row['paid_on']]
    missing = data.missing_payslips(store, period)
    cards([
        ('Net payroll', rupees(sum(row['net'] for row in rows), True), f'{len(rows)} payslips', '₹'),
        ('Missing payslips', len(missing), 'Active employees in this pay month', '▤'),
        ('Pending payments', len(pending), rupees(sum(row['net'] for row in pending), True), '↗'),
        ('Completed payments', len(paid), rupees(sum(row['net'] for row in paid), True), '✓'),
    ])
    default = 'Salary register' if st.session_state.get('payroll_open_section') == 'payslip' else 'Prepare'
    prepare, register_tab, report_tab = st.tabs(['Prepare', 'Salary register', 'Reports'], default=default)
    with prepare:
        preparation_queue(store, actor, month, missing)
        bulk_generate(store, actor, period, missing)
        editor(store, actor, store.employees(), period, today, selected=focus.get('employee_id'))
    with register_tab:
        register(store, actor, month, today, rows, selected=focus.get('payslip_id'))
    with report_tab:
        reports(store, month, rows)
