from datetime import timedelta
from pathlib import Path

from workforce.database.crm_operations import add_approval, approval_pending, crm_actor, record_event, scoped_record
from workforce.domain import crm_owner
from workforce.services.crm_functions import FUNCTIONS, function_for


DEMO_ITEMS = {
    'finance': (('Calibration supplier invoice', 'Aster Tooling'), ('Fleet delivery invoice', 'Juniper Mobility'),
                ('Plant travel expense', 'Nashik operations'), ('Packaging materials invoice', 'Cedar Packaging'),
                ('Dealer support invoice', 'Bluehill Motors')),
    'marketing': (('Compact SUV launch', 'Digital media'), ('Dealer campaign review', 'Retail marketing'),
                  ('Regional test-drive event', 'Pune dealers'), ('Quarterly content refresh', 'Brand team'),
                  ('Service awareness event', 'Dealer network')),
    'engineering': (('Brake calibration revision', 'Braking system'), ('Cabin vibration investigation', 'Vehicle dynamics'),
                    ('Cooling assembly validation', 'Thermal management'), ('Harness routing revision', 'Electrical system'),
                    ('Door latch test', 'Body engineering')),
    'manufacturing': (('Body assembly work order', 'Assembly line A'), ('Paint booth inspection', 'Paint shop'),
                       ('Trim station blockage', 'Final assembly'), ('Weld fixture maintenance', 'Body shop'),
                       ('Powertrain line work order', 'Assembly line B')),
    'quality': (('Incoming component audit', 'Receiving'), ('Panel gap nonconformance', 'Body assembly'),
                ('Torque corrective action', 'Final inspection'), ('Supplier quality audit', 'Supplier quality'),
                ('Paint finish verification', 'Paint shop')),
    'supply chain': (('Fastener purchase order', 'Cedar Fasteners'), ('Seat fabric vendor onboarding', 'Bluehill Textiles'),
                     ('Bearing delivery delay', 'Aster Components'), ('Packaging purchase order', 'Juniper Packaging'),
                     ('Electrical connector delivery', 'Meridian Parts')),
    'information technology': (('Dealer portal outage', 'Dealer portal'), ('Reporting account access', 'Analytics workspace'),
                                ('Device management update', 'Endpoint services'), ('Warehouse network incident', 'Plant network'),
                                ('Service desk account request', 'Service portal')),
    'customer service': (('Infotainment warranty claim', 'Juniper Motors'), ('Service appointment complaint', 'Cedar Honda'),
                         ('Maintenance coverage enquiry', 'Bluehill Motors'), ('Battery warranty claim', 'Meridian Auto'),
                         ('Roadside assistance enquiry', 'Aster Motors')),
    'operations': (('Shift handover improvement', 'Factory operations'), ('Warehouse intake issue', 'Receiving dock'),
                   ('Dealer onboarding request', 'Dealer operations'), ('Daily reporting improvement', 'Operations reporting'),
                   ('Inventory handoff review', 'Finished vehicles')),
}


def initialize(store, today):
    with store.connect() as connection:
        connection.executescript(Path(__file__).with_name('function_crm.sql').read_text(encoding='utf-8'))
    with store.connect(write=True) as connection:
        if connection.execute("SELECT 1 FROM settings WHERE key = 'department_crm_seeded'").fetchone():
            return
        dataset = connection.execute("SELECT value FROM settings WHERE key = 'dataset'").fetchone()
        if dataset and dataset['value'].startswith('Honda India'):
            seed(connection, today)
        connection.execute("INSERT INTO settings VALUES ('department_crm_seeded', '1')")


