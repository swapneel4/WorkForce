import os
from datetime import date
from functools import cache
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
    with _PROVISION_LOCKS[company]:
        if company == DEFAULT_COMPANY:
            store = open_workspace()
            if hosted and store.one("SELECT 1 FROM settings WHERE key = 'dataset' AND value LIKE 'Honda India%'"):
                if not store.one("SELECT 1 FROM settings WHERE key = 'honda_workspace_examples_v1'"):
                    with store.connect(write=True) as connection:
                        refresh_examples(connection, date.today())
            if hosted or store.one("SELECT 1 FROM settings WHERE key = 'sample_login' AND value = 'enabled'"):
                enable_company_login(store, company)
            return store
        primary = database_path()
        name = f'{primary.stem}.{company}.sqlite3' if os.environ.get('WORKFORCE_DB') else f'{company}_demo.sqlite3'
        store = _open_demo_company(company, primary.with_name(name))
        enable_company_login(store, company)
    return store


def is_demo_workspace(store, company):
    if os.environ.get('WORKFORCE_DEMO', '1') == '0':
        return False
    settings = {row['key']: row['value'] for row in store.all(
        "SELECT key, value FROM settings WHERE key IN ('mode', 'dataset')"
    )}
    return settings.get('mode') == 'demo' and settings.get('dataset') == f'{COMPANIES[company].name} · Fictional demo'


def enable_company_login(store, company):
    if is_demo_workspace(store, company):
        accounts.set_sample_passwords(store, email_suffix=f'@{COMPANIES[company].email_domain}', only_if_outdated=True)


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
