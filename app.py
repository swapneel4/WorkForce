from importlib import reload

from workforce import company_access


if __name__ == '__main__':
    # Cloud updates can leave the previous sign-in modules loaded.
    if not hasattr(company_access, 'company_admin_ids'):
        reload(company_access)
    from workforce import application

    if not hasattr(application, 'hr_workflows'):
        from workforce.database import hr_records
        from workforce.views import hr_inbox, hr_lifecycle, hr_time, personal_requests

        for module in (hr_records, hr_time, hr_inbox, hr_lifecycle, personal_requests):
            reload(module)
        reload(application)
    application.main(hosted=True)
