from datetime import date

import streamlit as st

from workforce.database import hr_workflows as data
from workforce.domain import workspace_for
from workforce.ui.components import choose, heading, table


def open_related(store, actor, item):
    hr = workspace_for(actor['department']) == 'HRMS'
    data.mark_read(store, actor['id'], item['id'])
    if item['kind'] == 'leave':
        request = store.one('SELECT start_on FROM leave_requests WHERE id = ? AND employee_id = ?',
                            (item['reference_id'], actor['id']))
        if request is None:
            return
        month = date.fromisoformat(request['start_on']).replace(day=1)
        st.session_state[f"leave_request_detail_{actor['id']}"] = item['reference_id']
        if hr:
            st.session_state.update({'page': 'Time & Leave', 'hr_time_tab': 'Leave', 'hr_time_month': month,
                                     'hr_time_employee': actor['id']})
        else:
            st.session_state.update({'page': 'My Requests', 'crm_personal_tab': 'My leave', 'crm_personal_month': month})
        return
    st.session_state['hr_onboarding_case'] = item['reference_id']
    if hr:
        st.session_state.update({'page': 'Onboarding & Offboarding', 'hr_lifecycle_tab': 'Onboarding workflows'})
    else:
        st.session_state.update({'page': 'My Requests', 'crm_personal_tab': 'My onboarding'})


def show(store, today, actor):
    heading('Notifications', 'Your leave decisions and onboarding updates.')
    unread_only = st.toggle('Unread only', key='workflow_unread_only')
    items = data.notifications(store, actor['id'], unread_only=unread_only)
    if data.unread_count(store, actor['id']):
        st.button('Mark all as read', on_click=data.mark_read, args=(store, actor['id']))
    table([{**row, 'status': 'Read' if row['read_at'] else 'Unread'} for row in items],
          {'title': 'Update', 'message': 'Message', 'created_at': 'Received', 'status': 'Status'},
          'You have no notifications in this view.')
    selected = choose('Open notification', items, lambda row: f"{row['title']} · #{row['id']}",
                      key='workflow_notification', placeholder='Choose a notification')
    if selected is not None:
        item = next(row for row in items if row['id'] == selected)
        st.text(item['message'])
        link_label = 'View leave request' if item['kind'] == 'leave' else 'View onboarding workflow'
        st.button(link_label, on_click=open_related, args=(store, actor, item), type='primary')
        if item['read_at'] is None:
            st.button('Mark as read', on_click=data.mark_read, args=(store, actor['id'], item['id']))
