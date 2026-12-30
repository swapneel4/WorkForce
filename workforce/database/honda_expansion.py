from datetime import timedelta

from workforce.database.department_crm import seed as seed_department_records
from workforce.database.honda import DEPARTMENTS, seed_hr_activity
from workforce.database.honda_crm_examples import seed_crm_examples
from workforce.database.honda_hr_examples import seed_hr_examples
from workforce.domain import HR_DEPARTMENT


EXTRA_NAMES = {
    HR_DEPARTMENT: ('Saanvi', 'Rohan', 'Tanvi', 'Yash', 'Ishita'),
    'Sales': ('Nisha', 'Karan', 'Anika', 'Ritvik', 'Dhruv'),
    'Marketing': ('Anaya', 'Mitali', 'Chirag', 'Lina', 'Vivaan'),
    'Finance': ('Pranav', 'Keira', 'Malika', 'Sahil', 'Jhanvi'),
    'Engineering': ('Aditi', 'Tanay', 'Nivaan', 'Zara', 'Naitik'),
    'Manufacturing': ('Rachit', 'Sneha', 'Avi', 'Lavanya', 'Atharv'),
    'Quality': ('Ishani', 'Tejas', 'Neeraj', 'Diya', 'Mihir'),
    'Supply Chain': ('Nandini', 'Eshan', 'Siddharth', 'Aditi', 'Neil'),
    'Information Technology': ('Niyati', 'Rituraj', 'Rhea', 'Shaan', 'Anirudh'),
    'Customer Service': ('Kavya', 'Sofia', 'Arjun', 'Reyansh', 'Vihan'),
    'Operations': ('Raina', 'Tia', 'Aniket', 'Varun', 'Ruhi'),
}

CLIENTS = (
    ('Bluecrest Fleet Services', 'Simran Anand', 'Regional leasing fleet'),
    ('Monsoon Delivery Co', 'Kartik Oberoi', 'Last-mile delivery vehicles'),
    ('Orchard Road Mobility', 'Shreya Shah', 'Dealership fleet expansion'),
    ('Skybridge Vehicle Rentals', 'Rohan Joshi', 'Corporate mobility programme'),
    ('Copperleaf Industrial Park', 'Megha Arora', 'Staff transportation fleet'),
    ('Daybreak Route Logistics', 'Ishita Sen', 'Light commercial fleet'),
    ('Asterline Campus Transport', 'Aditya Kale', 'Campus mobility services'),
    ('Greenmile Touring Group', 'Trisha Paul', 'Regional touring fleet'),
    ('Ridgeview Field Services', 'Neil Kapoor', 'Field operations vehicle order'),
    ('Lotusway Fleet Partners', 'Anya Mehta', 'Fleet maintenance and replacement'),
)

PROJECTS = (
    ('Sales', 'Fleet handover programme', ('Confirm order quantities', 'Schedule test drives',
                                          'Prepare delivery documents', 'Confirm customer handover')),
    ('Engineering', 'Fleet accessory validation', ('Review installation requirements', 'Prepare validation samples',
                                                    'Run fit and durability checks', 'Release validation notes')),
    ('Manufacturing', 'Regional assembly readiness', ('Confirm line capacity', 'Check fixture availability',
                                                      'Complete pilot build', 'Review build acceptance')),
    ('Supply Chain', 'Regional sourcing transition', ('Review supplier capacity', 'Confirm order allocation',
                                                      'Verify delivery schedule', 'Reconcile first shipment')),
    ('Customer Service', 'Fleet aftercare launch', ('Draft service checklist', 'Brief service advisors',
                                                   'Schedule first fleet inspections', 'Collect handover feedback')),
)

