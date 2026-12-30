from decimal import Decimal, ROUND_HALF_UP


STAGES = ('New', 'Contacted', 'Qualified', 'Proposal', 'Won', 'Lost')
TASK_STATUSES = ('To do', 'In progress', 'Done')
JOB_LEVELS = ('Employee', 'Manager', 'VP', 'CXO')
HR_DEPARTMENT = 'Human Resources'


def is_executive(person):
    return person['job_level'] in ('VP', 'CXO')


def workspace_for(department):
    function = department.strip().casefold()
    if function in (HR_DEPARTMENT.casefold(), 'hr'):
        return 'HRMS'
    return 'CRM'


def manages_hr(person):
    return workspace_for(person['department']) == 'HRMS' and (person['job_level'] == 'VP' or (
        person['job_level'] == 'CXO' and person['title'].casefold() in ('chief human resources officer', 'chro')
    ))


def crm_owner(person):
    return None if is_executive(person) else person['id']


def paise(amount):
    return int((Decimal(str(amount)) * 100).quantize(Decimal('1'), rounding=ROUND_HALF_UP))


def project_status(project, today):
    if project['total_tasks'] and project['done_tasks'] == project['total_tasks']:
        return 'Complete'
    if project['due_on'] < today.isoformat():
        return 'Overdue'
    if project['start_on'] > today.isoformat():
        return 'Planned'
    return 'Active'
