from hashlib import pbkdf2_hmac
from hmac import compare_digest
from secrets import token_bytes
from time import time

from workforce.domain import manages_hr, workspace_for


_HASH_ITERATIONS = 600_000
_MAX_ATTEMPTS = 5
_LOCK_SECONDS = 15 * 60
_DUMMY_SALT = token_bytes(16)
SAMPLE_PASSWORD = '1234'
SAMPLE_EMAIL_SUFFIX = '@honda-demo.example'
_SAMPLE_PASSWORD_VERSION = '2'
_SAMPLE_PASSWORD_SETTING = "SELECT value FROM settings WHERE key = 'sample_password_version'"
_REPLACE_CREDENTIALS = '''
    INSERT INTO employee_credentials (employee_id, salt, password_hash) VALUES (?, ?, ?)
    ON CONFLICT(employee_id) DO UPDATE SET salt = excluded.salt, password_hash = excluded.password_hash,
        revision = revision + 1, failed_attempts = 0, locked_until = 0
'''


def _hash(password, salt):
    return pbkdf2_hmac('sha256', password.encode('utf-8'), salt, _HASH_ITERATIONS)


def password_fields(password):
    if not 12 <= len(password) <= 128:
        raise ValueError('Passwords must contain 12 to 128 characters.')
    salt = token_bytes(16)
    return salt, _hash(password, salt)


def set_sample_passwords(store, *, email_suffix=SAMPLE_EMAIL_SUFFIX, only_if_outdated=False):
    if only_if_outdated and store.one(_SAMPLE_PASSWORD_SETTING) == {'value': _SAMPLE_PASSWORD_VERSION}:
        return []
    mode = store.one("SELECT value FROM settings WHERE key = 'mode'")
    if not mode or mode['value'] != 'demo':
        raise ValueError('Sample login requires a workspace initialized with the fictional roster.')
    roster = store.all('''
        SELECT e.id, e.name, e.email, e.title, d.name AS department FROM employees e
        JOIN departments d ON d.id = e.department_id
        WHERE e.email LIKE ? AND (e.status = 'Active' OR (? AND EXISTS (
            SELECT 1 FROM employee_credentials c WHERE c.employee_id = e.id
        ))) ORDER BY d.name, e.name
    ''', (f'%{email_suffix}', only_if_outdated))
    if not roster:
        if only_if_outdated:
            return []
        raise ValueError('There are no active fictional employees to provision.')
    entries = []
    for person in roster:
        salt = token_bytes(16)
        entries.append((salt, _hash(SAMPLE_PASSWORD, salt), person['id'], person['email'], only_if_outdated))
    with store.connect(write=True) as connection:
        version = connection.execute(_SAMPLE_PASSWORD_SETTING).fetchone()
        if only_if_outdated and version and version['value'] == _SAMPLE_PASSWORD_VERSION:
            return []
        connection.executemany('''
            INSERT INTO employee_credentials (employee_id, salt, password_hash)
            SELECT id, ?, ? FROM employees WHERE id = ? AND email = ? AND (status = 'Active' OR ?)
            ON CONFLICT(employee_id) DO UPDATE SET salt = excluded.salt, password_hash = excluded.password_hash,
                revision = revision + 1, failed_attempts = 0, locked_until = 0
        ''', entries)
        connection.execute('''
            INSERT INTO settings VALUES ('sample_login', 'enabled')
            ON CONFLICT(key) DO UPDATE SET value = excluded.value
        ''')
        connection.execute('''
            INSERT INTO settings VALUES ('sample_password_version', ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value
        ''', (_SAMPLE_PASSWORD_VERSION,))
    return roster


def login_roster(store):
    return store.all('''
        SELECT e.name, e.email, e.title, e.job_level, d.name AS department, e.email LIKE ? AS sample_account,
               COALESCE(NULLIF(d.display_name, ''), d.name) AS department_label
        FROM employees e JOIN departments d ON d.id = e.department_id
        JOIN employee_credentials c ON c.employee_id = e.id
        WHERE e.status = 'Active' AND EXISTS (SELECT 1 FROM settings WHERE key = 'sample_login' AND value = 'enabled')
        ORDER BY d.name COLLATE NOCASE, e.name COLLATE NOCASE
    ''', (f'%{SAMPLE_EMAIL_SUFFIX}',))


