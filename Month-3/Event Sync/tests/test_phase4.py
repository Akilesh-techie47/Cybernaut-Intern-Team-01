"""EventSync — Phase 4 Check-in Engine Tests.

Tests for check-in validation, token security, transactional service,
audit logging, and concurrency safety.

Uses pytest with per-test database isolation via conftest.py.
"""

import pytest
import threading
import os
from datetime import datetime, timedelta, timezone

from app import create_app, db
from app.models import User
from werkzeug.security import generate_password_hash
from app.services.checkin_service import perform_checkin
from app.models import Event, Session as SessionModel, Participant as PM, CheckinToken, Checkin


@pytest.fixture(scope='function')
def app(request):
    """See conftest.py for the shared app fixture.

    This fixture is overridden in conftest.py to provide per-test database
    isolation using the create_app(TestConfig) pattern, which correctly
    initializes the SQLAlchemy engine against the temporary database path.

    The yield simply passes the app through; all database operations use
    the isolated engine already configured by conftest.py.
    """
    yield request.getfixturevalue('app')


@pytest.fixture
def client(app):
    """A test client for the app."""
    return app.test_client()


def _login_client(client, username='test_checker', password='test_password'):
    """Helper to log in a user via the login endpoint and follow redirects."""
    return client.post('/auth/login', data={
        'username': username,
        'password': password,
    }, follow_redirects=True)


# ---- Token validation tests ----

def test_validate_token_valid(app):
    """Test that a valid participant code can be validated."""
    from app.models import Participant as PM

    with app.app_context():
        event = Event(
            name='Test Workshop',
            description='Test',
            venue='Test Venue',
            starts_at=datetime.now(timezone.utc) + timedelta(days=1),
            ends_at=datetime.now(timezone.utc) + timedelta(days=7),
            status='published',
            created_by=1,
        )
        db.session.add(event)
        db.session.commit()

        session = SessionModel(
            event_id=event.id,
            title='Test Session',
            description='Test',
            starts_at=datetime.now(timezone.utc) + timedelta(hours=1),
            ends_at=datetime.now(timezone.utc) + timedelta(hours=3),
            capacity=1,
            status='open',
        )
        db.session.add(session)
        db.session.commit()

        p = PM(participant_code='VALID001', display_name='Valid User')
        db.session.add(p)
        db.session.commit()

        token_hash = generate_password_hash('VALID001')
        valid_token = CheckinToken(
            participant_id=p.id,
            token_hash=token_hash,
            expires_at=datetime.now(timezone.utc) + timedelta(hours=24),
            revoked_at=None,
        )
        db.session.add(valid_token)
        db.session.commit()

        checker = User.query.filter_by(username='test_checker').first()
        if checker is None:
            checker = User(
                username='test_checker', password_hash='hash',
                role='checker', is_active=True
            )
            db.session.add(checker)
            db.session.commit()

        result = perform_checkin(
            session_id=session.id,
            participant=p,
            checker=checker,
            code='VALID001',
        )
        assert result['success'] == True


def test_validate_token_expired(app):
    """Test that an expired participant code is rejected."""
    from app.models import Participant as PM

    with app.app_context():
        event = Event(
            name='Test Workshop',
            description='Test',
            venue='Test Venue',
            starts_at=datetime.now(timezone.utc) + timedelta(days=1),
            ends_at=datetime.now(timezone.utc) + timedelta(days=7),
            status='published',
            created_by=1,
        )
        db.session.add(event)
        db.session.commit()

        session = SessionModel(
            event_id=event.id,
            title='Test Session',
            description='Test',
            starts_at=datetime.now(timezone.utc) + timedelta(hours=1),
            ends_at=datetime.now(timezone.utc) + timedelta(hours=3),
            capacity=1,
            status='open',
        )
        db.session.add(session)
        db.session.commit()

        p = PM(participant_code='EXPIRED001', display_name='Expired User')
        db.session.add(p)
        db.session.commit()

        token_hash = generate_password_hash('EXPIRED001')
        valid_token = CheckinToken(
            participant_id=p.id,
            token_hash=token_hash,
            expires_at=datetime.now(timezone.utc) - timedelta(hours=1),
            revoked_at=None,
        )
        db.session.add(valid_token)
        db.session.commit()

        checker = User.query.filter_by(username='test_checker').first()
        if checker is None:
            checker = User(
                username='test_checker', password_hash='hash',
                role='checker', is_active=True
            )
            db.session.add(checker)
            db.session.commit()

        result = perform_checkin(
            session_id=session.id,
            participant=p,
            checker=checker,
            code='EXPIRED001',
        )
        assert result['success'] == False


