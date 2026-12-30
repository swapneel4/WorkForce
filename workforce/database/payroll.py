import json
from datetime import date

from workforce.database.hr_records import hr_actor, next_month


COMPONENTS = {
    'basic': 'Basic salary', 'hra': 'HRA', 'allowances': 'Allowances',
    'pf': 'Provident fund', 'tax': 'Tax deduction', 'other': 'Other deductions',
}
PAYMENT_METHODS = ('Bank transfer', 'Cash', 'Cheque', 'Other')
SNAPSHOT_FIELDS = (*COMPONENTS, 'gross', 'deductions', 'net', 'paid_on', 'payment_method', 'payment_reference')


def _period_start(period):
    try:
        return date.fromisoformat(f'{period}-01')
    except ValueError as exc:
        raise ValueError('Select a valid pay month.') from exc


def _check_amounts(amounts):
    if len(amounts) != len(COMPONENTS) or any(not isinstance(value, int) or value < 0 for value in amounts):
        raise ValueError('Enter a valid nonnegative amount for every salary component.')
    if sum(amounts[:3]) < sum(amounts[3:]):
        raise ValueError('Total deductions cannot exceed gross pay.')


def _payment_fields(paid_on, method, reference):
    if paid_on is None:
        return None, '', ''
    payment_date = date.fromisoformat(str(paid_on))
    if payment_date > date.today():
        raise ValueError('Payment date cannot be in the future.')
    if method and method not in PAYMENT_METHODS:
        raise ValueError('Choose a valid payment method.')
    if len(reference.strip()) > 80:
        raise ValueError('Use up to 80 characters for the payment reference.')
    return payment_date.isoformat(), method or '', reference.strip()


def structures(store, employee_id):
    return store.all('''
        SELECT s.*, e.name AS saved_by FROM salary_structures s JOIN employees e ON e.id = s.changed_by
        WHERE s.employee_id = ? ORDER BY s.effective_period DESC
    ''', (employee_id,))


def effective_structure(store, employee_id, period):
    return store.one('''
        SELECT * FROM salary_structures WHERE employee_id = ? AND effective_period <= ?
        ORDER BY effective_period DESC LIMIT 1
    ''', (employee_id, period))


def save_structure(store, actor_id, employee_id, period, amounts):
    _period_start(period)
    _check_amounts(amounts)
    with store.connect(write=True) as connection:
        hr_actor(connection, actor_id, leader=True)
        employee = connection.execute('SELECT joined_on FROM employees WHERE id = ?', (employee_id,)).fetchone()
        if employee is None or period < employee['joined_on'][:7]:
            raise ValueError('Choose an effective month from the employee’s joining month onward.')
        connection.execute('''
            INSERT INTO salary_structures (employee_id, effective_period, basic, hra, allowances, pf, tax, other, changed_by)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(employee_id, effective_period) DO UPDATE SET basic = excluded.basic, hra = excluded.hra,
                allowances = excluded.allowances, pf = excluded.pf, tax = excluded.tax, other = excluded.other,
                changed_by = excluded.changed_by, saved_at = datetime('now', 'localtime')
        ''', (employee_id, period, *amounts, actor_id))


def _record(connection, payslip_id, actor_id, action, before=None, reason=''):
    current = connection.execute('SELECT * FROM payroll WHERE id = ?', (payslip_id,)).fetchone()
    previous = json.dumps({key: before[key] for key in SNAPSHOT_FIELDS}) if before is not None else None
    snapshot = json.dumps({key: current[key] for key in SNAPSHOT_FIELDS})
    connection.execute('''
        INSERT INTO payroll_history (payroll_id, actor_id, action, reason, previous, current)
        VALUES (?, ?, ?, ?, ?, ?)
    ''', (payslip_id, actor_id, action, reason, previous, snapshot))


