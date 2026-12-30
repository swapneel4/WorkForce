from datetime import date, timedelta

from workforce.database import hr_records as hr, payroll
from workforce.domain import HR_DEPARTMENT


DEMO_DESCRIPTION = 'Fictional WorkForce example'


def seed_hr_examples(connection, departments, today):
    hr_team = departments.get(HR_DEPARTMENT.casefold(), [])
    leader = next((person for person in hr_team if person['job_level'] == 'VP'), None)
    if leader is None:
        return
    staff = [person for person in hr_team if person['job_level'] in ('Employee', 'Manager')]
    month = today.replace(day=1)
    months = [month]
    for _ in range(5):
        months.append((months[-1] - timedelta(days=1)).replace(day=1))
    for year in {today.year, (today + timedelta(days=45)).year}:
        connection.executemany('''
            INSERT INTO hr_leave_allowances (year, category, days) VALUES (?, ?, ?) ON CONFLICT DO NOTHING
        ''', [(year, kind, days) for kind, days in hr.LEAVE_ALLOWANCES.items()])
    workdays, _ = hr.work_calendar(connection, months[-2], today + timedelta(days=45))
    future = sorted(day for day in workdays if day > today)
    connection.executemany('INSERT INTO hr_holidays (day, name) VALUES (?, ?) ON CONFLICT DO NOTHING', [
        (future[index], name) for index, name in ((13, 'Plant maintenance holiday'), (25, 'Company foundation day'))
        if index < len(future)
    ])
    workdays, _ = hr.work_calendar(connection, months[-2], today + timedelta(days=45))
    past_days = sorted((day for day in workdays if day <= today), reverse=True)
    upcoming = sorted(day for day in workdays if today + timedelta(days=4) <= day)
    other_staff = []
    for department, members in departments.items():
        for index, person in enumerate(members):
            add_profile(connection, person, members, leader['id'], index)
            add_attendance(connection, person, past_days)
            add_payslip_examples(connection, person, leader['id'], months)
            add_leave(connection, person, index, today, past_days, upcoming)
        if department != HR_DEPARTMENT.casefold():
            other_staff.extend(person for person in members if person['job_level'] == 'Employee')
    for person in staff:
        add_corrections(connection, person, leader, today, past_days)
    add_checklist_examples(connection, other_staff, staff, leader, today)
    add_payroll_preview(connection, staff, leader, hr.next_month(month), today)
    log_activity(connection, leader, 'People', 'Loaded fictional reporting lines and compensation examples.', today)
    log_activity(connection, leader, 'Payroll', 'Prepared sample pay periods and the next payroll preview.', today)


def add_profile(connection, person, members, actor, index):
    chief = next((row['id'] for row in members if row['job_level'] == 'CXO'), None)
    vp = next((row['id'] for row in members if row['job_level'] == 'VP'), chief)
    managers = [row['id'] for row in members if row['job_level'] == 'Manager'] or [vp]
    level = person['job_level']
    manager = {'CXO': None, 'VP': chief, 'Manager': vp, 'Employee': managers[index % len(managers)]}[level]
    employment = 'Full-time'
    if level == 'Employee':
        employment = {0: 'Contract', 1: 'Part-time'}.get(index % 5, 'Full-time')
    if connection.execute('''
        INSERT INTO hr_employee_profiles (employee_id, manager_id, employment_type) VALUES (?, ?, ?)
        ON CONFLICT DO NOTHING
    ''', (person['id'], manager, employment)).rowcount:
        hr.record_history(connection, person['id'], actor, 'Employment type', '', employment)
        if manager is not None:
            name = next(row['name'] for row in members if row['id'] == manager)
            hr.record_history(connection, person['id'], actor, 'Reporting manager', '', name)


def add_attendance(connection, person, days):
    joined = date.fromisoformat(person['joined_on'])
    connection.executemany('''
        INSERT INTO attendance (employee_id, day, status) VALUES (?, ?, ?) ON CONFLICT DO NOTHING
    ''', [(person['id'], day, ('Remote', 'Absent', 'On leave', 'Present')[min((person['id'] + day.toordinal()) % 23, 3)])
          for day in days if day >= joined])


