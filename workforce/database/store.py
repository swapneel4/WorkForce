import sqlite3
from contextlib import contextmanager
from datetime import date
from pathlib import Path

from workforce.database import payroll as payroll_data
from workforce.database.activity import record_change
from workforce.database.crm_operations import approval_pending, crm_actor, record_event
from workforce.database.honda import DEPARTMENTS, seed
from workforce.database.honda_expansion import expand_demo
from workforce.database.hr_records import check_leave_allowance, hr_actor, seed_hr_checklists, work_calendar
from workforce.domain import HR_DEPARTMENT


class Store:
    def __init__(self, path):
        self.path = Path(path)

    @contextmanager
    def connect(self, write=False):
        connection = sqlite3.connect(self.path, timeout=10)
        connection.row_factory = sqlite3.Row
        try:
            connection.execute('PRAGMA foreign_keys = ON')
            with connection:
                if write:
                    connection.execute('BEGIN IMMEDIATE')
                yield connection
                if write and connection.total_changes:
                    record_change(connection)
                    connection.execute('''
                        INSERT INTO settings (key, value) VALUES ('workspace_revision', '1')
                        ON CONFLICT(key) DO UPDATE SET value = CAST(settings.value AS INTEGER) + 1
                    ''')
        finally:
            connection.close()

    def initialize(self, demo):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as connection:
            connection.executescript((Path(__file__).with_name('schema.sql')).read_text(encoding='utf-8'))
            connection.executescript((Path(__file__).with_name('hrms.sql')).read_text(encoding='utf-8'))
            connection.executescript((Path(__file__).with_name('payroll.sql')).read_text(encoding='utf-8'))
            connection.executescript((Path(__file__).with_name('function_crm.sql')).read_text(encoding='utf-8'))
            connection.executescript((Path(__file__).with_name('crm_workspace.sql')).read_text(encoding='utf-8'))
        with self.connect(write=True) as connection:
            department_columns = {row['name'] for row in connection.execute('PRAGMA table_info(departments)')}
            if 'display_name' not in department_columns:
                connection.execute("ALTER TABLE departments ADD COLUMN display_name TEXT NOT NULL DEFAULT ''")
            employee_columns = {row['name'] for row in connection.execute('PRAGMA table_info(employees)')}
            if 'job_level' not in employee_columns:
                connection.execute('''
                    ALTER TABLE employees ADD COLUMN job_level TEXT NOT NULL DEFAULT 'Employee'
                    CHECK (job_level IN ('Employee', 'Manager', 'VP', 'CXO'))
                ''')
            if 'job_function' not in employee_columns:
                connection.execute("ALTER TABLE employees ADD COLUMN job_function TEXT NOT NULL DEFAULT ''")
                functions = {department.casefold(): function for department, function, *_ in DEPARTMENTS}
                departments = connection.execute('SELECT id, name FROM departments').fetchall()
                connection.executemany('UPDATE employees SET job_function = ? WHERE department_id = ?', (
                    (functions.get(row['name'].casefold(), row['name']), row['id']) for row in departments
                ))
            leave_columns = {row['name'] for row in connection.execute('PRAGMA table_info(leave_requests)')}
            if 'requested_at' not in leave_columns:
                connection.execute('ALTER TABLE leave_requests ADD COLUMN requested_at TEXT')
            payroll_columns = {row['name'] for row in connection.execute('PRAGMA table_info(payroll)')}
            if 'payment_method' not in payroll_columns:
                connection.execute("ALTER TABLE payroll ADD COLUMN payment_method TEXT NOT NULL DEFAULT ''")
            if 'payment_reference' not in payroll_columns:
                connection.execute("ALTER TABLE payroll ADD COLUMN payment_reference TEXT NOT NULL DEFAULT ''")
            if 'version' not in payroll_columns:
                connection.execute('ALTER TABLE payroll ADD COLUMN version INTEGER NOT NULL DEFAULT 1')
            record_columns = {row['name'] for row in connection.execute('PRAGMA table_info(crm_function_records)')}
            if 'closed_on' not in record_columns:
                connection.execute('ALTER TABLE crm_function_records ADD COLUMN closed_on TEXT')
            if 'contact_id' not in record_columns:
                connection.execute('ALTER TABLE crm_function_records ADD COLUMN contact_id INTEGER REFERENCES crm_contacts(id)')
            project_columns = {row['name'] for row in connection.execute('PRAGMA table_info(projects)')}
            if 'department_id' not in project_columns:
                connection.execute('ALTER TABLE projects ADD COLUMN department_id INTEGER REFERENCES departments(id)')
                connection.execute('''
                    UPDATE projects SET department_id = (SELECT department_id FROM employees WHERE id = projects.owner_id)
                ''')
            connection.execute('CREATE INDEX IF NOT EXISTS idx_projects_department ON projects(department_id)')
            mode = connection.execute("SELECT value FROM settings WHERE key = 'mode'").fetchone()
            if mode is None:
                if demo:
                    seed(connection)
                connection.execute('INSERT INTO settings VALUES (?, ?)', ('mode', 'demo' if demo else 'empty'))
            expand_demo(connection, date.today())
            seed_hr_checklists(connection, date.today())

    def add_first_hr_lead(self, name, email, today):
        with self.connect(write=True) as connection:
            if connection.execute('SELECT 1 FROM employees LIMIT 1').fetchone():
                raise ValueError('This workspace already has an employee roster.')
            connection.execute('INSERT INTO departments (name) VALUES (?) ON CONFLICT(name) DO NOTHING', (HR_DEPARTMENT,))
            connection.execute('''
                INSERT INTO employees (name, email, department_id, title, job_function, job_level, joined_on)
                SELECT ?, ?, id, 'VP of Human Resources', 'People Operations', 'VP', ? FROM departments WHERE name = ?
            ''', (name, email, today, HR_DEPARTMENT))

    def all(self, sql, params=()):
        with self.connect() as connection:
            return [dict(row) for row in connection.execute(sql, params)]

    def one(self, sql, params=()):
        with self.connect() as connection:
            row = connection.execute(sql, params).fetchone()
            return dict(row) if row is not None else None

    def execute(self, sql, params=()):
        with self.connect(write=True) as connection:
            return connection.execute(sql, params).rowcount

    def revision(self):
        row = self.one("SELECT value FROM settings WHERE key = 'workspace_revision'")
        return int(row['value']) if row else 0

    def employees(self):
        return self.all('''
            SELECT e.*, d.name AS department, COALESCE(NULLIF(d.display_name, ''), d.name) AS department_label FROM employees e
            JOIN departments d ON d.id = e.department_id ORDER BY e.name COLLATE NOCASE, e.id
        ''')

    def save_department(self, name, department_id=None):
        with self.connect(write=True) as connection:
            duplicate = connection.execute('''
                SELECT 1 FROM departments WHERE (? IS NULL OR id <> ?)
                  AND (name = ? COLLATE NOCASE OR display_name = ? COLLATE NOCASE)
            ''', (department_id, department_id, name, name)).fetchone()
            if duplicate:
                raise ValueError('That department name is already in use.')
            if department_id is None:
                connection.execute('INSERT INTO departments (name) VALUES (?)', (name,))
            elif not connection.execute('UPDATE departments SET display_name = ? WHERE id = ?', (name, department_id)).rowcount:
                raise ValueError('This department is no longer available.')

    def departments(self):
        return self.all("SELECT id, COALESCE(NULLIF(display_name, ''), name) AS label FROM departments ORDER BY label COLLATE NOCASE")

    @staticmethod
    def check_leave_dates(connection, employee_id, start, end, request_id=None):
        if end < start:
            raise ValueError('The last day must be on or after the first day.')
        overlap = connection.execute('''
            SELECT 1 FROM leave_requests WHERE employee_id = ? AND status <> 'Rejected'
            AND start_on <= ? AND end_on >= ? AND (? IS NULL OR id <> ?)
        ''', (employee_id, end, start, request_id, request_id)).fetchone()
        if overlap:
            raise ValueError('This employee already has a request covering part of those dates.')

    def request_leave(self, employee_id, start, end, category, reason):
        with self.connect(write=True) as connection:
            self.check_leave_dates(connection, employee_id, start, end)
            self.check_workdays(connection, start, end)
            connection.execute('''
                INSERT INTO leave_requests (employee_id, start_on, end_on, category, reason, requested_at)
                VALUES (?, ?, ?, ?, ?, datetime('now', 'localtime'))
            ''', (employee_id, start, end, category, reason))

    def update_leave(self, request_id, employee_scope, start, end, category, reason):
        with self.connect(write=True) as connection:
            request = connection.execute('''
                SELECT employee_id FROM leave_requests WHERE id = ? AND status = 'Pending'
                AND (? IS NULL OR employee_id = ?)
            ''', (request_id, employee_scope, employee_scope)).fetchone()
            if request is None:
                raise ValueError('Choose a pending leave request you can edit.')
            self.check_leave_dates(connection, request['employee_id'], start, end, request_id)
            self.check_workdays(connection, start, end)
            connection.execute('''
                UPDATE leave_requests SET start_on = ?, end_on = ?, category = ?, reason = ? WHERE id = ?
            ''', (start, end, category, reason, request_id))

    def reopen_leave(self, request_id, actor_id):
        with self.connect(write=True) as connection:
            hr_actor(connection, actor_id, leader=True)
            request = connection.execute('''
                SELECT employee_id, start_on, end_on FROM leave_requests WHERE id = ? AND status <> 'Pending'
            ''', (request_id,)).fetchone()
            if request is None:
                raise ValueError('Choose a reviewed leave request.')
            self.check_leave_dates(connection, request['employee_id'], request['start_on'], request['end_on'], request_id)
            connection.execute("UPDATE leave_requests SET status = 'Pending' WHERE id = ?", (request_id,))

    def review_leave(self, request_id, decision, actor_id):
        if decision not in ('Approved', 'Rejected'):
            raise ValueError('Choose Approved or Rejected for the leave request.')
        with self.connect(write=True) as connection:
            hr_actor(connection, actor_id, leader=True)
            request = connection.execute("SELECT * FROM leave_requests WHERE id = ? AND status = 'Pending'",
                                         (request_id,)).fetchone()
            if request is None:
                raise ValueError('This leave request has already been reviewed.')
            if decision == 'Approved':
                check_leave_allowance(connection, request)
            connection.execute('UPDATE leave_requests SET status = ? WHERE id = ?', (decision, request_id))

    @staticmethod
    def check_workdays(connection, start, end):
        if (end - start).days > 366:
            raise ValueError('Choose a leave period no longer than one year.')
        workdays, _ = work_calendar(connection, start, end)
        if not workdays:
            raise ValueError('Choose a date range with at least one working day.')

    def update_lead(self, lead_id, company, contact, email, owner_id, value, stage, actor_id=None, department_id=None,
                    person=None):
        with self.connect(write=True) as connection:
            actor = crm_actor(connection, person) if person is not None else None
            lead = connection.execute('''
                SELECT l.* FROM leads l JOIN employees e ON e.id = l.owner_id
                WHERE l.id = ? AND (? IS NULL OR e.department_id = ?)
            ''', (lead_id, department_id, department_id)).fetchone()
            if lead is None:
                raise ValueError('This lead is no longer available.')
            if actor_id is not None and (lead['owner_id'] != actor_id or owner_id != actor_id):
                raise ValueError('This lead is outside your assigned pipeline.')
            if department_id is not None and not connection.execute('''
                SELECT 1 FROM employees WHERE id = ? AND department_id = ? AND (status = 'Active' OR id = ?)
            ''', (owner_id, department_id, lead['owner_id'])).fetchone():
                raise ValueError('Choose a lead owner from this department.')
            if approval_pending(connection, 'lead', lead_id) and (company, contact, email, value, stage) != tuple(
                    lead[key] for key in ('company', 'contact', 'email', 'value', 'stage')):
                raise ValueError('Lead details and stage are locked while approval is pending.')
            closed_on = None
            customer_id = lead['customer_id'] if lead['company'].casefold() == company.casefold() else None
            if stage in ('Won', 'Lost'):
                closed_on = lead['closed_on'] if lead['stage'] == stage else date.today()
            if stage == 'Won' and customer_id is None:
                connection.execute('''
                    INSERT INTO customers (company, contact, email) VALUES (?, ?, ?)
                    ON CONFLICT(company) DO NOTHING
                ''', (company, contact, email))
                customer_id = connection.execute(
                    'SELECT id FROM customers WHERE company = ?', (company,)
                ).fetchone()['id']
            connection.execute('''
                UPDATE leads SET company = ?, contact = ?, email = ?, owner_id = ?, value = ?,
                stage = ?, closed_on = ?, customer_id = ? WHERE id = ?
            ''', (company, contact, email, owner_id, value, stage, closed_on, customer_id, lead_id))
            if actor is not None:
                summary = f"Stage changed · {lead['stage']} → {stage}" if lead['stage'] != stage else 'Lead updated'
                if lead['owner_id'] != owner_id:
                    summary += ' · Assignee changed'
                record_event(connection, actor, 'lead', lead_id, summary)

    def add_payroll(self, employee_id, period, amounts, *, paid_on=None, actor_id=None, expected_version=None,
                    method='', reference=''):
        payroll_data.save_payslip(self, employee_id, period, amounts, paid_on=paid_on, actor_id=actor_id,
                                  expected_version=expected_version, method=method, reference=reference)

    def complete_payroll(self, payroll_id, period, paid_on, *, actor_id=None, expected_version=None, method='', reference=''):
        payroll_data.complete_payment(self, payroll_id, period, paid_on, actor_id=actor_id,
                                      expected_version=expected_version, method=method, reference=reference)

    def reopen_payroll(self, payroll_id, period, paid_on, *, actor_id=None, expected_version=None, reason=''):
        payroll_data.reopen_payslip(self, payroll_id, period, paid_on, actor_id=actor_id,
                                    expected_version=expected_version, reason=reason)

    def projects(self, department_id=None):
        return self.all('''
            SELECT p.*, e.name AS owner, c.company, COUNT(t.id) AS total_tasks,
                   COUNT(CASE WHEN t.status = 'Done' THEN 1 END) AS done_tasks
            FROM projects p JOIN employees e ON e.id = p.owner_id
            LEFT JOIN customers c ON c.id = p.customer_id LEFT JOIN tasks t ON t.project_id = p.id
            WHERE ? IS NULL OR p.department_id = ?
            GROUP BY p.id ORDER BY p.due_on, p.id
        ''', (department_id, department_id))
