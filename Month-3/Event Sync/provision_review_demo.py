"""EventSync – Review demo provisioning (explicitly enabled, production-safe).

Purpose
-------
`seed.py` is intentionally blocked in production. This script provides a
dedicated, **explicitly enabled** synthetic review/demo fixture for deployed
environments (e.g. the Render Free internship review). It is safe to run
against a production database:

- Gated: refuses to run unless ``EVENTSYNC_REVIEW_DEMO=enable``.
- Idempotent: creates only missing rows; never deletes, resets, overwrites
  or re-passwords anything that already exists.
- Synthetic data only: placeholder names, fixed demo codes, no personal data.
- Credentials from the environment: demo passwords are read from
  ``EVENTSYNC_REVIEW_DEMO_PASSWORD`` (minimum 12 characters) and are never
  printed, logged, or committed.
- Schema-safe: calls ``db.create_all()`` (additive) so a fresh ephemeral
  database is fully usable after a hosting restart.

Scenario provisioned (review demonstration)
-------------------------------------------
- 1 published event: "Review Demo Workshop 2026"
- 1 OPEN session "Intro to Python" (capacity 3) with 2 accepted check-ins
  (Alice, Bob) -> exactly 1 seat remains for the capacity demonstration
- 1 CLOSED session "Advanced Python" (capacity 10)
- Participants (password = EVENTSYNC_REVIEW_DEMO_PASSWORD):
    Alice Johnson   review_participant_01  code RVWDUP01  valid + already
                                                  checked in (duplicate demo)
    Bob Smith       review_participant_02  code RVWEXP01  expired token
    Charlie Brown   review_participant_03  code RVWREV01  revoked token
    Dana Patel      review_participant_04  code RVWNEW01  valid, unused
                                                  (fills the last seat)
    Eli Rivera      review_participant_05  code RVWCAP01  valid, unused
                                                  (capacity rejection)
- Staff: review_organizer (organizer), review_checker (checker)

Usage
-----
    EVENTSYNC_REVIEW_DEMO=enable \
    EVENTSYNC_REVIEW_DEMO_PASSWORD=<strong-secret> \
    python provision_review_demo.py

Usage (Render start command)
----------------------------
    python provision_review_demo.py && gunicorn "wsgi:app" --bind 0.0.0.0:$PORT ...

On Render Free the filesystem is ephemeral: every restart/redeploy re-runs
this idempotent script, which recreates the full review fixture in the empty
database. Against a persistent database it is a no-op for existing rows.
"""

import os
import sys
from datetime import datetime, timedelta, timezone

from werkzeug.security import generate_password_hash

from app import create_app, db
from app.models import (
    AuditEntry,
    Checkin,
    CheckinToken,
    Event,
    Participant,
    Session,
    User,
)

# ---------------------------------------------------------------------------
# Synthetic review fixture constants (demo codes are not production secrets;
# they are displayed in the app for the reviewer).
# ---------------------------------------------------------------------------

EVENT_NAME = 'Review Demo Workshop 2026'
OPEN_SESSION_TITLE = 'Intro to Python'
CLOSED_SESSION_TITLE = 'Advanced Python'

ORGANIZER_USERNAME = 'review_organizer'
CHECKER_USERNAME = 'review_checker'

# (display_name, username, code, checkin?, token_state)
PARTICIPANTS = [
    ('Alice Johnson', 'review_participant_01', 'RVWDUP01', True, 'valid'),
    ('Bob Smith', 'review_participant_02', 'RVWEXP01', True, 'expired'),
    ('Charlie Brown', 'review_participant_03', 'RVWREV01', False, 'revoked'),
    ('Dana Patel', 'review_participant_04', 'RVWNEW01', False, 'valid'),
    ('Eli Rivera', 'review_participant_05', 'RVWCAP01', False, 'valid'),
]

MIN_PASSWORD_LENGTH = 12


def review_demo_enabled():
    """The explicit opt-in gate for this script."""
    return (os.environ.get('EVENTSYNC_REVIEW_DEMO') or '').strip().lower() == 'enable'


def _utc_now():
    return datetime.now(timezone.utc)


def _utc_naive(value):
    """Normalize a stored datetime to naive UTC for comparison."""
    if value is None:
        return None
    if value.tzinfo is not None:
        return value.astimezone(timezone.utc).replace(tzinfo=None)
    return value


def _token_is_usable(token):
    """True when the token is neither revoked nor expired."""
    if token.revoked_at is not None:
        return False
    expires = _utc_naive(token.expires_at)
    return expires is None or expires >= _utc_now().replace(tzinfo=None)


