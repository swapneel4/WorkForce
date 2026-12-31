from importlib import reload

from workforce import company_access


if __name__ == '__main__':
    # Cloud updates can leave the previous sign-in modules loaded.
    if not hasattr(company_access, 'company_admin_ids'):
        reload(company_access)
    from workforce import application

    if not hasattr(application, 'company_admin_ids'):
        reload(application)
    application.main(hosted=True)
