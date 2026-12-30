import streamlit as st

from workforce.database import payroll as data
from workforce.domain import manages_hr, paise
from workforce.ui.components import choose, employee_label, rupees, save, table


def amount_inputs(row):
    amounts = []
    for column, (key, label) in zip(st.columns(3) + st.columns(3), data.COMPONENTS.items()):
        current = row.get(key, 0) / 100
        amount = column.number_input(label, min_value=0.0, max_value=max(10_000_000.0, current),
                                     value=current, step=100.0, format='%.2f')
        amounts.append(paise(amount))
    return tuple(amounts)


def payment_inputs(today):
    date_column, method_column = st.columns(2)
    paid_on = date_column.date_input('Payment date', today, max_value=today)
    method = method_column.selectbox('Payment method', data.PAYMENT_METHODS, index=None, placeholder='Optional')
    reference = st.text_input('Payment reference', max_chars=80, placeholder='Optional transfer or receipt reference')
    return paid_on, method, reference


def salary_profile(store, actor, employee, today, initial_month=None):
    st.subheader('Salary structures', anchor=False)
    employee_id = employee['id']
    versions = data.structures(store, employee_id)
    rows = [{**row, 'basic': rupees(row['basic']), 'gross': rupees(sum(row[key] for key in ('basic', 'hra', 'allowances'))),
             'deductions': rupees(sum(row[key] for key in ('pf', 'tax', 'other')))} for row in versions]
    table(rows, {'effective_period': 'Effective month', 'basic': 'Basic', 'gross': 'Gross', 'deductions': 'Deductions',
                 'saved_by': 'Saved by'}, 'No salary structure has been set for this employee.')
    if not manages_hr(actor):
        return
    with st.expander('Set salary structure', expanded=initial_month is not None, icon=':material/request_quote:'):
        effective = st.date_input('Effective pay month', initial_month or today.replace(day=1),
                                  key=f'salary_structure_month_{employee_id}')
        period = effective.strftime('%Y-%m')
        current = data.effective_structure(store, employee_id, period)
        row = current or store.one('''
            SELECT * FROM payroll WHERE employee_id = ? AND period <= ? ORDER BY period DESC LIMIT 1
        ''', (employee_id, period)) or {}
        if current is None and row:
            st.caption(f"Starting amounts from payslip {row['period']}. Review the amounts before saving a structure.")
        st.caption('The structure applies to new payslips from the effective month. Existing payslips retain their saved amounts.')
        with st.form(f'salary_structure_{employee_id}_{period}'):
            amounts = amount_inputs(row)
            if st.form_submit_button('Save salary structure', type='primary'):
                save(lambda: data.save_structure(store, actor['id'], employee_id, period, amounts),
                     f"Salary structure saved · WF-{employee_id:04d} · {period}.")


def editor(store, actor, employees, period, today, selected=None):
    if not employees:
        st.info('Add an employee in People before generating payroll.')
        return
    with st.expander('Prepare or update a payslip', expanded=st.session_state.get('payroll_open_section') == 'editor',
                     icon=':material/receipt_long:'):
        employee = choose('Employee for payroll', employees, employee_label, key='prepare_payroll_employee',
                          selected=selected, placeholder='Choose an employee')
        if employee is None:
            return
        existing = store.one('SELECT * FROM payroll WHERE employee_id = ? AND period = ?', (employee, period))
        if existing and existing['paid_on']:
            st.info('This payslip is completed. Open it in the salary register to reopen it for correction.')
            return
        structure = data.effective_structure(store, employee, period) if existing is None else None
        row = existing or structure or {}
        if existing:
            st.caption('Status · Pending payment')
        elif structure:
            st.caption(f"Starting amounts from the salary structure effective {structure['effective_period']}.")
        version = existing['version'] if existing else 0
        with st.form(f'payroll_form_{employee}_{period}_{version}'):
            amounts = amount_inputs(row)
            if existing:
                st.caption('Payment details apply when you save and mark this payslip as completed.')
                paid_on, method, reference = payment_inputs(today)
            saved = st.form_submit_button('Save payslip changes' if existing else 'Generate payslip', type='primary')
            completed = existing is not None and st.form_submit_button('Save and mark as completed', icon=':material/check_circle:')
            if saved or completed:
                payment = {'paid_on': paid_on, 'method': method, 'reference': reference} if completed else {}
                message = 'Payslip saved and marked as completed' if completed else 'Payslip saved'
                save(lambda: store.add_payroll(employee, period, amounts, actor_id=actor['id'],
                                               expected_version=version, **payment), f'{message} · WF-{employee:04d} · {period}.')


