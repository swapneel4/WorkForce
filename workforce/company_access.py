import os
import sqlite3
from contextlib import closing
from hmac import compare_digest
from secrets import token_urlsafe
from time import time

from workforce.companies import COMPANIES
from workforce.company_workspaces import available_companies, company_workspace
from workforce.database.accounts import SAMPLE_PASSWORD
from workforce.database.sessions import REMEMBER_SECONDS, SESSION_SECONDS, _token_hash
from workforce.workspace import _account_setting, database_path


COMPANY_ACCESS_COOKIE = 'workforce_company_access'
COMPANY_ACCESS_ERROR = 'Company sign-in failed. Check the company ID and password.'


def _access_path():
    return database_path().with_suffix('.company-access.sqlite3')


def company_admin_ids():
    return {f'{company}-admin': company for company in available_companies()}


def _is_demo_workspace(company):
    if os.environ.get('WORKFORCE_DEMO', '1') == '0':
        return False
    store = company_workspace(company)
    settings = {row['key']: row['value'] for row in store.all(
        "SELECT key, value FROM settings WHERE key IN ('mode', 'dataset')"
    )}
    return settings.get('mode') == 'demo' and settings.get('dataset') == f'{COMPANIES[company].name} · Fictional demo'


def admin_company(username, password):
    if not password or len(password) > 128:
        return None
    company = company_admin_ids().get(username.strip().casefold())
    if company is None:
        return None
    expected = _account_setting(f'WORKFORCE_{company.upper()}_ADMIN_PASSWORD') or SAMPLE_PASSWORD
    if not isinstance(expected, str) or not compare_digest(password.encode('utf-8'), expected.encode('utf-8')):
        return None
    if expected == SAMPLE_PASSWORD and not _is_demo_workspace(company):
        return None
    return company


def issue(username, password, remember, previous=None):
    company = admin_company(username, password)
    if company is None:
        return None
    path = _access_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    now = int(time())
    expires = now + (REMEMBER_SECONDS if remember else SESSION_SECONDS)
    token = token_urlsafe(32)
    with closing(sqlite3.connect(path, timeout=10)) as connection, connection:
        connection.execute('''
            CREATE TABLE IF NOT EXISTS company_sessions (
                token_hash BLOB PRIMARY KEY NOT NULL,
                company TEXT NOT NULL,
                expires_at INTEGER NOT NULL
            )
        ''')
        connection.execute('DELETE FROM company_sessions WHERE expires_at <= ? OR token_hash = ?',
                           (now, _token_hash(previous)))
        connection.execute('INSERT INTO company_sessions VALUES (?, ?, ?)', (_token_hash(token), company, expires))
    return token


def lookup(token):
    digest = _token_hash(token)
    path = _access_path()
    if digest is None or not path.is_file():
        return None
    with closing(sqlite3.connect(path.as_uri() + '?mode=ro', uri=True, timeout=10)) as connection:
        row = connection.execute('SELECT company FROM company_sessions WHERE token_hash = ? AND expires_at > ?',
                                 (digest, int(time()))).fetchone()
    return row[0] if row and row[0] in available_companies() else None


def revoke(token):
    digest = _token_hash(token)
    path = _access_path()
    if digest is not None and path.is_file():
        with closing(sqlite3.connect(path, timeout=10)) as connection, connection:
            connection.execute('DELETE FROM company_sessions WHERE token_hash = ?', (digest,))
