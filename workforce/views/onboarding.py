from datetime import date, timedelta

import streamlit as st

from workforce.database import hr_records, hr_workflows as data
from workforce.domain import manages_hr, workspace_for
from workforce.ui.components import choose, employee_label, save, table


def start_form(store, today, actor):
    people = [row for row in store.employees() if row['status'] == 'Active']
    hr_staff = [row for row in people if workspace_for(row['department']) == 'HRMS']
    with st.expander('Start onboarding', icon=':material/person_add:'):
        employee_id = choose('Employee to onboard', people, employee_label, key='onboard_employee',
                             placeholder='Choose an employee')
        if employee_id is None:
            return
        employee = next(row for row in people if row['id'] == employee_id)
        teammates = [row for row in people if row['department_id'] == employee['department_id']]
        managers = [row for row in teammates if row['job_level'] in data.PROJECT_ROLES and row['id'] != employee_id]
        profile = store.one('SELECT manager_id FROM hr_employee_profiles WHERE employee_id = ?', (employee_id,))
        default_manager = profile['manager_id'] if profile else None
        if default_manager not in {row['id'] for row in managers}:
            default_manager = managers[0]['id'] if managers else actor['id']
        training = [row for row in people if row in hr_staff or row in teammates]
        allocation = [row for row in people if row in managers or (manages_hr(row) and row['id'] != employee_id)]
        if not allocation:
            allocation = [actor]
        with st.form(f'onboard_start_{employee_id}'):
            due = st.date_input('Onboarding deadline', today + timedelta(days=14), min_value=today)
            host = choose('Onboarding session owner', hr_staff, employee_label, selected=actor['id'])
            trainer = choose('Training owner', training, employee_label, selected=actor['id'])
            allocator = choose('Project allocation owner', allocation, employee_label, selected=default_manager)
            notes = st.text_area('Notes for the employee', max_chars=400)
            if st.form_submit_button('Start workflow', type='primary'):
                def start():
                    case = data.start_onboarding(store, actor['id'], employee_id, due, host, trainer, allocator, notes.strip())
                    st.session_state['hr_onboarding_case'] = case

                save(start, f"Onboarding started for {employee['name']}.")


def stage_form(store, today, actor, case, stage, steps):
    step = stage['step']
    key = f"onboarding_action_{case['id']}_{step}"
    project = reporting = task_due = None
    event_day = today
    if step == 3:
        projects = store.all('''
            SELECT id, name, start_on, due_on FROM projects
            WHERE department_id = ? AND due_on >= ? ORDER BY start_on, id
        ''', (case['department_id'], today))
        project_id = choose('Department project', projects, lambda row: f"{row['name']} · due {row['due_on']}",
                            key=key + '_project', placeholder='Choose a project')
        if not projects:
            st.info('A department project with an open deadline is needed for allocation.')
        if project_id is None:
            return
        project = next(row for row in projects if row['id'] == project_id)
        report_to = [row for row in store.employees() if row['department_id'] == case['department_id']
                     and row['status'] == 'Active' and row['id'] != case['employee_id']]
        if not report_to:
            st.info('An active colleague in the employee’s department is needed as a reporting lead.')
            return
    labels = [('Session date', 'Session notes', 'Complete onboarding session'),
              ('Training completion date', 'Training completed', 'Complete training'),
              ('Project start date', 'Handover notes', 'Allocate project'),
              ('', 'Your onboarding feedback', 'Submit feedback')]
    date_label, details_label, action_label = labels[step - 1]
    with st.form(key):
        if step == 1:
            event_day = st.date_input(date_label, today, max_value=today)
        if step == 2:
            session_day = steps[0]['event_day']
            first = date.fromisoformat(session_day) if session_day else None
            event_day = st.date_input(date_label, today, min_value=first, max_value=today)
        if step == 3:
            first = max(today, date.fromisoformat(project['start_on']))
            last = date.fromisoformat(project['due_on'])
            event_day = st.date_input(date_label, first, min_value=first, max_value=last)
            task_due = st.date_input('First task deadline', last, min_value=first, max_value=last)
            reporting = choose('Reporting lead', report_to, employee_label, placeholder='Choose a reporting lead')
        details = st.text_area(details_label, max_chars=600)
        if st.form_submit_button(action_label, type='primary'):
            save(lambda: data.complete_onboarding_stage(
                store, actor['id'], case['id'], step, today, event_day, details,
                project_id=project['id'] if project else None, reporting_id=reporting, task_due=task_due,
            ), f"{data.ONBOARDING_STAGES[step - 1]} saved for {case['name']}.")