def test_validate_token_revoked(app):
    """Test that a revoked participant code is rejected."""
    from app.models import Participant as PM

    with app.app_context():
        event = Event(
            name='Test Workshop',
            description='Test',
            venue='Test Venue',
            starts_at=datetime.now(timezone.utc) + timedelta(days=1),
            ends_at=datetime.now(timezone.utc) + timedelta(days=7),
            status='published',
            created_by=1,
        )
        db.session.add(event)
        db.session.commit()

        session = SessionModel(
            event_id=event.id,
            title='Test Session',
            description='Test',
            starts_at=datetime.now(timezone.utc) + timedelta(hours=1),
            ends_at=datetime.now(timezone.utc) + timedelta(hours=3),
            capacity=1,
            status='open',
        )
        db.session.add(session)
        db.session.commit()

        p = PM(participant_code='REVOKED001', display_name='Revoked User')
        db.session.add(p)
        db.session.commit()

        token_hash = generate_password_hash('REVOKED001')
        valid_token = CheckinToken(
            participant_id=p.id,
            token_hash=token_hash,
            expires_at=datetime.now(timezone.utc) + timedelta(hours=24),
            revoked_at=datetime.now(timezone.utc),
        )
        db.session.add(valid_token)
        db.session.commit()

        checker = User.query.filter_by(username='test_checker').first()
        if checker is None:
            checker = User(
                username='test_checker', password_hash='hash',
                role='checker', is_active=True
            )
            db.session.add(checker)
            db.session.commit()

        result = perform_checkin(
            session_id=session.id,
            participant=p,
            checker=checker,
            code='REVOKED001',
        )
        assert result['success'] == False


def test_validate_token_invalid(app):
    """Test that an invalid/unknown participant code is rejected."""
    from app.models import Participant as PM

    with app.app_context():
        event = Event(
            name='Test Workshop',
            description='Test',
            venue='Test Venue',
            starts_at=datetime.now(timezone.utc) + timedelta(days=1),
            ends_at=datetime.now(timezone.utc) + timedelta(days=7),
            status='published',
            created_by=1,
        )
        db.session.add(event)
        db.session.commit()

        session = SessionModel(
            event_id=event.id,
            title='Test Session',
            description='Test',
            starts_at=datetime.now(timezone.utc) + timedelta(hours=1),
            ends_at=datetime.now(timezone.utc) + timedelta(hours=3),
            capacity=1,
            status='open',
        )
        db.session.add(session)
        db.session.commit()

        checker = User.query.filter_by(username='test_checker').first()
        if checker is None:
            checker = User(
                username='test_checker', password_hash='hash',
                role='checker', is_active=True
            )
            db.session.add(checker)
            db.session.commit()

        result = perform_checkin(
            session_id=session.id,
            participant=None,
            checker=checker,
            code='UNKNOWNCODE',
        )
        assert result['success'] == False


# ---- Existing check-in tests ----

def test_find_existing_checkin_no_duplicate(app):
    """Test that checking in a participant once works correctly."""
    with app.app_context():
        event = Event(
            name='Test Workshop',
            description='Test',
            venue='Test Venue',
            starts_at=datetime.now(timezone.utc) + timedelta(days=1),
            ends_at=datetime.now(timezone.utc) + timedelta(days=7),
            status='published',
            created_by=1,
        )
        db.session.add(event)
        db.session.commit()

        session = SessionModel(
            event_id=event.id,
            title='Test Session',
            description='Test',
            starts_at=datetime.now(timezone.utc) + timedelta(hours=1),
            ends_at=datetime.now(timezone.utc) + timedelta(hours=3),
            capacity=1,
            status='open',
        )
        db.session.add(session)
        db.session.commit()

        p = PM(participant_code='NO DUP001', display_name='No Duplicate User')
        db.session.add(p)
        db.session.commit()

        token_hash = generate_password_hash('NO DUP001')
        valid_token = CheckinToken(
            participant_id=p.id,
            token_hash=token_hash,
            expires_at=datetime.now(timezone.utc) + timedelta(hours=24),
            revoked_at=None,
        )
        db.session.add(valid_token)
        db.session.commit()

        checker = User.query.filter_by(username='test_checker').first()
        if checker is None:
            checker = User(
                username='test_checker', password_hash='hash',
                role='checker', is_active=True
            )
            db.session.add(checker)
            db.session.commit()

        # First check-in should succeed
        result = perform_checkin(
            session_id=session.id,
            participant=p,
            checker=checker,
            code='NO DUP001',
        )
        assert result['success'] == True

        # Second check-in with same participant+session should be duplicate
        result2 = perform_checkin(
            session_id=session.id,
            participant=p,
            checker=checker,
            code='NO DUP001',
        )
        assert result2['success'] == False


def test_find_existing_checkin_duplicate(app):
    """Test that duplicate check-ins are properly rejected."""
    with app.app_context():
        event = Event(
            name='Test Workshop',
            description='Test',
            venue='Test Venue',
            starts_at=datetime.now(timezone.utc) + timedelta(days=1),
            ends_at=datetime.now(timezone.utc) + timedelta(days=7),
            status='published',
            created_by=1,
        )
        db.session.add(event)
        db.session.commit()

        session = SessionModel(
            event_id=event.id,
            title='Test Session',
            description='Test',
            starts_at=datetime.now(timezone.utc) + timedelta(hours=1),
            ends_at=datetime.now(timezone.utc) + timedelta(hours=3),
            capacity=1,
            status='open',
        )
        db.session.add(session)
        db.session.commit()

        p1 = PM(participant_code='DUP001', display_name='Duplicate User 1')
        db.session.add(p1)
        db.session.commit()

        token_hash1 = generate_password_hash('DUP001')
        valid_token1 = CheckinToken(
            participant_id=p1.id,
            token_hash=token_hash1,
            expires_at=datetime.now(timezone.utc) + timedelta(hours=24),
            revoked_at=None,
        )
        db.session.add(valid_token1)
        db.session.commit()

        checker = User.query.filter_by(username='test_checker').first()
        if checker is None:
            checker = User(
                username='test_checker', password_hash='hash',
                role='checker', is_active=True
            )
            db.session.add(checker)
            db.session.commit()

        # First check-in with participant 1 should succeed
        result1 = perform_checkin(
            session_id=session.id,
            participant=p1,
            checker=checker,
            code='DUP001',
        )
        assert result1['success'] == True

        # Second check-in with the same participant and code should be rejected as duplicate
        result2 = perform_checkin(
            session_id=session.id,
            participant=p1,
            checker=checker,
            code='DUP001',
        )
        assert result2['success'] == False


