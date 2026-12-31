from datetime import date

import streamlit as st

from workforce.database import hr_records as hr
from workforce.database import hr_workflows as workflows
from workforce.domain import manages_hr
from workforce.ui.components import cards, choose, heading, save, table
from workforce.views.hr_time import CORRECTION_COLUMNS, LEAVE_COLUMNS, correction_label, leave_label


def waiting_since(value, today):
    return f'{max(0, (today - date.fromisoformat(value[:10])).days)} days' if value else '—'


def leave_review(store, today, actor, pending):
    table([{**row, 'waiting': waiting_since(row['requested_at'], today)} for row in pending],
          {**LEAVE_COLUMNS, 'waiting': 'Waiting'}, 'No pending leave requests.')
    selection = choose('Leave request to review', pending, leave_label, key='inbox_leave_request',
                       placeholder='Choose a pending request')
    if selection is None:
        return
    row = next(item for item in pending if item['id'] == selection)
    start, end = date.fromisoformat(row['start_on']), date.fromisoformat(row['end_on'])
    with store.connect() as connection:
        workdays, _ = hr.work_calendar(connection, start, end)
        by_year = []
        for year in sorted({day.year for day in workdays}):
            available = hr.leave_balances(connection, row['employee_id'], year, exclude_id=row['id'])[row['category']]['available']
            by_year.append(f'{year} · {sum(day.year == year for day in workdays)} requested, {available} available')
    st.write(f"**{row['name']}** · {row['category']} · {start:%d %b %Y} to {end:%d %b %Y}")
    if row['reason']:
        st.text(row['reason'])
    st.caption(' · '.join(by_year) if by_year else 'No working days in this request.')
    with st.form(f'leave_review_{selection}'):
        note = st.text_input('Leave review note', max_chars=250, help='Required when rejecting a request.')
        left, right = st.columns(2)
        approved = left.form_submit_button('Approve leave', type='primary')
        rejected = right.form_submit_button('Reject leave')
        if approved or rejected:
            decision = 'Approved' if approved else 'Rejected'
            save(lambda: workflows.review_leave(store, selection, decision, actor['id'], note),
                 f"Leave {decision.lower()} · {row['name']} · #{selection}. The requester was notified.")


def correction_review(store, today, actor, pending):
    table([{**row, 'waiting': waiting_since(row['requested_at'], today),
            'original_status': row['original_status'] or 'Missing'} for row in pending],
          {**CORRECTION_COLUMNS, 'waiting': 'Waiting'}, 'No pending attendance corrections.')
    selection = choose('Correction to review', pending, correction_label, key='inbox_attendance_request',
                       placeholder='Choose a pending correction')
    if selection is None:
        return
    row = next(item for item in pending if item['id'] == selection)
    st.write(f"**{row['name']}** · {row['day']} · {row['original_status'] or 'Missing'} → {row['requested_status']}")
    st.text(row['reason'])
    with st.form(f'inbox_review_correction_{selection}'):
        note = st.text_input('Review note', max_chars=250)
        left, right = st.columns(2)
        approve = left.form_submit_button('Approve correction', type='primary')
        reject = right.form_submit_button('Reject correction')
        if approve or reject:
            decision = 'Approved' if approve else 'Rejected'
            save(lambda: hr.review_correction(store, actor['id'], selection, decision, note.strip()),
                 f"Attendance correction {decision.lower()} · {row['name']} · {row['day']}.")


def payroll_exceptions(month, rows):
    table(rows, {'name': 'Employee', 'department': 'Department', 'status': 'Payslip status'},
          'No payroll exceptions for this month.')
    selected = choose('Employee to open in payroll', rows, lambda row: f"{row['name']} · {row['status']}",
                      key='inbox_payroll_employee', placeholder='Choose an employee')
    if selected is not None:
        row = next(item for item in rows if item['id'] == selected)
        destination = {'page': 'Payroll', 'payroll_focus': {'month': month, 'employee_id': selected,
                                                            'payslip_id': row['payslip_id']},
                       'payroll_open_section': 'payslip' if row['payslip_id'] is not None else 'editor'}
        st.button('Open selected employee in Payroll', on_click=st.session_state.update, args=(destination,),
                  icon=':material/payments:')


def show(store, today, actor):
    leader = manages_hr(actor)
    heading('HR Inbox', 'Review leave, attendance corrections and payroll exceptions.' if leader
            else 'Track the leave requests and attendance corrections you submitted.')
    scope = None if leader else actor['id']
    leave = hr.leave_rows(store, scope)
    attendance = hr.corrections(store, scope)
    if not leader:
        left, right = st.tabs(['My leave requests', 'My attendance corrections'])
        with left:
            table(leave, LEAVE_COLUMNS, 'You have no leave requests.')
        with right:
            table(attendance, CORRECTION_COLUMNS, 'You have no attendance corrections.')
        st.button('Open Time & Leave', on_click=st.session_state.update, args=({'page': 'Time & Leave'},))
        return
    pending_leave = [row for row in leave if row['status'] == 'Pending']
    pending_attendance = [row for row in attendance if row['status'] == 'Pending']
    month = st.date_input('Payroll month', today.replace(day=1), key='inbox_payroll_month').replace(day=1)
    exceptions = [row for row in hr.payroll_coverage(store, month) if row['status'] != 'Completed']
    cards([
        ('Pending leave', len(pending_leave), 'Requests to review', '▤'),
        ('Attendance corrections', len(pending_attendance), 'Requests to review', '↗'),
        ('Payroll exceptions', len(exceptions), month.strftime('%B %Y'), '₹'),
    ])
    leave_tab, attendance_tab, payroll_tab = st.tabs(['Leave approvals', 'Attendance corrections', 'Payroll exceptions'],
                                                    default=st.session_state.get('hr_inbox_tab', 'Leave approvals'))
    with leave_tab:
        leave_review(store, today, actor, pending_leave)
    with attendance_tab:
        correction_review(store, today, actor, pending_attendance)
    with payroll_tab:
        payroll_exceptions(month, exceptions)
