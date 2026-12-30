from workforce.domain import TASK_STATUSES, is_executive, manages_hr, workspace_for


_CLIENTS = '''
    SELECT c.id, c.company FROM customers c
    WHERE EXISTS (SELECT 1 FROM projects p WHERE p.customer_id = c.id AND p.department_id = ?)
       OR EXISTS (SELECT 1 FROM leads l JOIN employees e ON e.id = l.owner_id
                  WHERE l.customer_id = c.id AND e.department_id = ?)
       OR (? AND NOT EXISTS (SELECT 1 FROM leads WHERE customer_id = c.id)
             AND NOT EXISTS (SELECT 1 FROM projects WHERE customer_id = c.id))
    ORDER BY c.company
'''


def department_clients(store, person):
    department = person['department_id']
    return store.all(_CLIENTS, (department, department, person['department'].casefold() == 'sales'))


def personal_tasks(store, person):
    return store.all('''
        SELECT t.*, p.name AS project FROM tasks t JOIN projects p ON p.id = t.project_id
        WHERE t.assignee_id = ? AND p.department_id = ? ORDER BY t.due_on, t.id
    ''', (person['id'], person['department_id']))


def search_records(store, person):
    is_hr = workspace_for(person['department']) == 'HRMS'
    has_portfolio = manages_hr(person) if is_hr else is_executive(person)
    if not has_portfolio:
        return [{'title': row['title'], 'detail': f"{row['project']} · {row['status']}"}
                for row in personal_tasks(store, person)]
    department = person['department_id']
    return store.all('''
        SELECT p.name AS title, p.description AS detail FROM projects p WHERE p.department_id = ?
        UNION ALL SELECT t.title, p.name || ' · ' || t.status
        FROM tasks t JOIN projects p ON p.id = t.project_id WHERE p.department_id = ?
        ORDER BY title
    ''', (department, department))


def _actor(connection, person, manage=False):
    actor = connection.execute('''
        SELECT e.*, d.name AS department FROM employees e JOIN departments d ON d.id = e.department_id
        WHERE e.id = ? AND e.department_id = ? AND e.status = 'Active'
    ''', (person['id'], person['department_id'])).fetchone()
    if actor is None:
        raise ValueError('Project access is limited to your department.')
    can_manage = manages_hr(actor) if workspace_for(actor['department']) == 'HRMS' else is_executive(actor)
    if manage and not can_manage:
        raise ValueError('Department leadership can create projects and assign tasks.')
    return actor


def _assignee(connection, employee_id, department, current=None):
    employee = connection.execute('''
        SELECT status FROM employees WHERE id = ? AND department_id = ?
    ''', (employee_id, department)).fetchone()
    if employee is None or (employee['status'] != 'Active' and employee_id != current):
        raise ValueError('Choose an active employee from your department.')


def save_project(store, person, project_id, values):
    name, customer_id, owner_id, start, due, description = values
    if due < start:
        raise ValueError('The deadline must be on or after the start date.')
    with store.connect(write=True) as connection:
        actor = _actor(connection, person, manage=True)
        department = actor['department_id']
        current = None
        if project_id is not None:
            current = connection.execute('SELECT owner_id FROM projects WHERE id = ? AND department_id = ?',
                                         (project_id, department)).fetchone()
            if current is None:
                raise ValueError('This project is outside your department.')
        _assignee(connection, owner_id, department, current['owner_id'] if current else None)
        if customer_id is not None:
            if workspace_for(actor['department']) == 'HRMS':
                raise ValueError('HR projects are internal to the department.')
            clients = connection.execute(_CLIENTS, (department, department, actor['department'].casefold() == 'sales'))
            if all(client['id'] != customer_id for client in clients):
                raise ValueError('Choose a client available to your department.')
        if current is None:
            connection.execute('''
                INSERT INTO projects (name, customer_id, owner_id, start_on, due_on, description, department_id)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            ''', (*values, department))
        else:
            connection.execute('''
                UPDATE projects SET name = ?, customer_id = ?, owner_id = ?, start_on = ?, due_on = ?, description = ?
                WHERE id = ? AND department_id = ?
            ''', (name, customer_id, owner_id, start, due, description, project_id, department))


def save_task(store, person, project_id, task_id, values, today):
    title, assignee_id, due, status = values
    if status not in TASK_STATUSES:
        raise ValueError('Choose a valid task status.')
    with store.connect(write=True) as connection:
        actor = _actor(connection, person, manage=True)
        department = actor['department_id']
        if not connection.execute('SELECT 1 FROM projects WHERE id = ? AND department_id = ?',
                                  (project_id, department)).fetchone():
            raise ValueError('This project is outside your department.')
        current = None
        if task_id is not None:
            current = connection.execute('SELECT * FROM tasks WHERE id = ? AND project_id = ?',
                                         (task_id, project_id)).fetchone()
            if current is None:
                raise ValueError('This task is outside the selected project.')
        _assignee(connection, assignee_id, department, current['assignee_id'] if current else None)

        completed = ((current['completed_on'] if current else None) or today) if status == 'Done' else None
        if current is None:
            connection.execute('''
                INSERT INTO tasks (title, assignee_id, due_on, status, completed_on, project_id) VALUES (?, ?, ?, ?, ?, ?)
            ''', (title, assignee_id, due, status, completed, project_id))
        else:
            connection.execute('''
                UPDATE tasks SET title = ?, assignee_id = ?, due_on = ?, status = ?, completed_on = ? WHERE id = ?
            ''', (title, assignee_id, due, status, completed, task_id))


def update_assigned_task(store, person, task_id, status, today):
    if status not in TASK_STATUSES:
        raise ValueError('Choose a valid task status.')
    with store.connect(write=True) as connection:
        actor = _actor(connection, person)
        updated = connection.execute('''
            UPDATE tasks SET status = ?, completed_on = CASE WHEN ? = 'Done' THEN COALESCE(completed_on, ?) END
            WHERE id = ? AND assignee_id = ? AND project_id IN (SELECT id FROM projects WHERE department_id = ?)
        ''', (status, status, today, task_id, actor['id'], actor['department_id'])).rowcount
        if not updated:
            raise ValueError('This task is not assigned to you in your department.')