def add_leave(connection, person, index, today, past, upcoming):
    status, category, reason = (
        ('Pending', 'Personal', 'Family appointment'), ('Approved', 'Sick', 'Medical recovery'),
        ('Rejected', 'Annual', 'Requested travel that overlaps team coverage')
    )[index % 3]
    occupied = connection.execute('SELECT start_on, end_on FROM leave_requests WHERE employee_id = ?',
                                  (person['id'],)).fetchall()
    if status == 'Approved':
        candidates = [date.fromisoformat(row['day']) for row in connection.execute('''
            SELECT day FROM attendance WHERE employee_id = ? AND status = 'On leave' AND day BETWEEN ? AND ?
            ORDER BY day DESC
        ''', (person['id'], today - timedelta(days=20), today))]
    else:
        candidates = upcoming[index:] if status == 'Pending' else past[index:]
    joined = person['joined_on']
    for day in candidates:
        stamp = day.isoformat()
        if stamp < joined or any(row['start_on'] <= stamp <= row['end_on'] for row in occupied):
            continue
        if status == 'Approved' and hr.leave_balances(connection, person['id'], day.year)[category]['available'] < 1:
            continue
        requested = max(date.fromisoformat(joined), min(today, day - timedelta(days=2)))
        connection.execute('''
            INSERT INTO leave_requests (employee_id, start_on, end_on, category, reason, status, requested_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        ''', (person['id'], day, day, category, f'{DEMO_DESCRIPTION} · {reason}.', status, f'{requested} 09:30:00'))
        if person['department'].casefold() == HR_DEPARTMENT.casefold():
            log_activity(connection, person, 'Time & Leave', f'Sample {category.lower()} leave request.', requested)
        break


