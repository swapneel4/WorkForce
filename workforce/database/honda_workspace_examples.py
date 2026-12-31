from workforce.database.honda_crm_examples import seed_crm_examples
from workforce.database.honda_hr_examples import seed_hr_examples


def refresh_examples(connection, today):
    settings = dict(connection.execute('''
        SELECT key, value FROM settings WHERE key IN ('dataset', 'mode', 'honda_workspace_examples_v1')
    ''').fetchall())
    if (settings.get('mode') != 'demo' or not settings.get('dataset', '').startswith('Honda India')
            or 'honda_workspace_examples_v1' in settings):
        return
    people = connection.execute('''
        SELECT e.*, d.name AS department FROM employees e JOIN departments d ON e.department_id = d.id
        WHERE e.status = 'Active' AND e.email LIKE '%@honda-demo.example' ORDER BY d.id, e.id
    ''')
    departments = {}
    for person in people:
        departments.setdefault(person['department'].casefold(), []).append(person)
    seed_crm_examples(connection, departments, today)
    seed_hr_examples(connection, departments, today)
    connection.execute("INSERT INTO settings VALUES ('honda_workspace_examples_v1', '1')")