def seed(connection, today, new_employees=None):
    departments = connection.execute('SELECT id, name FROM departments ORDER BY id').fetchall()
    for department in departments:
        key = department['name'].casefold()
        if key not in DEMO_ITEMS:
            continue
        owners = connection.execute('''
            SELECT id FROM employees WHERE department_id = ? AND status = 'Active' ORDER BY id
        ''', (department['id'],)).fetchall()
        function = FUNCTIONS[key]
        records = []
        for index, employee in enumerate(owners):
            if new_employees is not None and employee['id'] not in new_employees:
                continue
            title, party = DEMO_ITEMS[key][index % len(DEMO_ITEMS[key])]
            if index >= len(DEMO_ITEMS[key]):
                title = f'{title} · batch {index // len(DEMO_ITEMS[key]) + 1}'
            category = function.types[index % len(function.types)]
            active_stages = [stage for stage in function.stages if stage not in function.closed]
            status = active_stages[index % len(active_stages)]
            amount = (72_000 + index * 21_000) * 100 if function.amount_label else 0
            paid = amount // 3 if status == 'Partially paid' else 0
            records.append((department['id'], employee['id'], title, category, party, status, amount, paid,
                            today + timedelta(days=index * 4 - 3), 'Fictional Honda demo record.', today - timedelta(days=14)))
            records.append((department['id'], employee['id'], f'{title} · previous cycle', category, party,
                            function.closed[0], amount, amount if function.payments else 0,
                            today - timedelta(days=5 + index), 'Completed in the previous cycle.', today - timedelta(days=25)))
        connection.executemany('''
            INSERT INTO crm_function_records (department_id, owner_id, title, category, counterparty, status,
                                              amount, paid_amount, due_on, notes, created_on)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', records)


def records_for(store, person):
    scope = crm_owner(person)
    return store.all('''
        SELECT r.*, e.name AS owner, EXISTS(SELECT 1 FROM crm_approvals a WHERE a.record_id = r.id
                    AND a.status = 'Pending') AS approval_pending
        FROM crm_function_records r JOIN employees e ON e.id = r.owner_id
        WHERE r.department_id = ? AND (? IS NULL OR r.owner_id = ?) ORDER BY r.due_on, r.id
    ''', (person['department_id'], scope, scope))


def save_record(store, person, record_id, values, today):
    department = person['department_id']
    function = function_for(person['department'])
    values = values.copy()
    if values['category'] not in function.types or values['status'] not in function.stages:
        raise ValueError('Choose a record type and status for this department.')
    with store.connect(write=True) as connection:
        actor = crm_actor(connection, person)
        scope = crm_owner(actor)
        owner_id = values['owner_id']
        if scope is not None and owner_id != scope:
            raise ValueError('Employee access can only manage personally assigned records.')
        owner = connection.execute('SELECT status FROM employees WHERE id = ? AND department_id = ?',
                                   (owner_id, department)).fetchone()
        if owner is None:
            raise ValueError('Choose an assignee from this department.')
        current = scoped_record(connection, actor, 'record', record_id) if record_id is not None else None
        if owner['status'] != 'Active' and (current is None or current['owner_id'] != owner_id):
            raise ValueError('Choose an active assignee.')
        contact_id = values.get('contact_id', current['contact_id'] if current is not None else None)
        if contact_id is not None:
            contact = connection.execute('''
                SELECT c.name FROM crm_contacts c WHERE c.id = :contact AND c.department_id = :department
                  AND (:scope IS NULL OR c.owner_id = :scope OR EXISTS (SELECT 1 FROM crm_function_records r
                       WHERE r.contact_id = c.id AND r.department_id = :department AND r.owner_id = :scope))
            ''', {'contact': contact_id, 'department': department, 'scope': scope}).fetchone()
            if contact is None:
                raise ValueError('Choose a contact available to this department and assignment.')
            if not values['counterparty'] or current is None or current['contact_id'] != contact_id:
                values['counterparty'] = contact['name']
        material = ('title', 'category', 'counterparty', 'amount')
        changed = current is not None and any(values[field] != current[field] for field in material)
        waiting = current is not None and approval_pending(connection, 'record', record_id)
        if waiting and (changed or values['status'] != current['status']):
            raise ValueError('The record details and status are locked while approval is pending.')
        request = False
        paid = current['paid_amount'] if current is not None else 0
        if function.payments:
            if values['amount'] <= 0 or values['amount'] < paid:
                raise ValueError('Enter a positive amount that covers payments already recorded.')
            if values.get('paid_amount', paid) != paid:
                raise ValueError('Record payments from the approved Finance record.')
            if changed and paid:
                raise ValueError('Keep the approved record details after recording a payment.')
            request = current is None or (changed and current['status'] == 'Awaiting payment')
            values['status'] = 'Pending approval' if request else current['status']
        status = values['status']
        previous_status = current['status'] if current is not None else None
        closed_on = (current['closed_on'] if previous_status in function.closed else today) if status in function.closed else None
        params = {**values, 'record_id': record_id, 'department': department, 'today': today,
                  'closed_on': closed_on, 'contact_id': contact_id, 'paid_amount': paid}
        if current is None:
            record_id = connection.execute('''
                INSERT INTO crm_function_records (department_id, owner_id, title, category, counterparty, status,
                                                  amount, paid_amount, due_on, notes, created_on, closed_on, contact_id)
                VALUES (:department, :owner_id, :title, :category, :counterparty, :status,
                        :amount, :paid_amount, :due_on, :notes, :today, :closed_on, :contact_id)
            ''', params).lastrowid
            record_event(connection, actor, 'record', record_id, f'Record created · {status}')
        else:
            connection.execute('''
                UPDATE crm_function_records SET owner_id = :owner_id, title = :title, category = :category,
                    counterparty = :counterparty, status = :status, amount = :amount, paid_amount = :paid_amount,
                    due_on = :due_on, notes = :notes, closed_on = :closed_on, contact_id = :contact_id
                    WHERE id = :record_id AND department_id = :department
            ''', params)
            summary = f'Status changed · {previous_status} → {status}' if previous_status != status else 'Record updated'
            if current['owner_id'] != owner_id:
                summary += ' · Assignee changed'
            record_event(connection, actor, 'record', record_id, summary)
        if request:
            add_approval(connection, actor, 'record', record_id, f"Review {values['category'].lower()} before recording payment.")
