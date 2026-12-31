from urllib.parse import parse_qs, urlsplit

from starlette.concurrency import run_in_threadpool
from starlette.responses import PlainTextResponse, RedirectResponse
from starlette.routing import Route

from workforce import company_access
from workforce.companies import company_cookie, read_company_cookie
from workforce.company_workspaces import available_companies, company_workspace
from workforce.database import sessions
from workforce.login_access import LOGIN_TYPES, authenticate_login


def _origin(request):
    try:
        origin = urlsplit(request.headers.get('origin', ''))
    except ValueError:
        return None
    if (origin.scheme not in ('http', 'https') or origin.netloc.lower() != request.headers.get('host', '').lower()
            or request.headers.get('sec-fetch-site') not in (None, 'same-origin')):
        return None
    return origin


def _reply(request, suffix=''):
    prefix = request.scope.get('root_path', '').rstrip('/')
    return RedirectResponse(f'{prefix}/{suffix}', status_code=303, headers={'Cache-Control': 'no-store'})


def _cookie_params(request, origin):
    return dict(path=request.scope.get('root_path', '') or '/', httponly=True, samesite='lax',
                secure=origin.scheme == 'https' or request.url.scheme == 'https')


async def _fields(request):
    if request.headers.get('content-type', '').split(';', 1)[0] != 'application/x-www-form-urlencoded':
        raise ValueError('Unsupported form type')
    content = bytearray()
    async for chunk in request.stream():
        if len(content) + len(chunk) > 4096:
            raise ValueError('Form is too large')
        content.extend(chunk)
    return {key: values[0] for key, values in parse_qs(content.decode('utf-8'), max_num_fields=5).items()}


def _issue(company, login_type, username, password, remember, previous_cookie):
    store = company_workspace(company)
    signed_in = authenticate_login(store, login_type, username, password)
    if signed_in is None:
        return None
    previous_company, previous_token = read_company_cookie(previous_cookie)
    token = sessions.create(store, signed_in, remember, previous_token if previous_company == company else None)
    if token and previous_token and previous_company != company and previous_company in available_companies():
        sessions.revoke(company_workspace(previous_company), previous_token)
    return token


async def sign_in_company(request):
    origin = _origin(request)
    if origin is None:
        return PlainTextResponse('Open WorkForce to sign in.', status_code=403)
    try:
        fields = await _fields(request)
    except (UnicodeError, ValueError):
        return PlainTextResponse('Invalid sign-in form.', status_code=400)
    remember = fields.get('remember') == '1'
    token = await run_in_threadpool(company_access.issue, fields.get('username', '')[:80], fields.get('password', ''),
                                    remember, request.cookies.get(company_access.COMPANY_ACCESS_COOKIE))
    if token is None:
        return _reply(request, '?company_error=1')
    await run_in_threadpool(_revoke, request.cookies.get(sessions.COOKIE_NAME))
    response = _reply(request)
    cookie_params = _cookie_params(request, origin)
    response.set_cookie(company_access.COMPANY_ACCESS_COOKIE, token,
                        max_age=sessions.REMEMBER_SECONDS if remember else None, **cookie_params)
    response.delete_cookie(sessions.COOKIE_NAME, **cookie_params)
    return response


async def sign_in(request):
    origin = _origin(request)
    if origin is None:
        return PlainTextResponse('Open WorkForce to sign in.', status_code=403)
    try:
        fields = await _fields(request)
    except (UnicodeError, ValueError):
        return PlainTextResponse('Invalid sign-in form.', status_code=400)
    login_type = fields.get('login_type')
    if login_type not in LOGIN_TYPES:
        return PlainTextResponse('Choose a login type.', status_code=400)
    company = await run_in_threadpool(company_access.lookup, request.cookies.get(company_access.COMPANY_ACCESS_COOKIE))
    if company is None:
        return _reply(request)
    remember = fields.get('remember') == '1'
    token = await run_in_threadpool(_issue, company, login_type, fields.get('username', '')[:180], fields.get('password', ''),
                                    remember, request.cookies.get(sessions.COOKIE_NAME))
    if token is None:
        return _reply(request, f'?login_error={login_type}')
    response = _reply(request)
    response.set_cookie(sessions.COOKIE_NAME, company_cookie(company, token), max_age=sessions.REMEMBER_SECONDS if remember else None,
                        **_cookie_params(request, origin))
    return response


def _revoke(cookie):
    company, token = read_company_cookie(cookie)
    if token and company in available_companies():
        sessions.revoke(company_workspace(company), token)


async def sign_out(request):
    origin = _origin(request)
    if origin is None:
        return PlainTextResponse('Open WorkForce to sign out.', status_code=403)
    await run_in_threadpool(_revoke, request.cookies.get(sessions.COOKIE_NAME))
    response = _reply(request)
    response.delete_cookie(sessions.COOKIE_NAME, **_cookie_params(request, origin))
    return response


async def sign_out_company(request):
    origin = _origin(request)
    if origin is None:
        return PlainTextResponse('Open WorkForce to sign out.', status_code=403)
    await run_in_threadpool(company_access.revoke, request.cookies.get(company_access.COMPANY_ACCESS_COOKIE))
    await run_in_threadpool(_revoke, request.cookies.get(sessions.COOKIE_NAME))
    response = _reply(request)
    for cookie in (company_access.COMPANY_ACCESS_COOKIE, sessions.COOKIE_NAME):
        response.delete_cookie(cookie, **_cookie_params(request, origin))
    return response


ROUTES = [Route('/workforce/company/login', sign_in_company, methods=['POST']),
          Route('/workforce/company/logout', sign_out_company, methods=['POST']),
          Route('/workforce/session/login', sign_in, methods=['POST']),
          Route('/workforce/session/logout', sign_out, methods=['POST'])]
