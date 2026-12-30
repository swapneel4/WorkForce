from datetime import date

import streamlit as st

from workforce.database import accounts, employee_data as records
from workforce.domain import JOB_LEVELS, manages_hr
from workforce.ui.components import choose, heading, rupees, save, table
from workforce.views.hrms import employee_form


def matches(row, terms):
    joined = date.fromisoformat(row['joined_on'])
    values = [row[field] for field in ('code', 'name', 'email', 'department', 'job_function', 'title',
                                      'job_level', 'status', 'joined_on')]
    values.append(f'{joined:%d %b %Y}')
    if row['account_status'] is not None:
        values.append(row['account_status'])
    if row['period'] is not None:
        values.append(row['period'])
        values.extend(rupees(row[field]) for field in ('basic', 'gross', 'net'))
    searchable = ' '.join(values).casefold().replace(',', '')
    return all(term in searchable for term in terms)


def show_profile(store, actor, employee):
    st.subheader(employee['name'], anchor=False)
    details, account = st.columns(2)
    details.markdown('**Employment details**')
    details.text(f"Employee ID · {employee['code']}")
    details.text(f"Department · {employee['department']}")
    details.text(f"Job function · {employee['job_function']}")
    details.text(f"Job title · {employee['title']}")
    details.text(f"Job level · {employee['job_level']}")
    details.text(f"Joining date · {date.fromisoformat(employee['joined_on']):%d %b %Y}")
    details.text(f"Employment status · {employee['status']}")

    if employee['account_status'] is None:
        account.markdown('**Contact**')
        account.text(f"Work email · {employee['email']}")
        return

    account.markdown('**Sign-in account**')
    account.text(f"Username · {employee['email']}")
    account.text(f"Account status · {employee['account_status']}")
    st.subheader('Salary history', anchor=False)
    money = {'basic': 'Basic salary', 'gross': 'Gross salary', 'deductions': 'Deductions', 'net': 'Net pay'}
    history = [
        {**row, **{field: rupees(row[field]) for field in money}, 'paid_on': row['paid_on'] or 'Unpaid'}
        for row in records.salary_history(store, actor, employee['id'])
    ]
    table(history, {'period': 'Pay month', **money, 'paid_on': 'Paid on'}, 'No payroll records for this employee.')


def profile_editor(store, actor, employee):
    employee_id = employee['id']
    st.button('Open payroll for this employee', key='profile_payroll', icon=':material/payments:',
              on_click=st.session_state.update,
              args=({'page': 'Payroll', 'prepare_payroll_employee': employee_id},))
    with st.expander('Edit employee profile', icon=':material/edit:'):
        row = store.one('SELECT * FROM employees WHERE id = ?', (employee_id,))
        if row:
            employee_form(store, store.departments(), row)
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


def show(store, actor):
    heading('Employee Data', 'Search employee records and open a profile.')
    people = [{**row, 'code': f"WF-{row['id']:04d}"} for row in records.directory(store, actor)]
    departments = sorted({row['department'] for row in people})
    search, department_filter, level_filter = st.columns([2, 1, 1])
    query = search.text_input('Search employee data', placeholder='Name, ID, function, joining date or salary', max_chars=150)
    department = department_filter.selectbox('Department', departments, index=None, placeholder='All departments')
    level = level_filter.selectbox('Job level', JOB_LEVELS, index=None, placeholder='All job levels')

    terms = query.casefold().replace(',', '').split()
    visible = [row for row in people if (department is None or department == row['department'])
               and (level is None or level == row['job_level']) and matches(row, terms)]
    st.caption(f'{len(visible)} of {len(people)} employees')
    table([
        {**row, 'latest_gross': rupees(row['gross']) if row['gross'] is not None else None} for row in visible
    ], {'code': 'Employee ID', 'name': 'Name', 'department': 'Department', 'job_function': 'Job function',
        'title': 'Job title', 'job_level': 'Level', 'joined_on': 'Joined', 'status': 'Status',
        'latest_gross': 'Latest gross pay'}, 'No employees match your search.')
    if visible:
        selected = choose('Open employee profile', visible, lambda row: f"{row['name']} · {row['code']}",
                          key='employee_data_profile', selected=actor['id'])
        employee = next(row for row in visible if row['id'] == selected)
        show_profile(store, actor, employee)
        if manages_hr(actor):
            profile_editor(store, actor, employee)
