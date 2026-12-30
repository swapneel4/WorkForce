from datetime import date

import streamlit as st

from workforce.domain import STAGES, is_executive, manages_hr
from workforce.services.reporting import (attendance_trend, department_scores, leave_summary, percent,
                                          performance_scores, pipeline, projects_with_progress, sales_trend,
                                          workforce_performance)
from workforce.ui.components import cards, chart, choose, csv_download, employee_label, heading, rupees, table


def people_view(store, people, period, end):
    st.subheader('Workforce performance', anchor=False)
    st.caption('Score weights: task completion 40%, on-time task completion 30%, attendance 30%. Missing measures are omitted and remaining weights are scaled.')
    table([{**row, **{key: percent(row[key]) for key in ('attendance', 'completion', 'productivity')}} for row in people],
          {'name': 'Employee', 'department': 'Department', 'attendance': 'Attendance', 'completion': 'Task completion',
           'productivity': 'On-time completion', 'score': 'Score / 100'}, 'No employees match this department.')
    csv_download('Export performance report', [{
        'Employee': row['name'], 'Department': row['department'], 'Attendance (%)': row['attendance'],
        'Task completion (%)': row['completion'], 'On-time completion (%)': row['productivity'], 'Score': row['score'],
    } for row in people], f'workforce-performance-{period}.csv')
    left, right = st.columns(2)
    with left.container(border=True):
        st.subheader('Department scores', anchor=False)
        dept = [{'Department': row['department'], 'Score': row['score']} for row in department_scores(people)
                if row['score'] is not None]
        chart(dept, 'Department', 'Score', percentage=True)
    with right.container(border=True):
        st.subheader('Attendance trends', anchor=False)
        trend, order = attendance_trend(store, end)
        chart(trend, 'Month', 'Records', color='Status', order=order)
    st.subheader('Approved leave by employee', anchor=False)
    st.caption('Calendar days within the selected month, ranked by total days.')
    table(leave_summary(store, period), {'name': 'Employee', 'department': 'Department', 'requests': 'Requests', 'days': 'Days'},
          'No approved leave in this month.')


def employee_profile(store, people, period):
    if not people:
        st.info('Add employees in HRMS to see Employee 360° profiles.')
        return
    selected = choose('Employee profile', people, employee_label, key='analytics_employee')
    row = next(person for person in people if person['id'] == selected)
    st.subheader(row['name'], anchor=False)
    st.caption(f"WF-{selected:04d} · {row['title']} · {row['department']} · {row['status']}")
    cards([
        ('Overall score', f"{row['score']:g}/100" if row['score'] is not None else '—', 'Weighted performance', '◎'),
        ('Attendance', percent(row['attendance']), f"{row['present']} of {row['recorded']} records present or remote", '✓'),
        ('Task completion', percent(row['completion']), f"{row['done']} of {row['assigned']} tasks due this month", '▤'),
        ('Productivity', percent(row['productivity']), f"{row['on_time']} tasks completed by deadline", '↗'),
    ])
    left, right = st.columns(2)
    with left.container(border=True):
        st.subheader('Assigned tasks', anchor=False)
        tasks = store.all('''
            SELECT p.name AS project, t.title, t.due_on, t.status, t.completed_on FROM tasks t
            JOIN projects p ON p.id = t.project_id WHERE t.assignee_id = ? AND t.due_on LIKE ? ORDER BY t.due_on
        ''', (selected, period + '%'))
        table(tasks, {'project': 'Project', 'title': 'Task', 'due_on': 'Due', 'status': 'Status'},
              'No tasks due in this month.')
    with right.container(border=True):
        st.subheader('Leave history', anchor=False)
        requests = store.all('''
            SELECT category, start_on, end_on, status FROM leave_requests WHERE employee_id = ?
            AND start_on < date(? || '-01', '+1 month') AND end_on >= ? || '-01' ORDER BY start_on DESC
        ''', (selected, period, period))
        table(requests, {'category': 'Type', 'start_on': 'From', 'end_on': 'Through', 'status': 'Status'},
              'No leave requests in this month.')


def business_view(store, today, period, end):
    left, right = st.columns(2)
    with left.container(border=True):
        st.subheader('Current sales pipeline', anchor=False)
        rows = pipeline(store)
        chart([{'Stage': row['stage'], 'Deals': row['total']} for row in rows], 'Stage', 'Deals', order=list(STAGES))
    with right.container(border=True):
        st.subheader('Won sales trend', anchor=False)
        trend = sales_trend(store, end)
        chart(trend, 'Month', 'Won value (₹)', kind='line', order=[row['Month'] for row in trend])
    st.subheader('Deals closed in the selected month', anchor=False)
    rows = store.all('''
        SELECT l.company, e.name AS owner, l.stage, l.value, l.closed_on
        FROM leads l JOIN employees e ON e.id = l.owner_id WHERE l.closed_on LIKE ? ORDER BY l.closed_on DESC
    ''', (period + '%',))
    table([{**row, 'amount': rupees(row['value'])} for row in rows],
          {'company': 'Company', 'owner': 'Owner', 'stage': 'Outcome', 'amount': 'Deal value', 'closed_on': 'Closed'},
          'No closed deals in this month.')
    st.subheader('Current project progress', anchor=False)
    projects = [{**row, 'completion': percent(row['progress'])} for row in projects_with_progress(store, today)]
    table(projects, {'name': 'Project', 'owner': 'Owner', 'status': 'Status', 'completion': 'Complete', 'due_on': 'Deadline'},
          'No project progress to report.')


def show(store, today, person):
    heading('Analytics & Employee 360°', 'Review workforce performance, sales activity and project progress.')
    day = st.date_input('Select any date in the report month', today.replace(day=1), max_value=today, key='analytics_period')
    period = day.strftime('%Y-%m')
    end = today
    if period != today.strftime('%Y-%m'):
        last = store.one("SELECT date(? || '-01', '+1 month', '-1 day') AS day", (period,))['day']
        end = date.fromisoformat(last)
    manager_access = manages_hr(person)
    people = performance_scores(workforce_performance(store, period, None if manager_access else person['id']))
    names = ['Employee 360°' if manager_access else 'My performance']
    if manager_access:
        names.insert(0, 'Workforce reports')
    if is_executive(person):
        names.append('Sales & projects')
    tabs = dict(zip(names, st.tabs(names)))
    if manager_access:
        with tabs['Workforce reports']:
            departments = sorted({row['department'] for row in people})
            department = st.selectbox('Department for workforce performance', ['All departments', *departments])
            people_view(store, [row for row in people if department in ('All departments', row['department'])], period, end)
    with tabs['Employee 360°' if manager_access else 'My performance']:
        employee_profile(store, people, period)
    if 'Sales & projects' in tabs:
        with tabs['Sales & projects']:
            business_view(store, today, period, end)
