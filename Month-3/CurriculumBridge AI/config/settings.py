import os
import secrets
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
CB_ENV = os.environ.get('CB_ENV', 'development')
DEBUG = CB_ENV == 'development'
SECRET_KEY = os.environ.get('CB_SECRET_KEY') or (secrets.token_urlsafe(48) if DEBUG else '')
if not SECRET_KEY:
    raise RuntimeError('CB_SECRET_KEY is required outside development')
ALLOWED_HOSTS = [host.strip() for host in os.environ.get('CB_ALLOWED_HOSTS', 'localhost,127.0.0.1,testserver').split(',') if host.strip()]
CSRF_TRUSTED_ORIGINS = [origin.strip() for origin in os.environ.get('CB_CSRF_TRUSTED_ORIGINS', '').split(',') if origin.strip()]
INSTALLED_APPS = ['django.contrib.auth', 'django.contrib.contenttypes', 'django.contrib.sessions', 'django.contrib.messages', 'django.contrib.staticfiles', 'rest_framework', 'bridge']
MIDDLEWARE = ['django.middleware.security.SecurityMiddleware']
MIDDLEWARE += ['django.contrib.sessions.middleware.SessionMiddleware', 'bridge.middleware.SessionLanguageMiddleware', 'django.middleware.common.CommonMiddleware', 'django.middleware.csrf.CsrfViewMiddleware', 'django.contrib.auth.middleware.AuthenticationMiddleware', 'django.contrib.messages.middleware.MessageMiddleware', 'django.middleware.clickjacking.XFrameOptionsMiddleware']
ROOT_URLCONF = 'config.urls'
TEMPLATES = [{'BACKEND': 'django.template.backends.django.DjangoTemplates', 'DIRS': [], 'APP_DIRS': True, 'OPTIONS': {'context_processors': ['django.template.context_processors.request', 'django.contrib.auth.context_processors.auth', 'django.contrib.messages.context_processors.messages', 'bridge.pages.language_context']}}]
LOGIN_URL = '/login'
LOGIN_REDIRECT_URL = '/'
LOGOUT_REDIRECT_URL = '/login'
WSGI_APPLICATION = 'config.wsgi.application'
if os.environ.get('CB_DB_HOST'):
    DATABASES = {'default': {'ENGINE': 'django.db.backends.postgresql', 'NAME': os.environ['CB_DB_NAME'], 'USER': os.environ['CB_DB_USER'], 'PASSWORD': os.environ['CB_DB_PASSWORD'], 'HOST': os.environ['CB_DB_HOST'], 'PORT': os.environ.get('CB_DB_PORT', '5432')}}
else:
    if not DEBUG:
        raise RuntimeError('PostgreSQL settings are required outside development')
    DATABASES = {'default': {'ENGINE': 'django.db.backends.sqlite3', 'NAME': BASE_DIR / 'local.sqlite3'}}
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'
from bridge.languages import LANGUAGES
USE_I18N = True
LOCALE_PATHS = [BASE_DIR / 'locale']
USE_TZ = True
TIME_ZONE = 'UTC'
REST_FRAMEWORK = {'DEFAULT_AUTHENTICATION_CLASSES': ['rest_framework.authentication.SessionAuthentication'], 'DEFAULT_PERMISSION_CLASSES': ['rest_framework.permissions.IsAuthenticated'], 'DEFAULT_RENDERER_CLASSES': ['rest_framework.renderers.JSONRenderer']}
CSRF_COOKIE_SAMESITE = 'Lax'
SESSION_COOKIE_SAMESITE = 'Lax'
SESSION_COOKIE_SECURE = not DEBUG and CB_ENV != 'local-container'
CSRF_COOKIE_SECURE = not DEBUG and CB_ENV != 'local-container'
HTTPS_DEPLOYMENT = not DEBUG and CB_ENV != 'local-container'
SECURE_SSL_REDIRECT = HTTPS_DEPLOYMENT
SECURE_REDIRECT_EXEMPT = [r'^health/(live|ready)$']
SECURE_HSTS_SECONDS = int(os.environ.get('CB_HSTS_SECONDS', '3600' if HTTPS_DEPLOYMENT else '0'))
DATA_UPLOAD_MAX_MEMORY_SIZE = 1024 * 1024
FILE_UPLOAD_TEMP_DIR = str(BASE_DIR) if DEBUG else None
CB_ML_URL = os.environ.get('CB_ML_URL', 'http://127.0.0.1:5100')
CB_ML_TOKEN = os.environ.get('CB_ML_TOKEN', '')
CB_ML_ALLOWED_HOSTS = {h.strip().lower() for h in os.environ.get('CB_ML_ALLOWED_HOSTS', '').split(',') if h.strip()}
STATIC_URL = '/static/'
STATIC_ROOT = BASE_DIR / '.staticfiles'
STORAGES = {
    'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
    'staticfiles': {'BACKEND': 'django.contrib.staticfiles.storage.ManifestStaticFilesStorage' if not DEBUG or os.environ.get('CB_STATIC_MANIFEST') == '1' else 'django.contrib.staticfiles.storage.StaticFilesStorage'},
}
if os.environ.get('CB_TRUST_PROXY_SSL') == '1':
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')

