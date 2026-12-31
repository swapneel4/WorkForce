CREATE TABLE IF NOT EXISTS hr_onboarding_stages (
    case_id INTEGER NOT NULL REFERENCES hr_lifecycle_cases(id),
    step INTEGER NOT NULL CHECK (step BETWEEN 1 AND 4),
    owner_id INTEGER NOT NULL REFERENCES employees(id),
    completed_by INTEGER REFERENCES employees(id),
    completed_at TEXT,
    event_day TEXT,
    details TEXT NOT NULL DEFAULT '',
    project_id INTEGER REFERENCES projects(id),
    reporting_id INTEGER REFERENCES employees(id),
    task_id INTEGER UNIQUE REFERENCES tasks(id),
    reviewed_by INTEGER REFERENCES employees(id),
    reviewed_at TEXT,
    PRIMARY KEY (case_id, step)
);
CREATE INDEX IF NOT EXISTS idx_hr_onboarding_owner ON hr_onboarding_stages(owner_id);

CREATE TABLE IF NOT EXISTS hr_leave_decisions (
    id INTEGER PRIMARY KEY,
    request_id INTEGER NOT NULL REFERENCES leave_requests(id),
    reviewer_id INTEGER NOT NULL REFERENCES employees(id),
    decision TEXT NOT NULL CHECK (decision IN ('Approved', 'Rejected', 'Pending')),
    note TEXT NOT NULL DEFAULT '',
    decided_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);
CREATE INDEX IF NOT EXISTS idx_hr_leave_decisions ON hr_leave_decisions(request_id, id DESC);

CREATE TABLE IF NOT EXISTS employee_workflow_notifications (
    id INTEGER PRIMARY KEY,
    employee_id INTEGER NOT NULL REFERENCES employees(id),
    kind TEXT NOT NULL CHECK (kind IN ('leave', 'onboarding')),
    reference_id INTEGER NOT NULL,
    title TEXT NOT NULL,
    message TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    read_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_employee_workflow_notifications
    ON employee_workflow_notifications(employee_id, read_at, id DESC);
