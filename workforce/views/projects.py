from datetime import date, timedelta

import streamlit as st

from workforce.database import projects as project_data
from workforce.database.department_crm import records_for
from workforce.domain import TASK_STATUSES, is_executive, manages_hr, workspace_for
from workforce.services.crm_functions import is_sales
from workforce.services.reporting import crm_leads, percent, projects_with_progress, rate
from workforce.ui.components import active_employees, cards, choose, cleaned, employee_label, heading, save, table


def project_label(row):
    return f"{row['name']} · #{row['id']}"


def project_form(store, person, employees, customers, today, project=None):
    row = project or {}
    owners = active_employees(employees, row.get('owner_id'))
    if not owners:
        st.info('Add an active employee in HRMS before creating a project.')
        return
    with st.form(f"edit_project_{row['id']}" if project else 'new_project', clear_on_submit=project is None):
        name = st.text_input('Project name', row.get('name', ''), max_chars=120)
        left, right = st.columns(2)
        with left:
            owner = choose('Project owner', owners, employee_label, selected=row.get('owner_id', person['id']))
        customer = None
        if customers is not None:
            with right:
                customer = choose('Client', customers, lambda item: item['company'], selected=row.get('customer_id'), optional=True)
        left, right = st.columns(2)
        start = left.date_input('Start date', date.fromisoformat(row['start_on']) if row else today)
        due = right.date_input('Project deadline', date.fromisoformat(row['due_on']) if row else today + timedelta(days=14))
        description = st.text_area('Description', row.get('description', ''), max_chars=1000)
        submitted = st.form_submit_button('Save project' if project else 'Create project', type='primary')
    if submitted:
        def persist():
            values = (cleaned(name, 'Project name'), customer, owner, start, due, description.strip())
            project_data.save_project(store, person, row.get('id'), values)

        save(persist, 'Project saved.')


def task_form(store, person, employees, project, today, task=None):
    row = task or {}
    assignees = active_employees(employees, row.get('assignee_id'))
    if not assignees:
        st.info('Add an active employee in HRMS before assigning tasks.')
        return
    crm = workspace_for(person['department']) == 'CRM'
    details = None
    with st.form(f"edit_task_{row['id']}" if task else 'new_task', clear_on_submit=task is None):
        title = st.text_input('Task name', row.get('title', ''), max_chars=120)
        left, right = st.columns(2)
        with left:
            assignee = choose('Assignee', assignees, employee_label, selected=row.get('assignee_id'))
        initial_due = date.fromisoformat(row['due_on'] if row else project['due_on'])
        due = right.date_input('Task deadline', initial_due)
        status = st.selectbox('Task status', TASK_STATUSES, index=TASK_STATUSES.index(row.get('status', 'To do')))
        if crm:
            sales = is_sales(person['department'])
            options = crm_leads(store, person['department_id'], None) if sales else records_for(store, person)
            kind = 'lead' if sales else 'record'
            related_id = choose('Related CRM record', options, lambda item: item['company'] if sales else item['title'],
                                selected=row.get(f'{kind}_id'), optional=True)
            milestone = st.checkbox('Mark as a project milestone', value=bool(row.get('milestone', 0)))
            details = (milestone, kind, related_id)
        submitted = st.form_submit_button('Save task' if task else 'Add task', type='primary')
    if submitted:
        def persist():
            values = (cleaned(title, 'Task name'), assignee, due, status)
            project_data.save_task(store, person, project['id'], row.get('id'), values, today, crm_details=details)

        save(persist, 'Task saved.')


def project_tasks(store, person, projects, employees, today):
    if not projects:
        st.info('Create a project in the Project portfolio tab to assign tasks.')
        return
    crm = workspace_for(person['department']) == 'CRM'
    focus = st.session_state.get('crm_focus', {}) if crm else {}
    focused_project = focus.get('project_id') if focus.get('kind') == 'task' else None
    selected = choose('Project workspace', projects, project_label, key='task_project_select', selected=focused_project)
    project = next(row for row in projects if row['id'] == selected)
    st.subheader(project['name'], anchor=False)
    st.caption(f"{project['status']} · Owner: {project['owner']} · Deadline: {project['due_on']}")
    if project['description']:
        st.text(project['description'])
    st.progress(float(project['progress']) / 100, text=f"{project['done_tasks']} of {project['total_tasks']} tasks complete")
    tasks = project_data.crm_tasks(store, person, selected) if crm else store.all('''
        SELECT t.*, e.name AS assignee FROM tasks t JOIN employees e ON e.id = t.assignee_id
        WHERE t.project_id = ? ORDER BY t.status = 'Done', t.due_on, t.id
    ''', (selected,))
    for task in tasks:
        task['deadline'] = 'Overdue' if task['status'] != 'Done' and task['due_on'] < today.isoformat() else ''
        if crm:
            task['kind'] = 'Milestone' if task['milestone'] else 'Task'
    columns = {'title': 'Task', 'assignee': 'Assignee', 'due_on': 'Due', 'status': 'Status',
               'deadline': 'Deadline flag', 'completed_on': 'Completed'}
    if crm:
        columns.update({'kind': 'Type', 'related': 'CRM record'})
    table(tasks, columns, 'This project has no tasks yet.')
    with st.expander('Assign a task', expanded=not tasks, icon=':material/add_task:'):
        task_form(store, person, employees, project, today)
    if tasks:
        with st.expander('Update task', expanded=focused_project == selected, icon=':material/edit:'):
            task_id = choose('Task to update', tasks, lambda row: f"{row['title']} · #{row['id']}", key='edit_task_select',
                             selected=focus.get('id') if focus.get('kind') == 'task' else None)
            task = next(row for row in tasks if row['id'] == task_id)
            if crm and task['related']:
                open_linked_record(task)
            task_form(store, person, employees, project, today, task)


