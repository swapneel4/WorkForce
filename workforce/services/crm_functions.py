from dataclasses import dataclass


@dataclass(frozen=True)
class Function:
    navigation: str
    types: tuple[str, ...]
    stages: tuple[str, ...]
    closed: tuple[str, ...]
    entity: str
    amount_label: str | None = None
    payments: bool = False


FUNCTIONS = {
    'finance': Function('Invoices & payments', ('Supplier invoice', 'Customer invoice', 'Expense claim'),
                        ('Pending approval', 'Awaiting payment', 'Partially paid', 'Paid', 'Rejected'),
                        ('Paid', 'Rejected'), 'Vendor or customer', 'Invoice amount', True),
    'marketing': Function('Campaigns', ('Campaign', 'Content review', 'Partner event'),
                          ('Planned', 'In review', 'Live', 'Completed'), ('Completed',), 'Channel or partner', 'Budget'),
    'engineering': Function('Engineering requests', ('Change request', 'Design issue', 'Validation request'),
                            ('Submitted', 'In review', 'In progress', 'Validated', 'Closed'), ('Closed',), 'Vehicle system'),
    'manufacturing': Function('Work orders', ('Production order', 'Maintenance', 'Line issue'),
                              ('Scheduled', 'In progress', 'Blocked', 'Completed'), ('Completed',), 'Plant or line'),
    'quality': Function('Quality cases', ('Audit', 'Nonconformance', 'Corrective action'),
                        ('Reported', 'Investigating', 'Corrective action', 'Verified', 'Closed'), ('Closed',), 'Site or process'),
    'supply chain': Function('Procurement', ('Purchase order', 'Supplier onboarding', 'Delivery issue'),
                             ('Requested', 'Approved', 'In transit', 'Received', 'Cancelled'),
                             ('Received', 'Cancelled'), 'Supplier', 'Order value'),
    'information technology': Function('IT service desk', ('Incident', 'Access request', 'Change request'),
                                       ('New', 'Assigned', 'In progress', 'Resolved'), ('Resolved',), 'System'),
    'customer service': Function('Service cases', ('Warranty claim', 'Customer complaint', 'Service enquiry'),
                                 ('Open', 'Assigned', 'Awaiting customer', 'Resolved'), ('Resolved',), 'Customer or dealership'),
    'operations': Function('Operations requests', ('Process improvement', 'Operations issue', 'Service request'),
                           ('New', 'Planned', 'In progress', 'Completed'), ('Completed',), 'Process or location'),
}

DEFAULT_FUNCTION = Function('Department requests', ('Request', 'Issue', 'Review'),
                            ('New', 'In progress', 'Completed'), ('Completed',), 'Team or partner')

CONTACT_TYPES = {
    'sales': ('Customer', 'Dealer', 'Partner'),
    'finance': ('Vendor', 'Customer', 'Internal team'),
    'marketing': ('Media partner', 'Dealer', 'Agency'),
    'supply chain': ('Supplier', 'Logistics partner', 'Internal team'),
    'customer service': ('Customer', 'Dealership', 'Service partner'),
    'information technology': ('Vendor', 'System owner', 'Internal team'),
}


def contact_types(department):
    return CONTACT_TYPES.get(department.strip().casefold(), ('Partner', 'Vendor', 'Internal team'))


def is_sales(department):
    return department.strip().casefold() == 'sales'


def function_for(department):
    return FUNCTIONS.get(department.strip().casefold(), DEFAULT_FUNCTION)
