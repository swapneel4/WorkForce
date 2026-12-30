import argparse
import csv
import os
from datetime import date
from getpass import getpass
from pathlib import Path
from secrets import token_urlsafe
from tempfile import NamedTemporaryFile

from workforce.database.accounts import (SAMPLE_EMAIL_SUFFIX, SAMPLE_PASSWORD, initialize_account, password_fields,
                                         set_sample_passwords)
from workforce.database.store import Store
from workforce.domain import workspace_for


CREDENTIAL_COLUMNS = ('Name', 'Department', 'Title', 'Portal', 'Username', 'Password')


def provision_roster(store):
    output = store.path.parent / 'workforce-accounts.csv'
    roster = store.all('''
        SELECT e.id, e.name, e.email, e.title, d.name AS department FROM employees e
        JOIN departments d ON d.id = e.department_id
        WHERE e.status = 'Active' AND NOT EXISTS (SELECT 1 FROM employee_credentials c WHERE c.employee_id = e.id)
        ORDER BY d.name, e.name
    ''')
    if not roster:
        print('All active employees have passwords.')
        return
    if output.exists():
        raise ValueError('Move the existing workforce-accounts.csv to a private location before provisioning more accounts.')

    generated = [(person, 'WF-' + token_urlsafe(18)) for person in roster]
    entries = [(person, password, password_fields(password)) for person, password in generated]
    created = False
    try:
        with store.connect(write=True) as connection:
            with output.open('x', newline='', encoding='utf-8-sig') as file:
                created = True
                writer = csv.writer(file)
                writer.writerow(CREDENTIAL_COLUMNS)
                for person, password, fields in entries:
                    added = connection.execute('''
                        INSERT INTO employee_credentials (employee_id, salt, password_hash) VALUES (?, ?, ?)
                        ON CONFLICT(employee_id) DO NOTHING
                    ''', (person['id'], *fields)).rowcount
                    if added:
                        writer.writerow((person['name'], person['department'], person['title'], workspace_for(person['department']),
                                         person['email'], password))
    except BaseException:
        if created:
            output.unlink(missing_ok=True)
        raise
    print(f'Account credentials saved to {output}')


def provision_sample_login(store):
    output = store.path.parent / 'workforce-accounts.csv'
    existing = []
    if output.exists():
        with output.open(newline='', encoding='utf-8-sig') as file:
            reader = csv.DictReader(file)
            if tuple(reader.fieldnames or ()) != CREDENTIAL_COLUMNS:
                raise ValueError('The existing workforce-accounts.csv has unexpected columns.')
            existing = [row for row in reader if not row['Username'].casefold().endswith(SAMPLE_EMAIL_SUFFIX)]
    roster = set_sample_passwords(store)
    pending = None
    try:
        with NamedTemporaryFile(mode='w', newline='', encoding='utf-8-sig', dir=output.parent, delete=False) as file:
            pending = Path(file.name)
            writer = csv.writer(file)
            writer.writerow(CREDENTIAL_COLUMNS)
            writer.writerows([row[column] for column in CREDENTIAL_COLUMNS] for row in existing)
            for person in roster:
                writer.writerow((person['name'], person['department'], person['title'], workspace_for(person['department']),
                                 person['email'], SAMPLE_PASSWORD))
        pending.replace(output)
    finally:
        if pending is not None:
            pending.unlink(missing_ok=True)
    print(f'Employee login enabled for {len(roster)} fictional accounts. Credentials saved to {output}')


def prompt_password():
    password = getpass('New password: ')
    if password != getpass('Confirm password: '):
        raise ValueError('The passwords do not match.')
    if not 12 <= len(password) <= 128:
        raise ValueError('Passwords must contain 12 to 128 characters.')
    return password


def main():
    parser = argparse.ArgumentParser(description='Manage local WorkForce sign-in accounts.')
    commands = parser.add_subparsers(dest='action', required=True)
    commands.add_parser('provision', help='Create random passwords for the active roster and write a private CSV.')
    commands.add_parser('sample-login', help='Enable the employee picker and shared password for the fictional roster.')
    reset = commands.add_parser('reset', help='Set or reset a password for an active employee.')
    reset.add_argument('username', help='Employee work email')
    setup = commands.add_parser('setup-hr', help='Set up the first HR leader in an empty workspace.')
    setup.add_argument('name')
    setup.add_argument('username', help='Employee work email')
    args = parser.parse_args()
    root = Path(__file__).resolve().parent.parent
    store = Store(Path(os.environ.get('WORKFORCE_DB', root / 'data' / 'honda_demo.sqlite3')).resolve())
    store.initialize(demo=os.environ.get('WORKFORCE_DEMO', '1') != '0')
    try:
        if args.action == 'provision':
            provision_roster(store)
        elif args.action == 'sample-login':
            provision_sample_login(store)
        else:
            password = prompt_password()
            if args.action == 'setup-hr':
                name, email = args.name.strip(), args.username.strip()
                if not name or not email.partition('@')[0] or '.' not in email.partition('@')[2]:
                    raise ValueError('Enter a name and a valid work email for the HR lead.')
                store.add_first_hr_lead(name, email, date.today())
            initialize_account(store, args.username, password, replace=True)
            print('Password saved.')
    except (OSError, ValueError) as exc:
        parser.exit(1, f'{exc}\n')


if __name__ == '__main__':
    main()
