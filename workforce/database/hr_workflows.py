from datetime import date
from pathlib import Path

from workforce.database.hr_records import check_leave_allowance, hr_actor
from workforce.domain import manages_hr, workspace_for


ONBOARDING_STAGES = ('Onboarding session', 'Training', 'Project allocation', 'Employee feedback')
PROJECT_ROLES = ('Manager', 'VP', 'CXO')


def ensure_schema(store):
    if store.one("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'employee_workflow_notifications'"):
        return
    with store.connect() as connection:
        connection.executescript(Path(__file__).with_name('hr_workflows.sql').read_text(encoding='utf-8'))


def notify(connection, employee_id, kind, reference_id, title, message):
    connection.execute('''
        INSERT INTO employee_workflow_notifications (employee_id, kind, reference_id, title, message)
        VALUES (?, ?, ?, ?, ?)
    ''', (employee_id, kind, reference_id, title, message))


def unread_count(store, employee_id):
    return store.one('''
        SELECT COUNT(*) AS unread FROM employee_workflow_notifications WHERE employee_id = ? AND read_at IS NULL
    ''', (employee_id,))['unread']


def notifications(store, employee_id, *, unread_only):
    return store.all('''
        SELECT * FROM employee_workflow_notifications
        WHERE employee_id = ? AND (? = 0 OR read_at IS NULL) ORDER BY id DESC
    ''', (employee_id, unread_only))


def mark_read(store, employee_id, notification_id=None):
    store.execute('''
        UPDATE employee_workflow_notifications SET read_at = datetime('now', 'localtime')
        WHERE employee_id = ? AND read_at IS NULL AND (? IS NULL OR id = ?)
    ''', (employee_id, notification_id, notification_id))


def leave_history(store, request_id, employee_id):
    return store.all('''
        SELECT d.decision, d.note, d.decided_at, e.name AS reviewer
        FROM hr_leave_decisions d JOIN employees e ON e.id = d.reviewer_id
        JOIN leave_requests l ON l.id = d.request_id
        WHERE d.request_id = ? AND l.employee_id = ? ORDER BY d.id DESC
    ''', (request_id, employee_id))


def _record_leave_decision(connection, request, reviewer, decision, note):
    connection.execute('UPDATE leave_requests SET status = ? WHERE id = ?', (decision, request['id']))
    connection.execute('''
        INSERT INTO hr_leave_decisions (request_id, reviewer_id, decision, note) VALUES (?, ?, ?, ?)
    ''', (request['id'], reviewer['id'], decision, note))
    outcome = 'returned to pending' if decision == 'Pending' else decision.lower()
    period = request['start_on'] if request['start_on'] == request['end_on'] else f"{request['start_on']} to {request['end_on']}"
    subject = f"your {request['category'].lower()} leave request for {period}"
    message = (f"{reviewer['name']} returned {subject} to pending." if decision == 'Pending'
               else f"{reviewer['name']} {outcome} {subject}.")
    notify(connection, request['employee_id'], 'leave', request['id'], f'Leave {outcome}',
           f'{message} {note}' if note else message)


def review_leave(store, request_id, decision, actor_id, note=''):
    note = note.strip()
    if decision not in ('Approved', 'Rejected'):
        raise ValueError('Choose Approve or Reject.')
    if len(note) > 250 or (decision == 'Rejected' and not note):
        raise ValueError('Enter a reason for rejection. Review notes can be up to 250 characters.')
    with store.connect(write=True) as connection:
        reviewer = hr_actor(connection, actor_id, leader=True)
        request = connection.execute(
            "SELECT * FROM leave_requests WHERE id = ? AND status = 'Pending'", (request_id,)
        ).fetchone()
        if request is None:
            raise ValueError('This leave request has already been reviewed.')
        if decision == 'Approved':
            check_leave_allowance(connection, request)
        _record_leave_decision(connection, request, reviewer, decision, note)


def reopen_leave(store, request_id, actor_id):
    with store.connect(write=True) as connection:
        reviewer = hr_actor(connection, actor_id, leader=True)
        request = connection.execute(
            "SELECT * FROM leave_requests WHERE id = ? AND status <> 'Pending'", (request_id,)
        ).fetchone()
        if request is None:
            raise ValueError('Choose a reviewed leave request.')
        store.check_leave_dates(connection, request['employee_id'], request['start_on'], request['end_on'], request_id)
        _record_leave_decision(connection, request, reviewer, 'Pending', '')


def _active_employee(connection, employee_id):
    person = connection.execute('''
        SELECT e.*, d.name AS department FROM employees e JOIN departments d ON d.id = e.department_id
        WHERE e.id = ? AND e.status = 'Active'
    ''', (employee_id,)).fetchone()
    if person is None:
        raise ValueError('Choose an active employee.')
    return person


def _can_allocate(owner, department):
    return manages_hr(owner) or (owner['department_id'] == department and owner['job_level'] in PROJECT_ROLES)


