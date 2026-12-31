from base64 import b64encode
from datetime import date
from html import escape
from pathlib import Path

import streamlit as st

from workforce import company_access
from workforce.company_access import company_admin_ids
from workforce.companies import COMPANIES, read_company_cookie
from workforce.company_workspaces import company_workspace, employee_roster
from workforce.database import accounts, department_crm, hr_workflows, projects as project_data, sessions
from workforce.database.activity import activity_scope
from workforce.domain import crm_owner, is_executive, manages_hr
from workforce.login_access import DEFAULT_LOGIN_TYPE, LOGIN_TYPES, SIGN_IN_ERROR, authenticate_login, login_type_for
from workforce.services.crm_functions import is_sales
from workforce.services.reporting import crm_leads
from workforce.ui.components import heading, table
from workforce.views import (crm, crm_approvals, crm_contacts, crm_queue, crm_reports, dashboard, employee_data,
                             hr_dashboard, hr_inbox, hr_lifecycle, hr_reports, hr_time, payroll, personal_requests,
                             projects, workflow_notifications)


DASHBOARDS = {
    'CRM': dashboard.crm_dashboard,
    'HRMS': hr_dashboard.show,
}
CRM_PAGES = {
    'Work Queue': (crm_queue.show, ':material/task_alt:'),
    'Department Records': (crm.show, ':material/handshake:'),
    'Approvals': (crm_approvals.show, ':material/rule:'),
    'Projects & Tasks': (projects.show, ':material/folder_open:'),
    'Contacts & Partners': (crm_contacts.show, ':material/contacts:'),
    'Reports & Activity': (crm_reports.show, ':material/monitoring:'),
    'My Requests': (personal_requests.show, ':material/assignment_ind:'),
    'Notifications': (workflow_notifications.show, ':material/notifications:'),
}
HR_PAGES = {
    'HR Inbox': (hr_inbox.show, ':material/inbox:'),
    'People': (employee_data.show, ':material/groups:'),
    'Time & Leave': (hr_time.show, ':material/calendar_month:'),
    'Payroll': (payroll.show_workspace, ':material/payments:'),
    'Onboarding & Offboarding': (hr_lifecycle.show, ':material/checklist:'),
    'Reports & Activity': (hr_reports.show, ':material/monitoring:'),
    'Notifications': (workflow_notifications.show, ':material/notifications:'),
}
HOSTED_SESSION_KEY = 'workforce_hosted_session'
HOSTED_COMPANY_ACCESS_KEY = 'workforce_hosted_company_access'


@st.cache_data(show_spinner=False)
def office_watermark_style():
    photo = Path(__file__).parent / 'ui' / 'assets' / 'login-office.webp'
    encoded = b64encode(photo.read_bytes()).decode('ascii')
    return f'.stApp {{ --wf-office-image: url("data:image/webp;base64,{encoded}"); }}'


def brand():
    st.html('''<div class="wf-brand">
        <div class="wf-brand-mark" aria-hidden="true"><span class="wf-brand-glyph"></span></div>
        <strong>Work<span>Force</span></strong>
    </div>''')


def select_page(page):
    st.session_state['page'] = page
    if page in CRM_PAGES:
        st.session_state.pop('crm_focus', None)
    if page == 'People':
        st.session_state.pop('people_focus', None)
    if page == 'HR Inbox':
        st.session_state.pop('hr_inbox_tab', None)
    if page == 'Onboarding & Offboarding':
        st.session_state.pop('hr_lifecycle_tab', None)
    if page == 'Time & Leave':
        st.session_state.pop('hr_time_tab', None)
    if page == 'My Requests':
        st.session_state.pop('crm_personal_tab', None)
    if page == 'Payroll':
        st.session_state.pop('payroll_open_section', None)
        st.session_state.pop('payroll_focus', None)


