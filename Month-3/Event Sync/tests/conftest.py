"""Shared test fixtures for EventSync.

Provides a per-test isolated SQLite database using the application factory
pattern with a custom Config subclass that sets the database URI before
db.init_app() runs. This is the only way to guarantee the SQLAlchemy engine
is created against the correct temporary database path.

Also provides seed data (test users with hashed passwords) and a CSRF-enabled
fixture for genuine CSRF protection testing.
"""

from pathlib import Path

import pytest
from app import create_app
from app.config import Config
from app.extensions import db


@pytest.fixture(scope='function')
def app(tmp_path):
    """Create app with isolated temporary database.

    The SQLALCHEMY_DATABASE_URI is set via a TestConfig subclass passed to
    create_app(), which ensures the SQLAlchemy engine is initialized against
    the correct temporary database path from the very beginning.

    Yields the Flask app with the isolated database already created.

    Teardown removes the session, drops all tables, and disposes the engine.
    """
    db_path = (tmp_path / "eventsync_test.db").resolve()

    class TestConfig(Config):
        TESTING = True
        SQLALCHEMY_DATABASE_URI = f"sqlite:///{db_path.as_posix()}"
        WTF_CSRF_ENABLED = False

    application = create_app(TestConfig)

    with application.app_context():
        # Mandatory assertion: the actual engine path must match the intended path
        actual_path = Path(db.engine.url.database).resolve()
        assert actual_path == db_path, (
            f"Database path mismatch: expected {db_path}, got {actual_path}"
        )
        assert actual_path.name != "eventsync.db", (
            "Database must not be the real instance/eventsync.db"
        )

        db.create_all()

        # Seed test users into the isolated database
        _seed_test_users(application, db)

    try:
        yield application
    finally:
        with application.app_context():
            db.session.remove()
            db.engine.dispose()


def _seed_test_users(application, db):
    """Seed default test users into the isolated database.

    Creates test_organizer, test_checker, and test_participant users
    with hashed passwords. Idempotent - won't re-seed if users exist.
    """
    from app.models import User
    from werkzeug.security import generate_password_hash

    # Only seed if users don't already exist (idempotent)
    if not User.query.filter_by(username='test_organizer').first():
        organizer = User(
            username='test_organizer',
            password_hash=generate_password_hash('test_password'),
            role='organizer',
            is_active=True,
        )
        db.session.add(organizer)

    if not User.query.filter_by(username='test_checker').first():
        checker = User(
            username='test_checker',
            password_hash=generate_password_hash('test_password'),
            role='checker',
            is_active=True,
        )
        db.session.add(checker)

    if not User.query.filter_by(username='test_participant').first():
        participant = User(
            username='test_participant',
            password_hash=generate_password_hash('test_password'),
            role='participant',
            is_active=True,
        )
        db.session.add(participant)

    db.session.commit()


@pytest.fixture
def client(app):
    """A test client for the app, using the isolated database from conftest.py."""
    return app.test_client()


@pytest.fixture(scope='function')
def app_csrf_enabled(tmp_path):
    """Create app with isolated temporary database but WTF_CSRF_ENABLED = True.

    Same isolation as the default 'app' fixture, but with CSRF enabled
    for tests that need genuine CSRF protection testing.
    """
    db_path = (tmp_path / "eventsync_test_csrf.db").resolve()

    class CsrfEnabledConfig(Config):
        TESTING = True
        SQLALCHEMY_DATABASE_URI = f"sqlite:///{db_path.as_posix()}"
        WTF_CSRF_ENABLED = True

    application = create_app(CsrfEnabledConfig)

    with application.app_context():
        # Mandatory assertion: the actual engine path must match the intended path
        actual_path = Path(db.engine.url.database).resolve()
        assert actual_path == db_path, (
            f"Database path mismatch: expected {db_path}, got {actual_path}"
        )
        assert actual_path.name != "eventsync.db", (
            "Database must not be the real instance/eventsync.db"
        )
        db.create_all()

        # Seed test users
        _seed_test_users(application, db)

    try:
        yield application
    finally:
        with application.app_context():
            db.session.remove()
            db.engine.dispose()


@pytest.fixture(scope='function')
def client_csrf_enabled(app_csrf_enabled):
    """A test client associated with the app_csrf_enabled fixture.

    Uses the CSRF-enabled app instance so that WTForms CSRF protection
    is properly enforced on POST requests.
    """
    return app_csrf_enabled.test_client()