from datetime import date, timedelta

from workforce.domain import HR_DEPARTMENT, TASK_STATUSES, manages_hr, workspace_for


LEAVE_ALLOWANCES = {'Annual': 18, 'Sick': 10, 'Personal': 5}
ATTENDANCE_STATUSES = ('Present', 'Remote', 'Absent', 'On leave')
EMPLOYMENT_TYPES = ('Full-time', 'Part-time', 'Contract', 'Intern')
CHECKLISTS = {
    'Onboarding': ('Confirm employment details', 'Set up account and equipment', 'Schedule orientation'),
    'Offboarding': ('Complete work handover', 'Collect equipment and access cards', 'Review final payslip'),
}


def hr_actor(connection, actor_id, *, leader=False):
    actor = connection.execute('''
        SELECT e.*, d.name AS department FROM employees e JOIN departments d ON d.id = e.department_id
        WHERE e.id = ? AND e.status = 'Active'
    ''', (actor_id,)).fetchone()
    if actor is None or workspace_for(actor['department']) != 'HRMS' or (leader and not manages_hr(actor)):
        raise ValueError('This action requires HR leadership access.' if leader else 'This action requires an active HR account.')
    return actor


def days_between(start, end):
    return (start + timedelta(days=offset) for offset in range((end - start).days + 1))


def next_month(first):
    return (first.replace(day=28) + timedelta(days=4)).replace(day=1)


def work_calendar(connection, start, end):
    setting = connection.execute("SELECT value FROM settings WHERE key = 'hr_workweek'").fetchone()
    weekdays = {int(day) for day in setting['value'].split(',')} if setting else set(range(5))
    holidays = {date.fromisoformat(row['day']): row['name'] for row in connection.execute(
        'SELECT day, name FROM hr_holidays WHERE day BETWEEN ? AND ?', (start, end))}
    return {day for day in days_between(start, end) if day.weekday() in weekdays and day not in holidays}, holidays


def leave_balances(connection, employee_id, year, *, exclude_id=None):
    first, last = date(year, 1, 1), date(year, 12, 31)
    workdays, _ = work_calendar(connection, first, last)
    allowances = dict(LEAVE_ALLOWANCES)
    allowances.update({row['category']: row['days'] for row in connection.execute(
        'SELECT category, days FROM hr_leave_allowances WHERE year = ?', (year,))})
    balances = {kind: {'category': kind, 'allowance': limit, 'approved': 0, 'pending': 0}
                for kind, limit in allowances.items()}
    for row in connection.execute('''
        SELECT * FROM leave_requests WHERE employee_id = ? AND status IN ('Approved', 'Pending')
          AND start_on <= ? AND end_on >= ? AND (? IS NULL OR id <> ?)
    ''', (employee_id, last, first, exclude_id, exclude_id)):
        start, end = date.fromisoformat(row['start_on']), date.fromisoformat(row['end_on'])
        balances[row['category']][row['status'].lower()] += sum(start <= day <= end for day in workdays)
    for row in balances.values():
        row['available'] = row['allowance'] - row['approved']
    return balances


def check_leave_allowance(connection, request):
    start, end = date.fromisoformat(request['start_on']), date.fromisoformat(request['end_on'])
    workdays, _ = work_calendar(connection, start, end)
    if not workdays:
        raise ValueError('The request does not include a working day.')
    for year in sorted({day.year for day in workdays}):
        used = sum(day.year == year for day in workdays)
        available = leave_balances(connection, request['employee_id'], year, exclude_id=request['id'])[request['category']]['available']
        if used > available:
            raise ValueError(f"{request['category']} leave in {year} needs {used} days. Only {max(0, available)} remain.")