def add_corrections(connection, person, leader, today, past):
    joined = date.fromisoformat(person['joined_on'])
    eligible = [day for day in past if day >= joined]
    occupied = {row['day'] for row in connection.execute(
        'SELECT day FROM hr_attendance_corrections WHERE employee_id = ?', (person['id'],))}
    days = [day for day in eligible if day.isoformat() not in occupied][:3]
    for day, status in zip(days, ('Pending', 'Approved', 'Rejected')):
        attendance = connection.execute('SELECT status FROM attendance WHERE employee_id = ? AND day = ?',
                                        (person['id'], day)).fetchone()
        if attendance is None:
            continue
        current = attendance['status']
        alternate = 'Remote' if current == 'Present' else 'Present'
        original, requested = (alternate, current) if status == 'Approved' else (current, alternate)
        note = {'Pending': '', 'Approved': 'Supervisor confirmed the work location.',
                'Rejected': 'The submitted record did not match the attendance log.'}[status]
        reviewed = min(today, day + timedelta(days=1)) if status != 'Pending' else None
        connection.execute('''
            INSERT INTO hr_attendance_corrections (employee_id, day, original_status, requested_status, reason,
                                                    status, requested_at, reviewed_at, reviewer_id, review_note)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (person['id'], day, original, requested, f'{DEMO_DESCRIPTION} · check recorded work location.',
              status, f'{day} 10:00:00', f'{reviewed} 14:15:00' if reviewed else None,
              leader['id'] if reviewed else None, note))
        log_activity(connection, leader if reviewed else person, 'HR Inbox' if reviewed else 'Time & Leave',
                     f'Sample attendance correction · {status.lower()}.', reviewed or day)


def add_checklist_examples(connection, employees, staff, leader, today):
    if not employees or not staff:
        return
    for index, owner in enumerate(staff):
        person = employees[index % len(employees)]
        kind = 'Onboarding' if index % 2 == 0 else 'Offboarding'
        completed = index % 4 >= 2
        due = today + timedelta(days=-4 if completed else 8 + index)
        if connection.execute('''
            SELECT 1 FROM hr_lifecycle_cases WHERE employee_id = ? AND kind = ? AND completed_on IS NULL
        ''', (person['id'], kind)).fetchone():
            continue
        checklist = connection.execute('''
            INSERT INTO hr_lifecycle_cases (employee_id, kind, due_on, completed_on, notes) VALUES (?, ?, ?, ?, ?)
        ''', (person['id'], kind, due, due - timedelta(days=1) if completed else None,
              f'{DEMO_DESCRIPTION} · exercise the checklist and handover tasks.')).lastrowid
        statuses = ('Done',) * 3 if completed else ('In progress', 'Done', 'To do')
        connection.executemany('''
            INSERT INTO hr_lifecycle_tasks (case_id, owner_id, title, due_on, status) VALUES (?, ?, ?, ?, ?)
        ''', [(checklist, leader['id'] if offset == 1 else owner['id'], task, due - timedelta(days=2 - offset), status)
              for offset, (task, status) in enumerate(zip(hr.CHECKLISTS[kind], statuses))])
        log_activity(connection, owner, 'Onboarding & Offboarding', f'Sample {kind.lower()} checklist task assigned.', today)


def add_payslip_examples(connection, person, actor, months):
    latest = connection.execute('''
        SELECT * FROM payroll WHERE employee_id = ? AND period <= ? ORDER BY period DESC LIMIT 1
    ''', (person['id'], months[0].strftime('%Y-%m'))).fetchone()
    if latest is None:
        return
    amounts = tuple(latest[key] for key in payroll.COMPONENTS)
    earliest = max(months[-1].strftime('%Y-%m'), person['joined_on'][:7])
    if not connection.execute('SELECT 1 FROM salary_structures WHERE employee_id = ?', (person['id'],)).fetchone():
        connection.execute('''
            INSERT INTO salary_structures (employee_id, effective_period, basic, hra, allowances, pf, tax, other, changed_by)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (person['id'], earliest, *amounts, actor))
    for month in reversed(months):
        period = month.strftime('%Y-%m')
        if period < earliest or connection.execute('SELECT 1 FROM payroll WHERE employee_id = ? AND period = ?',
                                                     (person['id'], period)).fetchone():
            continue
        payment = (None, '', '') if month == months[0] else (
            hr.next_month(month) - timedelta(days=1), 'Bank transfer', f'DEMO-{period}-{person["id"]:04d}')
        payslip = payroll._insert(connection, person['id'], period, person['name'], person['department'], amounts, payment)
        payroll._record(connection, payslip, actor, 'Sample payment imported' if payment[0] else 'Sample payslip prepared')


def add_payroll_preview(connection, staff, leader, month, today):
    period = month.strftime('%Y-%m')
    for index, person in enumerate(staff[:3]):
        structure = connection.execute('''
            SELECT * FROM salary_structures WHERE employee_id = ? AND effective_period <= ?
            ORDER BY effective_period DESC LIMIT 1
        ''', (person['id'], period)).fetchone()
        if structure is None or connection.execute('SELECT 1 FROM payroll WHERE employee_id = ? AND period = ?',
                                                    (person['id'], period)).fetchone():
            continue
        amounts = tuple(structure[key] for key in payroll.COMPONENTS)
        if sum(amounts[:3]) - sum(amounts[3:]) < 45_000:
            continue
        payslip = payroll._insert(connection, person['id'], period, person['name'], person['department'],
                                  (*amounts[:-1], amounts[-1] + 45_000))
        payroll._record(connection, payslip, leader['id'], 'Sample payslip prepared',
                        reason='Fictional uniform deduction for the payroll review exercise.')
        if index == 1:
            row = connection.execute('SELECT * FROM payroll WHERE id = ?', (payslip,)).fetchone()
            connection.execute('INSERT INTO payroll_deduction_reviews VALUES (?, ?, ?, ?)',
                               (payslip, row['version'], leader['id'], f'{today} 14:30:00'))
            payroll._record(connection, payslip, leader['id'], 'Other deductions reviewed', row)


def log_activity(connection, actor, page, summary, day):
    connection.execute('''
        INSERT INTO workspace_activity (module, department_id, actor_id, page, summary, saved_at)
        VALUES ('HRMS', ?, ?, ?, ?, ?)
    ''', (actor['department_id'], actor['id'], page, summary, f'{day} 14:30:00'))