def workflow_card(store, today, actor, case):
    stages = data.onboarding_stages(store, actor, case)
    st.subheader(f"Onboarding · {case['name']}", anchor=False)
    st.progress(case['done'] / 4, text=f"{case['done']} of 4 stages complete")
    if case['notes'] and (manages_hr(actor) or case['employee_id'] == actor['id']):
        st.text(case['notes'])
    for row in stages:
        complete = row['completed_at'] and (row['step'] != 4 or row['reviewed_at'])
        row['name'] = data.ONBOARDING_STAGES[row['step'] - 1]
        row['status'] = 'Complete' if complete else 'Awaiting HR review' if row['completed_at'] else (
            'Current' if row['step'] == case['current_step'] else 'Upcoming')
    table(stages, {'step': 'Stage', 'name': 'Action', 'owner': 'Owner', 'status': 'Status',
                   'event_day': 'Date', 'finisher': 'Recorded by', 'reviewer': 'Reviewed by'})
    recorded = [row for row in stages if row['details']]
    if recorded:
        with st.expander('Recorded stage details'):
            table(recorded, {'name': 'Stage', 'details': 'Details', 'project': 'Project', 'reporting': 'Reporting lead'})
    if manages_hr(actor) or case['employee_id'] == actor['id']:
        checklist = hr_records.lifecycle_tasks(store, actor, case)
        if checklist:
            with st.expander('Previous checklist tasks'):
                table(checklist, {'title': 'Task', 'owner': 'Owner', 'due_on': 'Deadline', 'status': 'Status'})
    if case['completed_on']:
        st.success(f"Onboarding completed on {case['completed_on']}.")
        return
    current = next(row for row in stages if row['step'] == case['current_step'])
    if current['step'] == 4 and current['completed_at']:
        st.info('Next action · HR Management reviews employee feedback.')
        if current['details']:
            st.text(current['details'])
        if manages_hr(actor) and st.button('Review feedback and finish onboarding', type='primary',
                                           key=f"review_onboarding_{case['id']}"):
            save(lambda: data.review_onboarding_feedback(store, actor['id'], case['id'], today),
                 f"Onboarding completed for {case['name']}.")
    else:
        st.info(f"Next action · {current['name']} · {current['owner']}")
        if data.can_finish_stage(actor, case, current):
            stage_form(store, today, actor, case, current, stages)


def show(store, today, actor):
    if manages_hr(actor):
        start_form(store, today, actor)
    cases = data.onboarding_cases(store, actor)
    if not cases:
        st.info('No onboarding workflows to display.')
        return
    rows = [{**row, 'stage': data.ONBOARDING_STAGES[row['current_step'] - 1]
             if row['current_step'] else 'Completed'} for row in cases]
    table(rows, {'name': 'Employee', 'stage': 'Current stage', 'current_owner': 'Next action owner',
                 'done': 'Stages complete', 'due_on': 'Deadline'})
    selected = choose('Open onboarding case', cases, lambda row: f"{row['name']} · #{row['id']}",
                      key='hr_onboarding_case', placeholder='Choose an onboarding case')
    if selected is not None:
        workflow_card(store, today, actor, next(row for row in cases if row['id'] == selected))
