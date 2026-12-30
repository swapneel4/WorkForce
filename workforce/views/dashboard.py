from collections import Counter
from datetime import timedelta

import streamlit as st

from workforce.database import activity, projects
from workforce.database.department_crm import records_for
from workforce.domain import STAGES, crm_owner, manages_hr
from workforce.services.crm_functions import function_for, is_sales
from workforce.services.reporting import crm_followups, crm_leads, percent, projects_with_progress, recent_months
from workforce.ui.components import cards, rupees, table
from workforce.ui.insights import bars, counts_by, dashboard_heading, dashboard_link, trend
from workforce.views.crm import customers_for
from workforce.views.function_crm import records_table


_WORKFLOW_COLORS = ('#79a9ed', '#5b94df', '#3977cc', '#205cae', '#22519a', '#4596aa')
_SALES_COLORS = dict(zip(STAGES, (*_WORKFLOW_COLORS[:4], '#16847c', '#a66059')))


def assignee_filter(rows, key):
    owners = {row['owner_id']: row['owner'] for row in rows}
    return st.selectbox('Assigned to', sorted(owners, key=owners.get), format_func=owners.get,
                        index=None, placeholder='All assignees', key=key)


def sales_dashboard(store, today, person):
    owner_scope = crm_owner(person)
    scope = 'Department pipeline' if owner_scope is None else 'My pipeline'
    dashboard_heading(f"{person['department_label']} Dashboard", f"{person['name']} · {person['title']} · {scope}")
    department = person['department_id']
    leads = crm_leads(store, department, owner_scope)
    with st.container(border=True, key='dashboard-filters'):
        columns = st.columns([1, 1, 1.15] if owner_scope is None else [1, 1], vertical_alignment='bottom')
        with columns[0]:
            window = st.selectbox('Lead creation date', ['All dates', 'Last 30 days', 'Last 90 days'])
        assigned = None
        if owner_scope is None:
            with columns[1]:
                assigned = assignee_filter(leads, 'sales_dashboard_assignee')
        with columns[-1]:
            dashboard_link('Open Sales CRM', 'CRM', ':material/handshake:', 'dashboard_sales_link')

    start = today - timedelta(days=29 if window == 'Last 30 days' else 89)
    leads = [row for row in leads if (assigned is None or row['owner_id'] == assigned)
             and (window == 'All dates' or start.isoformat() <= row['created_on'] <= today.isoformat())]
    open_leads = [row for row in leads if row['closed_on'] is None]
    visible_ids = {row['id'] for row in leads}
    followups = [row for row in crm_followups(store, department, owner_scope)
                 if row['lead_id'] in visible_ids and row['completed_on'] is None]
    month = today.strftime('%Y-%m')
    won_totals = Counter()
    won_this_month = 0
    for row in leads:
        if row['stage'] == 'Won' and row['closed_on']:
            won_totals[row['closed_on'][:7]] += row['value']
            won_this_month += int(row['closed_on'].startswith(month))

    cards([
        ('Open leads', len(open_leads), f'{len(leads)} leads in view', '◎'),
        ('Pipeline value', rupees(sum(row['value'] for row in open_leads), True), 'Estimated open deal value', '₹'),
        ('Won this month', rupees(won_totals[month], True), f'{won_this_month} won deals', '✓'),
        ('Overdue follow-ups', sum(row['due_on'] < today.isoformat() for row in followups), 'Open and past due', '!'),
    ])
    left, right = st.columns(2)
    with left.container(border=True, key='dashboard-stage-panel'):
        st.subheader('Leads by stage', anchor=False)
        st.caption('Select a bar to filter the leads and follow-ups below. Double-click to clear.')
        stage = bars(counts_by(leads, 'stage', 'Stage', 'Leads', STAGES), 'Stage', 'Leads',
                     key=f'dashboard-sales-stage-{assigned}-{window}', order=list(STAGES), colors=_SALES_COLORS,
                     selectable=True)
    with right.container(border=True, key='dashboard-trend-panel'):
        st.subheader('Won deal value', anchor=False)
        st.caption('Recorded by close month for the leads in view.')
        trend([{'Month': period.strftime('%b %Y'), 'Won value (₹)': won_totals[period.strftime('%Y-%m')] / 100}
               for period in recent_months(today, 6)] if leads else [], 'Month', 'Won value (₹)', key='dashboard-won-trend')

    leads = [row for row in leads if stage is None or row['stage'] == stage]
    detail_ids = {row['id'] for row in leads}
    with st.container(border=True, key='dashboard-detail-panel'):
        lead_tab, followup_tab, customer_tab = st.tabs(['Pipeline records', 'Open follow-ups', 'Customers'])
        with lead_tab:
            if stage:
                st.caption(f'Stage · {stage}')
            table([{**row, 'value_display': rupees(row['value'])} for row in leads],
                  {'company': 'Company', 'stage': 'Stage', 'owner': 'Assigned to', 'created_on': 'Created',
                   'value_display': 'Deal value'}, 'No leads match these filters.')
        with followup_tab:
            table([row for row in followups if row['lead_id'] in detail_ids],
                  {'company': 'Company', 'due_on': 'Due', 'channel': 'Channel', 'notes': 'Notes'}, 'No open follow-ups.')
        with customer_tab:
            customers = customers_for(store, department, owner_scope)
            if stage or assigned is not None or window != 'All dates':
                connected = {row['customer_id'] for row in leads}
                customers = [row for row in customers if row['id'] in connected]
            table(customers, {'company': 'Company', 'contact': 'Contact', 'email': 'Email', 'phone': 'Phone'},
                  'No customers match these filters.')


