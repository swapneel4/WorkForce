from datetime import date
from html import escape

import streamlit as st

from workforce.database import crm_operations as operations
from workforce.domain import STAGES, crm_owner, paise
from workforce.services.crm_functions import is_sales
from workforce.services.reporting import crm_followups, crm_leads
from workforce.ui.components import (active_employees, choose, cleaned, email_address,
                                     employee_label, heading, rupees, save, table)
from workforce.views import function_crm
from workforce.views.crm_approvals import record_review


def lead_form(store, employees, today, person, department_id, owner_scope, lead=None):
    row = lead or {}
    owners = active_employees(employees, row.get('owner_id'))
    if owner_scope is None and not owners:
        st.info('Add an active Sales employee before creating a lead.')
        return
    with st.form(f"edit_lead_{row['id']}" if lead else 'new_lead', clear_on_submit=lead is None):
        left, right = st.columns(2)
        company = left.text_input('Company', row.get('company', ''), max_chars=120)
        contact = right.text_input('Contact person', row.get('contact', ''), max_chars=100)
        left, right = st.columns(2)
        email = left.text_input('Email address', row.get('email', ''), max_chars=150)
        value = right.number_input('Deal value (₹)', min_value=0.0, max_value=1_000_000_000.0,
                                   value=row.get('value', 0) / 100, step=1000.0, format='%.2f')
        owner = owner_scope
        if owner_scope is None:
            needs_reassignment = lead is not None and all(person['id'] != row['owner_id'] for person in owners)
            if needs_reassignment:
                st.caption('Select an eligible CRM owner to reassign this lead.')
            owner = choose('Lead owner', owners, employee_label, selected=row.get('owner_id'),
                           optional=needs_reassignment)
        stage = st.selectbox('Stage', STAGES, index=STAGES.index(row['stage'])) if lead else 'New'
        submitted = st.form_submit_button('Save lead' if lead else 'Add lead', type='primary')
    if submitted:
        def persist():
            if owner is None:
                raise ValueError('Select an eligible CRM owner before saving.')
            values = (cleaned(company, 'Company'), contact.strip(), email_address(email), owner, paise(value), stage)
            if lead:
                store.update_lead(lead['id'], *values, actor_id=owner_scope, department_id=department_id, person=person)
            else:
                with store.connect(write=True) as connection:
                    actor = operations.crm_actor(connection, person)
                    added = connection.execute('''
                        INSERT INTO leads (company, contact, email, owner_id, value, stage, created_on)
                        SELECT ?, ?, ?, id, ?, ?, ? FROM employees
                        WHERE id = ? AND department_id = ? AND status = 'Active'
                    ''', (*values[:3], *values[4:], today, owner, department_id))
                    if not added.rowcount:
                        raise ValueError('Choose an active lead owner from Sales.')
                    operations.record_event(connection, actor, 'lead', added.lastrowid, 'Lead created')

        save(persist, 'Lead saved.')


def lead_label(row):
    return f"{row['company']} · Lead {row['id']}"


def leads_view(store, leads, employees, today, person, department_id, owner_scope):
    board = []
    for stage in STAGES:
        rows = [row for row in leads if row['stage'] == stage]
        board.append(f'<div class="wf-stage"><span>{escape(stage)}</span>'
                     f'<strong>{len(rows)}</strong><small>{rupees(sum(row["value"] for row in rows), True)}</small></div>')
    st.html(f'<div class="wf-pipeline">{"".join(board)}</div>')

    left, right = st.columns([2, 1], vertical_alignment='bottom')
    query = left.text_input('Find leads', placeholder='Company or contact').strip().casefold()
    stage = right.selectbox('Filter by stage', ['All stages', *STAGES])
    rows = [{**row, 'amount': rupees(row['value'])} for row in leads
            if stage in ('All stages', row['stage']) and query in f"{row['company']} {row['contact']}".casefold()]
    table(rows, {'id': 'Lead', 'company': 'Company', 'contact': 'Contact', 'owner': 'Owner', 'amount': 'Value',
                 'stage': 'Stage', 'closed_on': 'Closed'}, 'No leads match these filters.')
    with st.expander('Add lead', expanded=not leads, icon=':material/person_add:'):
        lead_form(store, employees, today, person, department_id, owner_scope)
    if rows:
        focus = st.session_state.get('crm_focus', {})
        selected = choose('Lead record', rows, lead_label, key='edit_lead_select', placeholder='Choose a lead to update',
                          selected=focus.get('id') if focus.get('kind') == 'lead' else None)
        row = next((row for row in rows if row['id'] == selected), None)
        if row is not None:
            st.subheader(row['company'], anchor=False)
            record_review(store, person, 'lead', row)
            lead_form(store, employees, today, person, department_id, owner_scope, row)


