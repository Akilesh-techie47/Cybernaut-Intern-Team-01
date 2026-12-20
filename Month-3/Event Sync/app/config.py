"""EventSync configuration.

Four clearly separated modes:

- ``Config``            — shared base settings (dev-friendly defaults).
- ``DevelopmentConfig`` — local Flask development server (debug on).
- ``TestingConfig``     — pytest fixtures (testing on; CSRF off by default).
- ``ProductionConfig``  — hardened settings; requires explicit environment
  variables and fails fast when they are missing or weak.

Mode selection happens in ``app.create_app()`` via the ``EVENTSYNC_ENV``
environment variable (``development`` | ``testing`` | ``production``;
defaults to ``development``). An explicit config object passed to
``create_app()`` always wins, which is how the test fixtures isolate
databases.
"""

import os

basedir = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
DEMO_DB_PATH = os.path.join(basedir, 'instance', 'eventsync_demo.db')
DEMO_DATABASE_URI = 'sqlite:///' + DEMO_DB_PATH.replace('\\', '/')

# Minimum length enforced for production SECRET_KEY values.
PRODUCTION_SECRET_KEY_MIN_LENGTH = 32


class Config:
    """Shared base configuration.

    The SECRET_KEY fallback exists only so local development and the test
    fixtures keep working without extra setup. Production mode never uses
    it: ``ProductionConfig`` requires a strong key from the environment and
    refuses to start without one.
    """

    SECRET_KEY = os.environ.get('SECRET_KEY') or 'eventsync-dev-secret-key-do-not-use-in-production'
    # Use absolute path for SQLite database
    ABSOLUTE_INSTANCE_PATH = os.path.join(basedir, 'instance')
    SQLALCHEMY_DATABASE_URI = os.environ.get('DATABASE_URL') or f'sqlite:///{os.path.join(ABSOLUTE_INSTANCE_PATH, "eventsync.db")}'
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    # WTForms CSRF protection
    WTF_CSRF_ENABLED = True
    WTF_CSRF_TIME_LIMIT = 3600
    # Login settings
    REMEMBER_COOKIE_DURATION = 86400  # 24 hours
    # Check-in token settings (hours)
    CHECKIN_TOKEN_EXPIRY_HOURS = 24
    # Session check-in window (minutes) - how long after session starts can participants check in
    CHECKIN_WINDOW_MINUTES = 15
    # Presentation flag: local demo-credential hints on the login page are
    # only meaningful in development/testing. Production hides them (they
    # would mislead reviewers with credentials that do not exist there).
    SHOW_DEMO_HINTS = True


class DevelopmentConfig(Config):
    """Local development: Flask debug server, permissive local cookies."""

    DEBUG = True
    TESTING = False


class TestingConfig(Config):
    """Automated testing baseline.

    Test fixtures subclass ``Config`` directly and pin their own isolated
    database URI; this class exists for completeness and for any future
    suite that wants testing defaults out of the box.
    """

    DEBUG = False
    TESTING = True
    WTF_CSRF_ENABLED = False


class ProductionConfig(Config):
    """Hardened production configuration.

    Required environment variables (the application fails fast if either is
    missing or the secret is too short):

    - ``SECRET_KEY``   — strong random key (>= 32 characters).
    - ``DATABASE_URL`` — explicit persistent SQLite location.

    No development secret value is ever substituted in this mode.
    """

    DEBUG = False
    TESTING = False
    PROPAGATE_EXCEPTIONS = False

    # Hide local demo-credential hints on the deployed login page.
    SHOW_DEMO_HINTS = False

    # SECRET_KEY and SQLALCHEMY_DATABASE_URI are intentionally NOT set here:
    # they are loaded from the environment at application creation time (see
    # app.create_app) so the values reflect the real process environment.
    # There is no development fallback in this mode.

    # Secure cookie handling for HTTPS deployments.
    SESSION_COOKIE_SECURE = True
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = 'Lax'


def production_config_problems():
    """Return a list of human-readable production configuration problems.

    An empty list means the production configuration is complete.
    """
    problems = []

    secret_key = os.environ.get('SECRET_KEY')
    if not secret_key:
        problems.append('SECRET_KEY environment variable is required in production.')
    elif len(secret_key) < PRODUCTION_SECRET_KEY_MIN_LENGTH:
        problems.append(
            f'SECRET_KEY must be at least {PRODUCTION_SECRET_KEY_MIN_LENGTH} characters in production.'
        )

    if not os.environ.get('DATABASE_URL'):
        problems.append(
            'DATABASE_URL environment variable is required in production '
            '(explicit persistent SQLite location).'
        )

    return problems