def start_onboarding(store, actor_id, employee_id, due_on, session_owner, trainer, allocator, notes):
    with store.connect(write=True) as connection:
        hr_actor(connection, actor_id, leader=True)
        employee = _active_employee(connection, employee_id)
        hr_actor(connection, session_owner)
        training_owner = _active_employee(connection, trainer)
        if workspace_for(training_owner['department']) != 'HRMS' and training_owner['department_id'] != employee['department_id']:
            raise ValueError('Choose a trainer from HR or the employee’s department.')
        if not _can_allocate(_active_employee(connection, allocator), employee['department_id']):
            raise ValueError('Choose a department manager or an HR leader for project allocation.')
        existing = connection.execute('''
            SELECT id FROM hr_lifecycle_cases WHERE employee_id = ? AND kind = 'Onboarding' AND completed_on IS NULL
        ''', (employee_id,)).fetchone()
        if existing:
            case_id = existing['id']
            if connection.execute('SELECT 1 FROM hr_onboarding_stages WHERE case_id = ?', (case_id,)).fetchone():
                raise ValueError('An onboarding workflow is already open for this employee.')
            connection.execute('''
                UPDATE hr_lifecycle_cases SET due_on = ?, notes = COALESCE(NULLIF(?, ''), notes) WHERE id = ?
            ''', (due_on, notes, case_id))
        else:
            case_id = connection.execute('''
                INSERT INTO hr_lifecycle_cases (employee_id, kind, due_on, notes) VALUES (?, 'Onboarding', ?, ?)
            ''', (employee_id, due_on, notes)).lastrowid
        connection.executemany('INSERT INTO hr_onboarding_stages (case_id, step, owner_id) VALUES (?, ?, ?)', [
            (case_id, step, owner) for step, owner in enumerate((session_owner, trainer, allocator, employee_id), 1)
        ])
        _notify_stage(connection, session_owner, case_id, employee['name'], 1)
        return case_id


def _notify_stage(connection, owner, case_id, name, step):
    stage = ONBOARDING_STAGES[step - 1]
    notify(connection, owner, 'onboarding', case_id, f'Onboarding · {stage}', f'{stage} is ready for {name}.')


def onboarding_cases(store, actor):
    return store.all('''
        SELECT c.*, e.name, e.department_id,
               COUNT(CASE WHEN s.completed_at IS NOT NULL AND (s.step <> 4 OR s.reviewed_at IS NOT NULL) THEN 1 END) AS done,
               MIN(CASE WHEN s.completed_at IS NULL OR (s.step = 4 AND s.reviewed_at IS NULL) THEN s.step END) AS current_step,
               MAX(CASE WHEN s.step = (
                   SELECT MIN(u.step) FROM hr_onboarding_stages u WHERE u.case_id = c.id
                     AND (u.completed_at IS NULL OR (u.step = 4 AND u.reviewed_at IS NULL))
               ) THEN CASE WHEN s.completed_at IS NOT NULL THEN 'HR Management' ELSE owner.name END END) AS current_owner
        FROM hr_lifecycle_cases c JOIN employees e ON e.id = c.employee_id
        JOIN hr_onboarding_stages s ON s.case_id = c.id JOIN employees owner ON owner.id = s.owner_id
        WHERE :leader OR c.employee_id = :actor OR EXISTS (
            SELECT 1 FROM hr_onboarding_stages own WHERE own.case_id = c.id AND own.owner_id = :actor
        )
        GROUP BY c.id ORDER BY c.completed_on IS NOT NULL, c.due_on, c.id DESC
    ''', {'leader': manages_hr(actor), 'actor': actor['id']})


def onboarding_stages(store, actor, case):
    return store.all('''
        SELECT s.step, s.owner_id, owner.name AS owner, s.completed_at, s.reviewed_at,
               CASE WHEN :full OR s.owner_id = :actor THEN finisher.name END AS finisher,
               CASE WHEN :full THEN reviewer.name END AS reviewer,
               CASE WHEN :full OR s.owner_id = :actor THEN s.event_day END AS event_day,
               CASE WHEN :full OR s.owner_id = :actor THEN s.details END AS details,
               CASE WHEN :full OR s.owner_id = :actor THEN p.name END AS project,
               CASE WHEN :full OR s.owner_id = :actor THEN reporting.name END AS reporting
        FROM hr_onboarding_stages s JOIN employees owner ON owner.id = s.owner_id
        LEFT JOIN employees finisher ON finisher.id = s.completed_by
        LEFT JOIN employees reviewer ON reviewer.id = s.reviewed_by
        LEFT JOIN projects p ON p.id = s.project_id LEFT JOIN employees reporting ON reporting.id = s.reporting_id
        WHERE s.case_id = :case AND (:full OR EXISTS (
            SELECT 1 FROM hr_onboarding_stages own WHERE own.case_id = s.case_id AND own.owner_id = :actor
        ))
        ORDER BY s.step
    ''', {'case': case['id'], 'actor': actor['id'], 'full': manages_hr(actor) or actor['id'] == case['employee_id']})


