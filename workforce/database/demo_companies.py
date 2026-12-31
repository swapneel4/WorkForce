from datetime import timedelta

from workforce.companies import COMPANIES
from workforce.database import crm_demo_examples
from workforce.database.company_demo_data import DEMO_COMPANIES
from workforce.database.honda import DEPARTMENTS, seed_hr_activity
from workforce.database.honda_hr_examples import seed_hr_examples
from workforce.domain import HR_DEPARTMENT


ROLES = (
    ('CXO', '', 290_000), ('VP', 'Vice President', 178_000), ('Manager', 'Manager', 106_000),
    ('Employee', 'Senior Specialist', 74_000), ('Employee', 'Analyst', 58_000),
    ('Employee', 'Coordinator', 51_000), ('Employee', 'Specialist', 65_000),
    ('Manager', 'Programme Manager', 111_000), ('Employee', 'Associate', 47_000), ('Employee', 'Technician', 55_000),
)


def initialize_demo_company(store, company, today):
    store.initialize(demo=False)
    details, profile = COMPANIES[company], DEMO_COMPANIES[company]
    with store.connect(write=True) as connection:
        current = connection.execute("SELECT value FROM settings WHERE key = 'company'").fetchone()
        if current and current['value'] == company:
            return
        if current or connection.execute('SELECT 1 FROM employees LIMIT 1').fetchone():
            raise ValueError(f'The selected database already contains another workspace. Check the {details.name} data path.')
        connection.executemany('''
            INSERT INTO settings (key, value) VALUES (?, ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value
        ''', [('company', company), ('dataset', f'{details.name} · Fictional demo'), ('mode', 'demo')])
        departments = seed_people(connection, profile, details, today)
        crm_demo_examples.seed_crm_examples(
            connection, departments, today, items_by_department=profile.service_records, accounts=profile.sales_accounts,
            contact_names=tuple(f'{name} {profile.surnames[-1]}' for name in profile.first_names[:8]),
            email_domain=details.email_domain, sales_note=profile.sales_work, deal_value=profile.deal_value,
            sales_project='Helmet dealer' if company == 'shoei' else 'Brake distribution',
        )
        extra_customer_accounts(connection, profile, details)
        seed_projects(connection, departments, profile, today)
        seed_hr_examples(connection, departments, today)


def seed_people(connection, profile, details, today):
    result = {}
    last_month = today.replace(day=1) - timedelta(days=1)
    for index, (department, *_) in enumerate(DEPARTMENTS):
        function = profile.teams[index]
        department_id = connection.execute('INSERT INTO departments (name, display_name) VALUES (?, ?)',
                                           (department, 'Human Resources' if department == HR_DEPARTMENT else function)).lastrowid
        for position, (level, title, basic) in enumerate(ROLES):
            given = profile.first_names[(index * 3 + position) % len(profile.first_names)]
            surname = profile.surnames[index]
            name = f'{given} {surname}'
            title = profile.chief_titles[index] if level == 'CXO' else f'{function} {title}'
            email = f'{given.lower()}.{surname.lower()}@{details.email_domain}'
            joined = today - timedelta(days=2_100 - position * 195 - index * 9)
            employee = connection.execute('''
                INSERT INTO employees (name, email, department_id, title, job_function, job_level, joined_on)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            ''', (name, email, department_id, title, function, level, joined)).lastrowid
            seed_hr_activity(connection, employee, position, name, department, basic * profile.salary_factor // 100,
                             today, last_month)
        result[department.casefold()] = connection.execute('''
            SELECT e.*, d.name AS department FROM employees e JOIN departments d ON d.id = e.department_id
            WHERE d.id = ? ORDER BY e.id
        ''', (department_id,)).fetchall()
    return result


def extra_customer_accounts(connection, profile, details):
    connection.executemany('''
        INSERT INTO customers (company, contact, email, notes)
        VALUES (?, ?, ?, 'Fictional account for the Sales workflow.')
    ''', [(name, f'{profile.first_names[index]} {profile.surnames[-2]}', f'dealer-{index:02d}@{details.email_domain}')
          for index, name in enumerate(profile.sales_accounts[8:], 9)])


def seed_projects(connection, departments, profile, today):
    schedules = (
        (-35, -10, ('Done', 'Done', 'Done', 'Done')),
        (-22, -3, ('Done', 'In progress', 'To do', 'To do')),
        (4, 34, ('To do', 'To do', 'To do', 'To do')),
        (-10, 24, ('Done', 'In progress', 'In progress', 'To do')),
        (-16, 16, ('Done', 'Done', 'In progress', 'To do')),
    )
    for department, team in departments.items():
        leader = team[1]
        if department == HR_DEPARTMENT.casefold():
            names = profile.hr_projects
        elif department == 'sales':
            names = tuple(f'{name} dealer rollout' for name in profile.sales_accounts[:3])
        else:
            names = tuple(f'{title} follow-through' for title, _ in profile.service_records[department][:3])
        for index, (name, schedule) in enumerate(zip(names, schedules)):
            start_offset, due_offset, statuses = schedule
            start, due = today + timedelta(days=start_offset), today + timedelta(days=due_offset)
            project = connection.execute('''
                INSERT INTO projects (name, owner_id, department_id, start_on, due_on, description)
                VALUES (?, ?, ?, ?, ?, ?)
            ''', (name, leader['id'], leader['department_id'], start, due, f'Coordinate the work for {name.lower()}.')).lastrowid
            titles = ('Review requirements', 'Confirm owners and schedule', 'Carry out the work', 'Review and close the handover')
            for offset, (title, status) in enumerate(zip(titles, statuses)):
                assignee = team[2 + (index * len(titles) + offset) % (len(team) - 2)]
                deadline = start + (due - start) * (offset + 1) // len(titles)
                completed = min(today, deadline) if status == 'Done' else None
                connection.execute('''
                    INSERT INTO tasks (project_id, assignee_id, title, due_on, status, completed_on) VALUES (?, ?, ?, ?, ?, ?)
                ''', (project, assignee['id'], title, deadline, status, completed))