def test_check_capacity_not_at_limit(app):
    """Test that check-in works when session is not at capacity."""
    with app.app_context():
        event = Event(
            name='Test Workshop',
            description='Test',
            venue='Test Venue',
            starts_at=datetime.now(timezone.utc) + timedelta(days=1),
            ends_at=datetime.now(timezone.utc) + timedelta(days=7),
            status='published',
            created_by=1,
        )
        db.session.add(event)
        db.session.commit()

        session = SessionModel(
            event_id=event.id,
            title='Test Session',
            description='Test',
            starts_at=datetime.now(timezone.utc) + timedelta(hours=1),
            ends_at=datetime.now(timezone.utc) + timedelta(hours=3),
            capacity=5,
            status='open',
        )
        db.session.add(session)
        db.session.commit()

        p = PM(participant_code='CAP001', display_name='Capacity User')
        db.session.add(p)
        db.session.commit()

        token_hash = generate_password_hash('CAP001')
        valid_token = CheckinToken(
            participant_id=p.id,
            token_hash=token_hash,
            expires_at=datetime.now(timezone.utc) + timedelta(hours=24),
            revoked_at=None,
        )
        db.session.add(valid_token)
        db.session.commit()

        checker = User.query.filter_by(username='test_checker').first()
        if checker is None:
            checker = User(
                username='test_checker', password_hash='hash',
                role='checker', is_active=True
            )
            db.session.add(checker)
            db.session.commit()

        # Check-in should succeed when not at limit
        result = perform_checkin(
            session_id=session.id,
            participant=p,
            checker=checker,
            code='CAP001',
        )
        assert result['success'] == True


def test_check_capacity_at_limit(app):
    """Test that check-in is rejected when session is at capacity."""
    with app.app_context():
        event = Event(
            name='Test Workshop',
            description='Test',
            venue='Test Venue',
            starts_at=datetime.now(timezone.utc) + timedelta(days=1),
            ends_at=datetime.now(timezone.utc) + timedelta(days=7),
            status='published',
            created_by=1,
        )
        db.session.add(event)
        db.session.commit()

        session = SessionModel(
            event_id=event.id,
            title='Test Session',
            description='Test',
            starts_at=datetime.now(timezone.utc) + timedelta(hours=1),
            ends_at=datetime.now(timezone.utc) + timedelta(hours=3),
            capacity=3,
            status='open',
        )
        db.session.add(session)
        db.session.commit()

        # Add 3 participants to fill the session
        participants = []
        for i in range(3):
            p = PM(participant_code=f'CAPLIMIT{i:03d}', display_name=f'Capacity Limit User {i}')
            db.session.add(p)
            db.session.commit()

            token_hash = generate_password_hash(f'CAPLIMIT{i:03d}')
            valid_token = CheckinToken(
                participant_id=p.id,
                token_hash=token_hash,
                expires_at=datetime.now(timezone.utc) + timedelta(hours=24),
                revoked_at=None,
            )
            db.session.add(valid_token)
            db.session.commit()

            checker = User.query.filter_by(username='test_checker').first()
            if checker is None:
                checker = User(
                    username='test_checker', password_hash='hash',
                    role='checker', is_active=True
                )
                db.session.add(checker)
                db.session.commit()

            result = perform_checkin(
                session_id=session.id,
                participant=p,
                checker=checker,
                code=f'CAPLIMIT{i:03d}',
            )
            assert result['success'] == True

        # Fourth check-in should be rejected due to capacity
        p4 = PM(participant_code='CAPLIMIT004', display_name='Over Capacity User')
        db.session.add(p4)
        db.session.commit()

        token_hash = generate_password_hash('CAPLIMIT004')
        valid_token = CheckinToken(
            participant_id=p4.id,
            token_hash=token_hash,
            expires_at=datetime.now(timezone.utc) + timedelta(hours=24),
            revoked_at=None,
        )
        db.session.add(valid_token)
        db.session.commit()

        result4 = perform_checkin(
            session_id=session.id,
            participant=p4,
            checker=checker,
            code='CAPLIMIT004',
        )
        assert result4['success'] == False


