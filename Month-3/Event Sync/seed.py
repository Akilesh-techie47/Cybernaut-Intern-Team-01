"""
Seed data for EventSync – Live Workshop Check-In.

Creates demo accounts and synthetic workshop data for local development.
Run with: python seed.py (from project root, with venv activated)
See EventSync_MASTER_DEVELOPMENT.md §6 for suggested seed data.
"""

import os
import sys
import string
import random
from datetime import datetime, timedelta, timezone

# The seed.py is at the project root
PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(PROJECT_ROOT, 'instance', 'eventsync.db')

# Ensure the app package is importable
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app import create_app, db
from app.config import Config, DEMO_DATABASE_URI, DEMO_DB_PATH
from app.models import User, Event, Session, Participant, Checkin, CheckinToken, AuditEntry
from werkzeug.security import generate_password_hash, check_password_hash


def generate_participant_code(length=8):
    """Generate a random alphanumeric participant code."""
    characters = string.ascii_uppercase + string.digits
    return ''.join(random.choice(characters) for _ in range(length))


def ensure_not_production():
    """Refuse to seed demo data or development credentials in production.

    Seeding writes known development-only accounts (password = username)
    and synthetic participants. That must never happen against a production
    deployment; use ``init_db.py`` + ``provision_organizer.py`` instead.
    """
    env = (os.environ.get('EVENTSYNC_ENV') or '').strip().lower()
    if env == 'production':
        raise SystemExit(
            'Refusing to seed: EVENTSYNC_ENV=production. Demo accounts and '
            'synthetic data must never be initialized in production. Use '
            'init_db.py and provision_organizer.py instead.'
        )


