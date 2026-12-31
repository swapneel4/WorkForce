from dataclasses import dataclass


@dataclass(frozen=True)
class Company:
    name: str
    email_domain: str


DEFAULT_COMPANY = 'honda'
COMPANIES = {
    DEFAULT_COMPANY: Company('Honda India', 'honda-demo.example'),
    'shoei': Company('Shoei', 'shoei-demo.example'),
    'brembo': Company('Brembo', 'brembo-demo.example'),
}


def read_company_cookie(value):
    if not isinstance(value, str):
        return DEFAULT_COMPANY, None
    company, separator, token = value.partition('.')
    return (company, token) if separator else (DEFAULT_COMPANY, value)


def company_cookie(company, token):
    return f'{company}.{token}'
