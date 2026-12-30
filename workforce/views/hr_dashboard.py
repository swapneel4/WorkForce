from collections import Counter
from datetime import date, timedelta

import streamlit as st

from workforce.domain import manages_hr
from workforce.services.reporting import percent, rate, recent_months
from workforce.ui.components import cards, rupees, table
from workforce.ui.insights import bars, counts_by, dashboard_heading, dashboard_link, trend


_ATTENDANCE = ('Present', 'Remote', 'On leave', 'Absent')
_LEAVE_COLORS = {'Pending': '#ba7723', 'Approved': '#16847c', 'Rejected': '#a66059'}


def next_month(month):
    return (month.replace(day=28) + timedelta(days=4)).replace(day=1)


def report_data(store, month, department, employee):
    filters = {'month': month, 'end': next_month(month), 'period': month.strftime('%Y-%m'),
               'department': department, 'employee': employee}
    scope = '(:department IS NULL OR e.department_id = :department) AND (:employee IS NULL OR e.id = :employee)'
    attendance = store.all(f'''
        SELECT a.day, a.status, COUNT(*) AS records FROM attendance a JOIN employees e ON e.id = a.employee_id
        WHERE a.day >= :month AND a.day < :end AND {scope}
        GROUP BY a.day, a.status ORDER BY a.day DESC, a.status
    ''', filters)
    leave = store.all(f'''
        SELECT e.name, l.category, l.start_on, l.end_on, l.status
        FROM leave_requests l JOIN employees e ON e.id = l.employee_id
        WHERE l.start_on < :end AND l.end_on >= :month AND {scope}
        ORDER BY l.start_on, l.id
    ''', filters)
    payroll = store.one(f'''
        SELECT COALESCE(SUM(p.net), 0) AS net, COUNT(*) AS slips, COUNT(p.paid_on) AS paid
        FROM payroll p JOIN employees e ON e.id = p.employee_id
        WHERE p.period = :period AND {scope}
    ''', filters)
    return attendance, leave, payroll


def weekly_attendance(rows, month):
    recorded, present = Counter(), Counter()
    for row in rows:
        day = date.fromisoformat(row['day'])
        week = max(month, day - timedelta(days=day.weekday()))
        recorded[week] += row['records']
        if row['status'] in ('Present', 'Remote'):
            present[week] += row['records']
    return [{'Week of': week.strftime('%d %b'), 'Attendance (%)': rate(present[week], recorded[week])}
            for week in sorted(recorded)]


def show(store, today, person):
    executive = manages_hr(person)
    scope = 'Company workforce' if executive else 'My HR activity'
    dashboard_heading('HRM Dashboard', f"{person['name']} · {person['title']} · {scope}")
    departments = store.all('''
        SELECT d.id, COALESCE(NULLIF(d.display_name, ''), d.name) AS name, COUNT(e.id) AS active FROM departments d
        LEFT JOIN employees e ON e.department_id = d.id AND e.status = 'Active'
        GROUP BY d.id ORDER BY name COLLATE NOCASE
    ''') if executive else []
    months = [next_month(today), *reversed(recent_months(today, 12))]
    department = None
    with st.container(border=True, key='dashboard-filters'):
        filters = st.columns([1, 1, 1.25, 1] if executive else [1, 1, 1], vertical_alignment='bottom')
        month = filters[0].selectbox('Reporting month', months, index=1, format_func=lambda day: day.strftime('%B %Y'))
        if executive:
            labels = {row['id']: row['name'] for row in departments}
            department = filters[1].selectbox('Department', list(labels), index=None, format_func=labels.get,
                                              placeholder='All departments', key='hr_dashboard_department')
        with filters[-2]:
            dashboard_link('Open HR Inbox', 'HR Inbox', ':material/inbox:', 'open_hrm_records')
        with filters[-1]:
            dashboard_link('Open Payroll', 'Payroll', ':material/payments:', 'open_hrm_payroll')

    departments = [row for row in departments if department is None or row['id'] == department]
    employee = None if executive else person['id']
    attendance, leave, payroll = report_data(store, month, department, employee)
    recorded = sum(row['records'] for row in attendance)
    present = sum(row['records'] for row in attendance if row['status'] in ('Present', 'Remote'))
    pending = sum(row['status'] == 'Pending' for row in leave)
    attendance_card = ('Attendance', percent(rate(present, recorded)), f'{recorded:,} recorded days · present and remote', '%')
    pending_card = ('Pending leave', pending, 'Requests awaiting review', '↗')
    if executive:
        cards([
            ('Active employees', sum(row['active'] for row in departments), f'{len(departments)} departments in view', 'HR'),
            attendance_card, pending_card,
            ('Net payroll', rupees(payroll['net'], True), f"{payroll['paid']} of {payroll['slips']} payslips completed", '₹'),
        ])
    else:
        pay_status = 'Completed' if payroll['paid'] else 'Pending payment' if payroll['slips'] else 'No payslip for this month'
        cards([
            attendance_card, pending_card,
            ('Approved leave', sum(row['status'] == 'Approved' for row in leave), 'Requests overlapping this month', '✓'),
            ('My net pay', rupees(payroll['net']) if payroll['slips'] else '—', pay_status, '₹'),
        ])

    left, right = st.columns(2)
    with left.container(border=True, key='dashboard-attendance-panel'):
        st.subheader('Weekly attendance', anchor=False)
        st.caption('Present and remote days as a share of recorded days.')
        trend(weekly_attendance(attendance, month), 'Week of', 'Attendance (%)', key='dashboard-attendance-trend', percentage=True)
    with right.container(border=True, key='dashboard-leave-panel'):
        st.subheader('Leave requests by status', anchor=False)
        st.caption('Select a bar to filter the leave list below. Double-click to clear.')
        leave_status = bars(counts_by(leave, 'status', 'Status', 'Requests', _LEAVE_COLORS), 'Status', 'Requests',
                            key=f'dashboard-leave-status-{month.isoformat()}-{department}', order=list(_LEAVE_COLORS),
                            colors=_LEAVE_COLORS, selectable=True)

    with st.container(border=True, key='dashboard-detail-panel'):
        tabs = st.tabs(['Leave requests', 'Attendance records', 'Headcount'] if executive else ['Leave requests', 'Attendance records'])
        with tabs[0]:
            filtered = [row for row in leave if leave_status is None or row['status'] == leave_status]
            if leave_status:
                st.caption(f'Status · {leave_status}')
            columns = {'name': 'Employee'} if executive else {}
            columns.update({'category': 'Type', 'start_on': 'From', 'end_on': 'Through', 'status': 'Status'})
            table(filtered, columns, 'No leave requests match this selection.')
        with tabs[1]:
            selected = st.selectbox('Attendance status', _ATTENDANCE, index=None, placeholder='All attendance statuses')
            filtered = [row for row in attendance if selected is None or row['status'] == selected]
            columns = {'day': 'Date', 'status': 'Status'}
            if executive:
                columns['records'] = 'Records'
            table(filtered, columns, 'No attendance records match this selection.')
        if executive:
            with tabs[2]:
                bars([{'Department': row['name'], 'Active employees': row['active']} for row in departments],
                     'Department', 'Active employees', key='dashboard-headcount', order=[row['name'] for row in departments])