def company_login(*, hosted):
    admin_ids = company_admin_ids()

    def id_label(admin_id):
        return f'{admin_id} · {COMPANIES[admin_ids[admin_id]].name}'

    with st.container(key='login-card'):
        with st.container(key='login-intro'):
            brand()
            heading('Company Admin Login', 'Sign in to open your company’s CRM and HRM portal.')
        if hosted:
            with st.form('hosted_company_login', clear_on_submit=True, border=False):
                username = st.selectbox('Company ID', list(admin_ids), index=None, placeholder='Choose a company ID',
                                        format_func=id_label)
                password = st.text_input('Admin password', type='password', max_chars=128)
                submitted = st.form_submit_button('Open company portal', type='primary', width='stretch')
            if submitted:
                token = company_access.issue(username or '', password, remember=False)
                if token:
                    st.session_state[HOSTED_COMPANY_ACCESS_KEY] = token
                    st.rerun()
                st.error(company_access.COMPANY_ACCESS_ERROR)
        else:
            options = ''.join(f'<option value="{escape(admin_id)}">{escape(id_label(admin_id))}</option>'
                              for admin_id in admin_ids)
            st.html(f'''<form class="wf-auth-form" action="workforce/company/login" method="post">
                <label>Company ID
                    <select name="username" autocomplete="username" required>
                        <option value="" selected disabled>Choose a company ID</option>
                        {options}
                    </select>
                </label>
                <label>Admin password
                    <input type="password" name="password" autocomplete="current-password" maxlength="128" required>
                </label>
                <label class="wf-remember"><input type="checkbox" name="remember" value="1" checked> Keep this company open on this browser</label>
                <button type="submit">Open company portal</button>
            </form>''')
            if st.query_params.get('company_error') == '1':
                st.error(company_access.COMPANY_ACCESS_ERROR)


def switch_company(*, hosted):
    if hosted:
        if st.button('Switch company', type='tertiary'):
            company_access.revoke(st.session_state.pop(HOSTED_COMPANY_ACCESS_KEY, None))
            st.rerun()
    else:
        st.html('''<form class="wf-switch-company" action="workforce/company/logout" method="post">
            <button type="submit">Switch company</button>
        </form>''')


def employee_picker(people):
    groups = {}
    for person in people:
        groups.setdefault(person['department_label'], []).append(person)
    options = ['<option value="" selected disabled>Choose an employee</option>']
    for department, members in sorted(groups.items()):
        options.append(f'<optgroup label="{escape(department)}">')
        for person in members:
            options.append(f'<option value="{escape(person["email"])}">{escape(person["name"])} · '
                           f'{escape(person["title"])}</option>')
        options.append('</optgroup>')
    return f'<label>Employee<select name="username" autocomplete="username" required>{"".join(options)}</select></label>'


def hosted_login_form(store, company, login_type, people):
    form_key = f'hosted_login_{company}_{login_type}_{"roster" if people else "email"}'
    with st.form(form_key, clear_on_submit=True, border=False):
        if people:
            roster = {person['email']: person for person in people}

            def employee_label(email):
                person = roster[email]
                return f"{person['name']} · {person['title']} · {person['department_label']}"

            username = st.selectbox('Employee', list(roster), index=None, placeholder='Choose an employee',
                                    format_func=employee_label)
        else:
            username = st.text_input('Work email', max_chars=180)
        password = st.text_input('Password', type='password', max_chars=128)
        submitted = st.form_submit_button('Sign in', type='primary', width='stretch')
    if not submitted:
        return
    session = authenticate_login(store, login_type, username or '', password)
    if session:
        token = sessions.create(store, session, remember=False)
        if token:
            st.session_state[HOSTED_SESSION_KEY] = token
            st.rerun()
    st.error(SIGN_IN_ERROR)


def login_form(company, login_type, people=(), hosted_store=None):
    if hosted_store is not None:
        hosted_login_form(hosted_store, company, login_type, people)
        return
    identity = employee_picker(people) if people else '''<label>Work email
        <input type="email" name="username" autocomplete="username" maxlength="180" required>
    </label>'''
    st.html(f'''<form class="wf-auth-form" action="workforce/session/login" method="post">
        <input type="hidden" name="login_type" value="{login_type}">
        {identity}
        <label>Password
            <input type="password" name="password" autocomplete="current-password" maxlength="128" required>
        </label>
        <label class="wf-remember"><input type="checkbox" name="remember" value="1" checked> Keep me signed in on this browser</label>
        <button type="submit">Sign in</button>
    </form>''')


