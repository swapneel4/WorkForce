import streamlit as st

from workforce.ui.components import heading
from workforce.views import onboarding
from workforce.views.hr_time import leave_panel


def show(store, today, actor):
    heading('My Requests', 'Your leave requests, onboarding and assigned onboarding actions.')
    leave, stages = st.tabs(['My leave', 'My onboarding'],
                            default=st.session_state.get('crm_personal_tab', 'My leave'))
    with leave:
        default = None if 'crm_personal_month' in st.session_state else today.replace(day=1)
        month = (st.date_input('Leave month', default, key='crm_personal_month') or today).replace(day=1)
        leave_panel(store, today, actor, month, actor)
    with stages:
        onboarding.show(store, today, actor)
