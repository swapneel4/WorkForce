from collections import Counter
from datetime import date, timedelta

import streamlit as st

from workforce.database.department_crm import records_for
from workforce.domain import crm_owner
from workforce.services.crm_functions import function_for, is_sales
from workforce.services.reporting import crm_leads
from workforce.ui.components import cards, chart, csv_download, heading, rupees, table


def record_report(store, person):
    if is_sales(person['department']):
        rows = crm_leads(store, person['department_id'], crm_owner(person))
        return ([{**row, 'title': row['company'], 'category': 'Sales lead', 'status': row['stage'], 'amount': row['value'],
                  'counterparty': row['contact'], 'due_on': None} for row in rows], ('Won', 'Lost'), 'Deal value')
    function = function_for(person['department'])
    return records_for(store, person), function.closed, function.amount_label


def show(store, today, person):
    leader = crm_owner(person) is None
    heading('Reports & Activity', 'Department results, turnaround times and change history.' if leader else
            'Results and activity for your assigned work.')
    start_input, end_input, status_input = st.columns(3, vertical_alignment='bottom')
    first = start_input.date_input('Report from', today - timedelta(days=29), key='crm_report_from')
    last = end_input.date_input('Report through', today, key='crm_report_through')
    if first > last:
        st.error('The report end date must be on or after the start date.')
        return
    records, closed, amount = record_report(store, person)
    statuses = sorted({row['status'] for row in records})
    status = status_input.selectbox('Record status', statuses, index=None, placeholder='All statuses')
    params = {'first': first, 'last': last + timedelta(days=1), 'department': person['department_id'],
              'scope': crm_owner(person)}
    start_date, end_date = first.isoformat(), last.isoformat()
    rows = [row for row in records if (status is None or row['status'] == status) and
            (start_date <= row['created_on'] <= end_date or
             row['closed_on'] and start_date <= row['closed_on'] <= end_date)]
    completed = [row for row in rows if row['status'] in closed]
    durations = [(date.fromisoformat(row['closed_on']) - date.fromisoformat(row['created_on'])).days
                 for row in completed if row['closed_on'] and row['closed_on'] >= row['created_on']]
    overdue = sum(bool(row['due_on'] and row['due_on'] < today.isoformat() and row['status'] not in closed) for row in rows)
    overview, activity = st.tabs(['Record report', 'Activity history'])
    with overview:
        st.caption('Records created or closed in the selected period. Overdue counts reflect today.')
        cards([
            ('Open records', len(rows) - len(completed), 'In this selection', '▤'),
            ('Overdue', overdue, 'Open past deadline', '!'),
            ('Closed records', len(completed), 'In this selection', '✓'),
            ('Average turnaround', f'{sum(durations) / len(durations):.1f} days' if durations else '—',
             f'{len(durations)} records with known close dates', '↗'),
        ])
        counts = Counter(row['status'] for row in rows)
        if counts:
            chart([{'Status': key, 'Records': value} for key, value in counts.items()], 'Status', 'Records')
        columns = {'title': 'Record', 'category': 'Type', 'owner': 'Assigned to', 'status': 'Status',
                   'created_on': 'Created', 'due_on': 'Due', 'closed_on': 'Closed'}
        fields = {}
        if amount:
            fields['amount'] = amount
        payments = function_for(person['department']).payments
        if payments:
            fields['paid_amount'] = 'Recorded payments'
            fields['outstanding'] = 'Outstanding'
            rows = [{**row, 'outstanding': 0 if row['status'] == 'Rejected' else row['amount'] - row['paid_amount']} for row in rows]
        table([{**row, **{field: rupees(row[field]) for field in fields}} for row in rows], {**columns, **fields},
              'No records match the report period and status.')
        if leader:
            csv_download('Export CRM records', [
                {**{label: row[field] for field, label in columns.items()},
                 **{f'{label} (INR)': row[field] / 100 for field, label in fields.items()}} for row in rows
            ], f'workforce-crm-records-{end_date}.csv')
    with activity:
        event_rows = store.all('''
            SELECT v.saved_at, e.name AS actor, COALESCE(r.title, l.company) AS item, v.summary
            FROM crm_record_events v JOIN employees e ON e.id = v.actor_id
            LEFT JOIN crm_function_records r ON r.id = v.record_id
            LEFT JOIN leads l ON l.id = v.lead_id LEFT JOIN employees owner ON owner.id = l.owner_id
            WHERE v.department_id = :department AND COALESCE(r.department_id, owner.department_id) = :department
              AND (:scope IS NULL OR COALESCE(r.owner_id, l.owner_id) = :scope)
              AND v.saved_at >= :first AND v.saved_at < :last ORDER BY v.id DESC
        ''', params)
        st.subheader('Record changes and decisions', anchor=False)
        columns = {'saved_at': 'Saved at', 'actor': 'Saved by', 'item': 'Record', 'summary': 'Activity'}
        table(event_rows, columns, 'No record changes in this period.')
        if leader:
            csv_download('Export CRM activity', [{label: row[field] for field, label in columns.items()} for row in event_rows],
                         f'workforce-crm-activity-{end_date}.csv')
        workspace = store.all('''
            SELECT a.saved_at, e.name AS actor, a.page, a.summary FROM workspace_activity a
            JOIN employees e ON e.id = a.actor_id WHERE a.module = 'CRM' AND a.department_id = :department
              AND (:scope IS NULL OR a.actor_id = :scope) AND a.saved_at >= :first AND a.saved_at < :last
            ORDER BY a.id DESC
        ''', params)
        st.subheader('Workspace actions', anchor=False)
        table(workspace, {'saved_at': 'Saved at', 'actor': 'Saved by', 'page': 'Section', 'summary': 'Activity'},
              'No workspace actions in this period.')
