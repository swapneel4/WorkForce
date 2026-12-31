from datetime import timedelta

from workforce.database.department_crm import DEMO_ITEMS
from workforce.services.crm_contact_types import contact_types
from workforce.services.crm_functions import function_for


SALES_ACCOUNTS = (
    'Harborline Fleet Services', 'Silvergrove Vehicle Rentals', 'Cedarcrest Campus Mobility',
    'Northstar Regional Deliveries', 'Riverbend Leasing Group', 'Oakbridge Dealer Network',
    'Bluefern Corporate Transport', 'Suntrail Workshop Partners',
)
CONTACT_NAMES = ('Asha Mehta', 'Neel Rao', 'Tara Joshi', 'Aman Sen', 'Ira Nair', 'Dev Shah', 'Maya Kale', 'Ria Anand')
DECISIONS = ('Pending', 'Approved', 'Rejected', 'Approved', 'Approved', 'Pending', 'Approved', 'Rejected')
FINANCE_STATUSES = ('Pending approval', 'Awaiting payment', 'Rejected', 'Paid',
                    'Partially paid', 'Pending approval', 'Awaiting payment', 'Rejected')
SALES_STAGES = ('Qualified', 'Proposal', 'Contacted', 'Won', 'Lost', 'New', 'Proposal', 'Qualified')


def seed_crm_examples(connection, departments, today):
    for name, team in departments.items():
        if name not in DEMO_ITEMS and name != 'sales':
            continue
        leader = next((person for person in team if person['job_level'] == 'VP'), None)
        owners = [person for person in team if person['job_level'] in ('Employee', 'Manager')]
        if leader is None or not owners:
            continue
        department = leader['department_id']
        kind = 'lead' if name == 'sales' else 'record'
        items = SALES_ACCOUNTS if kind == 'lead' else DEMO_ITEMS[name]
        records = []
        for index, owner in enumerate(owners):
            index %= len(DECISIONS)
            created = today - timedelta(days=18 + index)
            due = today + timedelta(days=(-3, 3, 1, -4, 7, 5, 11, 14)[index])
            closed = today - timedelta(days=4 + index % 3)
            decision = DECISIONS[index]
            if kind == 'lead':
                title = items[index]
                contact = ensure_contact(connection, name, department, owner['id'], title, index)
                record = add_sales_lead(connection, owner['id'], title, contact, created, due, closed, index)
            else:
                title, partner = items[index % len(items)]
                title += ' · service improvement' if index >= len(items) else ' · department review'
                contact = ensure_contact(connection, name, department, owner['id'], partner, index)
                record = add_function_record(connection, name, department, owner['id'], contact, title, created,
                                             due, closed, index)
            add_review_history(connection, department, kind, record, owner['id'], leader['id'], title, decision,
                               created, closed)
            records.append((record, owner['id']))
        add_linked_projects(connection, leader, kind, items[0], records, today)
    link_legacy_contacts(connection)


def link_legacy_contacts(connection):
    connection.execute('''
        UPDATE crm_function_records AS record
        SET contact_id = contact.id
        FROM crm_contacts AS contact
        WHERE record.contact_id IS NULL AND record.department_id = contact.department_id
          AND contact.name = record.counterparty COLLATE NOCASE
          AND record.notes IN ('Fictional Honda demo record.', 'Completed in the previous cycle.')
    ''')


def ensure_contact(connection, name, department, owner, partner, index):
    types = contact_types(name)
    contact_type = types[index % len(types)]
    email = f'{name.replace(" ", "-")}-contact-{index + 1:02d}@honda-demo.example'
    connection.execute('''
        INSERT INTO crm_contacts (department_id, owner_id, name, kind, contact, email, notes)
        VALUES (?, ?, ?, ?, ?, ?, 'Fictional WorkForce partner for the department workflow.')
        ON CONFLICT(department_id, name) DO NOTHING
    ''', (department, owner, partner, contact_type, CONTACT_NAMES[index], email))
    return connection.execute('SELECT * FROM crm_contacts WHERE department_id = ? AND name = ?',
                              (department, partner)).fetchone()


def add_sales_lead(connection, owner, title, contact, created, due, closed, index):
    connection.execute('''
        INSERT INTO customers (company, contact, email, notes)
        VALUES (?, ?, ?, 'Fictional fleet account for the Sales workflow.') ON CONFLICT(company) DO NOTHING
    ''', (title, contact['contact'], contact['email']))
    customer = connection.execute('SELECT id FROM customers WHERE company = ?', (title,)).fetchone()['id']
    stage = SALES_STAGES[index]
    closed_on = closed if stage in ('Won', 'Lost') else None
    lead = connection.execute('''
        INSERT INTO leads (company, contact, email, owner_id, customer_id, value, stage, created_on, closed_on)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    ''', (title, contact['contact'], contact['email'], owner, customer, (450_000 + index * 62_500) * 100,
          stage, created, closed_on)).lastrowid
    connection.execute('''
        INSERT INTO followups (lead_id, due_on, channel, notes, completed_on) VALUES (?, ?, ?, ?, ?)
    ''', (lead, due, ('Call', 'Email', 'Meeting')[index % 3],
          'Review delivery dates and the vehicle shortlist with the fleet coordinator.', closed_on))
    return lead


