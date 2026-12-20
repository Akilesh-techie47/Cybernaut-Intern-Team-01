"""EventSync – production WSGI entry point.

Used by Gunicorn (and any WSGI server) for public deployment:

    gunicorn "wsgi:app" --bind 0.0.0.0:$PORT --workers 2 --threads 4

Defaults ``EVENTSYNC_ENV`` to ``production`` unless the process
environment already selects another mode. Production configuration
requires ``SECRET_KEY`` (>= 32 chars) and ``DATABASE_URL`` from the
environment; if either is missing the application refuses to start with
a clear error instead of falling back to development values.

This module never seeds data and never resets an existing database.
"""

import os

os.environ.setdefault('EVENTSYNC_ENV', 'production')

from app import create_app  # noqa: E402  (env must be set before import)

app = create_app()