def department_dashboard(store, today, person):
    department = person['department']
    function = function_for(department)
    executive = crm_owner(person) is None
    scope = 'Department activity' if executive else 'My assigned work'
    dashboard_heading(f"{person['department_label']} Dashboard", f"{person['name']} · {person['title']} · {scope}")
    rows = records_for(store, person)
    with st.container(border=True, key='dashboard-filters'):
        columns = st.columns([1, 1, 1, 1.15] if executive else [1, 1, 1.15], vertical_alignment='bottom')
        record_type = columns[0].selectbox('Record type', function.types, index=None, placeholder='All types')
        deadline = columns[1].selectbox('Deadline', ['Any deadline', 'Overdue', 'Next 14 days'])
        owner = None
        if executive:
            with columns[2]:
                owner = assignee_filter(rows, 'department_dashboard_assignee')
        with columns[-1]:
            dashboard_link(f'Open {function.navigation.lower()}', 'CRM', ':material/arrow_forward:', 'dashboard_records_link')

    date_key = today.isoformat()
    end = (today + timedelta(days=14)).isoformat()
    rows = [row for row in rows if (record_type is None or row['category'] == record_type)
            and (owner is None or row['owner_id'] == owner)]
    if deadline == 'Overdue':
        rows = [row for row in rows if row['status'] not in function.closed and row['due_on'] < date_key]
    elif deadline == 'Next 14 days':
        rows = [row for row in rows if row['status'] not in function.closed and date_key <= row['due_on'] <= end]
    active = [row for row in rows if row['status'] not in function.closed]
    overdue = [row for row in active if row['due_on'] < date_key]
    if function.payments:
        cards([
            ('Outstanding balance', rupees(sum(row['amount'] - row['paid_amount'] for row in active), True), 'Open invoices and expenses', '₹'),
            ('Payments recorded', rupees(sum(row['paid_amount'] for row in rows), True), 'Across the records in view', '✓'),
            ('Overdue balance', rupees(sum(row['amount'] - row['paid_amount'] for row in overdue), True), f'{len(overdue)} past due', '!'),
            ('Pending approval', sum(row['status'] == 'Pending approval' for row in rows), 'Invoices and expenses', '↗'),
        ])
    else:
        if function.amount_label:
            fourth = (f'Open {function.amount_label.lower()}', rupees(sum(row['amount'] for row in active), True),
                      'Across open records', '₹')
        else:
            fourth = ('Due in two weeks', sum(date_key <= row['due_on'] <= end for row in active),
                      'Open records with upcoming deadlines', '↗')
        cards([
            ('Open records', len(active), function.navigation, '◎'),
            ('Past due', len(overdue), 'Open records past deadline', '!'),
            ('Closed records', len(rows) - len(active), 'Across the records in view', '✓'),
            fourth,
        ])

    left, right = st.columns(2)
    with left.container(border=True, key='dashboard-stage-panel'):
        st.subheader('Work by status', anchor=False)
        st.caption('Select a bar to filter the records below. Double-click to clear.')
        colors = {stage: '#16847c' if stage in function.closed else _WORKFLOW_COLORS[index]
                  for index, stage in enumerate(function.stages)}
        if function.payments:
            colors['Rejected'] = '#a66059'
        status = bars(counts_by(rows, 'status', 'Status', 'Records', function.stages), 'Status', 'Records',
                      key=f'dashboard-dept-stage-{department}-{record_type}-{deadline}-{owner}', order=list(function.stages),
                      colors=colors, selectable=True)
    with right.container(border=True, key='dashboard-type-panel'):
        if function.payments:
            st.subheader('Outstanding by record type', anchor=False)
            st.caption('Unpaid balances on open invoices and claims.')
            outstanding = Counter()
            for row in active:
                outstanding[row['category']] += row['amount'] - row['paid_amount']
            values = [{'Type': category, 'Outstanding (₹)': outstanding[category] / 100} for category in function.types]
            bars(values, 'Type', 'Outstanding (₹)', key='dashboard-finance-types', order=list(function.types), currency=True)
        else:
            st.subheader('Work by record type', anchor=False)
            st.caption(function.navigation)
            bars(counts_by(rows, 'category', 'Type', 'Records', function.types), 'Type', 'Records',
                 key='dashboard-dept-types', order=list(function.types))

    visible = [row for row in rows if status is None or row['status'] == status]
    with st.container(border=True, key='dashboard-detail-panel'):
        if status:
            st.caption(f'Status · {status}')
        if executive:
            records_tab, workload_tab = st.tabs(['Records in view', 'Department workload'])
            with records_tab:
                records_table(visible, function, 'No records match these filters.')
            with workload_tab:
                owners = {row['owner_id']: row['owner'] for row in visible}
                opened = Counter(row['owner_id'] for row in visible if row['status'] not in function.closed)
                closed = Counter(row['owner_id'] for row in visible if row['status'] in function.closed)
                late = Counter(row['owner_id'] for row in visible if row['status'] not in function.closed and row['due_on'] < date_key)
                workload = [{'name': owners[id_], 'open': opened[id_], 'overdue': late[id_], 'closed': closed[id_]}
                            for id_ in sorted(owners, key=owners.get)]
                table(workload, {'name': 'Assigned to', 'open': 'Open', 'overdue': 'Past due', 'closed': 'Closed'},
                      'No department records match these filters.')
        else:
            st.subheader('Records in view', anchor=False)
            records_table(visible, function, 'No records match these filters.')


