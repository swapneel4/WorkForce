from datetime import timedelta

import streamlit as st

from workforce.database.department_crm import records_for
from workforce.database.projects import crm_tasks
from workforce.domain import crm_owner
from workforce.services.crm_functions import function_for, is_sales
from workforce.services.reporting import crm_followups, crm_leads
from workforce.ui.components import cards, choose, heading, table


def _item(kind, row, label, title, owner, due, status, **details):
    return {'id': f"{kind}-{row['id']}", 'item_id': row['id'], 'kind': kind, 'label': label,
            'title': title, 'owner': owner, 'due': due, 'status': status, **details}


def queue_rows(store, person):
    department, scope = person['department_id'], crm_owner(person)
    if is_sales(person['department']):
        followups = [row for row in crm_followups(store, department, scope) if row['completed_on'] is None]
        next_due = {}
        for row in followups:
            next_due.setdefault(row['lead_id'], row['due_on'])
        core = [_item('lead', row, 'Sales lead', row['company'], row['owner'], next_due.get(row['id']), row['stage'])
                for row in crm_leads(store, department, scope) if row['stage'] not in ('Won', 'Lost')]
        core.extend(_item('followup', row, 'Follow-up', f"{row['company']} · {row['channel']}", row['owner'], row['due_on'], 'Scheduled')
                    for row in followups)
    else:
        function = function_for(person['department'])
        core = [_item('record', row, row['category'], row['title'], row['owner'], row['due_on'], row['status'])
                for row in records_for(store, person) if row['status'] not in function.closed]
    core.extend(_item('task', row, 'Milestone' if row['milestone'] else 'Project task', row['title'], row['assignee'],
                      row['due_on'], row['status'], project_id=row['project_id'])
                for row in crm_tasks(store, person) if row['status'] != 'Done')
    return sorted(core, key=lambda row: (row['due'] is None, row['due'] or '', row['title'].casefold()))


def show(store, today, person):
    leader = crm_owner(person) is None
    heading('Work Queue', 'Open records, follow-ups and tasks across your department.' if leader else
            'Your assigned records, follow-ups, and tasks in deadline order.')
    rows = queue_rows(store, person)
    now, next_week = today.isoformat(), (today + timedelta(days=7)).isoformat()
    cards([
        ('Open work', len(rows), 'Records, follow-ups and tasks', '▤'),
        ('Overdue', sum(bool(row['due'] and row['due'] < now) for row in rows), 'Open work past its due date', '!'),
        ('Due this week', sum(bool(row['due'] and now <= row['due'] <= next_week) for row in rows), 'By the next seven days', '↗'),
    ])
    search, kind_filter, due_filter = st.columns([2, 1, 1], vertical_alignment='bottom')
    query = search.text_input('Find work', placeholder='Title or assignee').strip().casefold()
    kind = kind_filter.selectbox('Work type', sorted({row['label'] for row in rows}), index=None, placeholder='All work')
    deadline = due_filter.selectbox('Deadline', ['Any deadline', 'Overdue', 'Next seven days', 'No due date'])
    visible = [row for row in rows if (kind is None or kind == row['label']) and query in f"{row['title']} {row['owner']}".casefold()]
    if deadline == 'Overdue':
        visible = [row for row in visible if row['due'] and row['due'] < now]
    elif deadline == 'Next seven days':
        visible = [row for row in visible if row['due'] and now <= row['due'] <= next_week]
    elif deadline == 'No due date':
        visible = [row for row in visible if not row['due']]
    table(visible, {'title': 'Work item', 'label': 'Type', 'owner': 'Assigned to', 'due': 'Deadline', 'status': 'Status'},
          'No open items match your selection.')
    selected = choose('Work item', visible, lambda row: f"{row['title']} · {row['label']}", placeholder='Choose work to open')
    if selected is not None:
        row = next(item for item in visible if item['id'] == selected)
        destination = 'Projects & Tasks' if row['kind'] == 'task' else 'Department Records'
        focus = {'kind': row['kind'], 'id': row['item_id'], 'project_id': row.get('project_id')}
        st.button('Open selected work item', type='primary', icon=':material/arrow_forward:',
                  on_click=st.session_state.update, args=({'page': destination, 'crm_focus': focus},))
