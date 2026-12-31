from calendar import Calendar, day_name
from datetime import date, timedelta

import streamlit as st

from workforce.database import hr_records as hr
from workforce.database import hr_workflows as workflows
from workforce.domain import manages_hr
from workforce.ui.components import choose, cleaned, employee_label, heading, save, table


LEAVE_COLUMNS = {'name': 'Employee', 'category': 'Type', 'start_on': 'From', 'end_on': 'Through',
                 'reason': 'Reason', 'status': 'Status'}
CORRECTION_COLUMNS = {'name': 'Employee', 'day': 'Date', 'original_status': 'Recorded',
                      'requested_status': 'Requested', 'reason': 'Reason', 'status': 'Status',
                      'review_note': 'Review note'}


def leave_label(row):
    return f"{row['name']} · {row['category']} · {row['start_on']} to {row['end_on']} · #{row['id']}"


def correction_label(row):
    return f"{row['name']} · {row['day']} · {row['requested_status']} · #{row['id']}"


def attendance_calendar(store, today, employee, month, leader, actor):
    last = hr.next_month(month) - timedelta(days=1)
    with store.connect() as connection:
        workdays, holidays = hr.work_calendar(connection, month, last)
    attendance = store.all('SELECT day, status FROM attendance WHERE employee_id = ? AND day BETWEEN ? AND ? ORDER BY day',
                           (employee['id'], month, last))
    by_day = {date.fromisoformat(row['day']): row['status'] for row in attendance}
    approved = store.all('''
        SELECT start_on, end_on FROM leave_requests WHERE employee_id = ? AND status = 'Approved'
          AND start_on <= ? AND end_on >= ?
    ''', (employee['id'], last, month))
    leave = {day for day in workdays if any(row['start_on'] <= day.isoformat() <= row['end_on'] for row in approved)}
    joined = date.fromisoformat(employee['joined_on'])
    grid = []
    for week in Calendar().monthdatescalendar(month.year, month.month):
        cells = []
        for day in week:
            if day.month != month.month:
                cells.append('')
                continue
            if day in holidays:
                status = holidays[day]
            elif day in by_day:
                status = by_day[day]
            elif day in leave:
                status = 'Approved leave'
            elif day not in workdays:
                status = 'Day off'
            elif joined <= day <= today and employee['status'] == 'Active':
                status = 'Missing'
            else:
                status = '—'
            cells.append(f'{day.day} · {status}' + (' · On leave' if day in leave and day in by_day and status != 'On leave' else ''))
        grid.append(dict(enumerate(cells)))
    table(grid, {day: day_name[day][:3] for day in range(7)}, key='hr_attendance_calendar')
    table(attendance, {'day': 'Date', 'status': 'Recorded attendance'}, 'No recorded attendance this month.')
    if leader and month <= today:
        with st.expander('Record or correct attendance', icon=':material/edit_calendar:'):
            day = st.date_input('Attendance date', min(today, last), min_value=month, max_value=min(today, last),
                                key=f"hr_record_attendance_date_{month:%Y-%m}")
            current = by_day.get(day, 'Present')
            with st.form(f'hr_mark_attendance_{employee["id"]}_{day}'):
                status = st.selectbox('Attendance status', hr.ATTENDANCE_STATUSES, index=hr.ATTENDANCE_STATUSES.index(current))
                if st.form_submit_button('Save attendance', type='primary'):
                    save(lambda: hr.save_attendance(store, actor['id'], employee['id'], day, status, today),
                         f"Attendance saved · {employee['name']} · {day:%d %b %Y}.")


def correction_form(store, actor, today):
    with st.expander('Request an attendance correction', icon=':material/edit_calendar:'):
        with st.form('hr_request_correction', clear_on_submit=True):
            day = st.date_input('Date to correct', today, max_value=today)
            status = st.selectbox('Correct attendance to', hr.ATTENDANCE_STATUSES)
            reason = st.text_input('Reason for correction', max_chars=250)
            if st.form_submit_button('Submit correction', type='primary'):
                save(lambda: hr.request_correction(store, actor['id'], day, status, cleaned(reason, 'Reason'), today),
                     f'Attendance correction requested · {day:%d %b %Y}.')