def _token_is_expired(token):
    if token.revoked_at is not None:
        return False
    expires = _utc_naive(token.expires_at)
    return expires is not None and expires < _utc_now().replace(tzinfo=None)


def _get_or_create_user(username, role, password):
    user = User.query.filter_by(username=username).first()
    if user is not None:
        print(f'  user exists (unchanged): {username} ({role})')
        return user
    user = User(
        username=username,
        password_hash=generate_password_hash(password),
        role=role,
        is_active=True,
    )
    db.session.add(user)
    db.session.flush()
    print(f'  created user: {username} ({role})')
    return user


def _ensure_valid_token(participant, code):
    """Ensure the participant has at least one currently-valid token.

    Additive only: an existing usable token is kept; a new token row is added
    only when every existing token for this participant is expired/revoked.
    """
    for token in CheckinToken.query.filter_by(participant_id=participant.id).all():
        if _token_is_usable(token):
            return False  # already has a usable token
    db.session.add(CheckinToken(
        participant_id=participant.id,
        token_hash=generate_password_hash(code),
        expires_at=_utc_now() + timedelta(hours=24),
        revoked_at=None,
    ))
    return True


def _ensure_expired_token(participant, code):
    """Ensure the participant has at least one expired token."""
    for token in CheckinToken.query.filter_by(participant_id=participant.id).all():
        if _token_is_expired(token):
            return False
    db.session.add(CheckinToken(
        participant_id=participant.id,
        token_hash=generate_password_hash(code),
        expires_at=_utc_now() - timedelta(hours=1),
        revoked_at=None,
    ))
    return True


def _ensure_revoked_token(participant, code):
    """Ensure the participant has at least one revoked token."""
    for token in CheckinToken.query.filter_by(participant_id=participant.id).all():
        if token.revoked_at is not None:
            return False
    now = _utc_now()
    db.session.add(CheckinToken(
        participant_id=participant.id,
        token_hash=generate_password_hash(code),
        expires_at=now + timedelta(hours=12),
        revoked_at=now,
    ))
    return True