def history(store, payslip_id):
    rows = store.all('''
        SELECT h.*, e.name AS actor FROM payroll_history h LEFT JOIN employees e ON e.id = h.actor_id
        WHERE h.payroll_id = ? ORDER BY h.id DESC
    ''', (payslip_id,))
    return [{**row, 'previous': json.loads(row['previous']) if row['previous'] else {},
             'current': json.loads(row['current'])} for row in rows]


def _insert(connection, employee_id, period, name, department, amounts, payment=(None, '', '')):
    return connection.execute('''
        INSERT INTO payroll (employee_id, period, employee_name, department_name, basic, hra, allowances,
                             pf, tax, other, paid_on, payment_method, payment_reference)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    ''', (employee_id, period, name, department, *amounts, *payment)).lastrowid


def save_payslip(store, employee_id, period, amounts, *, actor_id=None, expected_version=None,
                 paid_on=None, method='', reference=''):
    _period_start(period)
    _check_amounts(amounts)
    payment = _payment_fields(paid_on, method, reference)
    with store.connect(write=True) as connection:
        if actor_id is not None:
            hr_actor(connection, actor_id, leader=True)
        before = connection.execute('SELECT * FROM payroll WHERE employee_id = ? AND period = ?',
                                    (employee_id, period)).fetchone()
        if before is not None and before['paid_on']:
            raise ValueError('This payslip is completed. Reopen it for correction before changing amounts.')
        current_version = before['version'] if before is not None else 0
        if expected_version is not None and current_version != expected_version:
            raise ValueError('This payslip changed while you were editing. Reopen the employee’s payslip to continue.')
        if before is None:
            employee = connection.execute('''
                SELECT e.name, COALESCE(NULLIF(d.display_name, ''), d.name) AS department
                FROM employees e JOIN departments d ON d.id = e.department_id WHERE e.id = ?
            ''', (employee_id,)).fetchone()
            if employee is None:
                raise ValueError('Choose an employee with a valid payroll record.')
            payslip_id = _insert(connection, employee_id, period, employee['name'], employee['department'], amounts, payment)
            action = 'Generated'
        else:
            payslip_id = before['id']
            connection.execute('''
                UPDATE payroll SET basic = ?, hra = ?, allowances = ?, pf = ?, tax = ?, other = ?,
                    paid_on = ?, payment_method = ?, payment_reference = ?, version = version + 1 WHERE id = ?
            ''', (*amounts, *payment, payslip_id))
            action = 'Amounts saved'
        _record(connection, payslip_id, actor_id, 'Saved and completed' if paid_on else action, before)


def complete_payment(store, payslip_id, period, paid_on, *, actor_id=None, expected_version=None, method='', reference=''):
    if paid_on is None:
        raise ValueError('Choose a payment date.')
    payment = _payment_fields(paid_on, method, reference)
    with store.connect(write=True) as connection:
        if actor_id is not None:
            hr_actor(connection, actor_id, leader=True)
        before = connection.execute('SELECT * FROM payroll WHERE id = ? AND period = ?', (payslip_id, period)).fetchone()
        if before is None or before['paid_on'] or (expected_version is not None and before['version'] != expected_version):
            raise ValueError('This payslip is completed or has changed. Review the current payslip before continuing.')
        connection.execute('''
            UPDATE payroll SET paid_on = ?, payment_method = ?, payment_reference = ?, version = version + 1 WHERE id = ?
        ''', (*payment, payslip_id))
        _record(connection, payslip_id, actor_id, 'Payment completed', before)


def reopen_payslip(store, payslip_id, period, paid_on, *, actor_id=None, expected_version=None, reason=''):
    if actor_id is not None and not reason.strip():
        raise ValueError('Enter a reason for reopening the payslip.')
    with store.connect(write=True) as connection:
        if actor_id is not None:
            hr_actor(connection, actor_id, leader=True)
        before = connection.execute('SELECT * FROM payroll WHERE id = ? AND period = ?', (payslip_id, period)).fetchone()
        if (before is None or not before['paid_on'] or before['paid_on'] != str(paid_on)
                or (expected_version is not None and before['version'] != expected_version)):
            raise ValueError('This payslip has changed or was already reopened. Select it again.')
        connection.execute('''
            UPDATE payroll SET paid_on = NULL, payment_method = '', payment_reference = '', version = version + 1 WHERE id = ?
        ''', (payslip_id,))
        _record(connection, payslip_id, actor_id, 'Reopened for correction', before, reason.strip())


