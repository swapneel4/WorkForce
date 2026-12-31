from datetime import date

import streamlit as st

from workforce.database import accounts, employee_data as records
from workforce.database.hr_records import leave_balances, lifecycle_cases
from workforce.domain import JOB_LEVELS, manages_hr
from workforce.ui.components import choose, heading, rupees, save, table
from workforce.views.hr_people_forms import department_directory, employee_form
from workforce.views.payroll_prepare import salary_profile


def matches(row, terms):
    joined = date.fromisoformat(row['joined_on'])
    values = [row[field] for field in ('code', 'name', 'email', 'department', 'job_function', 'title',
                                      'job_level', 'status', 'joined_on', 'employment_type')]
    values.append(row['manager'] or '')
    values.append(f'{joined:%d %b %Y}')
    if row['account_status'] is not None:
        values.append(row['account_status'])
    if row['period'] is not None:
        values.append(row['period'])
        values.extend(rupees(row[field]) for field in ('basic', 'gross', 'net'))
    searchable = ' '.join(values).casefold().replace(',', '')
    return all(term in searchable for term in terms)


def profile_overview(employee):
    details, account = st.columns(2)
    details.markdown('**Employment details**')
    details.text(f"Employee ID · {employee['code']}")
    details.text(f"Department · {employee['department']}")
    details.text(f"Job function · {employee['job_function']}")
    details.text(f"Job title · {employee['title']}")
    details.text(f"Job level · {employee['job_level']}")
    details.text(f"Joining date · {date.fromisoformat(employee['joined_on']):%d %b %Y}")
    details.text(f"Employment status · {employee['status']}")
    details.text(f"Employment type · {employee['employment_type']}")
    details.text(f"Reporting manager · {employee['manager'] or 'Unassigned'}")

    if employee['account_status'] is None:
        account.markdown('**Contact**')
        account.text(f"Work email · {employee['email']}")
        return

    account.markdown('**Sign-in account**')
    account.text(f"Username · {employee['email']}")
    account.text(f"Account status · {employee['account_status']}")


def profile_payroll(store, actor, employee):
    st.subheader('Salary history', anchor=False)
    money = {'basic': 'Basic salary', 'gross': 'Gross salary', 'deductions': 'Deductions', 'net': 'Net pay'}
    history = [
        {**row, **{field: rupees(row[field]) for field in money}, 'paid_on': row['paid_on'] or 'Unpaid'}
        for row in records.salary_history(store, actor, employee['id'])
    ]
    table(history, {'period': 'Pay month', **money, 'paid_on': 'Paid on'}, 'No payroll records for this employee.')


def profile_editor(store, actor, employee, departments, employees):
    employee_id = employee['id']
    st.button('Open payroll for this employee', key='profile_payroll', icon=':material/payments:',
              on_click=st.session_state.update,
              args=({'page': 'Payroll', 'payroll_focus': {'employee_id': employee_id}, 'payroll_open_section': 'editor'},))
    with st.expander('Edit employee profile', icon=':material/edit:'):
        row = records.employee_details(store, employee_id)
        if row:
            employee_form(store, actor, departments, employees, row)
    if employee['status'] != 'Active':
        return
    with st.expander('Set or reset sign-in password', icon=':material/lock_reset:'):
        with st.form(f'profile_password_{employee_id}', clear_on_submit=True):
            password = st.text_input('New password', type='password', max_chars=128, help='Use at least 12 characters.')
            confirmation = st.text_input('Confirm new password', type='password', max_chars=128)
            if st.form_submit_button('Save password', type='primary'):
                if password != confirmation:
                    st.error('The passwords do not match.')
                else:
                    save(lambda: accounts.set_employee_password(store, actor['id'], employee_id, password),
                         f"Employee sign-in password updated · {employee['code']}.")


def show(store, today, actor):
    heading('People', 'Employee directory, reporting relationships and employment history.')
    leader = manages_hr(actor)
    focus = st.session_state.get('people_focus', {}) if leader else {}
    department_records = store.departments() if leader else []
    employees = store.employees() if leader else []
    if leader:
        with st.expander('Manage departments', expanded=not department_records, icon=':material/domain:'):
            department_directory(store)
        if department_records:
            with st.expander('Add an employee', icon=':material/person_add:'):
                employee_form(store, actor, department_records, employees)
    people = [{**row, 'code': f"WF-{row['id']:04d}"} for row in records.directory(store, actor)]
    departments = sorted({row['department'] for row in people})
    search, department_filter, level_filter, status_filter = st.columns([2, 1, 1, 1], vertical_alignment='bottom')
    query = search.text_input('Search employee data', placeholder='Name, ID, function, joining date or salary', max_chars=150)
    department = department_filter.selectbox('Department', departments, index=None, placeholder='All departments')
    level = level_filter.selectbox('Job level', JOB_LEVELS, index=None, placeholder='All job levels')
    status = status_filter.selectbox('Status', ('Active', 'Inactive'), index=None, placeholder='All statuses')

    terms = query.casefold().replace(',', '').split()
    visible = [row for row in people if (department is None or department == row['department'])
               and (level is None or level == row['job_level']) and (status is None or status == row['status'])
               and matches(row, terms)]
    st.caption(f'{len(visible)} of {len(people)} employees')
    table([
        {**row, 'latest_gross': rupees(row['gross']) if row['gross'] is not None else None} for row in visible
    ], {'code': 'Employee ID', 'name': 'Name', 'department': 'Department', 'job_function': 'Job function',
        'title': 'Job title', 'job_level': 'Level', 'joined_on': 'Joined', 'status': 'Status',
        'latest_gross': 'Latest gross pay'}, 'No employees match your search.')
    if visible:
        selected = choose('Open employee profile', visible, lambda row: f"{row['name']} · {row['code']}",
                          key='employee_data_profile', selected=focus.get('employee_id', actor['id']))
        employee = next((row for row in visible if row['id'] == selected), None)
        if employee is None:
            return
        st.subheader(employee['name'], anchor=False)
        if employee['account_status'] is None:
            profile_overview(employee)
            return
        overview, time, pay, history = st.tabs(['Overview', 'Time and leave', 'Compensation', 'History'],
                                              default='Compensation' if focus else 'Overview')
        with overview:
            profile_overview(employee)
            cases = [row for row in lifecycle_cases(store, actor) if row['employee_id'] == selected]
            if cases:
                st.subheader('Checklists', anchor=False)
                table(cases, {'kind': 'Checklist', 'due_on': 'Due', 'done': 'Tasks done', 'tasks': 'Total tasks',
                              'completed_on': 'Completed'})
            if leader:
                profile_editor(store, actor, employee, department_records, employees)
        with time:
            with store.connect() as connection:
                balances = list(leave_balances(connection, selected, today.year).values())
            table(balances, {'category': 'Leave type', 'allowance': 'Annual allowance', 'approved': 'Used',
                             'pending': 'Pending', 'available': 'Available'})
            attendance = store.all('SELECT day, status FROM attendance WHERE employee_id = ? ORDER BY day DESC LIMIT 14',
                                   (selected,))
            table(attendance, {'day': 'Date', 'status': 'Attendance'}, 'No attendance records.')
        with pay:
            salary_profile(store, actor, employee, today, initial_month=focus.get('month') if selected == focus.get('employee_id') else None)
            profile_payroll(store, actor, employee)
        with history:
            table(records.employment_history(store, actor, selected),
                  {'field': 'Field', 'previous_value': 'Previous', 'new_value': 'New', 'actor': 'Saved by',
                   'saved_at': 'Saved at'}, 'Employment changes will appear here.')