def leave_request_form(store, employee, today, row=None):
    key = f"hr_edit_leave_{row['id']}" if row else f"hr_request_leave_{employee['id']}"
    with st.form(key, clear_on_submit=row is None):
        start, end = st.columns(2)
        first = start.date_input('First day', date.fromisoformat(row['start_on']) if row else today)
        last = end.date_input('Last day', date.fromisoformat(row['end_on']) if row else today)
        categories = list(hr.LEAVE_ALLOWANCES)
        category = st.selectbox('Leave type', categories, index=categories.index(row['category']) if row else 0)
        reason = st.text_input('Reason', row['reason'] if row else '', max_chars=250)
        if st.form_submit_button('Save request changes' if row else 'Submit leave request', type='primary'):
            if row is None:
                save(lambda: store.request_leave(employee['id'], first, last, category, cleaned(reason, 'Reason')),
                     f"Leave request submitted · {employee['name']}. HR Management can review it in HR Inbox.")
            else:
                save(lambda: store.update_leave(row['id'], employee['id'], first, last, category, cleaned(reason, 'Reason')),
                     f"Leave request updated · {employee['name']}.")


def leave_panel(store, today, employee, month, actor):
    first, end = month, hr.next_month(month)
    with store.connect() as connection:
        balances = list(hr.leave_balances(connection, employee['id'], month.year).values())
    st.subheader(f'Leave balances · {month.year}', anchor=False)
    table(balances, {'category': 'Leave type', 'allowance': 'Allowance', 'approved': 'Used',
                     'pending': 'Pending', 'available': 'Available'})
    requests = hr.leave_rows(store, employee['id'])
    in_month = [row for row in requests if row['start_on'] < end.isoformat() and row['end_on'] >= first.isoformat()]
    status = st.selectbox('Leave status', ('Pending', 'Approved', 'Rejected'), index=None, placeholder='All statuses')
    visible = [row for row in in_month if status is None or row['status'] == status]
    table(visible, LEAVE_COLUMNS,
          'No leave requests match this month and status.')
    opened = choose('View leave request', requests, leave_label,
                    key=f"leave_request_detail_{employee['id']}", placeholder='Choose a request')
    if opened is not None:
        row = next(row for row in requests if row['id'] == opened)
        st.subheader(f"Leave request #{opened} · {row['status']}", anchor=False)
        st.write(f"{row['category']} leave · {row['start_on']} to {row['end_on']}")
        if row['reason']:
            st.text(row['reason'])
        history = workflows.leave_history(store, opened, employee['id'])
        table(history, {'decision': 'Decision', 'reviewer': 'Reviewed by', 'note': 'Review note', 'decided_at': 'Time'},
              'This request has no recorded review history yet.')
    if employee['status'] == 'Active':
        with st.expander('Request leave', icon=':material/event_available:'):
            leave_request_form(store, employee, today)
    pending = [row for row in requests if row['status'] == 'Pending']
    if pending:
        with st.expander('Edit a pending request', icon=':material/edit:'):
            selected = choose('Pending request', pending, leave_label, key=f"hr_pending_leave_{employee['id']}",
                              placeholder='Choose a request')
            if selected is not None:
                leave_request_form(store, employee, today, next(row for row in pending if row['id'] == selected))
    if manages_hr(actor):
        reviewed = [row for row in requests if row['status'] != 'Pending']
        if reviewed:
            with st.expander('Correct a reviewed leave decision', icon=':material/history:'):
                selected = choose('Reviewed request', reviewed, lambda row: f"{leave_label(row)} · {row['status']}",
                                  key=f"hr_reviewed_leave_{employee['id']}", placeholder='Choose a reviewed request')
                if st.button('Return to pending', disabled=selected is None):
                    save(lambda: workflows.reopen_leave(store, selected, actor['id']),
                         f"Leave returned to pending · {employee['name']}. The requester was notified.")
        approved = store.all('''
            SELECT l.*, e.name FROM leave_requests l JOIN employees e ON e.id = l.employee_id
            WHERE l.status = 'Approved' AND l.start_on < ? AND l.end_on >= ? ORDER BY l.start_on, e.name
        ''', (end, first))
        with st.expander(f'Company leave calendar · {month:%B %Y}', icon=':material/calendar_month:'):
            table(approved, {'name': 'Employee', 'category': 'Type', 'start_on': 'From', 'end_on': 'Through'},
                  'No approved leave overlaps this month.')


