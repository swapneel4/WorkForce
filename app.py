from importlib import reload

from workforce import application


if __name__ == '__main__':
    # A Cloud update can leave the previous login module loaded.
    if not hasattr(application, 'LOGIN_TYPES'):
        reload(application)
    application.main(hosted=True)