def provision_review_demo():
    if not review_demo_enabled():
        raise SystemExit(
            'Refusing to provision review demo data: set EVENTSYNC_REVIEW_DEMO=enable '
            'to run this script explicitly.'
        )

    password = os.environ.get('EVENTSYNC_REVIEW_DEMO_PASSWORD') or ''
    if len(password) < MIN_PASSWORD_LENGTH:
        raise SystemExit(
            f'EVENTSYNC_REVIEW_DEMO_PASSWORD is required and must be at least '
            f'{MIN_PASSWORD_LENGTH} characters. No demo credentials were used.'
        )

    app = create_app()
    with app.app_context():
        # Additive schema creation (safe on fresh ephemeral databases; a no-op
        # when tables already exist). Never drops or resets anything.
        db.create_all()

        now = _utc_now()
        print('Provisioning EventSync review demo fixture (synthetic data only)...')

        # --- Staff users ---
        organizer = _get_or_create_user(ORGANIZER_USERNAME, 'organizer', password)
        checker = _get_or_create_user(CHECKER_USERNAME, 'checker', password)

        # --- Participant users + participant rows ---
        participants = []
        for display_name, username, code, checked_in, token_state in PARTICIPANTS:
            user = _get_or_create_user(username, 'participant', password)
            participant = Participant.query.filter_by(display_name=display_name).first()
            if participant is None:
                existing_code = Participant.query.filter_by(participant_code=code).first()
                if existing_code is not None:
                    raise SystemExit(
                        f'Participant code {code} is already used by another '
                        f'row; refusing to modify existing data.'
                    )
                participant = Participant(
                    user_id=user.id,
                    participant_code=code,
                    display_name=display_name,
                )
                db.session.add(participant)
                db.session.flush()
                print(f'  created participant: {display_name} ({code})')
            else:
                if participant.user_id is None:
                    participant.user_id = user.id
                print(f'  participant exists (unchanged): {display_name} ({participant.participant_code})')
            participants.append((participant, code, checked_in, token_state))

        db.session.commit()

        # --- Event ---
        event = Event.query.filter_by(name=EVENT_NAME).first()
        if event is None:
            event = Event(
                name=EVENT_NAME,
                description='Synthetic review-demo event for the internship review.',
                venue='Online Review Demo',
                starts_at=now - timedelta(days=1),
                ends_at=now + timedelta(days=7),
                status='published',
                created_by=organizer.id,
            )
            db.session.add(event)
            db.session.flush()
            print(f'  created event: {EVENT_NAME}')
        else:
            print(f'  event exists (unchanged): {EVENT_NAME}')

        # --- Sessions ---
        open_session = Session.query.filter_by(event_id=event.id, title=OPEN_SESSION_TITLE).first()
        if open_session is None:
            open_session = Session(
                event_id=event.id,
                title=OPEN_SESSION_TITLE,
                description='Review demo open session with one seat remaining.',
                starts_at=now - timedelta(hours=1),
                ends_at=now + timedelta(hours=6),
                capacity=3,
                status='open',
            )
            db.session.add(open_session)
            db.session.flush()
            print(f'  created open session: {OPEN_SESSION_TITLE} (capacity 3)')
        else:
            print(f'  open session exists (unchanged): {OPEN_SESSION_TITLE} (status={open_session.status})')

        closed_session = Session.query.filter_by(event_id=event.id, title=CLOSED_SESSION_TITLE).first()
        if closed_session is None:
            closed_session = Session(
                event_id=event.id,
                title=CLOSED_SESSION_TITLE,
                description='Review demo closed session (rejects check-ins).',
                starts_at=now + timedelta(days=1),
                ends_at=now + timedelta(days=1, hours=2),
                capacity=10,
                status='closed',
            )
            db.session.add(closed_session)
            db.session.flush()
            print(f'  created closed session: {CLOSED_SESSION_TITLE}')
        else:
            print(f'  closed session exists (unchanged): {CLOSED_SESSION_TITLE} (status={closed_session.status})')

        db.session.commit()

        # --- Accepted check-ins for the duplicate/expired scenarios ---
        for participant, code, checked_in, token_state in participants:
            if not checked_in:
                continue
            existing = Checkin.query.filter_by(
                session_id=open_session.id, participant_id=participant.id
            ).first()
            if existing is not None:
                print(f'  check-in exists (unchanged): {participant.display_name}')
                continue
            checkin = Checkin(
                session_id=open_session.id,
                participant_id=participant.id,
                checked_in_by=checker.id,
                status='accepted',
            )
            db.session.add(checkin)
            db.session.flush()
            audit = AuditEntry.query.filter_by(
                action='checkin_accepted', target_id=checkin.id
            ).first()
            if audit is None:
                db.session.add(AuditEntry(
                    actor_user_id=checker.id,
                    action='checkin_accepted',
                    target_type='checkin',
                    target_id=checkin.id,
                    result='accepted',
                    old_state=None,
                    new_state=f'participant {participant.display_name} checked into {OPEN_SESSION_TITLE}',
                    reason='Review demo fixture: pre-recorded accepted check-in',
                ))
            print(f'  created check-in: {participant.display_name} -> {OPEN_SESSION_TITLE}')

        db.session.commit()

        # --- Tokens (additive; never revokes/extends existing tokens) ---
        for participant, code, checked_in, token_state in participants:
            if token_state == 'valid':
                created = _ensure_valid_token(participant, code)
            elif token_state == 'expired':
                created = _ensure_expired_token(participant, code)
            elif token_state == 'revoked':
                created = _ensure_revoked_token(participant, code)
            else:
                created = False
            if created:
                print(f'  added {token_state} token for: {participant.display_name}')
            else:
                print(f'  {token_state} token present (unchanged): {participant.display_name}')

        db.session.commit()

        # --- Summary (never prints passwords) ---
        accepted = Checkin.query.filter_by(session_id=open_session.id, status='accepted').count()
        remaining = max(0, open_session.capacity - accepted)
        print('\nReview demo fixture ready:')
        print(f'  Event    : {EVENT_NAME} (published)')
        print(f'  Open     : {OPEN_SESSION_TITLE} - {accepted}/{open_session.capacity} checked in, {remaining} seat(s) remaining')
        print(f'  Closed   : {CLOSED_SESSION_TITLE} (check-ins rejected)')
        print('\n  Demo usernames (password = EVENTSYNC_REVIEW_DEMO_PASSWORD, never shown here):')
        print(f'    Organizer   : {ORGANIZER_USERNAME}')
        print(f'    Checker     : {CHECKER_USERNAME}')
        for display_name, username, code, checked_in, token_state in PARTICIPANTS:
            print(f'    Participant : {username}  ({display_name}, code {code}, {token_state}'
                  f'{", checked in" if checked_in else ""})')
        print('\n  Retrieve codes any time: sign in as the organizer -> Participants directory,')
        print('  or re-run this script (idempotent) to print the summary again.')


if __name__ == '__main__':
    try:
        provision_review_demo()
    except RuntimeError as exc:
        print(f'ERROR: {exc}', file=sys.stderr)
        sys.exit(1)