# Optional Supabase or other PostgreSQL connection. Supply the provider CA for verify-full.
if os.environ.get('CB_DB_HOST') and os.environ.get('CB_DB_SSLMODE'):
    sslmode = os.environ['CB_DB_SSLMODE']
    if sslmode not in ('require', 'verify-ca', 'verify-full'):
        raise RuntimeError('Use a TLS PostgreSQL sslmode')
    DATABASES['default']['OPTIONS'] = {'sslmode': sslmode}
    if os.environ.get('CB_DB_SSLROOTCERT'):
        DATABASES['default']['OPTIONS']['sslrootcert'] = os.environ['CB_DB_SSLROOTCERT']

# Optional private Supabase Storage. Never expose the signing credential to templates.
CB_STORAGE_URL = os.environ.get('CB_STORAGE_URL', '').rstrip('/')
CB_STORAGE_BUCKET = os.environ.get('CB_STORAGE_BUCKET', '')
CB_STORAGE_SIGNING_KEY = os.environ.get('CB_STORAGE_SIGNING_KEY', '')

CB_RESOURCE_DIRECTORY_URLS = {u.strip() for u in os.environ.get('CB_RESOURCE_DIRECTORY_URLS', '').split(',') if u.strip()}

# Optional isolated PostgreSQL schema. Provision it with a separate migration role.
if os.environ.get('CB_DB_SCHEMA'):
    import re
    schema = os.environ['CB_DB_SCHEMA']
    if not os.environ.get('CB_DB_HOST') or not re.fullmatch(r'[a-z][a-z0-9_]{0,62}', schema) or schema.startswith('pg_') or schema in ('public', 'information_schema'):
        raise RuntimeError('CB_DB_SCHEMA requires a private PostgreSQL schema name')
    DATABASES['default'].setdefault('OPTIONS', {})['options'] = '-c search_path=' + schema

if HTTPS_DEPLOYMENT and os.environ.get('CB_DB_HOST') and os.environ.get('CB_DB_SSLMODE') != 'verify-full':
    raise RuntimeError('Production PostgreSQL requires CB_DB_SSLMODE=verify-full')

# Optional metadata-only Drive reader. No OAuth flow or file downloads.
CB_DRIVE_FOLDER_ID = os.environ.get('CB_DRIVE_FOLDER_ID', '')
CB_DRIVE_READ_TOKEN = os.environ.get('CB_DRIVE_READ_TOKEN', '')
CB_DRIVE_SCOPE_ATTESTED = os.environ.get('CB_DRIVE_SCOPE_ATTESTED', '') == '1'

CB_DB_PROVIDER = os.environ.get('CB_DB_PROVIDER', '')
if CB_DB_PROVIDER == 'supabase' and (not os.environ.get('CB_DB_HOST') or
        not os.environ.get('CB_DB_SCHEMA') or os.environ.get('CB_DB_SSLMODE') != 'verify-full'):
    raise RuntimeError('Supabase PostgreSQL requires a private schema and verify-full TLS')
