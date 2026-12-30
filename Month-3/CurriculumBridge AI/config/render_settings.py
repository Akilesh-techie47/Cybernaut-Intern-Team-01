"""Production-only settings for a single Render web service."""
import os

from .settings import *  # noqa: F403,F401

if CB_ENV != 'production':  # noqa: F405
    raise RuntimeError('CB_ENV must be production')
if not HTTPS_DEPLOYMENT or not SECURE_SSL_REDIRECT or not CSRF_COOKIE_SECURE:  # noqa: F405
    raise RuntimeError('Secure production settings are mandatory')
if not CB_ML_TOKEN or CB_ML_URL != 'http://127.0.0.1:5100':  # noqa: F405
    raise RuntimeError('The internal service must use authenticated loopback')
if not ALLOWED_HOSTS or '*' in ALLOWED_HOSTS or any(h.startswith('.') for h in ALLOWED_HOSTS):  # noqa: F405
    raise RuntimeError('Specify exact allowed hosts')
if not os.environ.get('CB_DB_SCHEMA') or os.environ.get('CB_DB_SSLMODE') != 'verify-full':
    raise RuntimeError('Dedicated PostgreSQL schema and verify-full TLS required')
ROOT_URLCONF = 'config.render_urls'
# Never add user uploads or arbitrary directories to this static route.
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = 'DENY'
SECURE_REFERRER_POLICY = 'same-origin'

from .db_guard import validate_database
validate_database(os.environ)