def can_finish_stage(actor, case, stage):
    step = stage['step']
    if step == 4:
        return actor['id'] == case['employee_id']
    if manages_hr(actor):
        return True
    if actor['id'] != stage['owner_id']:
        return False
    in_hr = workspace_for(actor['department']) == 'HRMS'
    if step == 1:
        return in_hr
    if step == 3:
        return _can_allocate(actor, case['department_id'])
    return in_hr or actor['department_id'] == case['department_id']


def _create_allocation(connection, case, project_id, reporting_id, event_day, due_on, today):
    if project_id is None or reporting_id is None or due_on is None:
        raise ValueError('Choose a project, reporting lead and first task deadline.')
    project = connection.execute('SELECT * FROM projects WHERE id = ? AND department_id = ?',
                                 (project_id, case['department_id'])).fetchone()
    if project is None:
        raise ValueError('Choose a project in the employee’s department.')
    reporting = _active_employee(connection, reporting_id)
    if reporting['department_id'] != case['department_id'] or reporting_id == case['employee_id']:
        raise ValueError('Choose a reporting lead in the employee’s department.')
    if not date.fromisoformat(project['start_on']) <= event_day <= due_on <= date.fromisoformat(project['due_on']) or due_on < today:
        raise ValueError('Choose a start date and a task deadline within the project dates. The deadline must be today or later.')
    return connection.execute('''
        INSERT INTO tasks (project_id, assignee_id, title, due_on, status)
        VALUES (?, ?, 'Complete project handover', ?, 'To do')
    ''', (project_id, case['employee_id'], due_on)).lastrowid


def complete_onboarding_stage(store, actor_id, case_id, step, today, event_day, details, *,
                              project_id=None, reporting_id=None, task_due=None):
    details = details.strip()
    if not details or len(details) > 600:
        raise ValueError('Enter the stage details in 600 characters or fewer.')
    if step != 3 and event_day > today:
        raise ValueError('Choose today or an earlier completion date.')
    with store.connect(write=True) as connection:
        actor = _active_employee(connection, actor_id)
        case = connection.execute('''
            SELECT c.*, e.name, e.department_id FROM hr_lifecycle_cases c JOIN employees e ON e.id = c.employee_id
            WHERE c.id = ? AND c.kind = 'Onboarding' AND c.completed_on IS NULL AND e.status = 'Active'
        ''', (case_id,)).fetchone()
        stages = connection.execute('SELECT * FROM hr_onboarding_stages WHERE case_id = ? ORDER BY step',
                                    (case_id,)).fetchall()
        current = next((stage for stage in stages if stage['completed_at'] is None), None)
        if case is None or current is None or current['step'] != step:
            raise ValueError('This stage is no longer the current onboarding action.')
        if not can_finish_stage(actor, case, current):
            raise ValueError('This stage belongs to another employee.')
        if step == 2 and event_day.isoformat() < stages[0]['event_day']:
            raise ValueError('Training cannot be earlier than the onboarding session.')
        if step == 3 and event_day.isoformat() < stages[1]['event_day']:
            raise ValueError('The project start cannot be earlier than training.')
        task = None
        if step == 3:
            task = _create_allocation(connection, case, project_id, reporting_id, event_day, task_due, today)
        connection.execute('''
            UPDATE hr_onboarding_stages SET completed_by = ?, completed_at = datetime('now', 'localtime'),
                event_day = ?, details = ?, project_id = ?, reporting_id = ?, task_id = ?
            WHERE case_id = ? AND step = ?
        ''', (actor_id, event_day, details, project_id, reporting_id, task, case_id, step))
        if step == len(ONBOARDING_STAGES):
            leaders = connection.execute('''
                SELECT e.*, d.name AS department FROM employees e JOIN departments d ON d.id = e.department_id
                WHERE e.status = 'Active' AND e.job_level IN ('VP', 'CXO')
            ''')
            for reviewer in leaders:
                if manages_hr(reviewer):
                    notify(connection, reviewer['id'], 'onboarding', case_id, 'Onboarding feedback ready',
                           f"{case['name']} submitted feedback for HR review.")
        else:
            _notify_stage(connection, stages[step]['owner_id'], case_id, case['name'], step + 1)


def review_onboarding_feedback(store, actor_id, case_id, today):
    with store.connect(write=True) as connection:
        hr_actor(connection, actor_id, leader=True)
        case = connection.execute('''
            SELECT c.employee_id FROM hr_lifecycle_cases c JOIN hr_onboarding_stages s ON s.case_id = c.id
            WHERE c.id = ? AND c.completed_on IS NULL AND s.step = 4
              AND s.completed_at IS NOT NULL AND s.reviewed_at IS NULL
        ''', (case_id,)).fetchone()
        if case is None:
            raise ValueError('Choose an onboarding case with feedback waiting for review.')
        connection.execute('''
            UPDATE hr_onboarding_stages SET reviewed_at = datetime('now', 'localtime'), reviewed_by = ?
            WHERE case_id = ? AND step = 4
        ''', (actor_id, case_id))
        connection.execute('UPDATE hr_lifecycle_cases SET completed_on = ? WHERE id = ?', (today, case_id))
        notify(connection, case['employee_id'], 'onboarding', case_id, 'Onboarding complete',
               'HR reviewed your feedback. All four stages of your onboarding are complete.')
