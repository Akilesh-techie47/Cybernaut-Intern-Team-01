"""EventSync – safe first-organizer provisioning for real deployments.

Creates exactly one organizer account whose credentials come entirely from
environment variables. The password is never printed, logged, stored in
plaintext, or written to any file.

Required environment variables:
    EVENTSYNC_ORGANIZER_PASSWORD — initial password (minimum 12 characters).

Optional:
    EVENTSYNC_ORGANIZER_USERNAME — login name (default: ``organizer``).

Behavior:
- If the username already exists, the script exits without changing it
  (it never overwrites or resets an existing account).
- The table must already exist; run ``python init_db.py`` first.
- Known demo credentials from ``seed.py`` are never used here.

Usage:
    Windows PowerShell:
        $env:EVENTSYNC_ORGANIZER_PASSWORD = "<strong-secret>"
        .venv\\Scripts\\python.exe provision_organizer.py
"""

import os
import sys

from werkzeug.security import generate_password_hash

from app import create_app, db
from app.models import User

MIN_PASSWORD_LENGTH = 12


def provision_organizer():
    username = (os.environ.get('EVENTSYNC_ORGANIZER_USERNAME') or 'organizer').strip()
    password = os.environ.get('EVENTSYNC_ORGANIZER_PASSWORD') or ''

    if not username:
        print('ERROR: EVENTSYNC_ORGANIZER_USERNAME must not be empty.', file=sys.stderr)
        sys.exit(1)
    if len(password) < MIN_PASSWORD_LENGTH:
        print(
            f'ERROR: EVENTSYNC_ORGANIZER_PASSWORD must be at least '
            f'{MIN_PASSWORD_LENGTH} characters.',
            file=sys.stderr,
        )
        sys.exit(1)

    app = create_app()
    with app.app_context():
        if 'users' not in db.metadata.tables:
            print('ERROR: database schema missing. Run: python init_db.py', file=sys.stderr)
            sys.exit(1)

        existing = User.query.filter_by(username=username).first()
        if existing is not None:
            print(f'Organizer "{username}" already exists; nothing was changed.')
            return

        db.session.add(User(
            username=username,
            password_hash=generate_password_hash(password),
            role='organizer',
            is_active=True,
        ))
        db.session.commit()
        # Deliberately does not print the password or the hash.
        print(f'Created organizer account "{username}" (role=organizer).')
        print('Credentials came from the environment and were not logged.')


if __name__ == '__main__':
    try:
        provision_organizer()
    except RuntimeError as exc:
        print(f'ERROR: {exc}', file=sys.stderr)
        sys.exit(1)