def preparation_queue(store, actor, month, missing):
    period = month.strftime('%Y-%m')
    blocked = [row for row in missing if not row['effective_period']]
    corrections = data.pending_attendance(store, period)
    deductions = data.deduction_flags(store, period)
    count = len(blocked) + len(corrections) + len(deductions)
    with st.expander(f'Pre-payment review · {count} items', icon=':material/fact_check:'):
        st.markdown('**Missing salary structures**')
        table(blocked, {'name': 'Employee', 'department': 'Department'}, 'All missing payslips have a salary structure.')
        if blocked:
            employee = choose('Employee to set up', blocked, employee_label, key=f'payroll_blocked_employee_{period}',
                              placeholder='Choose an employee')
            if employee is not None:
                st.button('Open Compensation', icon=':material/person:', on_click=st.session_state.update,
                          args=({'page': 'People', 'people_focus': {'employee_id': employee, 'month': month}},))
        st.markdown('**Pending attendance corrections**')
        table(corrections, {'name': 'Employee', 'day': 'Date', 'requested_status': 'Requested status', 'reason': 'Reason'},
              'No open attendance corrections for this month’s payroll.')
        if corrections:
            st.button('Review attendance in HR Inbox', icon=':material/inbox:', on_click=st.session_state.update,
                      args=({'page': 'HR Inbox', 'hr_inbox_tab': 'Attendance corrections'},))
        st.markdown('**Other deductions to review**')
        table([{**row, 'amount': rupees(row['other'])} for row in deductions],
              {'employee_name': 'Employee', 'department_name': 'Department', 'amount': 'Other deductions'},
              'No other deductions are awaiting review.')
        if deductions:
            selected = choose('Payslip deduction to review', deductions,
                              lambda row: f"{row['employee_name']} · {rupees(row['other'])}", key=f'payroll_deduction_{period}',
                              placeholder='Choose a payslip')
            if selected is not None:
                row = next(item for item in deductions if item['id'] == selected)
                if st.button('Mark deduction as reviewed', icon=':material/check_circle:'):
                    save(lambda: data.review_deduction(store, actor['id'], selected, row['version']),
                         f"Other deductions reviewed · WF-{row['employee_id']:04d} · {period}.")


def bulk_generate(store, actor, period, missing):
    ready = {row['id']: row for row in missing if row['effective_period']}
    with st.expander(f'Generate missing payslips · {len(ready)} ready', icon=':material/library_add:'):
        table([{**row, 'net': rupees(sum(row[key] for key in ('basic', 'hra', 'allowances'))
                                     - sum(row[key] for key in ('pf', 'tax', 'other')))} for row in ready.values()],
              {'name': 'Employee', 'department': 'Department', 'effective_period': 'Structure month', 'net': 'Estimated net pay'},
              'No missing payslips with a salary structure for this month.')
        if ready:
            with st.form(f'bulk_payroll_{period}', clear_on_submit=True):
                selected = st.multiselect('Employees to generate payslips for', list(ready), default=list(ready),
                                          format_func=lambda employee_id: employee_label(ready[employee_id]))
                if st.form_submit_button('Generate selected payslips', type='primary'):
                    save(lambda: data.generate_missing(store, actor['id'], period, selected),
                         f'Missing payslips generated · {period}.')
