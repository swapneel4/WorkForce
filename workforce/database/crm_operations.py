from workforce.domain import STAGES, crm_owner, is_executive, workspace_for
from workforce.services.crm_functions import function_for, is_sales


def crm_actor(connection, person, *, leader=False):
    actor = connection.execute('''
        SELECT e.*, d.name AS department FROM employees e JOIN departments d ON d.id = e.department_id
        WHERE e.id = ? AND e.department_id = ? AND e.status = 'Active'
    ''', (person['id'], person['department_id'])).fetchone()
    if actor is None or workspace_for(actor['department']) != 'CRM':
        raise ValueError('This action requires an active account in this CRM department.')
    if leader and not is_executive(actor):
        raise ValueError('The department VP or CXO must review this request.')
    return actor


def _record_ids(kind, item_id):
    if kind == 'lead':
        return None, item_id
    if kind == 'record':
        return item_id, None
    raise ValueError('Choose a valid CRM record.')


def scoped_record(connection, actor, kind, item_id):
    is_lead = kind == 'lead'
    if kind not in ('lead', 'record') or is_sales(actor['department']) != is_lead:
        raise ValueError('Choose a record from your CRM function.')
    scope = crm_owner(actor)
    if is_lead:
        query = '''SELECT l.*, e.department_id FROM leads l JOIN employees e ON e.id = l.owner_id
                   WHERE l.id = ? AND e.department_id = ? AND (? IS NULL OR l.owner_id = ?)'''
    else:
        query = '''SELECT * FROM crm_function_records WHERE id = ? AND department_id = ?
                   AND (? IS NULL OR owner_id = ?)'''
    row = connection.execute(query, (item_id, actor['department_id'], scope, scope)).fetchone()
    if row is None:
        raise ValueError('This record is outside your department or assigned work.')
    return row


def record_event(connection, actor, kind, item_id, summary):
    connection.execute('''
        INSERT INTO crm_record_events (department_id, record_id, lead_id, actor_id, summary) VALUES (?, ?, ?, ?, ?)
    ''', (actor['department_id'], *_record_ids(kind, item_id), actor['id'], summary))


def record_history(store, person, kind, item_id):
    record_id, lead_id = _record_ids(kind, item_id)
    with store.connect() as connection:
        actor = crm_actor(connection, person)
        scoped_record(connection, actor, kind, item_id)
        return [dict(row) for row in connection.execute('''
            SELECT v.summary, v.saved_at, e.name AS actor FROM crm_record_events v
            JOIN employees e ON e.id = v.actor_id
            WHERE v.department_id = ? AND v.record_id IS ? AND v.lead_id IS ? ORDER BY v.id DESC
        ''', (actor['department_id'], record_id, lead_id))]


def approval_pending(connection, kind, item_id):
    return connection.execute('''
        SELECT 1 FROM crm_approvals WHERE record_id IS ? AND lead_id IS ? AND status = 'Pending'
    ''', _record_ids(kind, item_id)).fetchone() is not None


def add_approval(connection, actor, kind, item_id, reason):
    if approval_pending(connection, kind, item_id):
        raise ValueError('This record already has an approval request awaiting review.')
    connection.execute('''
        INSERT INTO crm_approvals (department_id, record_id, lead_id, requested_by, reason) VALUES (?, ?, ?, ?, ?)
    ''', (actor['department_id'], *_record_ids(kind, item_id), actor['id'], reason))
    record_event(connection, actor, kind, item_id, 'Submitted for approval')


def submit_approval(store, person, kind, item_id, reason):
    reason = reason.strip()
    if not reason or len(reason) > 250:
        raise ValueError('Enter a reason of up to 250 characters.')
    with store.connect(write=True) as connection:
        actor = crm_actor(connection, person)
        row = scoped_record(connection, actor, kind, item_id)
        if kind == 'lead':
            closed = STAGES[-2:]
            status = row['stage']
        else:
            function = function_for(actor['department'])
            closed = ('Paid', 'Partially paid', 'Awaiting payment') if function.payments else function.closed
            status = row['status']
            if function.payments and status == 'Rejected':
                connection.execute("UPDATE crm_function_records SET status = 'Pending approval', closed_on = NULL WHERE id = ?",
                                   (item_id,))
        if status in closed:
            raise ValueError('This record is already closed or has been released for payment.')
        add_approval(connection, actor, kind, item_id, reason)


def approvals_for(store, person):
    return store.all('''
        SELECT a.*, COALESCE(r.title, l.company) AS title, COALESCE(r.category, 'Sales lead') AS category,
               COALESCE(r.status, l.stage) AS record_status, COALESCE(r.amount, l.value) AS amount,
               COALESCE(r.counterparty, l.contact) AS related_to,
               requested.name AS requester, reviewed.name AS reviewer
        FROM crm_approvals a
        LEFT JOIN crm_function_records r ON r.id = a.record_id
        LEFT JOIN leads l ON l.id = a.lead_id LEFT JOIN employees owner ON owner.id = l.owner_id
        JOIN employees requested ON requested.id = a.requested_by LEFT JOIN employees reviewed ON reviewed.id = a.reviewed_by
        WHERE a.department_id = :department AND COALESCE(r.department_id, owner.department_id) = :department
          AND (:scope IS NULL OR COALESCE(r.owner_id, l.owner_id) = :scope)
        ORDER BY a.status <> 'Pending', a.id DESC
    ''', {'department': person['department_id'], 'scope': crm_owner(person)})


