from workforce.database import crm_demo_examples
from workforce.database.department_crm import DEMO_ITEMS


SALES_ACCOUNTS = (
    'Harborline Fleet Services', 'Silvergrove Vehicle Rentals', 'Cedarcrest Campus Mobility',
    'Northstar Regional Deliveries', 'Riverbend Leasing Group', 'Oakbridge Dealer Network',
    'Bluefern Corporate Transport', 'Suntrail Workshop Partners',
)
CONTACT_NAMES = ('Asha Mehta', 'Neel Rao', 'Tara Joshi', 'Aman Sen', 'Ira Nair', 'Dev Shah', 'Maya Kale', 'Ria Anand')


def seed_crm_examples(connection, departments, today):
    crm_demo_examples.seed_crm_examples(
        connection, departments, today, items_by_department=DEMO_ITEMS, accounts=SALES_ACCOUNTS,
        contact_names=CONTACT_NAMES, email_domain='honda-demo.example',
        sales_note='Review delivery dates and the vehicle shortlist with the fleet coordinator.',
        deal_value=450_000, sales_project='Fleet account',
    )
    link_legacy_contacts(connection)


def link_legacy_contacts(connection):
    connection.execute('''
        UPDATE crm_function_records AS record
        SET contact_id = contact.id
        FROM crm_contacts AS contact
        WHERE record.contact_id IS NULL AND record.department_id = contact.department_id
          AND contact.name = record.counterparty COLLATE NOCASE
          AND record.notes IN ('Fictional Honda demo record.', 'Completed in the previous cycle.')
    ''')
