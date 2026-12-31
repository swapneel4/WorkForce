from datetime import date, timedelta

import streamlit as st

from workforce.database import hr_records as hr
from workforce.domain import manages_hr
from workforce.services.reporting import percent, rate
from workforce.ui.components import csv_download, heading, rupees, table
from workforce.views.hr_dashboard import report_data


def report_table(rows, columns, name, period):
    table(rows, columns, f'No {name.lower()} records for this selection.')
    csv_download(f'Download {name.lower()} CSV', [{label: row.get(field) for field, label in columns.items()} for row in rows],
                 f"workforce-{name.lower().replace(' ', '-')}-{period}.csv")


def show(store, today, actor):
    leader = manages_hr(actor)
    heading('Reports & Activity', 'Monthly workforce reports and the history of saved changes.' if leader
            else 'Your attendance, leave, payroll and recent activity.')
    period_filter, department_filter = st.columns(2, vertical_alignment='bottom')
    month = period_filter.date_input('Reporting month', today.replace(day=1), key='hr_reports_month').replace(day=1)
    end = hr.next_month(month)
    period = month.strftime('%Y-%m')
    department = None
    if leader:
        departments = {row['id']: row['label'] for row in store.departments()}
        department = department_filter.selectbox('Department', list(departments), format_func=departments.__getitem__,
                                                  index=None, placeholder='All departments')
    employee = None if leader else actor['id']
    args = {'first': month, 'end': end, 'period': period, 'employee': employee, 'department': department}
    sections = ['Headcount', 'Attendance', 'Leave', 'Payroll', 'Activity'] if leader else ['Attendance', 'Leave', 'Payroll', 'Activity']
    tabs = dict(zip(sections, st.tabs(sections)))
    if leader:
        with tabs['Headcount']:
            rows = store.all('''
                SELECT COALESCE(NULLIF(d.display_name, ''), d.name) AS department,
                       COUNT(CASE WHEN e.status = 'Active' AND e.joined_on <= :today THEN 1 END) AS active,
                       COUNT(CASE WHEN e.joined_on >= :first AND e.joined_on < :end THEN 1 END) AS joined
                FROM departments d LEFT JOIN employees e ON e.department_id = d.id
                WHERE :department IS NULL OR d.id = :department
                GROUP BY d.id ORDER BY department COLLATE NOCASE
            ''', {**args, 'today': today})
            report_table(rows, {'department': 'Department', 'active': 'Current active employees',
                                'joined': 'Joining dates in selected month'}, 'Headcount', period)
    attendance, leave, pay_summary = report_data(store, month, department, employee)
    with tabs['Attendance']:
        count = sum(row['records'] for row in attendance)
        present = sum(row['records'] for row in attendance if row['status'] in ('Present', 'Remote'))
        st.metric('Attendance rate', percent(rate(present, count)), help='Present and remote records as a share of recorded days.')
        report_table(attendance, {'day': 'Date', 'status': 'Attendance status', 'records': 'Records'}, 'Attendance', period)
    with tabs['Leave']:
        with store.connect() as connection:
            workdays, _ = hr.work_calendar(connection, month, end - timedelta(days=1))
        rows = [{**row, 'workdays': sum(date.fromisoformat(row['start_on']) <= day <= date.fromisoformat(row['end_on'])
                                       for day in workdays)} for row in leave]
        report_table(rows, {'name': 'Employee', 'category': 'Leave type', 'start_on': 'From', 'end_on': 'Through',
                            'workdays': 'Working days in month', 'status': 'Status'}, 'Leave', period)
    with tabs['Payroll']:
        st.metric('Payslips completed', f"{pay_summary['paid']} of {pay_summary['slips']}")
        rows = store.all('''
            SELECT p.employee_name, p.department_name, p.gross, p.deductions, p.net, p.paid_on
            FROM payroll p JOIN employees e ON e.id = p.employee_id
            WHERE p.period = :period AND (:employee IS NULL OR p.employee_id = :employee)
              AND (:department IS NULL OR e.department_id = :department)
            ORDER BY p.employee_name COLLATE NOCASE
        ''', args)
        rows = [{**row, 'gross': rupees(row['gross']), 'deductions': rupees(row['deductions']), 'net': rupees(row['net']),
                 'status': 'Completed' if row['paid_on'] else 'Pending'} for row in rows]
        report_table(rows, {'employee_name': 'Employee', 'department_name': 'Payslip department', 'gross': 'Gross pay',
                            'deductions': 'Deductions', 'net': 'Net pay', 'status': 'Status', 'paid_on': 'Paid on'},
                     'Payroll', period)
    with tabs['Activity']:
        if leader:
            st.caption('Activity covers all HRM changes recorded in the selected month.')
        rows = store.all('''
            SELECT e.name, a.page, a.summary, a.saved_at FROM workspace_activity a
            JOIN employees e ON e.id = a.actor_id WHERE a.module = 'HRMS'
              AND a.saved_at >= :first AND a.saved_at < :end AND (:employee IS NULL OR a.actor_id = :employee)
            ORDER BY a.id DESC
        ''', args)
        report_table(rows, {'saved_at': 'Saved at', 'name': 'Saved by', 'page': 'Section', 'summary': 'Change'},
                     'Activity', period)
