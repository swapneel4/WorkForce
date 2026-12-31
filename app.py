import streamlit as st

from workforce.application import main
from workforce.database.accounts import set_sample_passwords
from workforce.workspace import open_workspace


@st.cache_resource(show_spinner=False)
def prepare_viva_workspace():
    store = open_workspace()
    dataset = store.one("SELECT value FROM settings WHERE key = 'dataset'")
    examples = store.one("SELECT 1 AS available FROM settings WHERE key = 'honda_workspace_examples_v1'")
    if dataset and dataset['value'].startswith('Honda India') and examples is None:
        store.initialize(demo=True)
    enabled = store.one("SELECT value FROM settings WHERE key = 'sample_login'")
    if not enabled:
        set_sample_passwords(store)


if __name__ == '__main__':
    prepare_viva_workspace()
    main(hosted=True)