def save_calendar(store, actor_id, weekdays, year, allowances):
    if not weekdays or not set(weekdays) <= set(range(7)):
        raise ValueError('Select at least one working day.')
    with store.connect(write=True) as connection:
        hr_actor(connection, actor_id, leader=True)
        connection.execute("INSERT INTO settings VALUES ('hr_workweek', ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                           (','.join(map(str, sorted(weekdays))),))
        connection.executemany('''
            INSERT INTO hr_leave_allowances (year, category, days) VALUES (?, ?, ?)
            ON CONFLICT(year, category) DO UPDATE SET days = excluded.days
        ''', [(year, category, days) for category, days in allowances.items()])


def save_holiday(store, actor_id, day, name):
    with store.connect(write=True) as connection:
        hr_actor(connection, actor_id, leader=True)
        if name is None:
            connection.execute('DELETE FROM hr_holidays WHERE day = ?', (day,))
        else:
            connection.execute('INSERT INTO hr_holidays VALUES (?, ?) ON CONFLICT(day) DO UPDATE SET name = excluded.name',
                               (day, name))


def leave_rows(store, employee_id=None):
    return store.all('''
        SELECT l.*, e.name FROM leave_requests l JOIN employees e ON e.id = l.employee_id
        WHERE ? IS NULL OR l.employee_id = ?
        ORDER BY CASE l.status WHEN 'Pending' THEN 0 ELSE 1 END, l.start_on DESC, l.id DESC
    ''', (employee_id, employee_id))


def corrections(store, employee_id=None):
    return store.all('''
        SELECT c.*, e.name, reviewer.name AS reviewer FROM hr_attendance_corrections c
        JOIN employees e ON e.id = c.employee_id LEFT JOIN employees reviewer ON reviewer.id = c.reviewer_id
        WHERE ? IS NULL OR c.employee_id = ?
        ORDER BY CASE c.status WHEN 'Pending' THEN 0 ELSE 1 END, c.day DESC, c.id DESC
    ''', (employee_id, employee_id))


def request_correction(store, actor_id, day, status, reason, today):
    with store.connect(write=True) as connection:
        actor = hr_actor(connection, actor_id)
        if not date.fromisoformat(actor['joined_on']) <= day <= today:
            raise ValueError('Choose a date from your joining date through today.')
        current = connection.execute('SELECT status FROM attendance WHERE employee_id = ? AND day = ?',
                                     (actor_id, day)).fetchone()
        original = current['status'] if current else None
        if original == status:
            raise ValueError('Choose a different attendance status.')
        if connection.execute('''
            SELECT 1 FROM hr_attendance_corrections WHERE employee_id = ? AND day = ? AND status = 'Pending'
        ''', (actor_id, day)).fetchone():
            raise ValueError('A correction for this date is already pending.')
        connection.execute('''
            INSERT INTO hr_attendance_corrections (employee_id, day, original_status, requested_status, reason)
            VALUES (?, ?, ?, ?, ?)
        ''', (actor_id, day, original, status, reason))


def write_attendance(connection, employee_id, day, status):
    connection.execute('''
        INSERT INTO attendance (employee_id, day, status) VALUES (?, ?, ?)
        ON CONFLICT(employee_id, day) DO UPDATE SET status = excluded.status
    ''', (employee_id, day, status))


def save_attendance(store, actor_id, employee_id, day, status, today):
    with store.connect(write=True) as connection:
        hr_actor(connection, actor_id, leader=True)
        employee = connection.execute('SELECT joined_on FROM employees WHERE id = ?', (employee_id,)).fetchone()
        if employee is None or not date.fromisoformat(employee['joined_on']) <= day <= today:
            raise ValueError('Choose a date from the employee’s joining date through today.')
        write_attendance(connection, employee_id, day, status)


def review_correction(store, actor_id, request_id, decision, note):
    if decision not in ('Approved', 'Rejected'):
        raise ValueError('Choose Approve or Reject.')
    with store.connect(write=True) as connection:
        hr_actor(connection, actor_id, leader=True)
        request = connection.execute("SELECT * FROM hr_attendance_corrections WHERE id = ? AND status = 'Pending'",
                                     (request_id,)).fetchone()
        if request is None:
            raise ValueError('This correction has already been reviewed.')
        if decision == 'Approved':
            current = connection.execute('SELECT status FROM attendance WHERE employee_id = ? AND day = ?',
                                         (request['employee_id'], request['day'])).fetchone()
            if (current['status'] if current else None) != request['original_status']:
                raise ValueError('Attendance has changed since this request was filed. Reject it and ask for a new request.')
            write_attendance(connection, request['employee_id'], request['day'], request['requested_status'])
        connection.execute('''
            UPDATE hr_attendance_corrections SET status = ?, review_note = ?, reviewer_id = ?,
                reviewed_at = datetime('now', 'localtime') WHERE id = ?
        ''', (decision, note, actor_id, request_id))


def payroll_coverage(store, month):
    return store.all('''
        SELECT e.id, e.name, COALESCE(NULLIF(d.display_name, ''), d.name) AS department,
               p.id AS payslip_id, CASE WHEN p.id IS NULL THEN 'Missing'
                    WHEN p.paid_on IS NULL THEN 'Pending' ELSE 'Completed' END AS status
        FROM employees e JOIN departments d ON d.id = e.department_id
        LEFT JOIN payroll p ON p.employee_id = e.id AND p.period = ?
        WHERE p.id IS NOT NULL OR (e.status = 'Active' AND e.joined_on < ?)
        ORDER BY e.name COLLATE NOCASE, e.id
    ''', (month.strftime('%Y-%m'), next_month(month)))


def record_history(connection, employee_id, actor_id, field, previous, current):
    if previous != current:
        connection.execute('''
            INSERT INTO hr_employee_history (employee_id, actor_id, field, previous_value, new_value)
            VALUES (?, ?, ?, ?, ?)
        ''', (employee_id, actor_id, field, previous, current))


def start_checklist(store, actor_id, employee_id, kind, due_on, notes):
    with store.connect(write=True) as connection:
        hr_actor(connection, actor_id, leader=True)
        if connection.execute('''
            SELECT 1 FROM hr_lifecycle_cases WHERE employee_id = ? AND kind = ? AND completed_on IS NULL
        ''', (employee_id, kind)).fetchone():
            raise ValueError(f'{kind} is already open for this employee.')
        case_id = connection.execute('''
            INSERT INTO hr_lifecycle_cases (employee_id, kind, due_on, notes) VALUES (?, ?, ?, ?)
        ''', (employee_id, kind, due_on, notes)).lastrowid
        connection.executemany('INSERT INTO hr_lifecycle_tasks (case_id, owner_id, title, due_on) VALUES (?, ?, ?, ?)',
                               [(case_id, actor_id, title, due_on) for title in CHECKLISTS[kind]])


def lifecycle_cases(store, actor):
    return store.all('''
        SELECT c.*, e.name, COUNT(t.id) AS tasks, COUNT(CASE WHEN t.status = 'Done' THEN 1 END) AS done
        FROM hr_lifecycle_cases c JOIN employees e ON e.id = c.employee_id
        LEFT JOIN hr_lifecycle_tasks t ON t.case_id = c.id
        WHERE NOT EXISTS (SELECT 1 FROM hr_onboarding_stages s WHERE s.case_id = c.id)
        AND (:manager OR c.employee_id = :actor OR EXISTS (
            SELECT 1 FROM hr_lifecycle_tasks owned WHERE owned.case_id = c.id AND owned.owner_id = :actor)
        )
        GROUP BY c.id ORDER BY c.completed_on IS NOT NULL, c.due_on, c.id
    ''', {'manager': manages_hr(actor), 'actor': actor['id']})


def lifecycle_tasks(store, actor, case):
    personal = None if manages_hr(actor) or actor['id'] == case['employee_id'] else actor['id']
    return store.all('''
        SELECT t.*, e.name AS owner FROM hr_lifecycle_tasks t JOIN employees e ON e.id = t.owner_id
        WHERE t.case_id = ? AND (? IS NULL OR t.owner_id = ?) ORDER BY t.due_on, t.id
    ''', (case['id'], personal, personal))


def update_checklist(store, actor_id, case_id, due_on, notes):
    with store.connect(write=True) as connection:
        hr_actor(connection, actor_id, leader=True)
        if not connection.execute('''
            UPDATE hr_lifecycle_cases SET due_on = ?, notes = ? WHERE id = ? AND completed_on IS NULL
              AND NOT EXISTS (SELECT 1 FROM hr_onboarding_stages WHERE case_id = hr_lifecycle_cases.id)
        ''', (due_on, notes, case_id)).rowcount:
            raise ValueError('Choose an open checklist.')


def save_lifecycle_task(store, actor_id, case_id, task_id, title, owner, due_on, status):
    if status not in TASK_STATUSES:
        raise ValueError('Choose a valid task status.')
    with store.connect(write=True) as connection:
        actor = hr_actor(connection, actor_id)
        case = connection.execute('''
            SELECT * FROM hr_lifecycle_cases WHERE id = ? AND completed_on IS NULL
              AND NOT EXISTS (SELECT 1 FROM hr_onboarding_stages WHERE case_id = hr_lifecycle_cases.id)
        ''', (case_id,)).fetchone()
        if case is None:
            raise ValueError('The checklist is already completed or no longer available.')
        current = connection.execute('SELECT * FROM hr_lifecycle_tasks WHERE id = ? AND case_id = ?',
                                     (task_id, case_id)).fetchone() if task_id is not None else None
        if task_id is not None and current is None:
            raise ValueError('Choose a task from this checklist.')
        if not manages_hr(actor):
            if current is None or current['owner_id'] != actor_id:
                raise ValueError('You can update tasks assigned to you.')
            connection.execute('UPDATE hr_lifecycle_tasks SET status = ? WHERE id = ?', (status, task_id))
            return
        if current is None or owner != current['owner_id']:
            hr_actor(connection, owner)
        if current is None:
            connection.execute('''
                INSERT INTO hr_lifecycle_tasks (case_id, owner_id, title, due_on, status) VALUES (?, ?, ?, ?, ?)
            ''', (case_id, owner, title, due_on, status))
        else:
            connection.execute('UPDATE hr_lifecycle_tasks SET owner_id = ?, title = ?, due_on = ?, status = ? WHERE id = ?',
                               (owner, title, due_on, status, task_id))


def finish_checklist(store, actor_id, case_id, today, deactivate):
    with store.connect(write=True) as connection:
        hr_actor(connection, actor_id, leader=True)
        case = connection.execute('''
            SELECT * FROM hr_lifecycle_cases WHERE id = ? AND completed_on IS NULL
              AND NOT EXISTS (SELECT 1 FROM hr_onboarding_stages WHERE case_id = hr_lifecycle_cases.id)
        ''', (case_id,)).fetchone()
        if case is None:
            raise ValueError('This checklist is already completed or no longer available.')
        if connection.execute("SELECT 1 FROM hr_lifecycle_tasks WHERE case_id = ? AND status <> 'Done'", (case_id,)).fetchone():
            raise ValueError('Complete every task before closing the checklist.')
        employee_id = case['employee_id']
        if deactivate:
            if case['kind'] != 'Offboarding' or employee_id == actor_id:
                raise ValueError('You cannot deactivate your own account or deactivate an employee during onboarding.')
            if connection.execute("UPDATE employees SET status = 'Inactive' WHERE id = ? AND status = 'Active'",
                                  (employee_id,)).rowcount:
                record_history(connection, employee_id, actor_id, 'Employment status', 'Active', 'Inactive')
            connection.execute('DELETE FROM account_sessions WHERE employee_id = ?', (employee_id,))
        connection.execute('UPDATE hr_lifecycle_cases SET completed_on = ? WHERE id = ?', (today, case_id))


def seed_hr_checklists(connection, today):
    enabled = connection.execute("SELECT value FROM settings WHERE key = 'mode'").fetchone()
    if not enabled or enabled['value'] != 'demo' or connection.execute(
            "SELECT 1 FROM settings WHERE key = 'hr_portal_examples'").fetchone():
        return
    roster = connection.execute('''
        SELECT e.id, e.job_level FROM employees e JOIN departments d ON d.id = e.department_id
        WHERE d.name = ? AND e.status = 'Active' AND e.email LIKE '%@honda-demo.example' ORDER BY e.id
    ''', (HR_DEPARTMENT,)).fetchall()
    leader = next((row['id'] for row in roster if row['job_level'] == 'VP'), None)
    staff = [row['id'] for row in roster if row['job_level'] == 'Employee']
    if leader is not None:
        for kind, employee_id in zip(CHECKLISTS, staff):
            due = today + timedelta(days=7)
            case_id = connection.execute('INSERT INTO hr_lifecycle_cases (employee_id, kind, due_on) VALUES (?, ?, ?)',
                                         (employee_id, kind, due)).lastrowid
            connection.executemany('INSERT INTO hr_lifecycle_tasks (case_id, owner_id, title, due_on) VALUES (?, ?, ?, ?)',
                                   [(case_id, employee_id if index == 0 else leader, title, due)
                                    for index, title in enumerate(CHECKLISTS[kind])])
    connection.execute("INSERT INTO settings VALUES ('hr_portal_examples', '1')")
