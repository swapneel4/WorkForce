from datetime import date

import streamlit as st

from workforce.database import employee_data
from workforce.database.hr_records import EMPLOYMENT_TYPES
from workforce.domain import JOB_LEVELS
from workforce.ui.components import choose, cleaned, email_address, employee_label, save, table


def employee_form(store, actor, departments, employees, employee=None):
    row = employee or {}
    form = f"edit_employee_{row['id']}" if employee else 'new_employee'
    managers = [person for person in employees if person['id'] != row.get('id')
                and (person['status'] == 'Active' or person['id'] == row.get('manager_id'))]
    with st.form(form, clear_on_submit=employee is None):
        left, right = st.columns(2)
        name = left.text_input('Full name', row.get('name', ''), max_chars=100)
        email = right.text_input('Work email', row.get('email', ''), max_chars=150)
        left, right = st.columns(2)
        with left:
            department = choose('Department', departments, lambda item: item['label'], selected=row.get('department_id'))
        title = right.text_input('Job title', row.get('title', ''), max_chars=100)
        left, right = st.columns(2)
        job_function = left.text_input('Job function', row.get('job_function', ''), max_chars=100,
                                       placeholder='Defaults to the department name')
        joined = right.date_input('Joining date', date.fromisoformat(row['joined_on']) if row else date.today())
        left, right = st.columns(2)
        level = left.selectbox('Job level', JOB_LEVELS, index=JOB_LEVELS.index(row.get('job_level', 'Employee')))
        employment_type = right.selectbox('Employment type', EMPLOYMENT_TYPES,
                                          index=EMPLOYMENT_TYPES.index(row.get('employment_type', 'Full-time')))
        left, right = st.columns(2)
        with left:
            manager = choose('Reporting manager', managers, employee_label, selected=row.get('manager_id'), optional=True)
        status = right.selectbox('Employment status', ['Active', 'Inactive'], index=int(row.get('status') == 'Inactive'))
        submitted = st.form_submit_button('Save employee' if employee else 'Add employee', type='primary')

    if submitted:
        def persist():
            function = job_function.strip() or next(item['label'] for item in departments if item['id'] == department)
            values = (cleaned(name, 'Full name'), email_address(email, required=True), department,
                      cleaned(title, 'Job title'), function, joined, status, level)
            employee_data.save_profile(store, actor['id'], row.get('id'), values, manager, employment_type)

        save(persist, f"Employee profile saved · {name.strip()}.", 'An employee with that email already exists.')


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
    selected = choose('Department to edit', records, lambda row: row['label'], key='edit_department_select',
                      placeholder='Choose a department')
    if selected is not None:
        row = next(item for item in records if item['id'] == selected)
        with st.form(f'edit_department_{selected}'):
            name = st.text_input('Department display name', row['label'], max_chars=80)
            if st.form_submit_button('Save department', type='primary'):
                save(lambda: store.save_department(cleaned(name, 'Department display name'), selected), 'Department updated.')