def customer_form(store, customer=None):
    row = customer or {}
    with st.form(f"edit_customer_{row['id']}" if customer else 'new_customer', clear_on_submit=customer is None):
        left, right = st.columns(2)
        company = left.text_input('Customer company', row.get('company', ''), max_chars=120)
        contact = right.text_input('Primary contact', row.get('contact', ''), max_chars=100)
        left, right = st.columns(2)
        email = left.text_input('Customer email', row.get('email', ''), max_chars=150)
        phone = right.text_input('Phone', row.get('phone', ''), max_chars=35)
        notes = st.text_area('Customer notes', row.get('notes', ''), max_chars=1000)
        submitted = st.form_submit_button('Save customer' if customer else 'Add customer', type='primary')
    if submitted:
        def persist():
            data = (cleaned(company, 'Company'), contact.strip(), email_address(email), phone.strip(), notes.strip())
            if customer:
                store.execute('UPDATE customers SET company = ?, contact = ?, email = ?, phone = ?, notes = ? WHERE id = ?',
                              (*data, customer['id']))
            else:
                store.execute('INSERT INTO customers (company, contact, email, phone, notes) VALUES (?, ?, ?, ?, ?)', data)

        save(persist, 'Customer saved.', 'A customer with that company name already exists.')


def customers_for(store, department_id, owner_scope):
    return store.all('''
        SELECT c.* FROM customers c WHERE EXISTS (
            SELECT 1 FROM leads l JOIN employees e ON e.id = l.owner_id
            WHERE l.customer_id = c.id AND e.department_id = ? AND (? IS NULL OR l.owner_id = ?)
        ) OR (? IS NULL AND NOT EXISTS (SELECT 1 FROM leads WHERE customer_id = c.id)
            AND NOT EXISTS (SELECT 1 FROM projects p JOIN employees e ON e.id = p.owner_id
                            WHERE p.customer_id = c.id AND e.department_id <> ?))
        ORDER BY c.company
    ''', (department_id, owner_scope, owner_scope, owner_scope, department_id))


def customers_view(store, department_id, owner_scope):
    customers = customers_for(store, department_id, owner_scope)
    query = st.text_input('Find customers', placeholder='Company, contact or email').strip().casefold()
    rows = [row for row in customers if query in f"{row['company']} {row['contact']} {row['email']}".casefold()]
    table(rows, {'company': 'Company', 'contact': 'Contact', 'email': 'Email', 'phone': 'Phone'}, 'No customers match this search.')
    if owner_scope is None:
        with st.expander('Add customer', expanded=not customers, icon=':material/add_business:'):
            customer_form(store)
    if rows:
        selected = choose('Customer record', rows, lambda row: row['company'], key='edit_customer_select',
                          placeholder='Choose a customer')
        if selected is not None:
            customer = next(row for row in rows if row['id'] == selected)
            leads = [lead for lead in crm_leads(store, department_id, owner_scope) if lead['customer_id'] == selected]
            st.subheader('Linked leads', anchor=False)
            table(leads, {'company': 'Company', 'stage': 'Stage', 'owner': 'Assigned to'}, 'No linked leads in your scope.')
            lead_ids = {lead['id'] for lead in leads}
            followups = [item for item in crm_followups(store, department_id, owner_scope) if item['lead_id'] in lead_ids]
            st.subheader('Follow-ups', anchor=False)
            table(followups, {'due_on': 'Due', 'channel': 'Channel', 'notes': 'Notes', 'completed_on': 'Completed'},
                  'No linked follow-ups in your scope.')
            if owner_scope is None:
                customer_form(store, customer)


def save_followup(store, lead, due, channel, notes, department_id, owner_scope):
    if not store.execute('''
        INSERT INTO followups (lead_id, due_on, channel, notes)
        SELECT l.id, ?, ?, ? FROM leads l JOIN employees e ON e.id = l.owner_id
        WHERE l.id = ? AND e.department_id = ? AND (? IS NULL OR l.owner_id = ?)
    ''', (due, channel, cleaned(notes, 'Follow-up notes'), lead, department_id, owner_scope, owner_scope)):
        raise ValueError('This lead is outside your assigned pipeline.')


def finish_followup(store, followup, completed_on, department_id, owner_scope):
    if not store.execute('''
        UPDATE followups SET completed_on = ? WHERE id = ? AND (completed_on IS NULL) = (? IS NOT NULL)
          AND lead_id IN (SELECT l.id FROM leads l JOIN employees e ON e.id = l.owner_id
                          WHERE e.department_id = ? AND (? IS NULL OR l.owner_id = ?))
    ''', (completed_on, followup, completed_on, department_id, owner_scope, owner_scope)):
        raise ValueError('This follow-up has already changed or is outside your assigned pipeline.')


