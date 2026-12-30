CREATE TABLE IF NOT EXISTS crm_contacts (
    id INTEGER PRIMARY KEY,
    department_id INTEGER NOT NULL REFERENCES departments(id),
    owner_id INTEGER NOT NULL REFERENCES employees(id),
    name TEXT NOT NULL COLLATE NOCASE,
    kind TEXT NOT NULL,
    contact TEXT NOT NULL DEFAULT '',
    email TEXT NOT NULL DEFAULT '',
    phone TEXT NOT NULL DEFAULT '',
    notes TEXT NOT NULL DEFAULT '',
    UNIQUE (department_id, name)
);

CREATE TABLE IF NOT EXISTS crm_approvals (
    id INTEGER PRIMARY KEY,
    department_id INTEGER NOT NULL REFERENCES departments(id),
    record_id INTEGER REFERENCES crm_function_records(id),
    lead_id INTEGER REFERENCES leads(id),
    requested_by INTEGER NOT NULL REFERENCES employees(id),
    requested_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    reason TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'Pending' CHECK (status IN ('Pending', 'Approved', 'Rejected')),
    reviewed_by INTEGER REFERENCES employees(id),
    reviewed_at TEXT,
    review_note TEXT NOT NULL DEFAULT '',
    CHECK ((record_id IS NULL) <> (lead_id IS NULL))
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_crm_record_pending_review ON crm_approvals(record_id) WHERE status = 'Pending';
CREATE UNIQUE INDEX IF NOT EXISTS idx_crm_lead_pending_review ON crm_approvals(lead_id) WHERE status = 'Pending';
CREATE INDEX IF NOT EXISTS idx_crm_approvals_department ON crm_approvals(department_id, status, id);

CREATE TABLE IF NOT EXISTS crm_record_events (
    id INTEGER PRIMARY KEY,
    department_id INTEGER NOT NULL REFERENCES departments(id),
    record_id INTEGER REFERENCES crm_function_records(id),
    lead_id INTEGER REFERENCES leads(id),
    actor_id INTEGER NOT NULL REFERENCES employees(id),
    summary TEXT NOT NULL,
    saved_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    CHECK ((record_id IS NULL) <> (lead_id IS NULL))
);
CREATE INDEX IF NOT EXISTS idx_crm_record_events ON crm_record_events(record_id, lead_id, id);

CREATE TABLE IF NOT EXISTS crm_payments (
    id INTEGER PRIMARY KEY,
    record_id INTEGER NOT NULL REFERENCES crm_function_records(id),
    recorded_by INTEGER NOT NULL REFERENCES employees(id),
    amount INTEGER NOT NULL CHECK (amount > 0),
    paid_on TEXT NOT NULL,
    reference TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_crm_payments_record ON crm_payments(record_id, id);
CREATE UNIQUE INDEX IF NOT EXISTS idx_crm_payment_reference
    ON crm_payments(record_id, reference COLLATE NOCASE) WHERE reference <> '';

CREATE TABLE IF NOT EXISTS crm_task_details (
    task_id INTEGER PRIMARY KEY REFERENCES tasks(id),
    milestone INTEGER NOT NULL DEFAULT 0 CHECK (milestone IN (0, 1)),
    record_id INTEGER REFERENCES crm_function_records(id),
    lead_id INTEGER REFERENCES leads(id),
    CHECK (record_id IS NULL OR lead_id IS NULL)
);