def seed(database_url=None, reset=False):
    """Run seed data creation.

    The normal command is idempotent and targets the application's configured
    database. The explicit ``--demo-refresh`` command targets only the
    git-ignored ``instance/eventsync_demo.db`` and recreates that synthetic
    fixture so a live demonstration starts with fresh relative timestamps.
    """
    ensure_not_production()
    if reset:
        if not database_url:
            raise ValueError('A database URL is required when reset=True')
        database_path = database_url.removeprefix('sqlite:///')
        if os.path.exists(database_path):
            os.remove(database_path)
        print(f'Refreshing dedicated demo database: {database_path}')

    app_config = None
    if database_url:
        class SeedConfig(Config):
            SQLALCHEMY_DATABASE_URI = database_url
            TESTING = False
        app_config = SeedConfig

    app = create_app(app_config) if app_config else create_app()
    with app.app_context():
        # Tables already created via manual init; db.create_all() idempotent
        db.create_all()

        # Check if organizer already exists (idempotent)
        cursor = User.query.filter_by(username='organizer_demo').first()
        if cursor is None:
            cursor = User(
                username='organizer_demo',
                password_hash=generate_password_hash('organizer_demo'),
                role='organizer',
                is_active=True,
            )
            db.session.add(cursor)
            print('Created organizer: organizer_demo')
        else:
            print('Organizer already exists: organizer_demo')

        # Resolve the organizer's actual primary key instead of assuming id=1
        # (older databases may contain rows created by earlier test runs).
        db.session.flush()
        organizer = User.query.filter_by(username='organizer_demo').first()

        # Create checker accounts
        for name, role in [('checker_demo', 'checker'), ('checker_two', 'checker')]:
            cursor = User.query.filter_by(username=name).first()
            if cursor is None:
                cursor = User(
                    username=name,
                    password_hash=generate_password_hash(name),
                    role=role,
                    is_active=True,
                )
                db.session.add(cursor)
                print(f'Created: {name}')
            else:
                print(f'Already exists: {name}')

        # Create participant accounts (login users) and synthetic participant rows.
        # Alice/Bob/Charlie cover duplicate, expired and revoked states against the
        # seeded check-ins. Dana and Eli are valid, not-yet-checked-in participants
        # so the live demo can show an accepted check-in filling the last seat
        # (Dana) followed by a capacity rejection (Eli).
        participant_names = [
            'Alice Johnson', 'Bob Smith', 'Charlie Brown',
            'Dana Patel', 'Eli Rivera',
        ]
        participants = []
        for idx, name in enumerate(participant_names, start=1):
            username = f'participant_demo_{idx:02d}'
            user = User.query.filter_by(username=username).first()
            if user is None:
                user = User(
                    username=username,
                    password_hash=generate_password_hash(username),
                    role='participant',
                    is_active=True,
                )
                db.session.add(user)
                db.session.flush()
                print(f'Created participant login: {username}')
            else:
                print(f'Participant login already exists: {username}')

            cursor = Participant.query.filter_by(display_name=name).first()
            if cursor is None:
                code = generate_participant_code()
                # Ensure code uniqueness
                while Participant.query.filter_by(participant_code=code).first() is not None:
                    code = generate_participant_code()
                cursor = Participant(
                    user_id=user.id,
                    participant_code=code,
                    display_name=name,
                )
                db.session.add(cursor)
                participants.append((code, name))
                print(f'Created participant: {name} ({code})')
            else:
                if cursor.user_id is None:
                    cursor.user_id = user.id
                    print(f'Linked participant login {username} to {name}')
                print(f'Already exists: {name}')

        db.session.commit()

        # Create event
        event = Event.query.filter_by(name='Python Workshop 2026').first()
        if event is None:
            event = Event(
                name='Python Workshop 2026',
                description='Intro to Python programming workshop',
                venue='Conference Room A, Tech College',
                starts_at=datetime.now(timezone.utc) + timedelta(days=1),
                ends_at=datetime.now(timezone.utc) + timedelta(days=7),
                status='published',
                created_by=organizer.id,
            )
            db.session.add(event)
            print('Created event: Python Workshop 2026')
        else:
            print('Event already exists: Python Workshop 2026')

        db.session.commit()

        # Create sessions
        from app.models import Session
        # Session 1: Open with capacity 3
        session1 = Session.query.filter_by(title='Intro to Python').first()
        if session1 is None:
            session1 = Session(
                event_id=event.id,
                title='Intro to Python',
                description='Beginner-friendly Python introduction',
                starts_at=datetime.now(timezone.utc) + timedelta(hours=1),
                ends_at=datetime.now(timezone.utc) + timedelta(hours=3),
                capacity=3,
                status='open',
            )
            db.session.add(session1)
            print('Created session: Intro to Python')
        else:
            print('Session already exists: Intro to Python')

        # Session 2: Closed
        session2 = Session.query.filter_by(title='Advanced Python').first()
        if session2 is None:
            session2 = Session(
                event_id=event.id,
                title='Advanced Python',
                description='Advanced Python patterns and tips',
                starts_at=datetime.now(timezone.utc) + timedelta(days=10),
                ends_at=datetime.now(timezone.utc) + timedelta(days=10, hours=2),
                capacity=10,
                status='closed',
            )
            db.session.add(session2)
            print('Created session: Advanced Python')
        else:
            print('Session already exists: Advanced Python')

        db.session.commit()

        # Get participants and sessions for check-in setup
        alice = Participant.query.filter_by(display_name='Alice Johnson').first()
        bob = Participant.query.filter_by(display_name='Bob Smith').first()
        charlie = Participant.query.filter_by(display_name='Charlie Brown').first()

        # Get session 1 ID (Open with capacity 3)
        session1 = Session.query.filter_by(status='open').first()

        # Create check-ins: Alice and Bob into session 1 (Intro to Python)
        if session1 and alice and bob:
            # Alice's check-in
            existing = Checkin.query.filter_by(session_id=session1.id, participant_id=alice.id).first()
            if existing is None:
                checkin1 = Checkin(
                    session_id=session1.id,
                    participant_id=alice.id,
                    checked_in_by=organizer.id,
                    status='accepted',
                )
                db.session.add(checkin1)
                print('Created check-in: Alice -> Intro to Python')

            # Bob's check-in
            existing = Checkin.query.filter_by(session_id=session1.id, participant_id=bob.id).first()
            if existing is None:
                checkin2 = Checkin(
                    session_id=session1.id,
                    participant_id=bob.id,
                    checked_in_by=organizer.id,
                    status='accepted',
                )
                db.session.add(checkin2)
                print('Created check-in: Bob -> Intro to Python')

            # Create audit entries for the check-ins
            from app.models import AuditEntry

            # Check-in Alice accepted (only if checkin1 exists)
            if 'checkin1' in locals():
                audit1 = AuditEntry.query.filter_by(
                    action='checkin_accepted',
                    target_id=checkin1.id,
                ).first()
                if audit1 is None:
                    audit1 = AuditEntry(
                        actor_user_id=organizer.id,
                        action='checkin_accepted',
                        target_type='checkin',
                        target_id=checkin1.id,
                        result='accepted',
                        old_state=None,
                        new_state=f'participant Alice Johnson checked into Intro to Python',
                        reason='Valid check-in for open session with capacity',
                    )
                    db.session.add(audit1)

            # Check-in Bob accepted (only if checkin2 exists)
            if 'checkin2' in locals():
                audit2 = AuditEntry.query.filter_by(
                    action='checkin_accepted',
                    target_id=checkin2.id,
                ).first()
                if audit2 is None:
                    audit2 = AuditEntry(
                        actor_user_id=organizer.id,
                        action='checkin_accepted',
                        target_type='checkin',
                        target_id=checkin2.id,
                        result='accepted',
                        old_state=None,
                        new_state=f'participant Bob Smith checked into Intro to Python',
                        reason='Valid check-in for open session with capacity',
                    )
                    db.session.add(audit2)

            if 'checkin1' in locals() or 'checkin2' in locals():
                db.session.commit()

        # Create check-in tokens
        # Token hash = hash of participant code (using participant code as the token value)
        from app.models import CheckinToken
        
        # Alice's token: valid (expires in 24 hours)
        if alice:
            token = CheckinToken.query.filter_by(participant_id=alice.id).first()
            if token is None:
                # Store hash of Alice's participant code as the token_hash
                alice_code_hash = generate_password_hash(alice.participant_code)
                expires = datetime.now(timezone.utc) + timedelta(hours=24)
                token = CheckinToken(
                    participant_id=alice.id,
                    token_hash=alice_code_hash,
                    expires_at=expires,
                    revoked_at=None,
                )
                db.session.add(token)
                print('Created token for Alice (valid)')

        # Bob's token: expired (1 hour ago)
        if bob:
            token = CheckinToken.query.filter_by(participant_id=bob.id).first()
            if token is None:
                # Store hash of Bob's participant code as the token_hash
                bob_code_hash = generate_password_hash(bob.participant_code)
                expires_old = datetime.now(timezone.utc) - timedelta(hours=1)
                token = CheckinToken(
                    participant_id=bob.id,
                    token_hash=bob_code_hash,
                    expires_at=expires_old,
                    revoked_at=None,
                )
                db.session.add(token)
                print('Created token for Bob (expired)')

        # Charlie's token: revoked
        if charlie:
            token = CheckinToken.query.filter_by(participant_id=charlie.id).first()
            if token is None:
                # Store hash of Charlie's participant code as the token_hash
                charlie_code_hash = generate_password_hash(charlie.participant_code)
                expires_revoked = datetime.now(timezone.utc) + timedelta(hours=12)
                token = CheckinToken(
                    participant_id=charlie.id,
                    token_hash=charlie_code_hash,
                    expires_at=expires_revoked,
                    revoked_at=datetime.now(timezone.utc),
                )
                db.session.add(token)
                print('Created token for Charlie (revoked)')

        # Dana and Eli: valid, unexpired tokens for participants who have not
        # checked in yet. Dana can take the last seat in the open session; Eli
        # then demonstrates capacity rejection once the session is full.
        for name, username in (('Dana Patel', 'participant_demo_04'), ('Eli Rivera', 'participant_demo_05')):
            p = Participant.query.filter_by(display_name=name).first()
            if not p:
                continue
            token = CheckinToken.query.filter_by(participant_id=p.id).first()
            if token is None:
                token = CheckinToken(
                    participant_id=p.id,
                    token_hash=generate_password_hash(p.participant_code),
                    expires_at=datetime.now(timezone.utc) + timedelta(hours=24),
                    revoked_at=None,
                )
                db.session.add(token)
                print(f'Created token for {name.split()[0]} (valid, not yet checked in)')

        db.session.commit()

        print('\nSeed data creation complete!')
        print(f'  - Organizer account: organizer_demo (password: organizer_demo)')
        print(f'  - Checker accounts: checker_demo, checker_two (password = username)')
        print(f'  - Participant accounts: participant_demo_01..05 (password = username)')
        print(f'  - Participant codes are printed above when first created')
        print(f'  - Event: 1 published event (Python Workshop 2026)')
        print(f'  - Sessions: 1 open (Intro to Python, capacity 3), 1 closed (Advanced Python)')
        print(f'  - Check-ins: 2 accepted check-ins in Intro to Python session')
        print(f'  - Tokens: 3 valid (Alice already checked in; Dana/Eli unused), 1 expired (Bob), 1 revoked (Charlie)')
        print(f'  - Audit entries: 2 accepted check-in entries')


if __name__ == '__main__':
    if '--demo-refresh' in sys.argv:
        seed(database_url=DEMO_DATABASE_URI, reset=True)
    else:
        seed()
