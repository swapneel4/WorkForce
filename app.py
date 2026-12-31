from datetime import date

import streamlit as st

from workforce.application import main
from workforce.database.accounts import set_sample_passwords
from workforce.database.honda_workspace_examples import refresh_examples
from workforce.workspace import open_workspace


@st.cache_resource(show_spinner=False)
def prepare_viva_workspace():
    store = open_workspace()
    with store.connect(write=True) as connection:
        refresh_examples(connection, date.today())
    enabled = store.one("SELECT value FROM settings WHERE key = 'sample_login'")
    if not enabled:
        set_sample_passwords(store)


if __name__ == '__main__':
    prepare_viva_workspace()
    main(hosted=True)