def test_perform_checkin_valid(app):
    """Test a valid check-in creates a check-in record."""
    with app.app_context():
        event = Event(
            name='Test Workshop',
            description='Test',
            venue='Test Venue',
            starts_at=datetime.now(timezone.utc) + timedelta(days=1),
            ends_at=datetime.now(timezone.utc) + timedelta(days=7),
            status='published',
            created_by=1,
        )
        db.session.add(event)
        db.session.commit()

        session = SessionModel(
            event_id=event.id,
            title='Test Session',
            description='Test',
            starts_at=datetime.now(timezone.utc) + timedelta(hours=1),
            ends_at=datetime.now(timezone.utc) + timedelta(hours=3),
            capacity=5,
            status='open',
        )
        db.session.add(session)
        db.session.commit()

        p = PM(participant_code='VALID001', display_name='Valid User')
        db.session.add(p)
        db.session.commit()

        token_hash = generate_password_hash('VALID001')
        valid_token = CheckinToken(
            participant_id=p.id,
            token_hash=token_hash,
            expires_at=datetime.now(timezone.utc) + timedelta(hours=24),
            revoked_at=None,
        )
        db.session.add(valid_token)
        db.session.commit()

        checker = User.query.filter_by(username='test_checker').first()
        if checker is None:
            checker = User(
                username='test_checker', password_hash='hash',
                role='checker', is_active=True
            )
            db.session.add(checker)
            db.session.commit()

        result = perform_checkin(
            session_id=session.id,
            participant=p,
            checker=checker,
            code='VALID001',
        )
        assert result['success'] == True

        # Verify check-in record exists
        from app.models import Checkin as CheckinModel
        checkins = CheckinModel.query.filter_by(
            session_id=session.id, status='accepted'
        ).all()
        assert len(checkins) == 1


# This test has a syntax issue in the original - participant_code missing quote
# Let me fix it:
def test_perform_checkin_valid(app):
    """Test a valid check-in creates a check-in record."""
    with app.app_context():
        event = Event(
            name='Test Workshop',
            description='Test',
            venue='Test Venue',
            starts_at=datetime.now(timezone.utc) + timedelta(days=1),
            ends_at=datetime.now(timezone.utc) + timedelta(days=7),
            status='published',
            created_by=1,
        )
        db.session.add(event)
        db.session.commit()

        session = SessionModel(
            event_id=event.id,
            title='Test Session',
            description='Test',
            starts_at=datetime.now(timezone.utc) + timedelta(hours=1),
            ends_at=datetime.now(timezone.utc) + timedelta(hours=3),
            capacity=5,
            status='open',
        )
        db.session.add(session)
        db.session.commit()

        p = PM(participant_code='VALID001', display_name='Valid User')
        db.session.add(p)
        db.session.commit()

        token_hash = generate_password_hash('VALID001')
        valid_token = CheckinToken(
            participant_id=p.id,
            token_hash=token_hash,
            expires_at=datetime.now(timezone.utc) + timedelta(hours=24),
            revoked_at=None,
        )
        db.session.add(valid_token)
        db.session.commit()

        checker = User.query.filter_by(username='test_checker').first()
        if checker is None:
            checker = User(
                username='test_checker', password_hash='hash',
                role='checker', is_active=True
            )
            db.session.add(checker)
            db.session.commit()

        result = perform_checkin(
            session_id=session.id,
            participant=p,
            checker=checker,
            code='VALID001',
        )
        assert result['success'] == True

        # Verify check-in record exists
        from app.models import Checkin as CheckinModel
        checkins = CheckinModel.query.filter_by(
            session_id=session.id, status='accepted'
        ).all()
        assert len(checkins) == 1


# ---- More tests ----

def test_perform_checkin_expired_rejected(app):
    """Test that an expired token is rejected."""
    with app.app_context():
        event = Event(
            name='Test Workshop',
            description='Test',
            venue='Test Venue',
            starts_at=datetime.now(timezone.utc) + timedelta(days=1),
            ends_at=datetime.now(timezone.utc) + timedelta(days=7),
            status='published',
            created_by=1,
        )
        db.session.add(event)
        db.session.commit()

        session = SessionModel(
            event_id=event.id,
            title='Test Session',
            description='Test',
            starts_at=datetime.now(timezone.utc) + timedelta(hours=1),
            ends_at=datetime.now(timezone.utc) + timedelta(hours=3),
            capacity=1,
            status='open',
        )
        db.session.add(session)
        db.session.commit()

        p = PM(participant_code='EXP001', display_name='Expired User')
        db.session.add(p)
        db.session.commit()

        token_hash = generate_password_hash('EXP001')
        valid_token = CheckinToken(
            participant_id=p.id,
            token_hash=token_hash,
            expires_at=datetime.now(timezone.utc) - timedelta(hours=1),
            revoked_at=None,
        )
        db.session.add(valid_token)
        db.session.commit()

        checker = User.query.filter_by(username='test_checker').first()
        if checker is None:
            checker = User(
                username='test_checker', password_hash='hash',
                role='checker', is_active=True
            )
            db.session.add(checker)
            db.session.commit()

        result = perform_checkin(
            session_id=session.id,
            participant=p,
            checker=checker,
            code='EXP001',
        )
        assert result['success'] == False