DEPARTMENT_PORTFOLIOS = {
    HR_DEPARTMENT: (
        ('Onboarding checklist refresh', 'Review the new-hire feedback', 'Publish the role-specific checklists'),
        ('Plant supervisor training rollout', 'Confirm supervisor training groups', 'Deliver the coaching workshops'),
        ('Staffing and succession review', 'Map critical positions and successors', 'Review staffing plans with department leads'),
        ('Employee listening survey', 'Draft the department survey questions', 'Launch the survey and collect responses'),
    ),
    'Sales': (
        ('Dealer lead routing refresh', 'Audit enquiry response times', 'Publish updated dealer routing rules'),
        ('Regional fleet renewals', 'Identify accounts nearing renewal', 'Send revised proposals to fleet customers'),
        ('Test-drive booking pilot', 'Confirm showroom participation', 'Roll out the shared booking calendar'),
        ('Certified used vehicle launch', 'Select the initial dealer sites', 'Brief sales teams on trade-in criteria'),
    ),
    'Marketing': (
        ('City showroom launch campaign', 'Review launch messaging and artwork', 'Release the showroom launch assets'),
        ('Owner loyalty email series', 'Segment customers by vehicle age', 'Schedule the renewal and service emails'),
        ('Hybrid mobility awareness campaign', 'Review hybrid education topics', 'Publish the explainer videos and dealer kits'),
        ('Auto expo content programme', 'Plan the exhibitor content calendar', 'Prepare event signage and media briefing notes'),
    ),
    'Finance': (
        ('Dealer reimbursement reconciliation', 'Match claims against dealer invoices', 'Close outstanding reimbursement discrepancies'),
        ('Supplier invoice exception review', 'Prioritise unresolved supplier invoices', 'Validate credit notes and payment corrections'),
        ('Quarterly cost forecast', 'Collect the departmental spending estimates', 'Consolidate the forecast for review'),
        ('Fixed asset audit preparation', 'Reconcile equipment tags with the asset register', 'Schedule the site inventory checks'),
    ),
    'Engineering': (
        ('Cabin noise reduction validation', 'Compare baseline cabin noise readings', 'Review road-test results and trim changes'),
        ('Infotainment compatibility checks', 'Select devices for the compatibility matrix', 'Run and document the pairing tests'),
        ('Battery enclosure durability study', 'Confirm environmental test conditions', 'Run the enclosure vibration and sealing checks'),
        ('Rear camera calibration refresh', 'Specify the calibration acceptance criteria', 'Validate revised settings across vehicle trims'),
    ),
    'Manufacturing': (
        ('Assembly line tool verification', 'Audit torque tools and maintenance records', 'Verify calibration at key workstations'),
        ('Paint booth changeover improvements', 'Measure baseline colour changeover times', 'Trial the revised cleaning sequence'),
        ('Line-side material flow pilot', 'Map replenishment routes across shifts', 'Pilot the revised delivery sequence'),
        ('Welding cell maintenance upgrade', 'Book downtime for the maintenance window', 'Replace worn fixtures and verify alignment'),
    ),
    'Quality': (
        ('Incoming parts inspection update', 'Review supplier nonconformance trends', 'Approve revised inspection checklists'),
        ('Warranty defect follow-up', 'Identify the recurring component defects', 'Verify corrective actions with component owners'),
        ('Final inspection audit cycle', 'Select vehicles for the audit sample', 'Document final inspection findings and actions'),
        ('Supplier traceability drill', 'Select the component lots for the drill', 'Run a simulated trace from vehicle to supplier'),
    ),
    'Supply Chain': (
        ('Spare parts replenishment review', 'Verify fast-moving part demand', 'Adjust reorder points for high-volume warehouses'),
        ('Packaging return recovery', 'Check outstanding returnable containers', 'Confirm the revised collection schedule with suppliers'),
        ('Regional freight route review', 'Compare carrier performance across routes', 'Pilot the routing changes on selected lanes'),
        ('Alternate component sourcing', 'Shortlist suppliers for critical components', 'Validate lead times and trial order readiness'),
    ),
    'Information Technology': (
        ('Service desk knowledge base refresh', 'Collect recurring help desk requests', 'Publish reviewed troubleshooting guides'),
        ('Endpoint inventory reconciliation', 'Compare device registers with site inventories', 'Resolve unassigned device records'),
        ('Dealer network monitoring rollout', 'Map dealer connectivity targets', 'Enable alerts and test incident notifications'),
        ('Disaster recovery rehearsal', 'Select applications for the recovery exercise', 'Run the restore and verify recovery timings'),
    ),
    'Customer Service': (
        ('Service appointment reminder pilot', 'Review no-show patterns at pilot dealers', 'Activate the appointment reminder schedule'),
        ('Warranty claim backlog review', 'Sort open claims by age and missing details', 'Follow up with dealerships on incomplete claims'),
        ('Roadside assistance feedback review', 'Collect customer feedback from recent calls', 'Review handoff issues with roadside partners'),
        ('Service advisor knowledge programme', 'Identify common customer service questions', 'Deliver product and warranty training modules'),
    ),
    'Operations': (
        ('Site handover checklist standardisation', 'Compare handover procedures at each site', 'Publish a shared handover checklist'),
        ('Facilities maintenance schedule review', 'Prioritise the outstanding maintenance requests', 'Agree the updated service calendar'),
        ('Operational KPI reporting rollout', 'Confirm weekly reporting definitions with site leads', 'Train departments on the consolidated scorecard'),
        ('Business continuity table-top exercise', 'Confirm disruption scenarios and participants', 'Facilitate the exercise and log recovery actions'),
    ),
}

