"""Regression tests for the explicitly-enabled review-demo provisioning
script and the production login-page demo-hint gating.

The provisioning tests run the script as a subprocess against isolated
temporary databases (the real application database is never touched).
"""

import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from werkzeug.security import check_password_hash

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEMO_PASSWORD = 'review-demo-secret-pass'  # synthetic test value, not a real credential


def _run_provision(tmp_db, enabled='enable', password=DEMO_PASSWORD):
    """Run provision_review_demo.py with a clean env pointed at tmp_db."""
    env = dict(os.environ)
    for var in ('EVENTSYNC_REVIEW_DEMO', 'EVENTSYNC_REVIEW_DEMO_PASSWORD',
                'EVENTSYNC_ENV', 'SECRET_KEY', 'DATABASE_URL'):
        env.pop(var, None)
    env['DATABASE_URL'] = f'sqlite:///{Path(tmp_db).as_posix()}'
    if enabled:
        env['EVENTSYNC_REVIEW_DEMO'] = enabled
    if password:
        env['EVENTSYNC_REVIEW_DEMO_PASSWORD'] = password
    return subprocess.run(
        [sys.executable, 'provision_review_demo.py'],
        capture_output=True, text=True, cwd=str(PROJECT_ROOT), env=env, timeout=300,
    )


def _open_verify_app(tmp_db):
    """Fresh app instance against the same database file for verification."""
    from app import create_app
    from app.config import Config

    class VerifyConfig(Config):
        SQLALCHEMY_DATABASE_URI = f'sqlite:///{Path(tmp_db).as_posix()}'
        TESTING = True

    return create_app(VerifyConfig)


def _naive_now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _token_state(app, code):
    """Return 'valid' / 'expired' / 'revoked' / 'none' for a demo code."""
    from app.models import CheckinToken

    with app.app_context():
        states = set()
        for token in CheckinToken.query.all():
            if not check_password_hash(token.token_hash, code):
                continue
            if token.revoked_at is not None:
                states.add('revoked')
            elif token.expires_at is not None and token.expires_at < _naive_now():
                states.add('expired')
            else:
                states.add('valid')
    if not states:
        return 'none'
    # Additive tokens may coexist; a usable token wins for the demo.
    return 'valid' if 'valid' in states else sorted(states)[0]


# ---- Gate behaviour ----

def test_review_demo_requires_explicit_enable_flag(tmp_path):
    db_path = tmp_path / 'review_gate.db'
    result = _run_provision(db_path, enabled='')  # flag absent/empty
    assert result.returncode != 0
    output = (result.stdout + result.stderr).lower()
    assert 'eventsync_review_demo=enable' in output
    assert not db_path.exists(), 'Blocked run must not create a database'


def test_review_demo_requires_strong_password_and_never_logs_it(tmp_path):
    db_path = tmp_path / 'review_pw.db'
    result = _run_provision(db_path, password='weak')
    assert result.returncode != 0
    assert '12 characters' in (result.stdout + result.stderr)
    assert not db_path.exists(), 'Blocked run must not create a database'

    # Full successful run: password must never appear in output.
    ok = _run_provision(tmp_path / 'review_ok.db')
    assert ok.returncode == 0, ok.stdout + ok.stderr
    assert DEMO_PASSWORD not in ok.stdout
    assert DEMO_PASSWORD not in ok.stderr
    assert 'never shown here' in ok.stdout


# ---- Scenario correctness + idempotency ----

def test_review_demo_provisions_scenario_and_is_idempotent(tmp_path):
    db_path = tmp_path / 'review_scenario.db'
    first = _run_provision(db_path)
    assert first.returncode == 0, first.stdout + first.stderr

    app = _open_verify_app(db_path)
    from app import db
    from app.models import Checkin, CheckinToken, Event, Participant, Session, User

    with app.app_context():
        # Staff + participant users (7 total, synthetic).
        for username in ('review_organizer', 'review_checker',
                         'review_participant_01', 'review_participant_02',
                         'review_participant_03', 'review_participant_04',
                         'review_participant_05'):
            assert User.query.filter_by(username=username).first() is not None, username
        assert User.query.count() == 7

        event = Event.query.filter_by(name='Review Demo Workshop 2026').first()
        assert event is not None and event.status == 'published'
        event_id = event.id

        open_session = Session.query.filter_by(title='Intro to Python').first()
        closed_session = Session.query.filter_by(title='Advanced Python').first()
        assert open_session is not None and open_session.status == 'open' and open_session.capacity == 3
        assert closed_session is not None and closed_session.status == 'closed'

        accepted = Checkin.query.filter_by(session_id=open_session.id, status='accepted').count()
        assert accepted == 2, 'Alice + Bob pre-checked-in; exactly one seat must remain'
        assert open_session.capacity - accepted == 1

        # Token states per demo code.
        assert _token_state(app, 'RVWDUP01') == 'valid'    # Alice: duplicate demo
        assert _token_state(app, 'RVWEXP01') == 'expired'  # Bob
        assert _token_state(app, 'RVWREV01') == 'revoked'  # Charlie
        assert _token_state(app, 'RVWNEW01') == 'valid'    # Dana: fills last seat
        assert _token_state(app, 'RVWCAP01') == 'valid'    # Eli: capacity rejection

        # Dana/Eli must NOT be checked in yet.
        dana = Participant.query.filter_by(display_name='Dana Patel').first()
        eli = Participant.query.filter_by(display_name='Eli Rivera').first()
        assert Checkin.query.filter_by(session_id=open_session.id, participant_id=dana.id).count() == 0
        assert Checkin.query.filter_by(session_id=open_session.id, participant_id=eli.id).count() == 0

        users_before = User.query.count()
        tokens_before = CheckinToken.query.count()
        checkins_before = Checkin.query.count()

    # Second run: idempotent — nothing duplicated, nothing reset.
    second = _run_provision(db_path)
    assert second.returncode == 0, second.stdout + second.stderr

    with app.app_context():
        assert User.query.count() == users_before == 7
        assert CheckinToken.query.count() == tokens_before == 5
        assert Checkin.query.count() == checkins_before == 2
        assert Event.query.filter_by(name='Review Demo Workshop 2026').count() == 1
        assert Session.query.filter_by(event_id=event_id).count() == 2


# ---- Login page demo-hint gating ----

def test_login_page_shows_demo_hints_in_development(client):
    response = client.get('/auth/login')
    assert response.status_code == 200
    body = response.data.decode('utf-8', errors='ignore')
    assert 'organizer_demo' in body
    assert 'Local demo accounts only' in body


def test_login_page_hides_demo_hints_in_production(tmp_path, monkeypatch):
    db_path = (tmp_path / 'eventsync_prod_login.db').resolve()
    monkeypatch.setenv('EVENTSYNC_ENV', 'production')
    monkeypatch.setenv('SECRET_KEY', 'x' * 48)
    monkeypatch.setenv('DATABASE_URL', f'sqlite:///{db_path.as_posix()}')

    from app import create_app, db
    from app.config import ProductionConfig
    app = create_app(ProductionConfig)
    with app.app_context():
        db.create_all()

    response = app.test_client().get('/auth/login')
    assert response.status_code == 200
    body = response.data.decode('utf-8', errors='ignore')
    assert 'organizer_demo' not in body
    assert 'Local demo accounts only' not in body
    assert 'checker_demo' not in body
    assert 'seed.py' not in body
    # The form itself must remain intact (dark theme untouched).
    assert 'Sign In' in body
    assert 'auth-form' in body