def decide_approval(store, person, approval_id, decision, note, next_status, today):
    if decision not in ('Approved', 'Rejected') or len(note.strip()) > 250:
        raise ValueError('Choose a decision and a note of up to 250 characters.')
    if decision == 'Rejected' and not note.strip():
        raise ValueError('Add a short reason when rejecting an approval request.')
    with store.connect(write=True) as connection:
        actor = crm_actor(connection, person, leader=True)
        review = connection.execute('''
            SELECT * FROM crm_approvals WHERE id = ? AND department_id = ? AND status = 'Pending'
        ''', (approval_id, actor['department_id'])).fetchone()
        if review is None:
            raise ValueError('This request has already been reviewed or is outside your department.')
        kind, item_id = ('lead', review['lead_id']) if review['lead_id'] else ('record', review['record_id'])
        row = scoped_record(connection, actor, kind, item_id)
        status_change = ''
        if kind == 'record':
            function = function_for(actor['department'])
            if function.payments:
                if row['status'] != 'Pending approval' or row['paid_amount']:
                    raise ValueError('This financial record is no longer waiting for approval.')
                next_status = 'Awaiting payment' if decision == 'Approved' else 'Rejected'
            elif decision == 'Rejected':
                next_status = None
            if next_status is not None:
                if next_status not in function.stages:
                    raise ValueError('Choose a status supported by your department.')
                closed_on = (row['closed_on'] or today) if next_status in function.closed else None
                connection.execute('UPDATE crm_function_records SET status = ?, closed_on = ? WHERE id = ?',
                                   (next_status, closed_on, item_id))
                status_change = f' · {next_status}'
        connection.execute('''
            UPDATE crm_approvals SET status = ?, review_note = ?, reviewed_by = ?,
                reviewed_at = datetime('now', 'localtime') WHERE id = ?
        ''', (decision, note.strip(), actor['id'], approval_id))
        record_event(connection, actor, kind, item_id, f'Approval {decision.lower()}{status_change}')


def record_payment(store, person, record_id, amount, paid_on, reference, today, expected_paid):
    reference = reference.strip()
    if amount <= 0 or paid_on > today or len(reference) > 80:
        raise ValueError('Enter a positive payment, a date through today and up to 80 characters for the reference.')
    with store.connect(write=True) as connection:
        actor = crm_actor(connection, person)
        if not function_for(actor['department']).payments:
            raise ValueError('Payments are recorded in Finance.')
        row = scoped_record(connection, actor, 'record', record_id)
        if row['status'] not in ('Awaiting payment', 'Partially paid') or row['paid_amount'] != expected_paid:
            raise ValueError('This record is awaiting approval or its payment balance has changed. Open it again.')
        updated = row['paid_amount'] + amount
        if updated > row['amount']:
            raise ValueError('Payment exceeds the remaining balance.')
        status = 'Paid' if updated == row['amount'] else 'Partially paid'
        connection.execute('''
            INSERT INTO crm_payments (record_id, recorded_by, amount, paid_on, reference) VALUES (?, ?, ?, ?, ?)
        ''', (record_id, actor['id'], amount, paid_on, reference))
        connection.execute('UPDATE crm_function_records SET paid_amount = ?, status = ?, closed_on = ? WHERE id = ?',
                           (updated, status, paid_on if status == 'Paid' else None, record_id))
        record_event(connection, actor, 'record', record_id, f'Payment recorded · INR {amount / 100:,.2f} · {status}')


def payments_for(store, person, record_id):
    with store.connect() as connection:
        actor = crm_actor(connection, person)
        scoped_record(connection, actor, 'record', record_id)
        return [dict(row) for row in connection.execute('''
            SELECT p.*, e.name AS actor FROM crm_payments p JOIN employees e ON e.id = p.recorded_by
            WHERE p.record_id = ? ORDER BY p.id DESC
        ''', (record_id,))]


def contact_choices(store, person):
    return store.all('''
        SELECT c.*, e.name AS owner FROM crm_contacts c JOIN employees e ON e.id = c.owner_id
        WHERE c.department_id = :department AND (:scope IS NULL OR c.owner_id = :scope OR EXISTS (
            SELECT 1 FROM crm_function_records r WHERE r.contact_id = c.id AND r.department_id = c.department_id
              AND r.owner_id = :scope))
        ORDER BY c.name COLLATE NOCASE, c.id
    ''', {'department': person['department_id'], 'scope': crm_owner(person)})


def save_contact(store, person, contact_id, values):
    with store.connect(write=True) as connection:
        actor = crm_actor(connection, person)
        scope = crm_owner(actor)
        if contact_id is None:
            connection.execute('''
                INSERT INTO crm_contacts (department_id, owner_id, name, kind, contact, email, phone, notes)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ''', (actor['department_id'], actor['id'], *values))
        elif not connection.execute('''
            UPDATE crm_contacts SET name = ?, kind = ?, contact = ?, email = ?, phone = ?, notes = ?
            WHERE id = ? AND department_id = ? AND (? IS NULL OR owner_id = ?)
        ''', (*values, contact_id, actor['department_id'], scope, scope)).rowcount:
            raise ValueError('Choose a contact you own or ask a department leader to edit it.')