def add_function_record(connection, name, department, owner, contact, title, created, due, closed, index):
    function = function_for(name)
    status = FINANCE_STATUSES[index] if function.payments else (
        function.stages[0] if DECISIONS[index] != 'Approved' else
        function.closed[0] if index == 3 else function.stages[1])
    amount = (32_000 + index * 17_500) * 100 if function.amount_label else 0
    paid = amount if status == 'Paid' else amount // 2 if status == 'Partially paid' else 0
    closed_on = closed if status in function.closed else None
    record = connection.execute('''
        INSERT INTO crm_function_records (department_id, owner_id, title, category, counterparty, status, amount,
                                          paid_amount, due_on, notes, created_on, closed_on, contact_id)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    ''', (department, owner, title, function.types[index % len(function.types)], contact['name'], status, amount, paid,
          due, 'Fictional work item with a partner, due date and approval history.', created, closed_on, contact['id'])).lastrowid
    if paid:
        connection.execute('''
            INSERT INTO crm_payments (record_id, recorded_by, amount, paid_on, reference) VALUES (?, ?, ?, ?, ?)
        ''', (record, owner, paid, closed + timedelta(days=1) if not closed_on else closed, f'DEMO-FIN-{index + 1:02d}'))
    return record


def add_review_history(connection, department, kind, item, owner, leader, title, decision, created, closed):
    record, lead = (item, None) if kind == 'record' else (None, item)
    requested = created + timedelta(days=2)
    reviewed = closed - timedelta(days=2) if decision != 'Pending' else None
    note = {'Approved': 'Scope and supporting details checked.', 'Rejected': 'Attach the missing supporting document.',
            'Pending': ''}[decision]
    connection.execute('''
        INSERT INTO crm_approvals (department_id, record_id, lead_id, requested_by, requested_at, reason, status,
                                   reviewed_by, reviewed_at, review_note)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    ''', (department, record, lead, owner, f'{requested} 10:15:00', 'Review the scope and supporting documents before proceeding.',
          decision, leader if reviewed else None, f'{reviewed} 14:30:00' if reviewed else None, note))
    events = [(owner, 'Sample record created', f'{created} 09:00:00'),
              (owner, 'Submitted for approval', f'{requested} 10:15:00')]
    if reviewed:
        events.append((leader, f'Approval {decision.lower()}', f'{reviewed} 14:30:00'))
    payment = connection.execute('SELECT paid_on, reference FROM crm_payments WHERE record_id = ?', (record,)).fetchone()
    if payment:
        events.append((owner, f"Payment recorded · {payment['reference']}", f"{payment['paid_on']} 15:00:00"))
    connection.executemany('''
        INSERT INTO crm_record_events (department_id, record_id, lead_id, actor_id, summary, saved_at)
        VALUES (?, ?, ?, ?, ?, ?)
    ''', [(department, record, lead, actor, summary, timestamp) for actor, summary, timestamp in events])
    actor, page, summary, saved_at = ((leader, 'Approvals', f"{decision} · {title}", f'{reviewed} 14:30:00') if reviewed else
                                     (owner, 'Department Records', f"Requested review · {title}", f'{requested} 10:15:00'))
    connection.execute('''
        INSERT INTO workspace_activity (module, department_id, actor_id, page, summary, saved_at)
        VALUES ('CRM', ?, ?, ?, ?, ?)
    ''', (department, actor, page, summary, saved_at))


def add_linked_projects(connection, leader, kind, first_item, records, today):
    subject = 'Fleet account' if kind == 'lead' else first_item[0].split()[0]
    for first in range(0, len(records), 4):
        completed = first != 0
        start = today - timedelta(days=32 + first)
        due = today + timedelta(days=-6 if completed else 18)
        name = f'{subject} portfolio review' if completed else f'{subject} workflow rollout'
        project = connection.execute('''
            INSERT INTO projects (name, owner_id, department_id, start_on, due_on, description)
            VALUES (?, ?, ?, ?, ?, 'Fictional project with milestones linked to department records.')
        ''', (name, leader['id'], leader['department_id'], start, due)).lastrowid
        for index, (record, owner) in enumerate(records[first:first + 4]):
            title = ('Confirm scope and record owner', 'Check supporting information',
                     'Review the outcome with the team', 'Update the handover and next steps')[index]
            task_due = start + (due - start) * (index + 1) // 4
            status = 'Done' if completed else ('Done', 'In progress', 'To do', 'To do')[index]
            task = connection.execute('''
                INSERT INTO tasks (project_id, assignee_id, title, due_on, status, completed_on) VALUES (?, ?, ?, ?, ?, ?)
            ''', (project, owner, title, task_due, status, task_due if status == 'Done' else None)).lastrowid
            record_id, lead_id = (record, None) if kind == 'record' else (None, record)
            connection.execute('INSERT INTO crm_task_details (task_id, milestone, record_id, lead_id) VALUES (?, ?, ?, ?)',
                               (task, index % 2 == 0, record_id, lead_id))
