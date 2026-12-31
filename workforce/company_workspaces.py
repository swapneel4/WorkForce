import os
from datetime import date
from functools import cache
from secrets import token_bytes
from threading import Lock

from workforce.companies import COMPANIES, DEFAULT_COMPANY
from workforce.database import accounts
from workforce.database.demo_companies import initialize_demo_company
from workforce.database.honda_workspace_examples import refresh_examples
from workforce.database.store import Store
from workforce.workspace import database_path, open_workspace


_PROVISION_LOCKS = {company: Lock() for company in COMPANIES}


def available_companies():
    return tuple(COMPANIES) if os.environ.get('WORKFORCE_DEMO', '1') != '0' else (DEFAULT_COMPANY,)


@cache
def _open_demo_company(company, path):
    store = Store(path)
    initialize_demo_company(store, company, date.today())
    return store


def company_workspace(company, *, hosted=False):
    if company not in available_companies():
        raise ValueError('Choose one of the available companies.')
    if company == DEFAULT_COMPANY:
        store = open_workspace()
        if hosted and store.one("SELECT 1 FROM settings WHERE key = 'dataset' AND value LIKE 'Honda India%'"):
            if not store.one("SELECT 1 FROM settings WHERE key = 'honda_workspace_examples_v1'"):
                with store.connect(write=True) as connection:
                    refresh_examples(connection, date.today())
            enable_company_login(store, company)
        return store
    with _PROVISION_LOCKS[company]:
        primary = database_path()
        name = f'{primary.stem}.{company}.sqlite3' if os.environ.get('WORKFORCE_DB') else f'{company}_demo.sqlite3'
        store = _open_demo_company(company, primary.with_name(name))
        enable_company_login(store, company)
    return store


def enable_company_login(store, company):
    if store.one("SELECT 1 FROM settings WHERE key = 'sample_login' AND value = 'enabled'"):
        return
    suffix = f"%@{COMPANIES[company].email_domain}"
    people = store.all('''
        SELECT e.id FROM employees e WHERE e.email LIKE ? AND e.status = 'Active'
          AND NOT EXISTS (SELECT 1 FROM employee_credentials c WHERE c.employee_id = e.id)
    ''', (suffix,))
    credentials = []
    for person in people:
        salt = token_bytes(16)
        credentials.append((person['id'], salt, accounts._hash(accounts.SAMPLE_PASSWORD, salt)))
    with store.connect(write=True) as connection:
        connection.executemany('''
            INSERT INTO employee_credentials (employee_id, salt, password_hash) VALUES (?, ?, ?)
            ON CONFLICT(employee_id) DO NOTHING
        ''', credentials)
        connection.execute("INSERT INTO settings VALUES ('sample_login', 'enabled') ON CONFLICT DO NOTHING")


def employee_roster(store, company):
    if company == DEFAULT_COMPANY:
        return accounts.login_roster(store)
    return store.all('''
        SELECT e.name, e.email, e.title, e.job_level, d.name AS department, e.email LIKE ? AS sample_account,
               COALESCE(NULLIF(d.display_name, ''), d.name) AS department_label
        FROM employees e JOIN departments d ON d.id = e.department_id
        JOIN employee_credentials c ON c.employee_id = e.id
        WHERE e.status = 'Active' AND EXISTS (SELECT 1 FROM settings WHERE key = 'sample_login' AND value = 'enabled')
        ORDER BY d.name COLLATE NOCASE, e.name COLLATE NOCASE
    ''', (f"%@{COMPANIES[company].email_domain}",))