def crm_dashboard(store, today, person):
    view = sales_dashboard if is_sales(person['department']) else department_dashboard
    view(store, today, person)


def activity_and_projects(store, today, person, module):
    team_access = manages_hr(person) if module == 'HRMS' else crm_owner(person) is None
    left, right = st.columns(2)
    with left.container(border=True, key='dashboard-projects'):
        st.subheader('Department projects' if team_access else 'My project tasks', anchor=False)
        if team_access:
            portfolio = projects_with_progress(store, today, person['department_id'])
            table([{**row, 'completion': percent(row['progress'])} for row in portfolio],
                  {'name': 'Project', 'due_on': 'Deadline', 'status': 'Status', 'completion': 'Progress'},
                  'No department projects yet.')
        else:
            tasks = projects.personal_tasks(store, person)
            ordered = sorted(tasks, key=lambda row: (row['status'] == 'Done', row['due_on'], row['id']))
            table(ordered, {'title': 'Task', 'project': 'Project', 'due_on': 'Due', 'status': 'Status'},
                  'No assigned tasks yet.')
        dashboard_link('Open Projects', 'Projects', ':material/folder_open:', 'dashboard_projects_link')
    with right.container(border=True, key='dashboard-activity'):
        st.subheader('Recent changes', anchor=False)
        columns = {'summary': 'Change', 'page': 'Module', 'saved_at': 'Saved at'}
        if team_access:
            columns['name'] = 'Saved by'
        table(activity.recent_changes(store, module, person, team_access), columns, 'Saved changes will appear here.')