def login(store, company, *, hosted):
    failed_login = None if hosted else st.query_params.get('login_error')
    login_types = tuple(LOGIN_TYPES)
    selected_login = failed_login if failed_login in LOGIN_TYPES else DEFAULT_LOGIN_TYPE
    with st.container(key='login-card'):
        with st.container(key='login-intro'):
            brand()
            heading(f'{COMPANIES[company].name} Login', 'Choose a CRM or HRM login type.')
        login_type = st.radio('Login type', login_types, index=login_types.index(selected_login),
                              format_func=lambda key: LOGIN_TYPES[key].label, key='login_type')
        st.caption(LOGIN_TYPES[login_type].audience)
        hosted_store = store if hosted else None
        people = [person for person in employee_roster(store, company) if login_type_for(person) == login_type]
        sample_people = [person for person in people if person['sample_account']]
        login_form(company, login_type, sample_people, hosted_store)
        if sample_people and len(sample_people) < len(people):
            with st.expander('Sign in with work email'):
                login_form(company, login_type, hosted_store=hosted_store)
        if failed_login == login_type:
            st.error(SIGN_IN_ERROR)
        switch_company(hosted=hosted)


def sidebar(module, person, company, current, unread, *, hosted_store=None):
    with st.sidebar:
        with st.container(key='sidebar-brand', gap='xxsmall'):
            brand()
            if company:
                st.caption(company)
        if module == 'CRM':
            label = person['department_label']
            st.html(f'<div class="wf-sidebar-label">{escape(label.upper())} CRM</div>')
            pages = [('Dashboard', f'{label} Dashboard', ':material/dashboard:'),
                     *((page, page, icon) for page, (_, icon) in CRM_PAGES.items())]
        else:
            st.html('<div class="wf-sidebar-label">HRM WORKSPACE</div>')
            pages = [('Dashboard', 'HRM Dashboard', ':material/dashboard:'),
                     *((page, page, icon) for page, (_, icon) in HR_PAGES.items())]
        with st.container(key='sidebar-navigation', gap='xxsmall'):
            for name, title, icon in pages:
                if name == 'Notifications' and unread:
                    title = f'Notifications ({unread})'
                st.button(title, key=f'nav_{name}', icon=icon, width='stretch',
                          type='primary' if name == current else 'tertiary', on_click=select_page, args=(name,))
        with st.container(key='sidebar-account', gap='xxsmall'):
            if hosted_store is None:
                st.html('''<form class="wf-sign-out" action="workforce/session/logout" method="post">
                    <button type="submit">Sign out</button>
                </form>''')
            elif st.button('Sign out', key='hosted_sign_out', type='tertiary', width='stretch'):
                sessions.revoke(hosted_store, st.session_state.get(HOSTED_SESSION_KEY))
                st.session_state.pop(HOSTED_SESSION_KEY, None)
                st.rerun()
            elevated = is_executive(person) if module == 'CRM' else manages_hr(person)
            access = 'Manager access' if elevated else 'Employee access'
            initials = ''.join(part[0].upper() for part in person['name'].split()[:2])
            st.html(f'''<div class="wf-persona">
                <span class="wf-persona-avatar" aria-hidden="true">{escape(initials)}</span>
                <div><strong>{escape(person['name'])}</strong><small>{escape(person['title'])} · {access}</small></div>
            </div>''')


def header(store, today, person, module, page):
    sales = module == 'CRM' and is_sales(person['department'])
    search = ''
    date_label = f'<time class="wf-header-date" datetime="{today.isoformat()}">{today:%d %b %Y}</time>'
    with st.container(key='workspace-toolbar', gap='xxsmall'):
        if page in ('People', 'My Requests', 'Notifications'):
            st.html(date_label)
        else:
            left, right = st.columns([3, 1], vertical_alignment='center')
            placeholder = 'Search employees…'
            if module == 'CRM':
                placeholder = 'Search leads…' if sales else 'Search department records…'
            if page == 'Projects & Tasks':
                placeholder = 'Search projects or tasks…'
            search = left.text_input('Search', placeholder=placeholder, label_visibility='collapsed', max_chars=100,
                                     key='global_search').strip()
            right.html(date_label)
    if not search:
        return
    if len(search) < 2:
        st.caption('Type at least two characters to search.')
        return
    query = search.casefold()
    if page == 'Projects & Tasks':
        records = project_data.search_records(store, person)
    elif sales:
        records = [{'title': row['company'], 'detail': row['stage']} for row in
                   crm_leads(store, person['department_id'], crm_owner(person))]
    elif module == 'CRM':
        records = [{'title': row['title'], 'detail': f"{row['category']} · {row['status']} · {row['counterparty']}"}
                   for row in department_crm.records_for(store, person)]
    else:
        records = store.all('SELECT name AS title, title AS detail FROM employees ORDER BY name')
    matches = [row for row in records if query in f"{row['title']} {row['detail']}".casefold()]
    with st.expander(f'Search results · {len(matches)} matches', expanded=True):
        table(matches[:25], {'title': 'Record', 'detail': 'Details'}, 'No matching records.')
        if len(matches) > 25:
            st.caption('Showing the first 25 matches. Refine your search to narrow the results.')


