import os
import sqlite3
from contextlib import closing
from hmac import compare_digest
from secrets import token_urlsafe
from time import time

from workforce.company_admin_codes import verify_company_code
from workforce.company_workspaces import available_companies
from workforce.database.sessions import REMEMBER_SECONDS, SESSION_SECONDS, _token_hash
from workforce.workspace import _account_setting, database_path


COMPANY_ACCESS_COOKIE = 'workforce_company_access'
COMPANY_ACCESS_ERROR = 'Company sign-in failed. Check the admin username and access code or password.'


def _access_path():
    return database_path().with_suffix('.company-access.sqlite3')


def admin_company(username, password):
    if not password or len(password) > 128:
        return None
    username = username.strip().casefold()
    company = next((key for key in available_companies() if username == f'{key}-admin'), None)
    if company is None:
        return None
    expected = _account_setting(f'WORKFORCE_{company.upper()}_ADMIN_PASSWORD')
    if isinstance(expected, str) and expected:
        return company if compare_digest(password.encode('utf-8'), expected.encode('utf-8')) else None
    if os.environ.get('WORKFORCE_DEMO', '1') != '0' and verify_company_code(company, password.strip()):
        return company
    return None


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