_MISSING = '''
    SELECT e.id, e.name, COALESCE(NULLIF(d.display_name, ''), d.name) AS department,
           s.effective_period, s.basic, s.hra, s.allowances, s.pf, s.tax, s.other
    FROM employees e JOIN departments d ON d.id = e.department_id
    LEFT JOIN salary_structures s ON s.employee_id = e.id AND s.effective_period = (
        SELECT MAX(previous.effective_period) FROM salary_structures previous
        WHERE previous.employee_id = e.id AND previous.effective_period <= :period
    )
    WHERE e.status = 'Active' AND e.joined_on < :end
      AND NOT EXISTS (SELECT 1 FROM payroll p WHERE p.employee_id = e.id AND p.period = :period)
    ORDER BY e.name COLLATE NOCASE, e.id
'''


def missing_payslips(store, period):
    return store.all(_MISSING, {'period': period, 'end': next_month(_period_start(period))})


def generate_missing(store, actor_id, period, employee_ids):
    if not employee_ids:
        raise ValueError('Select at least one employee with a salary structure.')
    with store.connect(write=True) as connection:
        hr_actor(connection, actor_id, leader=True)
        missing = connection.execute(_MISSING, {'period': period, 'end': next_month(_period_start(period))}).fetchall()
        targets = set(employee_ids)
        count = 0
        for row in missing:
            if row['id'] in targets and row['effective_period']:
                payslip_id = _insert(connection, row['id'], period, row['name'], row['department'],
                                     tuple(row[key] for key in COMPONENTS))
                _record(connection, payslip_id, actor_id, 'Generated from salary structure',
                        reason=f"Salary structure effective {row['effective_period']}")
                count += 1
        if not count:
            raise ValueError('No selected payslips are eligible to generate. Refresh the preview.')
        return count


def pending_attendance(store, period):
    first = _period_start(period)
    return store.all('''
        SELECT c.id, e.name, c.day, c.requested_status, c.reason FROM hr_attendance_corrections c
        JOIN employees e ON e.id = c.employee_id
        LEFT JOIN payroll p ON p.employee_id = e.id AND p.period = :period
        WHERE c.status = 'Pending' AND c.day >= :first AND c.day < :end AND p.paid_on IS NULL
          AND (e.status = 'Active' OR p.id IS NOT NULL) ORDER BY c.day, e.name
    ''', {'period': period, 'first': first, 'end': next_month(first)})


def deduction_flags(store, period):
    return store.all('''
        SELECT p.* FROM payroll p LEFT JOIN payroll_deduction_reviews r ON r.payroll_id = p.id AND r.version = p.version
        WHERE p.period = ? AND p.paid_on IS NULL AND p.other > 0 AND r.payroll_id IS NULL ORDER BY p.employee_name
    ''', (period,))


def review_deduction(store, actor_id, payslip_id, version):
    with store.connect(write=True) as connection:
        hr_actor(connection, actor_id, leader=True)
        row = connection.execute('SELECT * FROM payroll WHERE id = ? AND version = ? AND paid_on IS NULL AND other > 0',
                                 (payslip_id, version)).fetchone()
        if row is None:
            raise ValueError('This payslip changed. Review the current deductions first.')
        inserted = connection.execute('''
            INSERT INTO payroll_deduction_reviews (payroll_id, version, reviewer_id) VALUES (?, ?, ?)
            ON CONFLICT DO NOTHING
        ''', (payslip_id, version, actor_id)).rowcount
        if not inserted:
            raise ValueError('This deduction has already been reviewed.')
        _record(connection, payslip_id, actor_id, 'Other deductions reviewed', row)
