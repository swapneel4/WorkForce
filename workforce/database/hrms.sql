CREATE TABLE IF NOT EXISTS hr_employee_profiles (
    employee_id INTEGER PRIMARY KEY REFERENCES employees(id),
    manager_id INTEGER REFERENCES employees(id) CHECK (manager_id <> employee_id),
    employment_type TEXT NOT NULL CHECK (employment_type IN ('Full-time', 'Part-time', 'Contract', 'Intern'))
);

CREATE TABLE IF NOT EXISTS hr_employee_history (
    id INTEGER PRIMARY KEY,
    employee_id INTEGER NOT NULL REFERENCES employees(id),
    actor_id INTEGER NOT NULL REFERENCES employees(id),
    field TEXT NOT NULL,
    previous_value TEXT NOT NULL,
    new_value TEXT NOT NULL,
    saved_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);
CREATE INDEX IF NOT EXISTS idx_hr_employee_history ON hr_employee_history(employee_id, id);

CREATE TABLE IF NOT EXISTS hr_holidays (
    day TEXT PRIMARY KEY,
    name TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS hr_leave_allowances (
    year INTEGER NOT NULL,
    category TEXT NOT NULL CHECK (category IN ('Annual', 'Sick', 'Personal')),
    days INTEGER NOT NULL CHECK (days >= 0 AND days <= 366),
    PRIMARY KEY (year, category)
);

CREATE TABLE IF NOT EXISTS hr_attendance_corrections (
    id INTEGER PRIMARY KEY,
    employee_id INTEGER NOT NULL REFERENCES employees(id),
    day TEXT NOT NULL,
    original_status TEXT,
    requested_status TEXT NOT NULL CHECK (requested_status IN ('Present', 'Remote', 'Absent', 'On leave')),
    reason TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'Pending' CHECK (status IN ('Pending', 'Approved', 'Rejected')),
    requested_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    reviewed_at TEXT,
    reviewer_id INTEGER REFERENCES employees(id),
    review_note TEXT NOT NULL DEFAULT ''
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_hr_pending_correction
    ON hr_attendance_corrections(employee_id, day) WHERE status = 'Pending';

CREATE TABLE IF NOT EXISTS hr_lifecycle_cases (
    id INTEGER PRIMARY KEY,
    employee_id INTEGER NOT NULL REFERENCES employees(id),
    kind TEXT NOT NULL CHECK (kind IN ('Onboarding', 'Offboarding')),
    due_on TEXT NOT NULL,
    completed_on TEXT,
    notes TEXT NOT NULL DEFAULT ''
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_hr_open_checklist
    ON hr_lifecycle_cases(employee_id, kind) WHERE completed_on IS NULL;

CREATE TABLE IF NOT EXISTS hr_lifecycle_tasks (
    id INTEGER PRIMARY KEY,
    case_id INTEGER NOT NULL REFERENCES hr_lifecycle_cases(id),
    owner_id INTEGER NOT NULL REFERENCES employees(id),
    title TEXT NOT NULL,
    due_on TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'To do' CHECK (status IN ('To do', 'In progress', 'Done'))
);
CREATE INDEX IF NOT EXISTS idx_hr_checklist_tasks ON hr_lifecycle_tasks(case_id, owner_id);
