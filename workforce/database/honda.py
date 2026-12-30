from datetime import date, timedelta

from workforce.domain import HR_DEPARTMENT, workspace_for


DEPARTMENTS = (
    (HR_DEPARTMENT, 'People Operations', 'Chief Human Resources Officer', 'Workforce planning', ('Mira', 'Ahan', 'Leena', 'Nikhil', 'Avni'), 'Saran'),
    ('Sales', 'Sales', 'Chief Sales Officer', 'Dealer onboarding', ('Tara', 'Veer', 'Reva', 'Arin', 'Kabir'), 'Kohli'),
    ('Marketing', 'Marketing', 'Chief Marketing Officer', 'Campaign launch', ('Siya', 'Ravi', 'Neil', 'Naina', 'Ira'), 'Bedi'),
    ('Finance', 'Finance', 'Chief Financial Officer', 'Budget review', ('Disha', 'Rayan', 'Meera', 'Kunal', 'Anvi'), 'Kapadia'),
    ('Engineering', 'Vehicle Engineering', 'Chief Technology Officer', 'Prototype validation', ('Nila', 'Krish', 'Adil', 'Arya', 'Rehan'), 'Raval'),
    ('Manufacturing', 'Manufacturing', 'Chief Manufacturing Officer', 'Assembly readiness', ('Veda', 'Jai', 'Om', 'Ina', 'Dev'), 'Pal'),
    ('Quality', 'Quality Assurance', 'Chief Quality Officer', 'Quality audit', ('Ria', 'Milan', 'Ishan', 'Sana', 'Naveen'), 'Kapur'),
    ('Supply Chain', 'Supply Chain', 'Chief Supply Chain Officer', 'Supplier review', ('Sara', 'Rishav', 'Ishanvi', 'Zain', 'Mahi'), 'Gera'),
    ('Information Technology', 'IT Operations', 'Chief Information Officer', 'Systems rollout', ('Nova', 'Kian', 'Samir', 'Aarna', 'Ian'), 'Lal'),
    ('Customer Service', 'Customer Service', 'Chief Customer Officer', 'Service training', ('Iva', 'Samar', 'Nehal', 'Zoya', 'Rishi'), 'Batra'),
    ('Operations', 'Business Operations', 'Chief Operating Officer', 'Process improvement', ('Ana', 'Kavir', 'Maya', 'Aarush', 'Kira'), 'Nayar'),
)


def seed(connection):
    today = date.today()
    prior_month = today.replace(day=1) - timedelta(days=1)
    connection.execute("INSERT INTO settings VALUES ('dataset', 'Honda India · Fictional demo')")
    for number, (department, function, chief, project, names, surname) in enumerate(DEPARTMENTS, 1):
        department_id = connection.execute('INSERT INTO departments (name) VALUES (?)', (department,)).lastrowid
        customer = f'{project.split()[0]} Mobility Partners {number:02d}'
        customer_id = None
        if workspace_for(department) == 'CRM':
            customer_id = connection.execute('''
                INSERT INTO customers (company, contact, email, notes) VALUES (?, ?, ?, ?)
            ''', (customer, 'Demo contact', f'contact{number}@mobility.example', 'Fictional Honda demo account')).lastrowid
        project_id = None
        roles = (
            ('CXO', chief, 290_000), ('VP', f'VP of {department}', 185_000),
            ('Manager', f'{function} Manager', 102_000), ('Employee', f'{function} Specialist', 64_000),
            ('Employee', f'{function} Associate', 47_000),
        )
        for position, (given, (level, title, basic)) in enumerate(zip(names, roles)):
            name = f'{given} {surname}'
            employee = connection.execute('''
                INSERT INTO employees (name, email, department_id, title, job_function, job_level, joined_on)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            ''', (name, f'{given.lower()}.{surname.lower()}@honda-demo.example', department_id, title, function, level,
                  today - timedelta(days=1600 - position * 245 - number * 7))).lastrowid
            if project_id is None:
                project_id = connection.execute('''
                    INSERT INTO projects (name, customer_id, owner_id, department_id, start_on, due_on, description)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                ''', (project, customer_id, employee, department_id, today - timedelta(days=42), today + timedelta(days=17 - number),
                      f'Fictional project for the {department} department.')).lastrowid
            seed_activity(connection, employee, position, name, department, basic, customer_id, customer, project_id,
                          today, prior_month)


def seed_activity(connection, employee, position, name, department, basic, customer_id, customer,
                  project_id, today, prior_month):
    seed_hr_activity(connection, employee, position, name, department, basic, today, prior_month)
    if customer_id is not None:
        seed_crm_activity(connection, employee, position, customer_id, customer, today)
    connection.executemany('''
        INSERT INTO tasks (project_id, assignee_id, title, due_on, status, completed_on) VALUES (?, ?, ?, ?, ?, ?)
    ''', [(project_id, employee, 'Review the department checklist', today - timedelta(days=4), 'Done', today - timedelta(days=5)),
          (project_id, employee, 'Update the delivery tracker', today + timedelta(days=position + 1), 'In progress', None)])


def seed_hr_activity(connection, employee, position, name, department, basic, today, prior_month):
    entries = []
    for offset in range(80):
        day = today - timedelta(days=offset)
        if not offset or day.weekday() < 5:
            statuses = ('Absent', 'On leave', 'Remote', 'Remote')
            index = (employee * 3 + offset) % 19
            entries.append((employee, day, statuses[index] if index < len(statuses) else 'Present'))
    connection.executemany('INSERT INTO attendance VALUES (?, ?, ?)', entries)
    connection.execute('''
        INSERT INTO leave_requests (employee_id, start_on, end_on, category, reason, status)
        VALUES (?, ?, ?, 'Annual', ?, ?)
    ''', (employee, today + timedelta(days=position + 3), today + timedelta(days=position + 4),
          'Personal time off', 'Pending' if position % 2 else 'Approved'))
    basic *= 100
    connection.executemany('''
        INSERT INTO payroll (employee_id, period, employee_name, department_name,
                             basic, hra, allowances, pf, tax, other, paid_on)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    ''', [(employee, month.strftime('%Y-%m'), name, department, basic, basic * 35 // 100,
           600_000, basic * 10 // 100, basic * 8 // 100, 0, paid)
          for month, paid in ((prior_month, prior_month), (today, today if position > 1 else None))])


def seed_crm_activity(connection, employee, position, customer_id, customer, today):
    lead_id = connection.execute('''
        INSERT INTO leads (company, contact, email, owner_id, value, stage, created_on)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    ''', (f'{customer} · Fleet enquiry {position + 1}', 'Demo contact', f'leads{employee}@mobility.example',
          employee, (950_000 + employee * 31_000) * 100,
          ('Proposal', 'Qualified', 'Contacted', 'New', 'Proposal')[position],
          today - timedelta(days=position + 2))).lastrowid
    connection.execute('''
        INSERT INTO followups (lead_id, due_on, channel, notes) VALUES (?, ?, 'Call', ?)
    ''', (lead_id, today + timedelta(days=position - 1), 'Confirm delivery timeline and vehicle requirements.'))
    closed = today - timedelta(days=position * 12)
    outcome = 'Lost' if position == 4 else 'Won'
    connection.execute('''
        INSERT INTO leads (company, contact, owner_id, value, stage, customer_id, created_on, closed_on)
        VALUES (?, 'Demo contact', ?, ?, ?, ?, ?, ?)
    ''', (customer, employee, (650_000 + employee * 17_000) * 100, outcome,
          customer_id if outcome == 'Won' else None, closed - timedelta(days=20), closed))
