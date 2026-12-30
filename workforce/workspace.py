import os
from functools import cache
from pathlib import Path

import streamlit as st

from workforce.database import accounts
from workforce.database.store import Store


PROJECT_ROOT = Path(__file__).resolve().parent.parent


def database_path():
    return Path(os.environ.get('WORKFORCE_DB', PROJECT_ROOT / 'data' / 'honda_demo.sqlite3')).resolve()


def _account_setting(key):
    value = os.environ.get(key)
    if value is not None:
        return value
    try:
        return st.secrets.get(key)
    except FileNotFoundError:
        return None


@cache
def _workspace(path, sample_data):
    store = Store(path)
    store.initialize(sample_data)
    for module, prefix in (('CRM', 'WORKFORCE_CRM'), ('HRMS', 'WORKFORCE_HRM')):
        username = _account_setting(f'{prefix}_USERNAME')
        password = _account_setting(f'{prefix}_PASSWORD')
        if username or password:
            if not username or not password:
                raise ValueError(f'Configure both the {prefix} username and password.')
            accounts.initialize_account(store, username, password, module=module)
    return store


def open_workspace():
    return _workspace(database_path(), os.environ.get('WORKFORCE_DEMO', '1') != '0')