def calendar_panel(store, actor, today, year):
    holidays = store.all('SELECT day, name FROM hr_holidays WHERE day BETWEEN ? AND ? ORDER BY day',
                         (date(year, 1, 1), date(year, 12, 31)))
    setting = store.one("SELECT value FROM settings WHERE key = 'hr_workweek'")
    weekdays = [int(day) for day in setting['value'].split(',')] if setting else list(range(5))
    st.caption('Working days · ' + ', '.join(day_name[day] for day in weekdays))
    table(holidays, {'day': 'Date', 'name': 'Holiday'}, f'No holidays are configured for {year}.')
    if not manages_hr(actor):
        return
    with st.expander(f'Working week and {year} leave allowances', icon=':material/settings:'):
        allowances = dict(hr.LEAVE_ALLOWANCES)
        allowances.update({row['category']: row['days'] for row in store.all(
            'SELECT category, days FROM hr_leave_allowances WHERE year = ?', (year,))})
        with st.form(f'hr_calendar_settings_{year}'):
            days = st.multiselect('Working days', list(range(7)), default=weekdays, format_func=lambda day: day_name[day])
            columns = st.columns(len(allowances))
            new_allowances = {kind: column.number_input(f'{kind} days', 0, 366, value=allowances[kind])
                              for column, kind in zip(columns, allowances)}
            st.caption('Working days and holidays are used to recalculate leave balances.')
            if st.form_submit_button('Save calendar settings', type='primary'):
                save(lambda: hr.save_calendar(store, actor['id'], days, year, new_allowances),
                     f'Working week and {year} leave allowances saved.')
    with st.expander('Add or edit a holiday', icon=':material/event:'):
        with st.form('hr_holiday'):
            day = st.date_input('Holiday date', today if today.year == year else date(year, 1, 1),
                                min_value=date(year, 1, 1), max_value=date(year, 12, 31))
            name = st.text_input('Holiday name', max_chars=80)
            if st.form_submit_button('Save holiday', type='primary'):
                save(lambda: hr.save_holiday(store, actor['id'], day, cleaned(name, 'Holiday name')),
                     f'Holiday saved · {day:%d %b %Y}.')
        if holidays:
            chosen = st.selectbox('Holiday to remove', [row['day'] for row in holidays], index=None,
                                  placeholder='Choose a holiday')
            if st.button('Remove holiday', disabled=chosen is None):
                save(lambda: hr.save_holiday(store, actor['id'], chosen, None), f'Holiday removed · {chosen}.')


def show(store, today, actor):
    heading('Time & Leave', 'Attendance calendars, leave balances and request history.')
    manager = manages_hr(actor)
    month_filter, employee_filter = st.columns(2, vertical_alignment='bottom')
    month_default = None if 'hr_time_month' in st.session_state else today.replace(day=1)
    month = (month_filter.date_input('Reporting month', month_default, key='hr_time_month') or today).replace(day=1)
    employee = actor
    if manager:
        people = store.employees()
        with employee_filter:
            default_employee = None if 'hr_time_employee' in st.session_state else actor['id']
            selected = choose('Employee', people, employee_label, selected=default_employee, key='hr_time_employee',
                              placeholder='Choose an employee')
        employee = next((row for row in people if row['id'] == selected), actor)
    attendance, leave, calendar = st.tabs(['Attendance', 'Leave', 'Holiday calendar'],
                                         default=st.session_state.get('hr_time_tab', 'Attendance'))
    with attendance:
        attendance_calendar(store, today, employee, month, manager, actor)
        correction_form(store, actor, today)
        history = [row for row in hr.corrections(store, employee['id']) if row['day'].startswith(month.strftime('%Y-%m'))]
        st.subheader('Attendance corrections', anchor=False)
        table(history, CORRECTION_COLUMNS, 'No corrections for this month.')
    with leave:
        leave_panel(store, today, employee, month, actor)
    with calendar:
        calendar_panel(store, actor, today, month.year)
