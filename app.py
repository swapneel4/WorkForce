from importlib import reload

from workforce import application


if __name__ == '__main__':
    # A Cloud update can leave the previous single-company module loaded.
    if not hasattr(application, 'HOSTED_COMPANY_KEY'):
        reload(application)
    application.main(hosted=True)
