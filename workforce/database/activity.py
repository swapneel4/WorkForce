from contextlib import contextmanager
from contextvars import ContextVar


_actor = ContextVar('workforce_activity_actor', default=None)
_action = ContextVar('workforce_activity_action', default=None)


@contextmanager
def activity_scope(module, person, page):
    token = _actor.set((module, person['department_id'], person['id'], page))
    try:
        yield
    finally:
        _actor.reset(token)


@contextmanager
def describe_change(message):
    token = _action.set(message)
    try:
        yield
    finally:
        _action.reset(token)


def record_change(connection):
    actor, action = _actor.get(), _action.get()
    if actor and action:
        connection.execute('''
            INSERT INTO workspace_activity (module, department_id, actor_id, page, summary)
            VALUES (?, ?, ?, ?, ?)
        ''', (*actor, action))


def recent_changes(store, module, person, team_access):
    department = person['department_id'] if module == 'CRM' else None
    employee = None if team_access else person['id']
    return store.all('''
        SELECT a.summary, a.page, a.saved_at, e.name FROM workspace_activity a
        JOIN employees e ON e.id = a.actor_id
        WHERE a.module = ? AND (? IS NULL OR a.department_id = ?) AND (? IS NULL OR a.actor_id = ?)
        ORDER BY a.saved_at DESC, a.id DESC LIMIT 10
    ''', (module, department, department, employee, employee))