def open_linked_record(task):
    kind, item_id = ('lead', task['lead_id']) if task['lead_id'] else ('record', task['record_id'])
    st.button('Open linked CRM record', on_click=st.session_state.update,
              args=({'page': 'Department Records', 'crm_focus': {'kind': kind, 'id': item_id}},))


def personal_tasks(store, today, person, *, embedded=False):
    crm = workspace_for(person['department']) == 'CRM'
    if not embedded:
        heading('Projects & Tasks' if crm else 'Projects', f"{person['department_label']} · Your assigned tasks")
    rows = project_data.crm_tasks(store, person) if crm else project_data.personal_tasks(store, person)
    open_tasks = [row for row in rows if row['status'] != 'Done']
    cards([
        ('Open tasks', len(open_tasks), 'Assigned to you', '▤'),
        ('Overdue tasks', sum(row['due_on'] < today.isoformat() for row in open_tasks), 'Past their due date', '!'),
        ('Completed tasks', len(rows) - len(open_tasks), 'In your department', '✓'),
    ])
    st.subheader('My project tasks', anchor=False)
    columns = {'project': 'Project', 'title': 'Task', 'due_on': 'Due', 'status': 'Status'}
    if crm:
        columns['related'] = 'CRM record'
    table(rows, columns, 'No assigned tasks.')
    if rows:
        focus = st.session_state.get('crm_focus', {}) if crm else {}
        selected = choose('Task to update', rows, lambda row: f"{row['project']} · {row['title']}",
                          key='my_project_task', selected=focus.get('id') if focus.get('kind') == 'task' else None)
        row = next(item for item in rows if item['id'] == selected)
        if crm and row['related']:
            open_linked_record(row)
        with st.form(f'personal_task_{selected}'):
            status = st.selectbox('Task status', TASK_STATUSES, index=TASK_STATUSES.index(row['status']))
            if st.form_submit_button('Save task status', type='primary'):
                save(lambda: project_data.update_assigned_task(store, person, selected, status, today), 'Task status saved.')


def portfolio_table(projects, include_client=True):
    status = st.selectbox('Filter by project status', ['All projects', 'Planned', 'Active', 'Overdue', 'Complete'])
    visible = [{**row, 'completion': percent(row['progress'])} for row in projects if status in ('All projects', row['status'])]
    columns = {'name': 'Project'}
    if include_client:
        columns['company'] = 'Client'
    columns.update({'owner': 'Owner', 'due_on': 'Deadline', 'status': 'Status', 'completion': 'Progress'})
    table(visible, columns, 'No projects match this filter.')


def show(store, today, person, *, embedded=False):
    is_hr = workspace_for(person['department']) == 'HRMS'
    can_manage = manages_hr(person) if is_hr else is_executive(person)
    if not can_manage:
        personal_tasks(store, today, person, embedded=embedded)
        return
    if not embedded:
        heading('Projects' if is_hr else 'Projects & Tasks',
                f"{person['department_label']} · Department portfolio, task assignments and deadlines")
    department = person['department_id']
    projects = projects_with_progress(store, today, department)
    employees = [row for row in store.employees() if row['department_id'] == department]
    customers = None if is_hr else project_data.department_clients(store, person)
    overdue_tasks = store.one('''
        SELECT COUNT(*) AS total FROM tasks t JOIN projects p ON p.id = t.project_id
        WHERE t.status <> 'Done' AND t.due_on < ? AND p.department_id = ?
    ''', (today, department))['total']
    completion = rate(sum(row['done_tasks'] for row in projects), sum(row['total_tasks'] for row in projects))
    cards([
        ('Active projects', sum(row['status'] in ('Active', 'Overdue') for row in projects), f'{len(projects)} total projects', '▤'),
        ('Project deadlines missed', sum(row['status'] == 'Overdue' for row in projects), 'Open projects past deadline', '!'),
        ('Task completion', percent(completion), 'Completed across all projects', '✓'),
        ('Overdue tasks', overdue_tasks, 'Open tasks past deadline', '↗'),
    ])
    focused = not is_hr and st.session_state.get('crm_focus', {}).get('kind') == 'task'
    overview, tasks = st.tabs(['Project portfolio', 'Tasks'], default='Tasks' if focused else 'Project portfolio')
    with overview:
        portfolio_table(projects, include_client=not is_hr)
        with st.expander('Create project', expanded=not projects, icon=':material/create_new_folder:'):
            project_form(store, person, employees, customers, today)
        if projects:
            with st.expander('Edit project', icon=':material/edit:'):
                selected = choose('Project record', projects, project_label, key='edit_project_select')
                project_form(store, person, employees, customers, today, next(row for row in projects if row['id'] == selected))
    with tasks:
        project_tasks(store, person, projects, employees, today)
