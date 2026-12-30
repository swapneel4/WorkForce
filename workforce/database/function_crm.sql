CREATE TABLE IF NOT EXISTS crm_function_records (
    id INTEGER PRIMARY KEY,
    department_id INTEGER NOT NULL REFERENCES departments(id),
    owner_id INTEGER NOT NULL REFERENCES employees(id),
    title TEXT NOT NULL,
    category TEXT NOT NULL,
    counterparty TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL,
    amount INTEGER NOT NULL DEFAULT 0 CHECK (amount >= 0),
    paid_amount INTEGER NOT NULL DEFAULT 0 CHECK (paid_amount >= 0 AND paid_amount <= amount),
    due_on TEXT NOT NULL,
    notes TEXT NOT NULL DEFAULT '',
    created_on TEXT NOT NULL,
    closed_on TEXT,
    contact_id INTEGER REFERENCES crm_contacts(id)
);

CREATE INDEX IF NOT EXISTS idx_crm_function_scope ON crm_function_records(department_id, owner_id, due_on);
