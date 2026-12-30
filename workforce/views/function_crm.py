from datetime import date, timedelta

import streamlit as st

from workforce.database.department_crm import records_for, save_record
from workforce.domain import crm_owner, paise
from workforce.services.crm_functions import function_for
from workforce.ui.components import active_employees, choose, cleaned, employee_label, heading, rupees, save, table


def records_table(rows, function, empty='No matching records.'):
    columns = {'title': 'Record', 'category': 'Type', 'counterparty': function.entity,
               'owner': 'Assigned to', 'due_on': 'Due', 'status': 'Status'}
    if function.amount_label:
        columns['amount_display'] = function.amount_label
    if function.payments:
        columns.update({'paid_display': 'Amount paid', 'balance_display': 'Outstanding'})
    display = [{**row, 'amount_display': rupees(row['amount']), 'paid_display': rupees(row['paid_amount']),
                'balance_display': rupees(0 if row['status'] == 'Rejected' else row['amount'] - row['paid_amount'])}
               for row in rows]
    table(display, columns, empty)


def record_form(store, today, person, function, record=None):
    record = record or {}
    scope = crm_owner(person)
    with st.form(f"function_edit_{record['id']}" if record else 'function_add', clear_on_submit=not record):
        left, right = st.columns(2)
        title = left.text_input('Record title', record.get('title', ''), max_chars=140)
        category = right.selectbox('Record type', function.types,
                                   index=function.types.index(record.get('category', function.types[0])))
        left, right = st.columns(2)
        counterparty = left.text_input(function.entity, record.get('counterparty', ''), max_chars=120)
        initial_due = date.fromisoformat(record['due_on']) if record else today + timedelta(days=7)
        due_on = right.date_input('Due date', initial_due)
        left, right = st.columns(2)
        status = left.selectbox('Status', function.stages,
                                index=function.stages.index(record.get('status', function.stages[0])))
        owner_id = scope
        if scope is None:
            people = [row for row in store.employees() if row['department_id'] == person['department_id']]
            with right:
                owner_id = choose('Assigned to', active_employees(people, record.get('owner_id')),
                                  employee_label, selected=record.get('owner_id', person['id']))
        amount = paid = 0.0
        if function.amount_label:
            left, right = st.columns(2)
            amount = left.number_input(f'{function.amount_label} (₹)', min_value=0.0, max_value=1_000_000_000.0,
                                       value=record.get('amount', 0) / 100, step=100.0, format='%.2f')
            if function.payments:
                paid = right.number_input('Amount paid (₹)', min_value=0.0, max_value=1_000_000_000.0,
                                          value=record.get('paid_amount', 0) / 100, step=100.0, format='%.2f')
        notes = st.text_area('Notes', record.get('notes', ''), max_chars=1500)
        submitted = st.form_submit_button('Save changes' if record else 'Create record', type='primary')

    if submitted:
        def persist():
            values = {'title': cleaned(title, 'Record title'), 'category': category, 'counterparty': counterparty.strip(),
                      'owner_id': owner_id, 'status': status, 'amount': paise(amount), 'paid_amount': paise(paid),
                      'due_on': due_on, 'notes': notes.strip()}
            save_record(store, person, record.get('id'), values, today)

        save(persist, 'Record saved.')


def show(store, today, person):
    function = function_for(person['department'])
    manager_access = crm_owner(person) is None
    scope = 'Company records for this department' if manager_access else 'Records assigned to you'
    heading(function.navigation, f"{person['department_label']} CRM · {scope}")
    rows = records_for(store, person)
    left, center, right = st.columns([2, 1, 1])
    query = left.text_input('Find records', placeholder=f'Name or {function.entity.lower()}').strip().casefold()
    category = center.selectbox('Filter by type', ['All types', *function.types])
    status = right.selectbox('Filter by status', ['All statuses', *function.stages])
    matches = [row for row in rows if category in ('All types', row['category'])
               and status in ('All statuses', row['status'])
               and query in f"{row['title']} {row['counterparty']}".casefold()]
    records_table(matches, function)
    with st.expander('Add invoice or expense' if function.payments else 'Add record', expanded=not rows,
                     icon=':material/add_task:'):
        record_form(store, today, person, function)
    if matches:
        selected = choose('Record to update', matches, lambda row: f"{row['title']} · #{row['id']}",
                          key='function_record_select', placeholder='Choose a record from the results')
        if selected is not None:
            record_form(store, today, person, function, next(row for row in matches if row['id'] == selected))
