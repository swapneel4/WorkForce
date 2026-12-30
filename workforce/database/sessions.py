from hashlib import sha256
from secrets import token_urlsafe
from time import time


COOKIE_NAME = 'workforce_session'
REMEMBER_SECONDS = 14 * 24 * 60 * 60
SESSION_SECONDS = 8 * 60 * 60


def _token_hash(token):
    if not isinstance(token, str) or len(token) != 43 or not token.isascii():
        return None
    return sha256(token.encode('ascii')).digest()


def create(store, session, remember, previous_token=None):
    module, employee_id, revision = session
    now = int(time())
    expires = now + (REMEMBER_SECONDS if remember else SESSION_SECONDS)
    token = token_urlsafe(32)
    previous_hash = _token_hash(previous_token)
    with store.connect(write=True) as connection:
        connection.execute('DELETE FROM account_sessions WHERE expires_at <= ?', (now,))
        if previous_hash is not None:
            connection.execute('DELETE FROM account_sessions WHERE token_hash = ?', (previous_hash,))
        inserted = connection.execute('''
            INSERT INTO account_sessions (token_hash, employee_id, module, revision, expires_at)
            SELECT ?, c.employee_id, ?, c.revision, ? FROM employee_credentials c
            JOIN employees e ON e.id = c.employee_id
            WHERE c.employee_id = ? AND c.revision = ? AND e.status = 'Active'
        ''', (_token_hash(token), module, expires, employee_id, revision)).rowcount
    return token if inserted else None


def lookup(store, token):
    digest = _token_hash(token)
    if digest is None:
        return None
    row = store.one('''
        SELECT s.module, s.employee_id, s.revision FROM account_sessions s
        JOIN employee_credentials c ON c.employee_id = s.employee_id AND c.revision = s.revision
        WHERE s.token_hash = ? AND s.expires_at > ?
    ''', (digest, int(time())))
    return (row['module'], row['employee_id'], row['revision']) if row else None


def revoke(store, token):
    digest = _token_hash(token)
    if digest is not None:
        store.execute('DELETE FROM account_sessions WHERE token_hash = ?', (digest,))
