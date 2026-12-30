"""Start one public Django worker and a token-protected loopback Flask worker.

No migration/seed, public Flask endpoint, or credential output occurs here.
"""
import os
import re
import signal
import subprocess
import sys
import time
from urllib.request import ProxyHandler, Request, build_opener
from urllib.error import URLError

class BootstrapError(ValueError):
    """Safe operator-facing diagnostic. Never include environment values."""


STOP = False


def stop(_signum, _frame):
    global STOP
    STOP = True


def configuration(env):
    required = ('CB_SECRET_KEY', 'CB_ML_TOKEN', 'CB_DB_HOST', 'CB_DB_NAME',
                'CB_DB_USER', 'CB_DB_PASSWORD', 'CB_DB_SCHEMA', 'CB_DB_SSLROOTCERT')
    missing = [k for k in required if not env.get(k)]
    if missing:
        raise BootstrapError('CFG_MISSING:' + ','.join(missing))
    if len(env['CB_SECRET_KEY']) < 50:
        raise BootstrapError('CFG_DJANGO_SECRET_TOO_SHORT')
    if len(env['CB_ML_TOKEN']) < 32:
        raise BootstrapError('CFG_ML_TOKEN_TOO_SHORT')
    if env['CB_SECRET_KEY'] == env['CB_ML_TOKEN']:
        raise BootstrapError('CFG_SECRETS_MUST_DIFFER')
    if env.get('CB_ENV') != 'production':
        raise BootstrapError('CFG_ENV_NOT_PRODUCTION')
    if env.get('CB_DB_SSLMODE') != 'verify-full':
        raise BootstrapError('CFG_TLS_MODE')
    from config.db_guard import validate_database
    if env.get('CB_DB_PROVIDER') != 'supabase':
        raise BootstrapError('CFG_DB_PROVIDER')
    codes = {
        'Private schema required': 'CFG_DB_SCHEMA',
        'Project reference required': 'CFG_PROJECT_REF',
        'Restricted runtime role required': 'CFG_RUNTIME_ROLE',
        'Only database session port 5432 is supported': 'CFG_DB_PORT_OR_NAME',
        'Confirm the regional session host': 'CFG_POOLER_HOST',
        'Select direct or session mode': 'CFG_DB_MODE',
        'Database target or role mismatch': 'CFG_DB_HOST_OR_USER',
        'Verified TLS and CA are required': 'CFG_TLS_CA_REQUIRED',
    }
    try:
        validate_database(env)
    except ValueError as exc:
        raise BootstrapError(codes.get(str(exc), 'CFG_DB_GUARD')) from None
    ca = env['CB_DB_SSLROOTCERT']
    if not os.path.isfile(ca):
        raise BootstrapError('CFG_CA_NOT_FILE')
    try:
        with open(ca, 'rb') as f:
            if not f.read(1):
                raise BootstrapError('CFG_CA_EMPTY')
    except OSError:
        raise BootstrapError('CFG_CA_UNREADABLE') from None
    try:
        port = int(env.get('PORT', '10000'))
    except (ValueError, TypeError):
        raise BootstrapError('CFG_PORT_FORMAT') from None
    if not (1024 <= port <= 65535) or port in (5100, 18012, 18013, 19099):
        raise BootstrapError('CFG_PORT_RANGE')
    hostname = env.get('RENDER_EXTERNAL_HOSTNAME', '')
    if not re.fullmatch(r'[a-z0-9][a-z0-9-]*\.onrender\.com', hostname):
        raise BootstrapError('CFG_RENDER_HOSTNAME')
    web_env = dict(env)
    web_env.update(CB_ML_URL='http://127.0.0.1:5100',
        CB_ML_ALLOWED_HOSTS='', CB_ALLOWED_HOSTS=hostname+',127.0.0.1,localhost',
        CB_CSRF_TRUSTED_ORIGINS='https://'+hostname,
        DJANGO_SETTINGS_MODULE='config.render_settings')
    # Public ingress must be verified to replace forwarded scheme headers.
    if web_env.get('CB_TRUST_PROXY_SSL') != '1':
        raise BootstrapError('CFG_PROXY_TLS')
    ml_env = {k: v for k, v in env.items() if k in
              ('PATH', 'LANG', 'LC_ALL', 'HOME', 'TZ', 'PYTHONUNBUFFERED',
               'PYTHONDONTWRITEBYTECODE', 'CB_ML_TOKEN')}
    return port, web_env, ml_env


def command(module, address, *args):
    return [sys.executable, '-m', 'gunicorn', module, '--bind', address,
            '--workers', '1', '--timeout', '30', '--graceful-timeout', '15', *args]


def shutdown(children):
    for child in children:
        if child.poll() is None:
            child.terminate()
    deadline = time.monotonic() + 18
    for child in children:
        try:
            child.wait(timeout=max(0.1, deadline-time.monotonic()))
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait()


def wait_flask(child, token):
    opener = build_opener(ProxyHandler({}))
    request = Request('http://127.0.0.1:5100/health',
                      headers={'Authorization': 'Bearer ' + token})
    deadline = time.monotonic()+20
    while not STOP and child.poll() is None and time.monotonic() < deadline:
        try:
            with opener.open(request, timeout=1) as response:
                if response.status == 200:
                    return True
        except (URLError, OSError):
            pass
        time.sleep(.2)
    return False


def run(env):
    port, web_env, ml_env = configuration(env)
    children = []
    try:
        # Read-only preflight; no startup migration. Fail if schema is missing.
        check = subprocess.Popen([sys.executable, 'manage.py', 'migrate', '--check'],
                                 env=web_env)
        children.append(check)
        deadline = time.monotonic() + 45
        while check.poll() is None and not STOP and time.monotonic() < deadline:
            time.sleep(.2)
        if STOP:
            return 0
        if check.poll() != 0:
            return 1
        ml = subprocess.Popen(command('ml_service.wsgi:app', '127.0.0.1:5100'),
                              env=ml_env)
        children.append(ml)
        if not wait_flask(ml, ml_env['CB_ML_TOKEN']):
            return 0 if STOP else 1
        if STOP:
            return 0
        web = subprocess.Popen(command('config.wsgi:application', f'0.0.0.0:{port}',
                            '--threads', '2'), env=web_env)
        children.append(web)
        while not STOP and ml.poll() is None and web.poll() is None:
            time.sleep(.2)
        return 0 if STOP else 1
    finally:
        shutdown(children)


def main():
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    try:
        return run(os.environ)
    except BootstrapError as exc:
        print('Deployment bootstrap failed: ' + str(exc), file=sys.stderr)
        return 1
    except (ValueError, OSError):
        print('Deployment bootstrap failed: CFG_UNEXPECTED', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
