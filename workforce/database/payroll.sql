CREATE TABLE IF NOT EXISTS salary_structures (
    employee_id INTEGER NOT NULL REFERENCES employees(id),
    effective_period TEXT NOT NULL,
    basic INTEGER NOT NULL CHECK (basic >= 0),
    hra INTEGER NOT NULL CHECK (hra >= 0),
    allowances INTEGER NOT NULL CHECK (allowances >= 0),
    pf INTEGER NOT NULL CHECK (pf >= 0),
    tax INTEGER NOT NULL CHECK (tax >= 0),
    other INTEGER NOT NULL CHECK (other >= 0),
    changed_by INTEGER NOT NULL REFERENCES employees(id),
    saved_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    CHECK (basic + hra + allowances >= pf + tax + other),
    PRIMARY KEY (employee_id, effective_period)
);

CREATE TABLE IF NOT EXISTS payroll_history (
    id INTEGER PRIMARY KEY,
    payroll_id INTEGER NOT NULL REFERENCES payroll(id),
    actor_id INTEGER REFERENCES employees(id),
    action TEXT NOT NULL,
    reason TEXT NOT NULL DEFAULT '',
    previous TEXT,
    current TEXT NOT NULL,
    saved_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);
CREATE INDEX IF NOT EXISTS idx_payroll_history ON payroll_history(payroll_id, id);

CREATE TABLE IF NOT EXISTS payroll_deduction_reviews (
    payroll_id INTEGER NOT NULL REFERENCES payroll(id),
    version INTEGER NOT NULL,
    reviewer_id INTEGER NOT NULL REFERENCES employees(id),
    reviewed_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    PRIMARY KEY (payroll_id, version)
);
