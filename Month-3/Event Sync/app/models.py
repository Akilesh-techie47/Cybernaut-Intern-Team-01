"""
Core models for EventSync – Live Workshop Check-In.

Normalized relational models with SQLAlchemy ORM.
See EventSync_MASTER_DEVELOPMENT.md for full spec.
"""

from datetime import datetime, timezone
from flask_login import UserMixin
from .extensions import db, login_manager
from werkzeug.security import check_password_hash, generate_password_hash


@login_manager.user_loader
def load_user(user_id):
    """Flask-Login user loader."""
    from .models import User
    return User.query.get(int(user_id))


class User(UserMixin, db.Model):
    """User account with role-based access."""
    __tablename__ = 'users'

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(64), unique=True, nullable=False)
    password_hash = db.Column(db.String(128), nullable=False)
    role = db.Column(db.String(20), nullable=False)  # 'organizer', 'checker', 'participant'
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)

    # Relationships
    events = db.relationship('Event', backref='creator', lazy='dynamic')
    checkins = db.relationship('Checkin', backref='checked_in_by_user', lazy='dynamic')

    def __repr__(self):
        return f'<User {self.username} ({self.role})>'

    def check_password(self, password):
        """Verify a password against the stored hash."""
        return check_password_hash(self.password_hash, password)

    def get_id(self):
        """Return the user's unique ID for Flask-Login."""
        return str(self.id)


class Event(db.Model):
    """Workshop event containing multiple sessions."""
    __tablename__ = 'events'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    description = db.Column(db.Text, nullable=True)
    venue = db.Column(db.String(200), nullable=True)
    starts_at = db.Column(db.DateTime, nullable=False)
    ends_at = db.Column(db.DateTime, nullable=False)
    status = db.Column(db.String(20), default='draft', nullable=False)  # draft, published, completed, cancelled
    created_by = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)
    updated_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc), nullable=False)

    # Relationships
    sessions = db.relationship('Session', backref='event', lazy='dynamic')

    def __repr__(self):
        return f'<Event {self.name}>'


class Session(db.Model):
    """A session within an event where participants can check in."""
    __tablename__ = 'sessions'

    id = db.Column(db.Integer, primary_key=True)
    event_id = db.Column(db.Integer, db.ForeignKey('events.id'), nullable=False)
    title = db.Column(db.String(120), nullable=False)
    description = db.Column(db.Text, nullable=True)
    starts_at = db.Column(db.DateTime, nullable=False)
    ends_at = db.Column(db.DateTime, nullable=False)
    capacity = db.Column(db.Integer, nullable=False)
    status = db.Column(db.String(20), default='scheduled', nullable=False)  # scheduled, open, closed, cancelled
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)
    updated_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc), nullable=False)

    # Relationships
    checkins = db.relationship('Checkin', backref='session_obj', lazy='dynamic')

    # Constraint: unique title per event
    __table_args__ = (
        db.UniqueConstraint('event_id', 'title', name='uq_event_title'),
    )

    def __repr__(self):
        return f'<Session {self.title} (event_id={self.event_id})>'


class Participant(db.Model):
    """Workshop participant with a unique check-in code."""
    __tablename__ = 'participants'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    participant_code = db.Column(db.String(32), unique=True, nullable=False)
    display_name = db.Column(db.String(64), nullable=False)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)

    # Relationships
    checkins = db.relationship('Checkin', backref='participant_obj', lazy='dynamic')

    def __repr__(self):
        return f'<Participant {self.display_name} ({self.participant_code})>'


class Checkin(db.Model):
    """A check-in record linking a participant to a session."""
    __tablename__ = 'checkins'

    id = db.Column(db.Integer, primary_key=True)
    session_id = db.Column(db.Integer, db.ForeignKey('sessions.id'), nullable=False)
    participant_id = db.Column(db.Integer, db.ForeignKey('participants.id'), nullable=False)
    checked_in_by = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    checked_in_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)
    status = db.Column(db.String(20), default='accepted', nullable=False)  # accepted, rejected

    # Constraint: one check-in per participant per session
    __table_args__ = (
        db.UniqueConstraint('session_id', 'participant_id', name='uq_session_participant'),
    )

    def __repr__(self):
        return f'<Checkin {self.id} session={self.session_id} participant={self.participant_id}>'


class CheckinToken(db.Model):
    """Short-lived check-in token for a participant."""
    __tablename__ = 'checkin_tokens'

    id = db.Column(db.Integer, primary_key=True)
    participant_id = db.Column(db.Integer, db.ForeignKey('participants.id'), nullable=False)
    token_hash = db.Column(db.String(128), nullable=False)  # Hash of participant code
    expires_at = db.Column(db.DateTime, nullable=False)
    revoked_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)

    # Relationships
    participant = db.relationship('Participant', backref='tokens', lazy='select')

    def __repr__(self):
        return f'<CheckinToken {self.token_hash[:8]}... for participant {self.participant_id}>'


class AuditEntry(db.Model):
    """Append-only audit trail for important actions."""
    __tablename__ = 'audit_entries'

    id = db.Column(db.Integer, primary_key=True)
    actor_user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    action = db.Column(db.String(50), nullable=False)  # e.g., 'checkin_accepted', 'checkin_rejected', 'code_revoked'
    target_type = db.Column(db.String(30), nullable=False)  # e.g., 'checkin', 'token', 'session'
    target_id = db.Column(db.Integer, nullable=True)
    result = db.Column(db.String(20), nullable=False)  # 'accepted', 'rejected', 'failed'
    old_state = db.Column(db.Text, nullable=True)
    new_state = db.Column(db.Text, nullable=True)
    reason = db.Column(db.String(200), nullable=True)  # safe, non-sensitive explanation
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)

    def __repr__(self):
        return f'<AuditEntry {self.id} action={self.action} result={self.result}>'