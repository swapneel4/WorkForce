from datetime import date, timedelta

import streamlit as st

from workforce.database.department_crm import records_for, save_record
from workforce.database import crm_operations as operations
from workforce.domain import crm_owner, paise
from workforce.services.crm_functions import function_for
from workforce.ui.components import active_employees, choose, cleaned, employee_label, heading, rupees, save, table
from workforce.views.crm_approvals import record_review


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
    contacts = operations.contact_choices(store, person)
    with st.form(f"function_edit_{record['id']}" if record else 'function_add', clear_on_submit=not record):
        left, right = st.columns(2)
        title = left.text_input('Record title', record.get('title', ''), max_chars=140)
        category = right.selectbox('Record type', function.types,
                                   index=function.types.index(record.get('category', function.types[0])))
        left, right = st.columns(2)
        counterparty = left.text_input(function.entity, record.get('counterparty', ''), max_chars=120)
        initial_due = date.fromisoformat(record['due_on']) if record else today + timedelta(days=7)
        due_on = right.date_input('Due date', initial_due)
        contact_id = choose('Linked contact or partner', contacts, lambda row: row['name'],
                            selected=record.get('contact_id'), optional=True)
        left, right = st.columns(2)
        status = record.get('status', function.stages[0])
        if function.payments or record.get('approval_pending'):
            left.caption(f'Status · {status}')
        else:
            status = left.selectbox('Status', function.stages, index=function.stages.index(status))
        owner_id = scope
        if scope is None:
            people = [row for row in store.employees() if row['department_id'] == person['department_id']]
            with right:
                owner_id = choose('Assigned to', active_employees(people, record.get('owner_id')),
                                  employee_label, selected=record.get('owner_id', person['id']))
        amount = 0.0
        if function.amount_label:
            amount = st.number_input(f'{function.amount_label} (₹)', min_value=0.0, max_value=1_000_000_000.0,
                                     value=record.get('amount', 0) / 100, step=100.0, format='%.2f')
        if function.payments and not record:
            st.caption('Saving sends this record to the Finance approval queue.')
        notes = st.text_area('Notes', record.get('notes', ''), max_chars=1500)
        submitted = st.form_submit_button('Save changes' if record else 'Create record', type='primary')

    if submitted:
        def persist():
            values = {'title': cleaned(title, 'Record title'), 'category': category, 'counterparty': counterparty.strip(),
                      'contact_id': contact_id, 'owner_id': owner_id, 'status': status, 'amount': paise(amount),
                      'due_on': due_on, 'notes': notes.strip()}
            save_record(store, person, record.get('id'), values, today)

        save(persist, f'Record saved · {title.strip()}.')


def payment_panel(store, today, person, row):
    payments = operations.payments_for(store, person, row['id'])
    balance = row['amount'] - row['paid_amount']
    with st.expander('Payments', expanded=row['status'] in ('Awaiting payment', 'Partially paid'), icon=':material/payments:'):
        left, right = st.columns(2)
        left.metric('Amount paid', rupees(row['paid_amount']))
        right.metric('Remaining balance', rupees(0 if row['status'] == 'Rejected' else balance))
        table([{**payment, 'amount': rupees(payment['amount'])} for payment in payments],
              {'paid_on': 'Payment date', 'amount': 'Amount', 'reference': 'Reference', 'actor': 'Recorded by'},
              'New payment entries will appear here.')
        if row['status'] not in ('Awaiting payment', 'Partially paid') or not balance:
            return
        with st.form(f"crm_payment_{row['id']}_{row['paid_amount']}"):
            amount = st.number_input('Payment amount (₹)', min_value=0.01, max_value=balance / 100,
                                     value=balance / 100, step=max(.01, min(100.0, balance / 100)), format='%.2f')
            paid_on = st.date_input('Payment date', today, max_value=today)
            reference = st.text_input('Payment reference', max_chars=80, placeholder='Optional receipt or transfer reference')
            if st.form_submit_button('Record payment', type='primary'):
                save(lambda: operations.record_payment(store, person, row['id'], paise(amount), paid_on, reference,
                                                        today, row['paid_amount']),
                     f"Finance payment recorded · {row['title']}.", 'This payment reference is already recorded for this item.')


def show(store, today, person):
    function = function_for(person['department'])
    manager_access = crm_owner(person) is None
    scope = 'Company records for this department' if manager_access else 'Records assigned to you'
    heading('Department Records', f"{function.navigation} · {scope}")
    rows = records_for(store, person)
    left, center, right = st.columns([2, 1, 1], vertical_alignment='bottom')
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
        focus = st.session_state.get('crm_focus', {})
        selected = choose('Record to update', matches, lambda row: f"{row['title']} · #{row['id']}",
                          key='function_record_select', selected=focus.get('id') if focus.get('kind') == 'record' else None,
                          placeholder='Choose a record from the results')
        row = next((row for row in matches if row['id'] == selected), None)
        if row is not None:
            st.subheader(row['title'], anchor=False)
            if function.payments:
                payment_panel(store, today, person, row)
            record_review(store, person, 'record', row)
            with st.expander('Edit record', expanded=not function.payments, icon=':material/edit:'):
                record_form(store, today, person, function, row)
