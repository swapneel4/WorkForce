from dataclasses import dataclass

from workforce.database import accounts
from workforce.domain import is_executive, manages_hr, workspace_for


@dataclass(frozen=True)
class LoginType:
    label: str
    module: str
    audience: str


LOGIN_TYPES = {
    'crm-management': LoginType('CRM Management', 'CRM', 'For department VPs and CXOs outside HR.'),
    'crm-employee': LoginType('CRM Employee', 'CRM', 'For employees and department managers outside HR.'),
    'hrm-management': LoginType('HRM Management', 'HRMS', 'For the VP of HR and the CHRO.'),
    'hrm-employee': LoginType('HRM Employee', 'HRMS', 'For HR employees and HR managers.'),
}
DEFAULT_LOGIN_TYPE = 'crm-employee'
SIGN_IN_ERROR = 'Sign-in failed. Check your company, login type, and credentials.'


def login_type_for(person):
    if workspace_for(person['department']) == 'CRM':
        return 'crm-management' if is_executive(person) else 'crm-employee'
    return 'hrm-management' if manages_hr(person) else 'hrm-employee'


def authenticate_login(store, login_type, username, password):
    session = accounts.authenticate(store, LOGIN_TYPES[login_type].module, username, password)
    person = accounts.session_employee(store, session) if session else None
    return session if person and login_type_for(person) == login_type else None
