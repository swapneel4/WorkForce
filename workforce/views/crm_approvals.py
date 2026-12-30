from datetime import date

import streamlit as st

from workforce.database import crm_operations as data
from workforce.domain import is_executive
from workforce.services.crm_functions import function_for
from workforce.ui.components import choose, cleaned, heading, rupees, save, table


_COLUMNS = {'title': 'Record', 'category': 'Type', 'requester': 'Requested by', 'requested_at': 'Requested at',
            'status': 'Decision', 'reviewer': 'Reviewed by', 'reviewed_at': 'Reviewed at', 'review_note': 'Review note'}


def record_review(store, person, kind, row):
    title = row['company'] if kind == 'lead' else row['title']
    field = 'lead_id' if kind == 'lead' else 'record_id'
    reviews = [item for item in data.approvals_for(store, person) if item[field] == row['id']]
    with st.expander('Approval and record history', icon=':material/history:'):
        if reviews:
            table(reviews, _COLUMNS)
        function = function_for(person['department'])
        eligible = row['stage'] not in ('Won', 'Lost') if kind == 'lead' else row['status'] not in function.closed
        if kind == 'record' and function.payments:
            eligible = row['status'] in ('Pending approval', 'Rejected')
        pending = any(item['status'] == 'Pending' for item in reviews)
        if pending:
            st.info('Approval is pending.')
        if eligible and not pending:
            with st.form(f"crm_request_review_{kind}_{row['id']}"):
                reason = st.text_area('Reason for review', max_chars=250)
                if st.form_submit_button('Submit for approval', type='primary'):
                    save(lambda: data.submit_approval(store, person, kind, row['id'], cleaned(reason, 'Reason')),
                         f'Approval requested · {title}.')
        table(data.record_history(store, person, kind, row['id']),
              {'saved_at': 'Saved at', 'actor': 'Actor', 'summary': 'Record activity'}, 'No activity has been recorded for this item yet.')


def show(store, today, person):
    leader = is_executive(person)
    heading('Approvals', 'Review work submitted in your department.' if leader else 'Track decisions for your assigned records.')
    rows = data.approvals_for(store, person)
    pending = [row for row in rows if row['status'] == 'Pending']
    pending_tab, history_tab = st.tabs(['Pending review', 'Decision history'])
    with pending_tab:
        table([{**row, 'age': max(0, (today - date.fromisoformat(row['requested_at'][:10])).days)} for row in pending],
              {**_COLUMNS, 'age': 'Days waiting'}, 'No approval requests are waiting.')
        if leader and pending:
            selected = choose('Approval request', pending, lambda row: f"{row['title']} · {row['category']} · #{row['id']}",
                              key='crm_approval_request', placeholder='Choose a request')
            row = next((item for item in pending if item['id'] == selected), None)
            if row is not None:
                st.subheader(row['title'], anchor=False)
                st.write(f"{row['category']} · {row['record_status']}")
                if row['related_to']:
                    st.text(row['related_to'])
                if row['amount']:
                    st.write(f"Amount · {rupees(row['amount'])}")
                st.text(row['reason'])
                function = function_for(person['department'])
                with st.form(f'crm_approval_decision_{selected}'):
                    next_status = None
                    if row['record_id'] is not None and not function.payments:
                        next_status = st.selectbox('Department status after approval', function.stages,
                                                   index=None, placeholder='Choose a status if needed')
                    note = st.text_input('Review note', max_chars=250, help='Required for rejection.')
                    left, right = st.columns(2)
                    approve = left.form_submit_button('Approve', type='primary')
                    reject = right.form_submit_button('Reject')
                    if approve or reject:
                        decision = 'Approved' if approve else 'Rejected'
                        save(lambda: data.decide_approval(store, person, selected, decision, note, next_status, today),
                             f"Approval {decision.lower()} · {row['title']}.")
    with history_tab:
        decision = st.selectbox('Decision', ['Approved', 'Rejected'], index=None, placeholder='All decisions')
        table([row for row in rows if row['status'] != 'Pending' and (decision is None or row['status'] == decision)],
              _COLUMNS, 'No reviewed requests match this selection.')
