CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS departments (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE COLLATE NOCASE,
    display_name TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS employees (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE COLLATE NOCASE,
    department_id INTEGER NOT NULL REFERENCES departments(id),
    title TEXT NOT NULL,
    job_function TEXT NOT NULL DEFAULT '',
    job_level TEXT NOT NULL DEFAULT 'Employee' CHECK (job_level IN ('Employee', 'Manager', 'VP', 'CXO')),
    joined_on TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'Active' CHECK (status IN ('Active', 'Inactive'))
);

CREATE TABLE IF NOT EXISTS employee_credentials (
    employee_id INTEGER PRIMARY KEY REFERENCES employees(id),
    salt BLOB NOT NULL,
    password_hash BLOB NOT NULL,
    revision INTEGER NOT NULL DEFAULT 1,
    failed_attempts INTEGER NOT NULL DEFAULT 0,
    locked_until INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS account_sessions (
    token_hash BLOB PRIMARY KEY NOT NULL,
    employee_id INTEGER NOT NULL REFERENCES employee_credentials(employee_id) ON DELETE CASCADE,
    module TEXT NOT NULL CHECK (module IN ('CRM', 'HRMS')),
    revision INTEGER NOT NULL,
    expires_at INTEGER NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_account_sessions_expiry ON account_sessions(expires_at);

CREATE TABLE IF NOT EXISTS workspace_activity (
    id INTEGER PRIMARY KEY,
    module TEXT NOT NULL CHECK (module IN ('CRM', 'HRMS')),
    department_id INTEGER NOT NULL REFERENCES departments(id),
    actor_id INTEGER NOT NULL REFERENCES employees(id),
    page TEXT NOT NULL,
    summary TEXT NOT NULL,
    saved_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE INDEX IF NOT EXISTS idx_activity_department ON workspace_activity(module, department_id, id);
CREATE INDEX IF NOT EXISTS idx_activity_actor ON workspace_activity(module, actor_id, id);

CREATE TABLE IF NOT EXISTS attendance (
    employee_id INTEGER NOT NULL REFERENCES employees(id),
    day TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('Present', 'Remote', 'Absent', 'On leave')),
    PRIMARY KEY (employee_id, day)
);

CREATE TABLE IF NOT EXISTS leave_requests (
    id INTEGER PRIMARY KEY,
    employee_id INTEGER NOT NULL REFERENCES employees(id),
    start_on TEXT NOT NULL,
    end_on TEXT NOT NULL CHECK (end_on >= start_on),
    category TEXT NOT NULL CHECK (category IN ('Annual', 'Sick', 'Personal')),
    reason TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'Pending' CHECK (status IN ('Pending', 'Approved', 'Rejected')),
    requested_at TEXT
);

CREATE TABLE IF NOT EXISTS customers (
    id INTEGER PRIMARY KEY,
    company TEXT NOT NULL UNIQUE COLLATE NOCASE,
    contact TEXT NOT NULL DEFAULT '',
    email TEXT NOT NULL DEFAULT '',
    phone TEXT NOT NULL DEFAULT '',
    notes TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS leads (
    id INTEGER PRIMARY KEY,
    company TEXT NOT NULL,
    contact TEXT NOT NULL DEFAULT '',
    email TEXT NOT NULL DEFAULT '',
    owner_id INTEGER NOT NULL REFERENCES employees(id),
    customer_id INTEGER REFERENCES customers(id),
    value INTEGER NOT NULL CHECK (value >= 0),
    stage TEXT NOT NULL CHECK (stage IN ('New', 'Contacted', 'Qualified', 'Proposal', 'Won', 'Lost')),
    created_on TEXT NOT NULL,
    closed_on TEXT,
    CHECK ((stage IN ('Won', 'Lost')) = (closed_on IS NOT NULL))
);

CREATE TABLE IF NOT EXISTS followups (
    id INTEGER PRIMARY KEY,
    lead_id INTEGER NOT NULL REFERENCES leads(id),
    due_on TEXT NOT NULL,
    channel TEXT NOT NULL CHECK (channel IN ('Call', 'Email', 'Meeting')),
    notes TEXT NOT NULL,
    completed_on TEXT
);

CREATE TABLE IF NOT EXISTS projects (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    customer_id INTEGER REFERENCES customers(id),
    owner_id INTEGER NOT NULL REFERENCES employees(id),
    department_id INTEGER NOT NULL REFERENCES departments(id),
    start_on TEXT NOT NULL,
    due_on TEXT NOT NULL CHECK (due_on >= start_on),
    description TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY,
    project_id INTEGER NOT NULL REFERENCES projects(id),
    assignee_id INTEGER NOT NULL REFERENCES employees(id),
    title TEXT NOT NULL,
    due_on TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'To do' CHECK (status IN ('To do', 'In progress', 'Done')),
    completed_on TEXT,
    CHECK ((status = 'Done') = (completed_on IS NOT NULL))
);

CREATE TABLE IF NOT EXISTS payroll (
    id INTEGER PRIMARY KEY,
    employee_id INTEGER NOT NULL REFERENCES employees(id),
    period TEXT NOT NULL,
    employee_name TEXT NOT NULL,
    department_name TEXT NOT NULL,
    basic INTEGER NOT NULL CHECK (basic >= 0),
    hra INTEGER NOT NULL CHECK (hra >= 0),
    allowances INTEGER NOT NULL CHECK (allowances >= 0),
    pf INTEGER NOT NULL CHECK (pf >= 0),
    tax INTEGER NOT NULL CHECK (tax >= 0),
    other INTEGER NOT NULL CHECK (other >= 0),
    gross INTEGER GENERATED ALWAYS AS (basic + hra + allowances) STORED,
    deductions INTEGER GENERATED ALWAYS AS (pf + tax + other) STORED,
    net INTEGER GENERATED ALWAYS AS (gross - deductions) STORED CHECK (net >= 0),
    paid_on TEXT,
    payment_method TEXT NOT NULL DEFAULT '',
    payment_reference TEXT NOT NULL DEFAULT '',
    version INTEGER NOT NULL DEFAULT 1,
    UNIQUE (employee_id, period)
);

CREATE INDEX IF NOT EXISTS idx_attendance_day ON attendance(day);
CREATE INDEX IF NOT EXISTS idx_leave_employee ON leave_requests(employee_id, start_on, end_on);
CREATE INDEX IF NOT EXISTS idx_leads_stage ON leads(stage, closed_on);
CREATE INDEX IF NOT EXISTS idx_followups_lead ON followups(lead_id, due_on);
CREATE INDEX IF NOT EXISTS idx_tasks_project ON tasks(project_id);
CREATE INDEX IF NOT EXISTS idx_tasks_assignee ON tasks(assignee_id);
CREATE INDEX IF NOT EXISTS idx_payroll_period ON payroll(period);
