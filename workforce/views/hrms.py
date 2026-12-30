from datetime import date

import streamlit as st

from workforce.domain import JOB_LEVELS, manages_hr
from workforce.services.reporting import percent, rate
from workforce.ui.components import (active_employees, cards, choose, cleaned, email_address,
                                     employee_label, heading, save, table)
from workforce.views import payroll


LEAVE_TYPES = ('Annual', 'Sick', 'Personal')
ATTENDANCE_STATUSES = ('Present', 'Remote', 'Absent', 'On leave')


def employee_form(store, departments, employee=None):
    row = employee or {}
    form = f"edit_employee_{row['id']}" if employee else 'new_employee'
    with st.form(form, clear_on_submit=employee is None):
        left, right = st.columns(2)
        name = left.text_input('Full name', row.get('name', ''), max_chars=100)
        email = right.text_input('Work email', row.get('email', ''), max_chars=150)
        department = choose('Department', departments, lambda item: item['label'], selected=row.get('department_id'))
        left, right = st.columns(2)
        title = left.text_input('Job title', row.get('title', ''), max_chars=100)
        joined = right.date_input('Joining date', date.fromisoformat(row['joined_on']) if row else date.today())
        job_function = st.text_input('Job function', row.get('job_function', ''), max_chars=100,
                                     placeholder='Defaults to the department name')
        level = st.selectbox('Job level', JOB_LEVELS, index=JOB_LEVELS.index(row.get('job_level', 'Employee')))
        status = st.selectbox('Employment status', ['Active', 'Inactive'], index=int(row.get('status') == 'Inactive'))
        submitted = st.form_submit_button('Save employee' if employee else 'Add employee', type='primary')

    if submitted:
        def persist():
            function = job_function.strip() or next(item['label'] for item in departments if item['id'] == department)
            values = (cleaned(name, 'Full name'), email_address(email, required=True), department,
                      cleaned(title, 'Job title'), function, joined, status, level)
            if employee:
                store.execute('''
                    UPDATE employees SET name = ?, email = ?, department_id = ?, title = ?, job_function = ?,
                    joined_on = ?, status = ?, job_level = ? WHERE id = ?
                ''', (*values, employee['id']))
            else:
                store.execute('''
                    INSERT INTO employees (name, email, department_id, title, job_function, joined_on, status, job_level)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ''', values)

        save(persist, 'Employee saved.', 'An employee with that email already exists.')


def directory(store, people, departments, manager_access):
    left, right, third = st.columns([2, 1, 1])
    query = left.text_input('Find employees', placeholder='Name, email or employee ID').strip().casefold()
    department = right.selectbox('Filter by department', ['All departments', *[row['label'] for row in departments]])
    status = third.selectbox('Filter by status', ['All employees', 'Active', 'Inactive'])
    visible = []
    for person in people:
        code = f"WF-{person['id']:04d}"
        searchable = f"{person['name']} {person['email']} {code}".casefold()
        if query in searchable and department in ('All departments', person['department_label']) and status in ('All employees', person['status']):
            visible.append({**person, 'code': code})
    table(visible, {'code': 'Employee ID', 'name': 'Name', 'email': 'Email', 'department_label': 'Department',
                    'title': 'Job title', 'job_level': 'Level', 'joined_on': 'Joined', 'status': 'Status'},
          'No employees match these filters.')
    if not manager_access:
        return
    if not departments:
        st.info('Add a department in the Departments tab to start adding employees.')
        return
    with st.expander('Add employee', expanded=not people, icon=':material/person_add:'):
        employee_form(store, departments)
    if visible:
        selected = choose('Employee record', visible, employee_label, key='edit_employee_select',
                          placeholder='Choose an employee to edit')
        if selected is not None:
            employee_form(store, departments, next(person for person in visible if person['id'] == selected))


