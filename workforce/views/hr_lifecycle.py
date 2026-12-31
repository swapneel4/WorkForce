from datetime import date, timedelta

import streamlit as st

from workforce.database import hr_records as hr
from workforce.domain import TASK_STATUSES, manages_hr, workspace_for
from workforce.ui.components import choose, cleaned, employee_label, heading, save, table
from workforce.views import onboarding, projects


def start_form(store, today, actor, people):
    with st.expander('Create employee checklist', icon=':material/playlist_add:'):
        with st.form('hr_start_checklist', clear_on_submit=True):
            employee_id = choose('Employee for checklist', people, employee_label, placeholder='Choose an employee')
            kind = 'Offboarding'
            due_on = st.date_input('Checklist deadline', today + timedelta(days=7))
            notes = st.text_area('Checklist notes', max_chars=400)
            if st.form_submit_button('Create offboarding checklist', type='primary', disabled=not people):
                if employee_id is None:
                    st.error('Choose an employee for this checklist.')
                else:
                    employee = next(row for row in people if row['id'] == employee_id)
                    save(lambda: hr.start_checklist(store, actor['id'], employee_id, kind, due_on, notes.strip()),
                         f"{kind} checklist created · {employee['name']}.")


def task_form(store, actor, case, people, task=None):
    task = task or {}
    leader = manages_hr(actor)
    with st.form(f"hr_lifecycle_task_{case['id']}_{task.get('id', 'new')}"):
        if leader:
            title = st.text_input('Task title', task.get('title', ''), max_chars=130)
            owners = [row for row in people if row['status'] == 'Active' or row['id'] == task.get('owner_id')]
            owner = choose('Task owner', owners, employee_label, selected=task.get('owner_id', actor['id']))
            due_on = st.date_input('Task deadline', date.fromisoformat(task.get('due_on', case['due_on'])))
        else:
            title, owner, due_on = task['title'], task['owner_id'], date.fromisoformat(task['due_on'])
        status = st.selectbox('Task status', TASK_STATUSES, index=TASK_STATUSES.index(task.get('status', 'To do')))
        if st.form_submit_button('Save task' if task else 'Add task', type='primary'):
            save(lambda: hr.save_lifecycle_task(store, actor['id'], case['id'], task.get('id'),
                                              cleaned(title, 'Task title'), owner, due_on, status),
                 f"{case['kind']} task saved · {title.strip()} · {status}.")


def checklist(store, today, actor, case, people):
    leader = manages_hr(actor)
    st.subheader(f"{case['kind']} · {case['name']}", anchor=False)
    st.progress(case['done'] / max(case['tasks'], 1), text=f"{case['done']} of {case['tasks']} tasks complete")
    if case['notes'] and (leader or actor['id'] == case['employee_id']):
        st.text(case['notes'])
    tasks = hr.lifecycle_tasks(store, actor, case)
    table(tasks, {'title': 'Task', 'owner': 'Owner', 'due_on': 'Due', 'status': 'Status'}, 'No tasks to display.')
    if case['completed_on']:
        st.success(f"Completed · {case['completed_on']}")
        return
    editable = tasks if leader else [task for task in tasks if task['owner_id'] == actor['id']]
    selected = choose('Task to update', editable, lambda row: f"{row['title']} · {row['status']}",
                      key=f"hr_lifecycle_select_{case['id']}", placeholder='Choose a task')
    if selected is not None:
        task_form(store, actor, case, people, next(row for row in editable if row['id'] == selected))
    if not leader:
        return
    with st.expander('Add a checklist task', icon=':material/add_task:'):
        task_form(store, actor, case, people)
    with st.expander('Edit checklist details', icon=':material/edit:'):
        with st.form(f"hr_lifecycle_details_{case['id']}"):
            due_on = st.date_input('Checklist deadline', date.fromisoformat(case['due_on']))
            notes = st.text_area('Checklist notes', case['notes'], max_chars=400)
            if st.form_submit_button('Save checklist details'):
                save(lambda: hr.update_checklist(store, actor['id'], case['id'], due_on, notes.strip()),
                     f"{case['kind']} checklist updated · {case['name']}.")
    if case['done'] == case['tasks']:
        can_deactivate = case['kind'] == 'Offboarding' and case['employee_id'] != actor['id']
        deactivate = can_deactivate and st.checkbox('Also deactivate this employee’s sign-in account', key=f"hr_deactivate_{case['id']}")
        action = 'Complete checklist and deactivate employee' if deactivate else 'Complete checklist'
        if st.button(action, key=f"hr_finish_checklist_{case['id']}", type='primary'):
            detail = ' and employee deactivated' if deactivate else ''
            save(lambda: hr.finish_checklist(store, actor['id'], case['id'], today, deactivate),
                 f"{case['kind']} completed{detail} · {case['name']}.")


def show(store, today, actor):
    heading('Onboarding & Offboarding', 'Employee checklists, deadlines and HR project work.')
    primary = st.session_state.get('hr_lifecycle_tab', 'Onboarding workflows')
    onboarding_tab, cases_tab, projects_tab = st.tabs(['Onboarding workflows', 'Employee checklists', 'HR Projects'],
                                                        default=primary)
    with onboarding_tab:
        onboarding.show(store, today, actor)
    with cases_tab:
        leader = manages_hr(actor)
        people = store.employees() if leader else []
        if leader:
            start_form(store, today, actor, [row for row in people if row['status'] == 'Active'])
        cases = hr.lifecycle_cases(store, actor)
        filter_column, status_column = st.columns(2, vertical_alignment='bottom')
        kind = filter_column.selectbox('Checklist type filter', list(hr.CHECKLISTS), index=None, placeholder='All checklists')
        state = status_column.selectbox('Checklist status', ['Open', 'Completed'], index=None, placeholder='All statuses')
        visible = [{**row, 'state': 'Completed' if row['completed_on'] else 'Open'} for row in cases
                   if kind is None or row['kind'] == kind]
        visible = [row for row in visible if state is None or row['state'] == state]
        table(visible, {'name': 'Employee', 'kind': 'Checklist', 'due_on': 'Deadline', 'done': 'Tasks done',
                        'tasks': 'Total tasks', 'state': 'Status'}, 'No checklists match your filters.')
        selected = choose('Open checklist', visible, lambda row: f"{row['name']} · {row['kind']} · {row['state']}",
                          key='hr_lifecycle_case', placeholder='Choose a checklist')
        if selected is not None:
            owners = [row for row in people if workspace_for(row['department']) == 'HRMS']
            checklist(store, today, actor, next(row for row in visible if row['id'] == selected), owners)
    with projects_tab:
        projects.show(store, today, actor, embedded=True)
