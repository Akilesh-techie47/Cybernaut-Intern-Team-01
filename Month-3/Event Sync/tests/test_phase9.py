"""Phase 9 regression tests for session lifecycle and closure safety."""

import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

from app import db
from app.models import AuditEntry, Checkin, CheckinToken, Event, Participant, Session, User
from app.services.checkin_service import perform_checkin
from app.services.session_service import transition_session
from werkzeug.security import generate_password_hash


def _login(client, username, password='test_password'):
    return client.post(
        '/auth/login',
        data={'username': username, 'password': password},
        follow_redirects=True,
    )


def _create_session(app, status='scheduled', capacity=2, owner_id=1):
    with app.app_context():
        now = datetime.now(timezone.utc)
        event = Event(
            name=f'Phase 9 Event {status}',
            description='Lifecycle regression fixture',
            venue='Test Venue',
            starts_at=now + timedelta(days=1),
            ends_at=now + timedelta(days=2),
            status='published',
            created_by=owner_id,
        )
        db.session.add(event)
        db.session.flush()
        session = Session(
            event_id=event.id,
            title=f'Phase 9 Session {status}',
            description='Lifecycle regression fixture',
            starts_at=now + timedelta(hours=1),
            ends_at=now + timedelta(hours=3),
            capacity=capacity,
            status=status,
        )
        db.session.add(session)
        db.session.commit()
        return session.id


def _create_participant(app, code='PHASE9CODE', name='Phase Nine Participant'):
    with app.app_context():
        participant = Participant(
            participant_code=code,
            display_name=name,
        )
        db.session.add(participant)
        db.session.flush()
        db.session.add(CheckinToken(
            participant_id=participant.id,
            token_hash=generate_password_hash(code),
            expires_at=datetime.now(timezone.utc) + timedelta(hours=24),
        ))
        db.session.commit()
        return participant.id


def test_authorized_organizer_can_open_and_close_session(app, client):
    session_id = _create_session(app)
    _login(client, 'test_organizer')

    opened = client.post(
        f'/organizer/sessions/{session_id}/status',
        data={'status': 'open'},
    )
    assert opened.status_code == 302
    with app.app_context():
        session = db.session.get(Session, session_id)
        assert session.status == 'open'
        assert db.session.query(Checkin).filter_by(session_id=session_id).count() == 0

    closed = client.post(
        f'/organizer/sessions/{session_id}/status',
        data={'status': 'closed'},
    )
    assert closed.status_code == 302
    with app.app_context():
        assert db.session.get(Session, session_id).status == 'closed'
        assert AuditEntry.query.filter_by(
            action='session_status_changed', target_id=session_id
        ).count() >= 2


def test_invalid_transition_is_rejected(app, client):
    session_id = _create_session(app, status='scheduled')
    _login(client, 'test_organizer')

    response = client.post(
        f'/organizer/sessions/{session_id}/status',
        data={'status': 'closed'},
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert b'Transition from scheduled to closed is not allowed' in response.data
    with app.app_context():
        assert db.session.get(Session, session_id).status == 'scheduled'


def test_non_owner_organizer_cannot_change_session_status(app, client):
    with app.app_context():
        other = User(
            username='other_organizer',
            password_hash=generate_password_hash('other_password'),
            role='organizer',
            is_active=True,
        )
        db.session.add(other)
        db.session.commit()
        other_id = other.id
    session_id = _create_session(app, owner_id=1)
    _login(client, 'other_organizer', 'other_password')

    response = client.post(
        f'/organizer/sessions/{session_id}/status',
        data={'status': 'open'},
    )
    assert response.status_code == 302
    assert '/auth/denied' in response.headers['Location']
    with app.app_context():
        assert db.session.get(Session, session_id).status == 'scheduled'
        assert other_id != 1


def test_status_post_requires_csrf(client_csrf_enabled, app_csrf_enabled):
    session_id = _create_session(app_csrf_enabled)
    response = client_csrf_enabled.post(
        f'/organizer/sessions/{session_id}/status',
        data={'status': 'open'},
    )
    assert response.status_code == 400


def test_checkin_is_rejected_after_session_closure(app):
    session_id = _create_session(app, status='open')
    participant_id = _create_participant(app)
    with app.app_context():
        organizer = User.query.filter_by(username='test_organizer').first()
        participant = db.session.get(Participant, participant_id)
        session = db.session.get(Session, session_id)
        assert transition_session(session_id, 'closed', organizer)['success'] is True
        result = perform_checkin(session_id, participant, organizer, 'PHASE9CODE')
        assert result['success'] is False
        assert 'not open' in result['reason'].lower()
        assert Checkin.query.filter_by(session_id=session.id).count() == 0


def test_concurrent_duplicate_submission_stores_one_checkin(app):
    session_id = _create_session(app, status='open', capacity=2)
    participant_id = _create_participant(app, code='RACEPHASE9')
    barrier = threading.Barrier(2)

    def worker():
        with app.app_context():
            participant = db.session.get(Participant, participant_id)
            checker = User.query.filter_by(username='test_checker').first()
            barrier.wait(timeout=10)
            return perform_checkin(session_id, participant, checker, 'RACEPHASE9')

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = [pool.submit(worker) for _ in range(2)]
        outcomes = [future.result(timeout=20) for future in results]

    assert sum(result['success'] for result in outcomes) == 1
    assert sum(not result['success'] for result in outcomes) == 1
    with app.app_context():
        assert Checkin.query.filter_by(
            session_id=session_id, participant_id=participant_id, status='accepted'
        ).count() == 1