@st.fragment(run_every=2.0)
def refresh_workspace(store, revision, rendered_day, session, token, company, access_token):
    if (company_access.lookup(access_token) != company or sessions.lookup(store, token) != session
            or store.revision() != revision or date.today() != rendered_day):
        st.rerun()


def clear_employee_state():
    for key in ('page', 'global_search', 'notice', 'crm_focus', 'hr_lifecycle_tab', 'hr_inbox_tab', 'people_focus',
                'payroll_open_section', 'payroll_focus', 'hr_time_tab', 'crm_personal_tab', HOSTED_SESSION_KEY):
        st.session_state.pop(key, None)


def main(*, hosted=False):
    ui_directory = Path(__file__).parent / 'ui'
    st.set_page_config(
        page_title='WorkForce',
        page_icon=str(ui_directory / 'assets' / 'workforce-icon.png'),
        layout='wide',
        initial_sidebar_state='auto',
    )
    css = (ui_directory / 'styles.css').read_text(encoding='utf-8')
    st.html(f'<style>{css}\n{office_watermark_style()}</style>')
    access_token = (st.session_state.get(HOSTED_COMPANY_ACCESS_KEY) if hosted else
                    st.context.cookies.get(company_access.COMPANY_ACCESS_COOKIE))
    company_key = company_access.lookup(access_token)
    if company_key is None:
        clear_employee_state()
        st.session_state.pop(HOSTED_COMPANY_ACCESS_KEY, None)
        company_login(hosted=hosted)
        return
    try:
        with st.spinner(f'Opening {COMPANIES[company_key].name}…'):
            store = company_workspace(company_key, hosted=hosted)
    except ValueError as error:
        st.error(str(error))
        switch_company(hosted=hosted)
        return
    if hosted:
        token = st.session_state.get(HOSTED_SESSION_KEY)
    else:
        signed_company, token = read_company_cookie(st.context.cookies.get(sessions.COOKIE_NAME))
        if signed_company != company_key:
            token = None
    session = sessions.lookup(store, token)
    person = accounts.session_employee(store, session) if session and session[0] in DASHBOARDS else None
    if person is None:
        clear_employee_state()
        login(store, company_key, hosted=hosted)
        return
    today = date.today()
    hr_workflows.ensure_schema(store)
    revision = store.revision()
    dataset = store.one("SELECT value FROM settings WHERE key = 'dataset'")
    company = dataset['value'].partition(' · ')[0] if dataset else None
    module = session[0]
    page = st.session_state.get('page', 'Dashboard')
    if module == 'CRM':
        page = {'CRM': 'Department Records', 'Projects': 'Projects & Tasks'}.get(page, page)
    else:
        if page == 'Projects':
            st.session_state['hr_lifecycle_tab'] = 'HR Projects'
        page = {'HRMS': 'Time & Leave', 'Employee Data': 'People', 'Projects': 'Onboarding & Offboarding'}.get(page, page)
    pages = CRM_PAGES if module == 'CRM' else HR_PAGES
    valid_pages = ('Dashboard', *pages)
    if page not in valid_pages:
        page = 'Dashboard'
    st.session_state['page'] = page
    unread = hr_workflows.unread_count(store, person['id'])
    sidebar(module, person, company, page, unread, hosted_store=store if hosted else None)
    with st.container(key='workspace-content'), activity_scope(module, person, page):
        header(store, today, person, module, page)
        notice = st.session_state.pop('notice', None)
        if notice:
            st.success(notice)
        if page == 'Dashboard':
            with st.container(key='workspace-dashboard'):
                DASHBOARDS[module](store, today, person)
                dashboard.activity_and_projects(store, today, person, module)
        else:
            pages[page][0](store, today, person)
    if page in ('Dashboard', 'HR Inbox', 'Notifications', 'Onboarding & Offboarding', 'My Requests', 'Time & Leave'):
        refresh_workspace(store, revision, today, session, token, company_key, access_token)