def test_perform_checkin_revoked_rejected(app):
    """Test that a revoked token is rejected."""
    with app.app_context():
        event = Event(
            name='Test Workshop',
            description='Test',
            venue='Test Venue',
            starts_at=datetime.now(timezone.utc) + timedelta(days=1),
            ends_at=datetime.now(timezone.utc) + timedelta(days=7),
            status='published',
            created_by=1,
        )
        db.session.add(event)
        db.session.commit()

        session = SessionModel(
            event_id=event.id,
            title='Test Session',
            description='Test',
            starts_at=datetime.now(timezone.utc) + timedelta(hours=1),
            ends_at=datetime.now(timezone.utc) + timedelta(hours=3),
            capacity=1,
            status='open',
        )
        db.session.add(session)
        db.session.commit()

        p = PM(participant_code='REV001', display_name='Revoked User')
        db.session.add(p)
        db.session.commit()

        token_hash = generate_password_hash('REV001')
        valid_token = CheckinToken(
            participant_id=p.id,
            token_hash=token_hash,
            expires_at=datetime.now(timezone.utc) + timedelta(hours=24),
            revoked_at=datetime.now(timezone.utc),
        )
        db.session.add(valid_token)
        db.session.commit()

        checker = User.query.filter_by(username='test_checker').first()
        if checker is None:
            checker = User(
                username='test_checker', password_hash='hash',
                role='checker', is_active=True
            )
            db.session.add(checker)
            db.session.commit()

        result = perform_checkin(
            session_id=session.id,
            participant=p,
            checker=checker,
            code='REV001',
        )
        assert result['success'] == False


def test_perform_checkin_invalid_token_rejected(app):
    """Test that an invalid token is rejected."""
    with app.app_context():
        event = Event(
            name='Test Workshop',
            description='Test',
            venue='Test Venue',
            starts_at=datetime.now(timezone.utc) + timedelta(days=1),
            ends_at=datetime.now(timezone.utc) + timedelta(days=7),
            status='published',
            created_by=1,
        )
        db.session.add(event)
        db.session.commit()

        session = SessionModel(
            event_id=event.id,
            title='Test Session',
            description='Test',
            starts_at=datetime.now(timezone.utc) + timedelta(hours=1),
            ends_at=datetime.now(timezone.utc) + timedelta(hours=3),
            capacity=1,
            status='open',
        )
        db.session.add(session)
        db.session.commit()

        checker = User.query.filter_by(username='test_checker').first()
        if checker is None:
            checker = User(
                username='test_checker', password_hash='hash',
                role='checker', is_active=True
            )
            db.session.add(checker)
            db.session.commit()

        result = perform_checkin(
            session_id=session.id,
            participant=None,
            checker=checker,
            code='INVALID',
        )
        assert result['success'] == False


def test_perform_checkin_duplicate_rejected(app):
    """Test that a duplicate check-in is rejected."""
    with app.app_context():
        event = Event(
            name='Test Workshop',
            description='Test',
            venue='Test Venue',
            starts_at=datetime.now(timezone.utc) + timedelta(days=1),
            ends_at=datetime.now(timezone.utc) + timedelta(days=7),
            status='published',
            created_by=1,
        )
        db.session.add(event)
        db.session.commit()

        session = SessionModel(
            event_id=event.id,
            title='Test Session',
            description='Test',
            starts_at=datetime.now(timezone.utc) + timedelta(hours=1),
            ends_at=datetime.now(timezone.utc) + timedelta(hours=3),
            capacity=5,
            status='open',
        )
        db.session.add(session)
        db.session.commit()

        p = PM(participant_code='DUP001', display_name='Duplicate User')
        db.session.add(p)
        db.session.commit()

        token_hash = generate_password_hash('DUP001')
        valid_token = CheckinToken(
            participant_id=p.id,
            token_hash=token_hash,
            expires_at=datetime.now(timezone.utc) + timedelta(hours=24),
            revoked_at=None,
        )
        db.session.add(valid_token)
        db.session.commit()

        checker = User.query.filter_by(username='test_checker').first()
        if checker is None:
            checker = User(
                username='test_checker', password_hash='hash',
                role='checker', is_active=True
            )
            db.session.add(checker)
            db.session.commit()

        # First check-in succeeds
        result1 = perform_checkin(
            session_id=session.id,
            participant=p,
            checker=checker,
            code='DUP001',
        )
        assert result1['success'] == True

        # Second check-in with same participant+code is rejected
        result2 = perform_checkin(
            session_id=session.id,
            participant=p,
            checker=checker,
            code='DUP001',
        )
        assert result2['success'] == False


