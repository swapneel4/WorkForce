from collections import defaultdict
from datetime import date

from workforce.domain import STAGES, project_status


def rate(numerator, denominator):
    return round(100 * numerator / denominator, 1) if denominator else None


def percent(value):
    return f'{value:g}%' if value is not None else '—'


def workforce_performance(store, period, employee_scope=None):
    return store.all('''
        WITH attendance_totals AS (
            SELECT employee_id, COUNT(*) AS recorded,
                   COUNT(CASE WHEN status IN ('Present', 'Remote') THEN 1 END) AS present
            FROM attendance WHERE day LIKE ? GROUP BY employee_id
        ), task_totals AS (
            SELECT assignee_id, COUNT(*) AS assigned,
                   COUNT(CASE WHEN status = 'Done' AND completed_on <= ? THEN 1 END) AS done,
                   COUNT(CASE WHEN status = 'Done' AND completed_on <= due_on AND completed_on <= ? THEN 1 END) AS on_time
            FROM tasks WHERE due_on LIKE ? GROUP BY assignee_id
        )
        SELECT e.id, e.name, e.title, e.status, d.name AS department,
               COALESCE(a.recorded, 0) AS recorded, COALESCE(a.present, 0) AS present,
               COALESCE(t.assigned, 0) AS assigned, COALESCE(t.done, 0) AS done,
               COALESCE(t.on_time, 0) AS on_time
        FROM employees e JOIN departments d ON d.id = e.department_id
        LEFT JOIN attendance_totals a ON a.employee_id = e.id
        LEFT JOIN task_totals t ON t.assignee_id = e.id
        WHERE ? IS NULL OR e.id = ?
        ORDER BY e.name, e.id
    ''', (f'{period}%', f'{period}-31', f'{period}-31', f'{period}%', employee_scope, employee_scope))


def performance_scores(rows):
    scored = []
    for row in rows:
        attendance = rate(row['present'], row['recorded'])
        completion = rate(row['done'], row['assigned'])
        productivity = rate(row['on_time'], row['assigned'])
        inputs = [(value, weight) for value, weight in ((attendance, 30), (completion, 40), (productivity, 30))
                  if value is not None]
        score = round(sum(value * weight for value, weight in inputs) / sum(weight for _, weight in inputs), 1) if inputs else None
        scored.append({**row, 'attendance': attendance, 'completion': completion, 'productivity': productivity,
                       'score': score})
    return scored


def department_scores(people):
    departments = defaultdict(list)
    for person in people:
        departments[person['department']].append(person)
    result = []
    for name, members in sorted(departments.items()):
        scores = [row['score'] for row in members if row['score'] is not None]
        result.append({'department': name, 'employees': len(members),
                       'score': round(sum(scores) / len(scores), 1) if scores else None})
    return result


def recent_months(today, count=4):
    months = []
    for offset in range(count - 1, -1, -1):
        year, month = divmod(today.year * 12 + today.month - 1 - offset, 12)
        months.append(date(year, month + 1, 1))
    return months


def attendance_trend(store, today):
    months = recent_months(today)
    rows = store.all('''
        SELECT substr(day, 1, 7) AS period, status, COUNT(*) AS total
        FROM attendance WHERE day >= ? AND day <= ? GROUP BY period, status
    ''', (months[0], today))
    order = {month.strftime('%Y-%m'): month.strftime('%b %Y') for month in months}
    return [{'Month': order[row['period']], 'Status': row['status'], 'Records': row['total']} for row in rows], list(order.values())


def crm_leads(store, department_id, owner_scope):
    return store.all('''
        SELECT l.*, e.name AS owner FROM leads l JOIN employees e ON e.id = l.owner_id
        WHERE e.department_id = ? AND (? IS NULL OR l.owner_id = ?) ORDER BY l.created_on DESC, l.id DESC
    ''', (department_id, owner_scope, owner_scope))


def crm_followups(store, department_id, owner_scope):
    return store.all('''
        SELECT f.*, l.company, l.owner_id, e.name AS owner FROM followups f JOIN leads l ON l.id = f.lead_id
        JOIN employees e ON e.id = l.owner_id
        WHERE e.department_id = ? AND (? IS NULL OR l.owner_id = ?)
        ORDER BY f.completed_on IS NOT NULL, f.due_on, f.id
    ''', (department_id, owner_scope, owner_scope))


def pipeline(store):
    rows = store.all('SELECT stage, COUNT(*) AS total, SUM(value) AS total_value FROM leads GROUP BY stage')
    return sorted(rows, key=lambda row: STAGES.index(row['stage']))


def sales_trend(store, today):
    months = recent_months(today)
    rows = store.all('''
        SELECT substr(closed_on, 1, 7) AS period, SUM(value) AS won
        FROM leads WHERE stage = 'Won' AND closed_on BETWEEN ? AND ? GROUP BY period
    ''', (months[0], today))
    if not rows:
        return []
    values = {row['period']: row['won'] / 100 for row in rows}
    return [{'Month': month.strftime('%b %Y'), 'Won value (₹)': values.get(month.strftime('%Y-%m'), 0)} for month in months]


def productivity_trend(store, today):
    months = recent_months(today)
    rows = store.all('''
        SELECT substr(due_on, 1, 7) AS period, COUNT(*) AS assigned,
               COUNT(CASE WHEN status = 'Done' AND completed_on <= due_on THEN 1 END) AS on_time
        FROM tasks WHERE due_on >= ? AND due_on < date(?, '+1 month') GROUP BY period ORDER BY period
    ''', (months[0], months[-1]))
    labels = {month.strftime('%Y-%m'): month.strftime('%b %Y') for month in months}
    return [{'Month': labels[row['period']], 'On-time completion (%)': rate(row['on_time'], row['assigned'])}
            for row in rows]


def projects_with_progress(store, today, department_id=None):
    return [{**row, 'progress': rate(row['done_tasks'], row['total_tasks']) or 0,
             'status': project_status(row, today)} for row in store.projects(department_id)]


def leave_summary(store, period):
    return store.all('''
        SELECT e.name, d.name AS department, COUNT(*) AS requests,
               CAST(SUM(julianday(MIN(l.end_on, date(? || '-01', '+1 month', '-1 day')))
                      - julianday(MAX(l.start_on, ? || '-01')) + 1) AS INTEGER) AS days
        FROM leave_requests l JOIN employees e ON e.id = l.employee_id
        JOIN departments d ON d.id = e.department_id
        WHERE l.status = 'Approved' AND l.start_on < date(? || '-01', '+1 month') AND l.end_on >= ? || '-01'
        GROUP BY e.id ORDER BY days DESC, e.name
    ''', (period, period, period, period))