PORTFOLIO_SCHEDULES = (
    (-58, -38, ('Done', 'Done', 'Done', 'Done')),
    (-36, -17, ('Done', 'In progress', 'To do', 'To do')),
    (-24, 30, ('Done', 'Done', 'In progress', 'To do')),
    (24, 58, ('To do', 'To do', 'To do', 'To do')),
)


def expand_demo(connection, today):
    dataset = connection.execute("SELECT value FROM settings WHERE key = 'dataset'").fetchone()
    if not dataset or not dataset['value'].startswith('Honda India'):
        return
    if not connection.execute("SELECT 1 FROM settings WHERE key = 'honda_expanded_roster_v1'").fetchone():
        new_employees = expand_roster(connection, today)
        customers = add_clients(connection, today)
        add_projects(connection, customers, today)
        if connection.execute("SELECT 1 FROM settings WHERE key = 'department_crm_seeded' AND value = '1'").fetchone():
            seed_department_records(connection, today, new_employees=new_employees)
        connection.execute("INSERT INTO settings VALUES ('honda_expanded_roster_v1', '1')")
    if not connection.execute("SELECT 1 FROM settings WHERE key = 'honda_department_portfolios_v1'").fetchone():
        add_department_portfolios(connection, today)
        connection.execute("INSERT INTO settings VALUES ('honda_department_portfolios_v1', '1')")
    if not connection.execute("SELECT 1 FROM settings WHERE key = 'department_crm_seeded'").fetchone():
        seed_department_records(connection, today)
        connection.execute("INSERT INTO settings VALUES ('department_crm_seeded', '1')")
    if not connection.execute("SELECT 1 FROM settings WHERE key = 'honda_workspace_examples_v1'").fetchone():
        mode = connection.execute("SELECT value FROM settings WHERE key = 'mode'").fetchone()
        if mode and mode['value'] == 'demo':
            seed_workspace_examples(connection, today)
            connection.execute("INSERT INTO settings VALUES ('honda_workspace_examples_v1', '1')")


def seed_workspace_examples(connection, today):
    people = connection.execute('''
        SELECT e.*, d.name AS department FROM employees e JOIN departments d ON e.department_id = d.id
        WHERE e.status = 'Active' AND e.email LIKE '%@honda-demo.example' ORDER BY d.id, e.id
    ''')
    departments = {}
    for person in people:
        departments.setdefault(person['department'].casefold(), []).append(person)
    seed_crm_examples(connection, departments, today)
    seed_hr_examples(connection, departments, today)


def expand_roster(connection, today):
    prior_month = today.replace(day=1) - timedelta(days=1)
    new_employees = set()
    for department, function, _, _, _, surname in DEPARTMENTS:
        row = connection.execute('''
            SELECT d.id, COUNT(e.id) AS active FROM departments d LEFT JOIN employees e
            ON e.department_id = d.id AND e.status = 'Active' WHERE d.name = ? GROUP BY d.id
        ''', (department,)).fetchone()
        if row is None:
            continue
        roles = (('Employee', 'Analyst', 56_000), ('Employee', 'Coordinator', 48_000),
                 ('Manager', 'Delivery Manager', 110_000), ('Employee', 'Senior Specialist', 71_000),
                 ('Employee', 'Associate', 45_000))
        target = max(10 - row['active'], 0)
        added = 0
        for index, (given, (level, title, basic)) in enumerate(zip(EXTRA_NAMES[department], roles)):
            if added >= target:
                break
            name = f'{given} {surname}'
            email = f'{given.lower()}.{surname.lower()}@honda-demo.example'
            cursor = connection.execute('''
                INSERT INTO employees (name, email, department_id, title, job_function, job_level, joined_on)
                VALUES (?, ?, ?, ?, ?, ?, ?) ON CONFLICT(email) DO NOTHING
            ''', (name, email, row['id'], f'{function} {title}', function, level, today - timedelta(days=180 + index * 78)))
            if cursor.rowcount:
                new_employees.add(cursor.lastrowid)
                added += 1
                seed_hr_activity(connection, cursor.lastrowid, index + 5, name, department, basic, today, prior_month)
    return new_employees