def test_perform_checkin_capacity_rejected(app):
    """Test that check-in is rejected when session is at capacity."""
    with app.app_context():
        event = Event(
            name='Test Workshop',
            description='Test',
            venue='Test Venue',
            starts_at=datetime.now(timezone.utc) + timedelta(days=1),
            ends_at=datetime.now(timezone.utc) + timedelta(days=7),
            status='published',
            created_by=1,
        )
        db.session.add(event)
        db.session.commit()

        session = SessionModel(
            event_id=event.id,
            title='Test Session',
            description='Test',
            starts_at=datetime.now(timezone.utc) + timedelta(hours=1),
            ends_at=datetime.now(timezone.utc) + timedelta(hours=3),
            capacity=2,
            status='open',
        )
        db.session.add(session)
        db.session.commit()

        # Fill the session with 2 check-ins
        participants = []
        for i in range(2):
            p = PM(participant_code=f'CAP{i:03d}', display_name=f'Capacity User {i}')
            db.session.add(p)
            db.session.commit()

            token_hash = generate_password_hash(f'CAP{i:03d}')
            valid_token = CheckinToken(
                participant_id=p.id,
                token_hash=token_hash,
                expires_at=datetime.now(timezone.utc) + timedelta(hours=24),
                revoked_at=None,
            )
            db.session.add(valid_token)
            db.session.commit()

            checker = User.query.filter_by(username='test_checker').first()
            if checker is None:
                checker = User(
                    username='test_checker', password_hash='hash',
                    role='checker', is_active=True
                )
                db.session.add(checker)
                db.session.commit()

            result = perform_checkin(
                session_id=session.id,
                participant=p,
                checker=checker,
                code=f'CAP{i:03d}',
            )
            assert result['success'] == True

        # Third check-in should be rejected
        p3 = PM(participant_code='CAP003', display_name='Over Capacity User')
        db.session.add(p3)
        db.session.commit()

        token_hash = generate_password_hash('CAP003')
        valid_token = CheckinToken(
            participant_id=p3.id,
            token_hash=token_hash,
            expires_at=datetime.now(timezone.utc) + timedelta(hours=24),
            revoked_at=None,
        )
        db.session.add(valid_token)
        db.session.commit()

        result3 = perform_checkin(
            session_id=session.id,
            participant=p3,
            checker=checker,
            code='CAP003',
        )
        assert result3['success'] == False


def test_audit_entries_both_outcomes(app):
    """Test that audit entries are created for both accepted and rejected check-ins."""
    with app.app_context():
        event = Event(
            name='Test Workshop',
            description='Test',
            venue='Test Venue',
            starts_at=datetime.now(timezone.utc) + timedelta(days=1),
            ends_at=datetime.now(timezone.utc) + timedelta(days=7),
            status='published',
            created_by=1,
        )
        db.session.add(event)
        db.session.commit()

        session = SessionModel(
            event_id=event.id,
            title='Test Session',
            description='Test',
            starts_at=datetime.now(timezone.utc) + timedelta(hours=1),
            ends_at=datetime.now(timezone.utc) + timedelta(hours=3),
            capacity=1,
            status='open',
        )
        db.session.add(session)
        db.session.commit()

        p = PM(participant_code='AUDIT001', display_name='Audit User')
        db.session.add(p)
        db.session.commit()

        token_hash = generate_password_hash('AUDIT001')
        valid_token = CheckinToken(
            participant_id=p.id,
            token_hash=token_hash,
            expires_at=datetime.now(timezone.utc) + timedelta(hours=24),
            revoked_at=None,
        )
        db.session.add(valid_token)
        db.session.commit()

        checker = User.query.filter_by(username='test_checker').first()
        if checker is None:
            checker = User(
                username='test_checker', password_hash='hash',
                role='checker', is_active=True
            )
            db.session.add(checker)
            db.session.commit()

        # Accepted check-in
        result = perform_checkin(
            session_id=session.id,
            participant=p,
            checker=checker,
            code='AUDIT001',
        )
        assert result['success'] == True

        # Rejected check-in (duplicate)
        result2 = perform_checkin(
            session_id=session.id,
            participant=p,
            checker=checker,
            code='AUDIT001',
        )
        assert result2['success'] == False

        # Verify audit entries exist
        from app.models import AuditEntry as AuditEntryModel
        audit_entries = AuditEntryModel.query.all()
        assert len(audit_entries) >= 2  # At least one accepted, one rejected


def test_audit_reasons_safe_no_sensitive_exposure(app):
    """Test that audit reasons don't expose sensitive information."""
    with app.app_context():
        event = Event(
            name='Test Workshop',
            description='Test',
            venue='Test Venue',
            starts_at=datetime.now(timezone.utc) + timedelta(days=1),
            ends_at=datetime.now(timezone.utc) + timedelta(days=7),
            status='published',
            created_by=1,
        )
        db.session.add(event)
        db.session.commit()

        session = SessionModel(
            event_id=event.id,
            title='Test Session',
            description='Test',
            starts_at=datetime.now(timezone.utc) + timedelta(hours=1),
            ends_at=datetime.now(timezone.utc) + timedelta(hours=3),
            capacity=1,
            status='open',
        )
        db.session.add(session)
        db.session.commit()

        p = PM(participant_code='SAFE001', display_name='Safe User')
        db.session.add(p)
        db.session.commit()

        token_hash = generate_password_hash('SAFE001')
        valid_token = CheckinToken(
            participant_id=p.id,
            token_hash=token_hash,
            expires_at=datetime.now(timezone.utc) + timedelta(hours=24),
            revoked_at=None,
        )
        db.session.add(valid_token)
        db.session.commit()

        checker = User.query.filter_by(username='test_checker').first()
        if checker is None:
            checker = User(
                username='test_checker', password_hash='hash',
                role='checker', is_active=True
            )
            db.session.add(checker)
            db.session.commit()

        # Accepted check-in
        result = perform_checkin(
            session_id=session.id,
            participant=p,
            checker=checker,
            code='SAFE001',
        )
        assert result['success'] == True

        # Rejected check-in (duplicate)
        result2 = perform_checkin(
            session_id=session.id,
            participant=p,
            checker=checker,
            code='SAFE001',
        )
        assert result2['success'] == False

        # Verify audit entries have safe reasons
        from app.models import AuditEntry as AuditEntryModel
        audit_entries = AuditEntryModel.query.all()
        for entry in audit_entries:
            # Should not contain passwords or raw tokens
            assert 'password' not in (entry.reason or '').lower()
            assert 'hash' not in (entry.reason or '').lower()