def attendance(store, people, today, employee_scope):
    day = st.date_input('Attendance date', today, max_value=today, key='record_attendance_date')
    rows = store.all('''
        SELECT a.employee_id, e.name, COALESCE(NULLIF(d.display_name, ''), d.name) AS department, a.status FROM attendance a
        JOIN employees e ON e.id = a.employee_id JOIN departments d ON d.id = e.department_id
        WHERE a.day = ? AND (? IS NULL OR a.employee_id = ?) ORDER BY e.name
    ''', (day, employee_scope, employee_scope))
    table(rows, {'name': 'Employee', 'department': 'Department', 'status': 'Attendance'}, 'No attendance has been recorded for this date.')
    if employee_scope is not None:
        return
    recorded_ids = {row['employee_id'] for row in rows}
    eligible = [row for row in people if row['status'] == 'Active' or row['id'] in recorded_ids]
    if not eligible:
        st.info('Add an active employee to record attendance.')
        return
    employee = choose('Employee to mark', eligible, employee_label, placeholder='Choose an employee')
    if employee is None:
        return
    current = next((row['status'] for row in rows if row['employee_id'] == employee), 'Present')
    with st.form(f'attendance_entry_{employee}_{day.isoformat()}'):
        status = st.selectbox('Attendance status', ATTENDANCE_STATUSES, index=ATTENDANCE_STATUSES.index(current))
        if st.form_submit_button('Save attendance', type='primary'):
            save(lambda: store.execute('''
                INSERT INTO attendance (employee_id, day, status) VALUES (?, ?, ?)
                ON CONFLICT(employee_id, day) DO UPDATE SET status = excluded.status
            ''', (employee, day, status)), 'Attendance saved.')


def leave_label(row):
    return f"{row['name']} · {row['category']} · {row['start_on']} to {row['end_on']} · #{row['id']}"


def leave(store, people, today, employee_scope):
    requests = store.all('''
        SELECT l.*, e.name FROM leave_requests l JOIN employees e ON e.id = l.employee_id
        WHERE ? IS NULL OR l.employee_id = ?
        ORDER BY CASE l.status WHEN 'Pending' THEN 0 ELSE 1 END, l.start_on DESC, l.id DESC
    ''', (employee_scope, employee_scope))
    pending = [row for row in requests if row['status'] == 'Pending']
    if employee_scope is None:
        if pending:
            request, approve, reject = st.columns([3, 1, 1], vertical_alignment='bottom')
            with request:
                selected = choose('Pending leave request', pending, leave_label, key='pending_leave_request',
                                  placeholder='Choose a request')
            approve_clicked = approve.button('Approve leave', key='approve_leave', type='primary',
                                             icon=':material/check_circle:', disabled=selected is None)
            reject_clicked = reject.button('Reject leave', key='reject_leave', icon=':material/cancel:',
                                           disabled=selected is None)
            if approve_clicked or reject_clicked:
                decision = 'Approved' if approve_clicked else 'Rejected'
                save(lambda: store.review_leave(selected, decision), f'Leave request {decision.lower()}.')
        elif requests:
            st.caption('All leave requests have been reviewed.')
    table(requests, {'name': 'Employee', 'category': 'Type', 'start_on': 'From', 'end_on': 'Through',
                     'reason': 'Reason', 'status': 'Status'}, 'No leave requests yet.')
    active = active_employees(people)
    if active:
        with st.expander('Request leave', expanded=not requests, icon=':material/event_available:'):
            with st.form('request_leave', clear_on_submit=True):
                employee = employee_scope
                if employee_scope is None:
                    employee = choose('Employee requesting leave', active, employee_label)
                left, right = st.columns(2)
                start = left.date_input('First day', today)
                end = right.date_input('Last day', today)
                category = st.selectbox('Leave type', LEAVE_TYPES)
                reason = st.text_input('Reason', max_chars=250)
                if st.form_submit_button('Submit leave request', type='primary'):
                    if end < start:
                        st.error('The last day must be on or after the first day.')
                    else:
                        save(lambda: store.request_leave(employee, start, end, category, reason.strip()),
                             'Leave request submitted.')
    if pending:
        with st.expander('Edit a pending request', icon=':material/edit:'):
            selected = choose('Request to edit', pending, leave_label, key='edit_leave_select', placeholder='Choose a request')
            if selected is not None:
                row = next(item for item in pending if item['id'] == selected)
                with st.form(f'edit_leave_{selected}'):
                    left, right = st.columns(2)
                    start = left.date_input('First day', date.fromisoformat(row['start_on']))
                    end = right.date_input('Last day', date.fromisoformat(row['end_on']))
                    category = st.selectbox('Leave type', LEAVE_TYPES, index=LEAVE_TYPES.index(row['category']))
                    reason = st.text_input('Reason', row['reason'], max_chars=250)
                    if st.form_submit_button('Save request changes', type='primary'):
                        save(lambda: store.update_leave(selected, employee_scope, start, end, category, reason.strip()),
                             'Leave request updated.')
    reviewed = [row for row in requests if row['status'] != 'Pending']
    if employee_scope is None and reviewed:
        with st.expander('Correct a reviewed decision', icon=':material/history:'):
            selected = choose('Reviewed request', reviewed, lambda row: f"{leave_label(row)} · {row['status']}",
                              key='reopen_leave_select', placeholder='Choose a reviewed request')
            if st.button('Return to pending', key='reopen_leave', disabled=selected is None):
                save(lambda: store.reopen_leave(selected), 'Leave request returned to pending.')


