from importlib import reload

from workforce import company_access, company_workspaces
from workforce.database import accounts


if __name__ == '__main__':
    # Cloud updates can leave the previous sign-in modules loaded.
    cached_login_modules = not (
        hasattr(accounts, '_SAMPLE_PASSWORD_VERSION')
        and hasattr(company_workspaces, 'is_demo_workspace')
        and hasattr(company_access, '_PREVIOUS_SAMPLE_PASSWORD')
    )
    if cached_login_modules:
        for module in (accounts, company_workspaces, company_access):
            reload(module)
    from workforce import application

    if not hasattr(application, 'hr_workflows'):
        from workforce.database import hr_records
        from workforce.views import hr_inbox, hr_lifecycle, hr_time, personal_requests

        for module in (hr_records, hr_time, hr_inbox, hr_lifecycle, personal_requests):
            reload(module)
        reload(application)
    elif cached_login_modules:
        reload(application)
    application.main(hosted=True)
