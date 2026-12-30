from pathlib import Path

import streamlit as st

from workforce.database.accounts import set_sample_passwords
from workforce.database.store import Store
from workforce.session_routes import ROUTES
from workforce.workspace import database_path


def prepare_viva_workspace():
    store = Store(database_path())
    store.initialize(demo=True)
    enabled = store.one("SELECT value FROM settings WHERE key = 'sample_login'")
    if not enabled:
        set_sample_passwords(store)


prepare_viva_workspace()
app = st.App(Path(__file__).parent / 'workforce' / 'streamlit_app.py', routes=ROUTES)


if __name__ == '__main__':
    app.run()