def add_clients(connection, today):
    owners = active_department_members(connection, 'Sales')
    customers = []
    for index, (company, contact, activity) in enumerate(CLIENTS):
        email = f'fleet-client-{index + 1:02d}@honda-demo.example'
        connection.execute('''
            INSERT INTO customers (company, contact, email, notes) VALUES (?, ?, ?, ?)
            ON CONFLICT(company) DO NOTHING
        ''', (company, contact, email, f'Fictional Honda client. {activity}.'))
        customer = connection.execute('SELECT id FROM customers WHERE company = ?', (company,)).fetchone()['id']
        customers.append(customer)
        if not owners:
            continue
        stage = ('Qualified', 'Proposal', 'Won', 'Contacted', 'New')[index % 5]
        created = today - timedelta(days=12 + index)
        lead = connection.execute('''
            INSERT INTO leads (company, contact, email, owner_id, customer_id, value, stage, created_on, closed_on)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (company, contact, email, owners[index % len(owners)], customer, (680_000 + index * 215_000) * 100,
              stage, created, today - timedelta(days=2) if stage == 'Won' else None)).lastrowid
        connection.execute('''
            INSERT INTO followups (lead_id, due_on, channel, notes) VALUES (?, ?, ?, ?)
        ''', (lead, today + timedelta(days=index - 2), 'Call' if index % 2 else 'Email', f'Follow up about {activity.lower()}.'))
    return customers


def add_projects(connection, customers, today):
    for index, (department, name, tasks) in enumerate(PROJECTS):
        members = active_department_members(connection, department)
        if not members:
            continue
        project = connection.execute('''
            INSERT INTO projects (name, customer_id, owner_id, department_id, start_on, due_on, description)
            SELECT ?, ?, id, department_id, ?, ?, ? FROM employees WHERE id = ?
        ''', (name, customers[index], today - timedelta(days=16), today + timedelta(days=20 + index),
              f'Fictional Honda project led by {department}.', members[0])).lastrowid
        schedule = (-6, -2, 4, 10)
        statuses = ('Done', 'Done', 'In progress', 'To do')
        connection.executemany('''
            INSERT INTO tasks (project_id, assignee_id, title, due_on, status, completed_on) VALUES (?, ?, ?, ?, ?, ?)
        ''', [(project, members[(position + 1) % len(members)], title, today + timedelta(days=offset), status,
               today + timedelta(days=offset - 1) if status == 'Done' else None)
              for position, (title, offset, status) in enumerate(zip(tasks, schedule, statuses))])


def add_department_portfolios(connection, today):
    for department_offset, (department, projects) in enumerate(DEPARTMENT_PORTFOLIOS.items()):
        members = active_department_members(connection, department)
        if not members:
            continue
        for index, ((name, planning, delivery), (start_offset, due_offset, statuses)) in enumerate(
            zip(projects, PORTFOLIO_SCHEDULES)
        ):
            start = today + timedelta(days=start_offset)
            due = today + timedelta(days=due_offset + department_offset)
            owner = members[index % min(2, len(members))]
            project = connection.execute('''
                INSERT INTO projects (name, owner_id, department_id, start_on, due_on, description)
                SELECT :name, e.id, e.department_id, :start, :due, :description FROM employees e
                WHERE e.id = :owner AND NOT EXISTS (
                    SELECT 1 FROM projects p WHERE p.department_id = e.department_id AND p.name = :name COLLATE NOCASE
                )
            ''', {'name': name, 'owner': owner, 'start': start, 'due': due, 'description': f'{planning}. {delivery}.'})
            if not project.rowcount:
                continue
            milestones = (planning, 'Confirm milestones and owners', delivery, 'Review results and record next steps')
            tasks = []
            for position, (title, status) in enumerate(zip(milestones, statuses)):
                assignee = members[(index * len(milestones) + position + 1) % len(members)]
                task_due = start + (due - start) * (position + 1) // len(milestones)
                completed = min(today, task_due - timedelta(days=1)) if status == 'Done' else None
                tasks.append((project.lastrowid, assignee, title, task_due, status, completed))
            connection.executemany('''
                INSERT INTO tasks (project_id, assignee_id, title, due_on, status, completed_on)
                VALUES (?, ?, ?, ?, ?, ?)
            ''', tasks)


def active_department_members(connection, department):
    rows = connection.execute('''
        SELECT e.id FROM employees e JOIN departments d ON d.id = e.department_id
        WHERE d.name = ? AND e.status = 'Active'
        ORDER BY CASE e.job_level WHEN 'Manager' THEN 0 WHEN 'Employee' THEN 1 ELSE 2 END, e.id
    ''', (department,)).fetchall()
    return [row['id'] for row in rows]
