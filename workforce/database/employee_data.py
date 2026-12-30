from time import time

from workforce.database.hr_records import hr_actor, record_history
from workforce.domain import manages_hr, workspace_for


def directory(store, actor):
    if workspace_for(actor['department']) != 'HRMS':
        return []
    return store.all('''
        SELECT e.id, e.name, e.email, COALESCE(NULLIF(d.display_name, ''), d.name) AS department,
               e.title, e.job_level, e.joined_on, e.status,
               profile.manager_id, manager.name AS manager, COALESCE(profile.employment_type, 'Full-time') AS employment_type,
               COALESCE(NULLIF(e.job_function, ''), NULLIF(d.display_name, ''), d.name) AS job_function,
               p.period, p.basic, p.gross, p.net,
               CASE WHEN access.id IS NULL THEN NULL
                    WHEN e.status = 'Inactive' THEN 'Inactive'
                    WHEN c.employee_id IS NULL THEN 'Not provisioned'
                    WHEN c.locked_until > :now THEN 'Temporarily locked'
                    ELSE 'Active' END AS account_status
        FROM employees e
        JOIN departments d ON d.id = e.department_id
        LEFT JOIN hr_employee_profiles profile ON profile.employee_id = e.id
        LEFT JOIN employees manager ON manager.id = profile.manager_id
        LEFT JOIN employees access ON access.id = e.id AND (:manager OR e.id = :actor_id)
        LEFT JOIN employee_credentials c ON c.employee_id = access.id
        LEFT JOIN payroll p ON p.id = (
            SELECT id FROM payroll WHERE employee_id = access.id ORDER BY period DESC LIMIT 1
        )
        ORDER BY e.name COLLATE NOCASE, e.id
    ''', {'manager': manages_hr(actor), 'actor_id': actor['id'], 'now': int(time())})


def salary_history(store, actor, employee_id):
    if workspace_for(actor['department']) != 'HRMS' or (employee_id != actor['id'] and not manages_hr(actor)):
        return []
    return store.all('''
        SELECT period, basic, gross, deductions, net, paid_on
        FROM payroll WHERE employee_id = ? ORDER BY period DESC
    ''', (employee_id,))


_EMPLOYEE_DETAILS = '''
    SELECT e.*, COALESCE(NULLIF(d.display_name, ''), d.name) AS department,
           p.manager_id, COALESCE(m.name, '') AS manager, COALESCE(p.employment_type, 'Full-time') AS employment_type
    FROM employees e JOIN departments d ON d.id = e.department_id
    LEFT JOIN hr_employee_profiles p ON p.employee_id = e.id LEFT JOIN employees m ON m.id = p.manager_id
    WHERE e.id = ?
'''


def employee_details(store, employee_id):
    return store.one(_EMPLOYEE_DETAILS, (employee_id,))


def save_profile(store, actor_id, employee_id, values, manager_id, employment_type):
    with store.connect(write=True) as connection:
        hr_actor(connection, actor_id, leader=True)
        previous = connection.execute(_EMPLOYEE_DETAILS, (employee_id,)).fetchone() if employee_id is not None else None
        if employee_id is not None and previous is None:
            raise ValueError('The employee record is no longer available.')
        if manager_id is not None and (previous is None or previous['manager_id'] != manager_id):
            manager = connection.execute("SELECT id FROM employees WHERE id = ? AND status = 'Active'", (manager_id,)).fetchone()
            if manager is None:
                raise ValueError('Choose an active reporting manager.')
            cycle = connection.execute('''
                WITH RECURSIVE managers(id) AS (
                    SELECT ? UNION SELECT p.manager_id FROM hr_employee_profiles p
                    JOIN managers m ON m.id = p.employee_id WHERE p.manager_id IS NOT NULL
                ) SELECT 1 FROM managers WHERE id = ?
            ''', (manager_id, employee_id)).fetchone()
            if cycle:
                raise ValueError('This reporting assignment would create a management loop.')
        if previous is None:
            employee_id = connection.execute('''
                INSERT INTO employees (name, email, department_id, title, job_function, joined_on, status, job_level)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ''', values).lastrowid
        else:
            connection.execute('''
                UPDATE employees SET name = ?, email = ?, department_id = ?, title = ?, job_function = ?,
                    joined_on = ?, status = ?, job_level = ? WHERE id = ?
            ''', (*values, employee_id))
        connection.execute('''
            INSERT INTO hr_employee_profiles VALUES (?, ?, ?)
            ON CONFLICT(employee_id) DO UPDATE SET manager_id = excluded.manager_id, employment_type = excluded.employment_type
        ''', (employee_id, manager_id, employment_type))
        current = connection.execute(_EMPLOYEE_DETAILS, (employee_id,)).fetchone()
        if previous is None:
            record_history(connection, employee_id, actor_id, 'Employee profile', '', 'Created')
        else:
            fields = {'name': 'Full name', 'email': 'Work email', 'department': 'Department', 'title': 'Job title',
                      'job_function': 'Job function', 'joined_on': 'Joining date', 'status': 'Employment status',
                      'job_level': 'Job level', 'manager': 'Reporting manager', 'employment_type': 'Employment type'}
            for field, label in fields.items():
                record_history(connection, employee_id, actor_id, label, previous[field], current[field])
            if current['status'] == 'Inactive':
                connection.execute('DELETE FROM account_sessions WHERE employee_id = ?', (employee_id,))


def employment_history(store, actor, employee_id):
    if workspace_for(actor['department']) != 'HRMS' or (employee_id != actor['id'] and not manages_hr(actor)):
        return []
    return store.all('''
        SELECT h.*, e.name AS actor FROM hr_employee_history h JOIN employees e ON e.id = h.actor_id
        WHERE h.employee_id = ? ORDER BY h.id DESC
    ''', (employee_id,))
