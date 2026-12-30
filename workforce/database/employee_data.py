from time import time

from workforce.domain import manages_hr, workspace_for


def directory(store, actor):
    if workspace_for(actor['department']) != 'HRMS':
        return []
    return store.all('''
        SELECT e.id, e.name, e.email, COALESCE(NULLIF(d.display_name, ''), d.name) AS department,
               e.title, e.job_level, e.joined_on, e.status,
               COALESCE(NULLIF(e.job_function, ''), NULLIF(d.display_name, ''), d.name) AS job_function,
               p.period, p.basic, p.gross, p.net,
               CASE WHEN access.id IS NULL THEN NULL
                    WHEN e.status = 'Inactive' THEN 'Inactive'
                    WHEN c.employee_id IS NULL THEN 'Not provisioned'
                    WHEN c.locked_until > :now THEN 'Temporarily locked'
                    ELSE 'Active' END AS account_status
        FROM employees e
        JOIN departments d ON d.id = e.department_id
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
