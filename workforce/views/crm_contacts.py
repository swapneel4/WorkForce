from collections import Counter

import streamlit as st

from workforce.database import crm_operations as data
from workforce.database.department_crm import records_for
from workforce.domain import crm_owner, is_executive
from workforce.services.crm_functions import function_for, is_sales
from workforce.services.reporting import crm_leads
from workforce.ui.components import choose, cleaned, email_address, heading, save, table
from workforce.views.crm import customers_view


_TYPES = {
    'sales': ('Customer', 'Dealer', 'Partner'),
    'finance': ('Vendor', 'Customer', 'Internal team'),
    'marketing': ('Media partner', 'Dealer', 'Agency'),
    'supply chain': ('Supplier', 'Logistics partner', 'Internal team'),
    'customer service': ('Customer', 'Dealership', 'Service partner'),
    'information technology': ('Vendor', 'System owner', 'Internal team'),
}


def contact_form(store, person, row=None, prefill=''):
    values = row or {}
    kinds = _TYPES.get(person['department'].casefold(), ('Partner', 'Vendor', 'Internal team'))
    current_kind = values.get('kind', kinds[0])
    if current_kind not in kinds:
        kinds = (*kinds, current_kind)
    with st.form(f"crm_contact_{values.get('id', 'new')}", clear_on_submit=row is None):
        left, right = st.columns(2)
        name = left.text_input('Organization or relationship name', values.get('name', prefill), max_chars=120)
        kind = right.selectbox('Relationship type', kinds, index=kinds.index(current_kind))
        left, right = st.columns(2)
        contact = left.text_input('Contact person', values.get('contact', ''), max_chars=100)
        email = right.text_input('Contact email', values.get('email', ''), max_chars=150)
        phone = st.text_input('Phone', values.get('phone', ''), max_chars=35)
        notes = st.text_area('Contact notes', values.get('notes', ''), max_chars=1000)
        if st.form_submit_button('Save contact' if row else 'Add contact', type='primary'):
            save(lambda: data.save_contact(store, person, values.get('id'),
                                           (cleaned(name, 'Relationship name'), kind, contact.strip(), email_address(email),
                                            phone.strip(), notes.strip())),
                 f'CRM contact saved · {name.strip()}.', 'This name is already registered in this department.')


def directory(store, person, sales):
    contacts = data.contact_choices(store, person)
    if sales:
        source = crm_leads(store, person['department_id'], crm_owner(person))
        counts = Counter(row['company'] for row in source)
    else:
        source = records_for(store, person)
        counts = Counter(row['counterparty'] for row in source if row['counterparty'])
        st.caption(f"Existing department records use {function_for(person['department']).entity.lower()} relationships.")
    query = st.text_input('Find a contact', placeholder='Name, primary contact or email').strip().casefold()
    visible = [row for row in contacts if query in f"{row['name']} {row['contact']} {row['email']}".casefold()]
    table(visible, {'name': 'Relationship', 'kind': 'Type', 'contact': 'Primary contact', 'email': 'Email',
                    'phone': 'Phone', 'owner': 'Added by'}, 'No directory contacts match this search.')
    if counts:
        with st.expander('Relationships in department records', expanded=not contacts):
            table([{'name': name, 'records': counts[name]} for name in sorted(counts, key=str.casefold)
                   if query in name.casefold()], {'name': 'Relationship', 'records': 'Records in your scope'},
                  'No existing relationships match this search.')
    with st.expander('Add a contact or partner', icon=':material/person_add:'):
        prefill = st.selectbox('Use a name from an existing record', sorted(counts, key=str.casefold), index=None,
                               placeholder='Optional relationship name')
        contact_form(store, person, prefill=prefill or '')
    selected = choose('Open contact', visible, lambda row: row['name'], key='crm_contact_selected',
                      placeholder='Choose a contact')
    row = next((item for item in visible if item['id'] == selected), None)
    if row is None:
        return
    st.subheader(row['name'], anchor=False)
    if row['notes']:
        st.text(row['notes'])
    name = row['name'].casefold()
    if sales:
        linked = [{**item, 'title': item['company'], 'status': item['stage']} for item in source
                  if item['company'].casefold() == name]
    else:
        linked = [item for item in source if item['contact_id'] == selected or
                  (item['contact_id'] is None and item['counterparty'].casefold() == name)]
    table(linked, {'title': 'Related record', 'status': 'Status', 'owner': 'Assigned to'}, 'No linked records in your scope.')
    record_id = choose('Related record activity', linked, lambda item: item['title'], key='crm_contact_record',
                       placeholder='Choose a related record')
    if record_id is not None:
        kind = 'lead' if sales else 'record'
        st.button('Open related CRM record', on_click=st.session_state.update,
                  args=({'page': 'Department Records', 'crm_focus': {'kind': kind, 'id': record_id}},))
        table(data.record_history(store, person, kind, record_id),
              {'saved_at': 'Saved at', 'actor': 'Actor', 'summary': 'Activity'}, 'No recent activity for this record.')
    if is_executive(person) or row['owner_id'] == person['id']:
        with st.expander('Edit contact details', icon=':material/edit:'):
            contact_form(store, person, row)


def show(store, today, person):
    heading('Contacts & Partners', 'Find the people and organizations connected to your work.')
    sales = is_sales(person['department'])
    if sales:
        customers, partners = st.tabs(['Customers', 'Contact directory'])
        with customers:
            customers_view(store, person['department_id'], crm_owner(person))
        with partners:
            directory(store, person, sales)
    else:
        directory(store, person, sales)