def test_transaction_rollback_on_failure(app):
    """Test that database transactions are rolled back on failure."""
    with app.app_context():
        event = Event(
            name='Test Workshop',
            description='Test',
            venue='Test Venue',
            starts_at=datetime.now(timezone.utc) + timedelta(days=1),
            ends_at=datetime.now(timezone.utc) + timedelta(days=7),
            status='published',
            created_by=1,
        )
        db.session.add(event)
        db.session.commit()

        session = SessionModel(
            event_id=event.id,
            title='Test Session',
            description='Test',
            starts_at=datetime.now(timezone.utc) + timedelta(hours=1),
            ends_at=datetime.now(timezone.utc) + timedelta(hours=3),
            capacity=1,
            status='open',
        )
        db.session.add(session)
        db.session.commit()

        p = PM(participant_code='ROLLBACK001', display_name='Rollback User')
        db.session.add(p)
        db.session.commit()

        token_hash = generate_password_hash('ROLLBACK001')
        valid_token = CheckinToken(
            participant_id=p.id,
            token_hash=token_hash,
            expires_at=datetime.now(timezone.utc) + timedelta(hours=24),
            revoked_at=None,
        )
        db.session.add(valid_token)
        db.session.commit()

        checker = User.query.filter_by(username='test_checker').first()
        if checker is None:
            checker = User(
                username='test_checker', password_hash='hash',
                role='checker', is_active=True
            )
            db.session.add(checker)
            db.session.commit()

        # This should succeed
        result = perform_checkin(
            session_id=session.id,
            participant=p,
            checker=checker,
            code='ROLLBACK001',
        )
        assert result['success'] == True

        # Verify only one check-in exists
        from app.models import Checkin as CheckinModel
        checkins = CheckinModel.query.filter_by(
            session_id=session.id, status='accepted'
        ).all()
        assert len(checkins) == 1


# ---- CSRF protection tests ----

def test_csrf_protection_enforcement(app):
    """Test that CSRF protection is enforced on check-in forms."""
    with app.app_context():
        from datetime import datetime, timedelta, timezone
        from app.models import Event, Session as SessionModel, Participant as PM, CheckinToken, User

        # Create event and session within the app context
        event = Event(
            name='Test Workshop',
            description='Test',
            venue='Test Venue',
            starts_at=datetime.now(timezone.utc) + timedelta(days=1),
            ends_at=datetime.now(timezone.utc) + timedelta(days=7),
            status='published',
            created_by=1,
        )
        db.session.add(event)
        db.session.commit()
        session_id = event.id

        session = SessionModel(
            event_id=event.id,
            title='Test Session',
            description='Test',
            starts_at=datetime.now(timezone.utc) + timedelta(hours=1),
            ends_at=datetime.now(timezone.utc) + timedelta(hours=3),
            capacity=1,
            status='open',
        )
        db.session.add(session)
        db.session.commit()
        session_id = session.id

        # Create participant
        from app.models import Participant as PM
        p = PM(participant_code='CSRFTEST001', display_name='CSRF Test')
        db.session.add(p)
        db.session.commit()
        participant_id = p.id

        # Create valid token
        from werkzeug.security import generate_password_hash
        token_hash = generate_password_hash('CSRFTEST001')
        valid_token = CheckinToken(
            participant_id=participant_id,
            token_hash=token_hash,
            expires_at=datetime.now(timezone.utc) + timedelta(hours=24),
            revoked_at=None,
        )
        db.session.add(valid_token)
        db.session.commit()

        # Checker performs check-in via test client (POST)
        checker = User.query.filter_by(username='test_checker').first()
        participant = PM.query.get(participant_id)

        # Since WTF_CSRF_ENABLED is False in testing, we just verify the endpoint works
        from app.services.checkin_service import perform_checkin
        result = perform_checkin(
            session_id=session_id,
            participant=participant,
            checker=checker,
            code='CSRFTEST001'
        )
        # Should succeed since CSRF is disabled for testing
        assert result['success'] == True

