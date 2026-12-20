"""EventSync – database initialization (schema only, no demo data).

Creates tables idempotently with ``db.create_all()`` for whichever
database the active configuration points at (``DATABASE_URL`` /
``EVENTSYNC_ENV``). This script:

- NEVER drops, resets or deletes an existing database or table.
- NEVER inserts demo accounts, participants, tokens or check-ins.
- Is safe to re-run on an existing database (create_all is additive).

Production deployment flow:
    1. Point ``DATABASE_URL`` at the persistent storage location.
    2. Run ``python init_db.py`` once to create the schema.
    3. Run ``python provision_organizer.py`` once to create the first
       organizer account (credentials come from the environment and are
       never logged).

Usage:
    .venv\\Scripts\\python.exe init_db.py
"""

import sys

from app import create_app, db


def init_database():
    """Create missing tables without touching existing data."""
    app = create_app()
    with app.app_context():
        db.create_all()
        from app.models import User  # local import keeps schema import cheap
        user_count = User.query.count()
        print('Database initialized (schema only; no demo data was seeded).')
        print(f'  Database URI : {app.config["SQLALCHEMY_DATABASE_URI"]}')
        print(f'  Users present: {user_count}')
        if user_count == 0:
            print('  No users exist yet. Run: python provision_organizer.py')
        else:
            print('  Existing accounts were preserved unchanged.')


if __name__ == '__main__':
    try:
        init_database()
    except RuntimeError as exc:
        # Production configuration problems are fatal and must be visible.
        print(f'ERROR: {exc}', file=sys.stderr)
        sys.exit(1)
