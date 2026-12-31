import sqlite3
from contextlib import closing
from hmac import compare_digest
from secrets import token_urlsafe
from time import time

from workforce.company_workspaces import available_companies, company_workspace, is_demo_workspace
from workforce.database.accounts import SAMPLE_PASSWORD
from workforce.database.sessions import REMEMBER_SECONDS, SESSION_SECONDS, _token_hash
from workforce.workspace import _account_setting, database_path


COMPANY_ACCESS_COOKIE = 'workforce_company_access'
COMPANY_ACCESS_ERROR = 'Company sign-in failed. Check the company ID and password.'
_PREVIOUS_SAMPLE_PASSWORD = '1234567890'


def _access_path():
    return database_path().with_suffix('.company-access.sqlite3')


def company_admin_ids():
    return {f'{company}-admin': company for company in available_companies()}


def admin_company(username, password):
    if not password or len(password) > 128:
        return None
    company = company_admin_ids().get(username.strip().casefold())
    if company is None:
        return None
    expected = _account_setting(f'WORKFORCE_{company.upper()}_ADMIN_PASSWORD') or SAMPLE_PASSWORD
    sample_login = expected in (SAMPLE_PASSWORD, _PREVIOUS_SAMPLE_PASSWORD)
    if sample_login:
        expected = SAMPLE_PASSWORD
    if not isinstance(expected, str) or not compare_digest(password.encode('utf-8'), expected.encode('utf-8')):
        return None
    if sample_login and not is_demo_workspace(company_workspace(company), company):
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