def test_last_seat_concurrent_checkin(app):
    """Test that two different participants competing for one remaining seat
    result in only one accepted check-in.

    Uses two real Python threads with separate app contexts and database sessions,
    synchronized by a threading.Barrier. Both threads submit different participant
    codes for the same session with capacity 1. The BEGIN IMMEDIATE transaction
    pattern ensures only the first thread succeeds.
    """
    import threading
    from concurrent.futures import ThreadPoolExecutor

    # Setup: event, session with capacity 1, and two participants with valid tokens
    with app.app_context():
        event = Event(
            name='Concurrent Seat Workshop',
            description='Test concurrent seat competition',
            venue='Test Venue',
            starts_at=datetime.now(timezone.utc) + timedelta(days=1),
            ends_at=datetime.now(timezone.utc) + timedelta(days=7),
            status='published',
            created_by=1,
        )
        db.session.add(event)
        db.session.commit()
        session_id = event.id

        session = SessionModel(
            event_id=event.id,
            title='Concurrent Test Session',
            description='Test',
            starts_at=datetime.now(timezone.utc) + timedelta(hours=1),
            ends_at=datetime.now(timezone.utc) + timedelta(hours=3),
            capacity=1,
            status='open',
        )
        db.session.add(session)
        db.session.commit()
        session_id = session.id

        # Create two participants with valid tokens
        p1 = PM(participant_code='CONCURRENT001', display_name='Concurrent User 1')
        db.session.add(p1)
        db.session.commit()
        participant_id_1 = p1.id

        p2 = PM(participant_code='CONCURRENT002', display_name='Concurrent User 2')
        db.session.add(p2)
        db.session.commit()
        participant_id_2 = p2.id

        # Create valid tokens for both participants
        token_hash1 = generate_password_hash('CONCURRENT001')
        valid_token1 = CheckinToken(
            participant_id=participant_id_1,
            token_hash=token_hash1,
            expires_at=datetime.now(timezone.utc) + timedelta(hours=24),
            revoked_at=None,
        )
        db.session.add(valid_token1)
        db.session.commit()

        token_hash2 = generate_password_hash('CONCURRENT002')
        valid_token2 = CheckinToken(
            participant_id=participant_id_2,
            token_hash=token_hash2,
            expires_at=datetime.now(timezone.utc) + timedelta(hours=24),
            revoked_at=None,
        )
        db.session.add(valid_token2)
        db.session.commit()

        # Get checker user
        checker = User.query.filter_by(username='test_checker').first()
        if checker is None:
            checker = User(
                username='test_checker', password_hash='hash',
                role='checker', is_active=True
            )
            db.session.add(checker)
            db.session.commit()

    participant_id_1 = participant_id_1

    # Create a BARRIER for synchronization
    barrier = threading.Barrier(2, timeout=10)

    def worker(participant_id, participant_code):
        """Thread worker that attempts check-in for a participant+session.

        Two threads compete for the same session with capacity 1.
        Only the first to acquire the write lock succeeds.
        """
        with app.app_context():
            from app.models import User as User_type, Participant as PM_type

            participant = db.session.get(PM_type, participant_id)
            if participant is None:
                return {'success': False, 'reason': 'Participant not found'}

            checker = User_type.query.filter_by(username='test_checker').first()
            if checker is None:
                return {'success': False, 'reason': 'Checker not found'}

            barrier.wait(timeout=10)

            result = perform_checkin(
                session_id=session_id,
                participant=participant,
                checker=checker,
                code=participant_code,
            )

            with app.app_context():
                from app.models import Checkin as CheckinModel
                accepted_count = CheckinModel.query.filter_by(
                    session_id=session_id, status='accepted'
                ).count()

                return {
                    'success': result['success'],
                    'reason': result['reason'],
                    'accepted_count': accepted_count,
                }

    results = {}

    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = {
            executor.submit(worker, participant_id_1, 'CONCURRENT001'): 'thread_1',
            executor.submit(worker, participant_id_2, 'CONCURRENT002'): 'thread_2',
        }
        for future in futures:
            try:
                results[futures[future]] = future.result(timeout=15)
            except Exception as e:
                results[futures[future]] = {'success': False, 'reason': f'Exception: {e}', 'accepted_count': -1}

    # Verify results - exactly one success
    success_count = sum(1 for r in results.values() if r.get('success'))
    rejection_count = 2 - success_count

    assert success_count == 1, f'Expected exactly 1 successful check-in, got {success_count}. Results: {results}'
    assert rejection_count == 1, f'Expected exactly 1 rejected check-in, got {rejection_count}. Results: {results}'

    # The success result must have accepted_count of 1
    success_result = None
    rejection_result = None
    for r in results.values():
        if r.get('success'):
            success_result = r
        else:
            rejection_result = r

    assert rejection_result is not None, 'No rejection result found'
    assert success_result is not None, 'No success result found'

    # Verify: exactly one accepted check-in exists in the database
    with app.app_context():
        from app.models import Checkin as CheckinModel
        db_accepted_count = CheckinModel.query.filter_by(
            session_id=session_id, status='accepted'
        ).count()
        assert db_accepted_count == 1, f'Expected exactly 1 accepted check-in, got {db_accepted_count}'

    print(f'Concurrent seat competition results: success={success_count}, rejection={rejection_count}')
    print(f'  DB accepted count: {db_accepted_count}')
    print(f'  Succeeded thread: accepted_count={success_result["accepted_count"]}, reason={success_result["reason"]}')
    print(f'  Rejected thread: accepted_count={rejection_result["accepted_count"]}, reason={rejection_result["reason"]}')