def update_followup(store, followup_id, lead_id, due, channel, notes, department_id, owner_scope):
    if not store.execute('''
        UPDATE followups SET lead_id = :lead, due_on = :due, channel = :channel, notes = :notes WHERE id = :id
          AND lead_id IN (SELECT l.id FROM leads l JOIN employees e ON e.id = l.owner_id
                          WHERE e.department_id = :department AND (:owner IS NULL OR l.owner_id = :owner))
          AND EXISTS (SELECT 1 FROM leads l JOIN employees e ON e.id = l.owner_id
                      WHERE l.id = :lead AND e.department_id = :department AND (:owner IS NULL OR l.owner_id = :owner))
    ''', {'lead': lead_id, 'due': due, 'channel': channel, 'notes': cleaned(notes, 'Follow-up notes'),
          'id': followup_id, 'department': department_id, 'owner': owner_scope}):
        raise ValueError('Choose a follow-up and lead from your assigned pipeline.')


def followups_view(store, rows, leads, today, department_id, owner_scope):
    for row in rows:
        row['status'] = 'Done' if row['completed_on'] else ('Overdue' if row['due_on'] < today.isoformat() else 'Scheduled')
    table(rows, {'company': 'Company', 'channel': 'Channel', 'due_on': 'Due', 'notes': 'Notes', 'status': 'Status'},
          'No follow-ups scheduled.')
    if leads:
        with st.expander('Schedule follow-up', expanded=not rows, icon=':material/add_task:'):
            with st.form('new_followup', clear_on_submit=True):
                lead = choose('Lead for follow-up', leads, lead_label)
                left, right = st.columns(2)
                channel = left.selectbox('Channel', ['Call', 'Email', 'Meeting'])
                due = right.date_input('Follow-up date', today)
                notes = st.text_area('Follow-up notes', max_chars=1000)
                if st.form_submit_button('Save follow-up', type='primary'):
                    save(lambda: save_followup(store, lead, due, channel, notes, department_id, owner_scope), 'Follow-up scheduled.')
    if rows:
        followup = choose('Follow-up to update', rows, lambda row: f"{row['company']} · {row['due_on']} · #{row['id']}",
                          key='edit_followup_select', placeholder='Choose a follow-up',
                          selected=st.session_state.get('crm_focus', {}).get('id')
                          if st.session_state.get('crm_focus', {}).get('kind') == 'followup' else None)
        if followup is None:
            return
        row = next(item for item in rows if item['id'] == followup)
        with st.form(f'edit_followup_{followup}'):
            lead = choose('Related lead', leads, lead_label, selected=row['lead_id'], placeholder='Choose a lead')
            channels = ['Call', 'Email', 'Meeting']
            left, right = st.columns(2)
            channel = left.selectbox('Channel', channels, index=channels.index(row['channel']))
            due = right.date_input('Follow-up date', date.fromisoformat(row['due_on']))
            notes = st.text_area('Follow-up notes', row['notes'], max_chars=1000)
            if st.form_submit_button('Save follow-up changes', type='primary'):
                save(lambda: update_followup(store, followup, lead, due, channel, notes, department_id, owner_scope),
                     'Follow-up updated.')
        completed = row['completed_on'] is not None
        if st.button('Reopen follow-up' if completed else 'Mark follow-up complete', key=f'followup_action_{followup}'):
            save(lambda: finish_followup(store, followup, None if completed else today, department_id, owner_scope),
                 'Follow-up reopened.' if completed else 'Follow-up completed.')


def show(store, today, person):
    if not is_sales(person['department']):
        function_crm.show(store, today, person)
        return
    department_id = person['department_id']
    owner_scope = crm_owner(person)
    subtitle = ('Manager access · Company-wide Sales pipeline, assignment and customer management' if owner_scope is None
                else 'Employee access · Your leads, follow-ups and linked customers')
    heading('Department Records', subtitle)
    leads = crm_leads(store, department_id, owner_scope)
    followups = crm_followups(store, department_id, owner_scope)
    default = 'Follow-ups' if st.session_state.get('crm_focus', {}).get('kind') == 'followup' else 'Sales pipeline'
    lead_tab, followup_tab = st.tabs(['Sales pipeline', 'Follow-ups'], default=default)
    with lead_tab:
        employees = [row for row in store.employees() if row['department_id'] == department_id] if owner_scope is None else []
        leads_view(store, leads, employees, today, person, department_id, owner_scope)
    with followup_tab:
        followups_view(store, followups, leads, today, department_id, owner_scope)
