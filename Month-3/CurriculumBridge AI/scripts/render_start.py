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

STOP = False


def stop(_signum, _frame):
    global STOP
    STOP = True


def configuration(env):
    required = ('CB_SECRET_KEY', 'CB_ML_TOKEN', 'CB_DB_HOST', 'CB_DB_NAME',
                'CB_DB_USER', 'CB_DB_PASSWORD', 'CB_DB_SCHEMA', 'CB_DB_SSLROOTCERT')
    if any(not env.get(k) for k in required):
        raise ValueError('Required deployment settings are missing')
    if len(env['CB_SECRET_KEY']) < 50 or len(env['CB_ML_TOKEN']) < 32 or env['CB_SECRET_KEY'] == env['CB_ML_TOKEN']:
        raise ValueError('Distinct strong deployment secrets are required')
    if env.get('CB_ENV') != 'production' or env.get('CB_DB_SSLMODE') != 'verify-full':
        raise ValueError('Production and verify-full TLS are required')
    if env.get('CB_DB_PROVIDER') != 'supabase' or not re.fullmatch(r'db\.[a-z0-9]{20}\.supabase\.co', env['CB_DB_HOST']) or env['CB_DB_HOST'] != env.get('CB_EXPECTED_DB_HOST'):
        raise ValueError('Dedicated database target is required')
    if not os.path.isfile(env['CB_DB_SSLROOTCERT']):
        raise ValueError('Trusted database CA file is required')
    port = int(env.get('PORT', '10000'))
    if not (1024 <= port <= 65535) or port in (5100, 18012, 18013, 19099):
        raise ValueError('Invalid public port')
    hostname = env.get('RENDER_EXTERNAL_HOSTNAME', '')
    if not re.fullmatch(r'[a-z0-9][a-z0-9-]*\.onrender\.com', hostname):
        raise ValueError('Verified Render external hostname is required')
    web_env = dict(env)
    web_env.update(CB_ML_URL='http://127.0.0.1:5100',
        CB_ML_ALLOWED_HOSTS='', CB_ALLOWED_HOSTS=hostname+',127.0.0.1,localhost',
        CB_CSRF_TRUSTED_ORIGINS='https://'+hostname,
        DJANGO_SETTINGS_MODULE='config.render_settings')
    # Public ingress must be verified to replace forwarded scheme headers.
    if web_env.get('CB_TRUST_PROXY_SSL') != '1':
        raise ValueError('Verified TLS proxy configuration required')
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
    except (ValueError, OSError):
        print('Deployment bootstrap failed; check required settings.', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