def initialize_account(store, username, password, module=None, replace=False):
    employee = store.one('''
        SELECT e.id, d.name AS department FROM employees e JOIN departments d ON d.id = e.department_id
        WHERE e.email = ? AND e.status = 'Active'
    ''', (username.strip(),))
    if employee is None or (module and workspace_for(employee['department']) != module):
        raise ValueError('The username must belong to an active employee in the selected workspace.')
    if not replace and store.one('SELECT 1 FROM employee_credentials WHERE employee_id = ?', (employee['id'],)):
        return
    fields = (employee['id'], *password_fields(password))
    if replace:
        store.execute(_REPLACE_CREDENTIALS, fields)
    else:
        store.execute('''
            INSERT INTO employee_credentials (employee_id, salt, password_hash) VALUES (?, ?, ?)
            ON CONFLICT(employee_id) DO NOTHING
        ''', fields)


def set_employee_password(store, actor_id, employee_id, password):
    fields = password_fields(password)
    with store.connect(write=True) as connection:
        actor = connection.execute('''
            SELECT e.job_level, e.title, d.name AS department FROM employees e
            JOIN departments d ON d.id = e.department_id WHERE e.id = ? AND e.status = 'Active'
        ''', (actor_id,)).fetchone()
        if actor is None or not manages_hr(actor):
            raise ValueError('HR leadership can set employee passwords.')
        if not connection.execute("SELECT 1 FROM employees WHERE id = ? AND status = 'Active'", (employee_id,)).fetchone():
            raise ValueError('Choose an active employee to set a password.')
        connection.execute(_REPLACE_CREDENTIALS, (employee_id, *fields))


def authenticate(store, module, username, password):
    if not username.strip() or not password or len(password) > 128:
        return None
    account = store.one('''
        SELECT c.*, e.status FROM employee_credentials c JOIN employees e ON e.id = c.employee_id
        WHERE e.email = ?
    ''', (username.strip(),))
    now = int(time())
    if account is None:
        _hash(password, _DUMMY_SALT)
        return None
    if account['status'] != 'Active' or account['locked_until'] > now:
        return None
    matches = compare_digest(_hash(password, account['salt']), account['password_hash'])
    with store.connect(write=True) as connection:
        latest = connection.execute('''
            SELECT c.revision, c.failed_attempts, c.locked_until, e.status, d.name AS department
            FROM employee_credentials c JOIN employees e ON e.id = c.employee_id
            JOIN departments d ON d.id = e.department_id WHERE c.employee_id = ?
        ''', (account['employee_id'],)).fetchone()
        if (latest is None or latest['revision'] != account['revision'] or latest['locked_until'] > now
                or latest['status'] != 'Active'):
            return None
        if not matches:
            attempts = (latest['failed_attempts'] if not latest['locked_until'] else 0) + 1
            locked_until = now + _LOCK_SECONDS if attempts >= _MAX_ATTEMPTS else 0
            connection.execute('UPDATE employee_credentials SET failed_attempts = ?, locked_until = ? WHERE employee_id = ?',
                               (attempts, locked_until, account['employee_id']))
            return None
        if workspace_for(latest['department']) != module:
            return None
        connection.execute('UPDATE employee_credentials SET failed_attempts = 0, locked_until = 0 WHERE employee_id = ?',
                           (account['employee_id'],))
        return module, account['employee_id'], latest['revision']


def session_employee(store, session):
    module, employee_id, revision = session
    person = store.one('''
        SELECT e.*, d.name AS department, COALESCE(NULLIF(d.display_name, ''), d.name) AS department_label
        FROM employees e JOIN departments d ON d.id = e.department_id
        JOIN employee_credentials c ON c.employee_id = e.id
        WHERE e.id = ? AND c.revision = ? AND e.status = 'Active'
    ''', (employee_id, revision))
    if person is None or workspace_for(person['department']) != module:
        return None
    return person
