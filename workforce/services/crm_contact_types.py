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