def department_directory(store):
    records = store.all('''
        SELECT d.id, COALESCE(NULLIF(d.display_name, ''), d.name) AS label, COUNT(e.id) AS employees,
               COUNT(CASE WHEN e.status = 'Active' THEN 1 END) AS active
        FROM departments d LEFT JOIN employees e ON e.department_id = d.id
        GROUP BY d.id ORDER BY label COLLATE NOCASE
    ''')
    table(records, {'label': 'Department', 'employees': 'Employees', 'active': 'Active'}, 'No departments yet.')
    with st.form('new_department', clear_on_submit=True):
        name = st.text_input('Department name', max_chars=80)
        if st.form_submit_button('Add department', type='primary'):
            save(lambda: store.save_department(cleaned(name, 'Department name')), 'Department added.')
    if records:
        selected = choose('Department to edit', records, lambda row: row['label'], key='edit_department_select',
                          placeholder='Choose a department')
        if selected is not None:
            with st.form(f'edit_department_{selected}'):
                row = next(item for item in records if item['id'] == selected)
                name = st.text_input('Department display name', row['label'], max_chars=80)
                if st.form_submit_button('Save department', type='primary'):
                    save(lambda: store.save_department(cleaned(name, 'Department display name'), selected), 'Department updated.')


def show_payroll(store, today, person):
    manager_access = manages_hr(person)
    subtitle = 'HRMS · Company salary register and payslips' if manager_access else 'HRMS · View and download your payslips'
    heading('Payroll', subtitle)
    payroll.show(store, today, None if manager_access else person['id'])


def show(store, today, person):
    manager_access = manages_hr(person)
    employee_scope = None if manager_access else person['id']
    subtitle = ('Manager access · Employee records, attendance, leave approvals and company payroll' if manager_access
                else 'Employee access · Employee directory, your attendance, leave and payslips')
    heading('Human Resource Management', subtitle)
    people = store.employees()
    departments = store.departments()
    recorded = store.one('''
        SELECT COUNT(*) AS total, COUNT(CASE WHEN status IN ('Present', 'Remote') THEN 1 END) AS present
        FROM attendance WHERE day = ? AND (? IS NULL OR employee_id = ?)
    ''', (today, employee_scope, employee_scope))
    on_leave = store.one('''
        SELECT COUNT(DISTINCT employee_id) AS total FROM leave_requests
        WHERE status = 'Approved' AND ? BETWEEN start_on AND end_on AND (? IS NULL OR employee_id = ?)
    ''', (today, employee_scope, employee_scope))['total']
    if not manager_access:
        st.caption('Attendance and leave totals are for your own records.')
    cards([
        ('Active employees', sum(row['status'] == 'Active' for row in people), f'{len(departments)} departments', 'HR'),
        ('Present today', recorded['present'], f"{recorded['total']} attendance records", '✓'),
        ('On approved leave', on_leave, today.strftime('%d %b %Y'), '↗'),
        ('Attendance today', percent(rate(recorded['present'], recorded['total'])), 'Present and remote', '%'),
    ])
    names = ['Employees', 'Attendance', 'Leave', 'Payroll']
    if manager_access:
        names.insert(3, 'Departments')
    tabs = dict(zip(names, st.tabs(names)))
    with tabs['Employees']:
        directory(store, people, departments, manager_access)
    with tabs['Attendance']:
        attendance(store, people, today, employee_scope)
    with tabs['Leave']:
        leave(store, people, today, employee_scope)
    if manager_access:
        with tabs['Departments']:
            department_directory(store)
    with tabs['Payroll']:
        payroll.show(store, today, employee_scope)
