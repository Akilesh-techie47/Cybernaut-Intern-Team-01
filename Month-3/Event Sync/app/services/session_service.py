"""EventSync — Session life-cycle service.

Centralises the organizer-controlled session status transitions. The route
layer only authenticates/authorises the request and renders feedback; every
transition rule, ownership check and audit entry lives here.

Allowed transitions:
    scheduled -> open | cancelled
    open      -> closed | cancelled
    closed    -> open | cancelled
    cancelled -> (terminal)

Historical check-in rows are never modified or deleted by a transition.
"""

from datetime import datetime, timezone

from sqlalchemy import text

from app import db
from app.models import AuditEntry, Event, Session


SESSION_STATUSES = ('scheduled', 'open', 'closed', 'cancelled')

ALLOWED_SESSION_TRANSITIONS = {
    'scheduled': ('open', 'cancelled'),
    'open': ('closed', 'cancelled'),
    'closed': ('open', 'cancelled'),
    'cancelled': (),
}


def allowed_next_statuses(status):
    """Return the target statuses reachable from the current status."""
    return ALLOWED_SESSION_TRANSITIONS.get(status, ())


def _utc_naive(value):
    if value is None:
        return None
    if value.tzinfo is not None:
        return value.astimezone(timezone.utc).replace(tzinfo=None)
    return value


def _result(success, old_status, new_status, reason=None, **extra):
    payload = {
        'success': success,
        'old_status': old_status,
        'new_status': new_status,
        'reason': reason,
        'unauthorized': False,
        'not_found': False,
    }
    payload.update(extra)
    return payload


def _record_rejection(session_id, actor_id, old_status, requested_status, reason):
    """Store a safe rejected-transition audit entry and commit."""
    audit = AuditEntry(
        actor_user_id=actor_id,
        action='session_status_rejected',
        target_type='session',
        target_id=session_id,
        result='rejected',
        old_state=old_status,
        new_state=requested_status,
        reason=reason[:200],
    )
    db.session.add(audit)
    db.session.commit()
    return _result(False, old_status, requested_status, reason)


def transition_session(session_id, target_status, actor):
    """Validate and apply a session status transition for an organizer.

    The transition is evaluated inside a ``BEGIN IMMEDIATE`` transaction so
    concurrent organizer requests see the latest committed status before a
    transition is accepted or rejected.
    """
    if actor is None or getattr(actor, 'role', None) != 'organizer':
        return _result(False, None, None, 'Organizer role required', unauthorized=True)

    raw_target = (target_status or '').strip().lower()
    requested = raw_target[:20] if raw_target else None

    try:
        db.session.execute(text('BEGIN IMMEDIATE'))

        session = db.session.get(Session, session_id)
        if session is None:
            db.session.rollback()
            return _result(False, None, requested, 'Session not found', not_found=True)

        old_status = session.status
        event = db.session.get(Event, session.event_id)

        # Ownership: an organizer may change status only for their own event.
        if event is None or event.created_by != actor.id:
            reason = 'Access denied: only the organizer who owns this event can change session status'
            result = _record_rejection(session.id, actor.id, old_status, requested, reason)
            result['unauthorized'] = True
            return result

        if raw_target not in SESSION_STATUSES:
            return _record_rejection(
                session.id, actor.id, old_status, requested,
                'Invalid target session status',
            )

        if raw_target == old_status:
            return _record_rejection(
                session.id, actor.id, old_status, raw_target,
                f'Session is already {old_status}',
            )

        if raw_target not in ALLOWED_SESSION_TRANSITIONS.get(old_status, ()):
            return _record_rejection(
                session.id, actor.id, old_status, raw_target,
                f'Transition from {old_status} to {raw_target} is not allowed',
            )

        if raw_target == 'open':
            if event is not None and event.status == 'cancelled':
                return _record_rejection(
                    session.id, actor.id, old_status, raw_target,
                    'Cannot open a session for a cancelled event',
                )
            ends_at = _utc_naive(session.ends_at)
            if ends_at is not None and ends_at <= datetime.now(timezone.utc).replace(tzinfo=None):
                return _record_rejection(
                    session.id, actor.id, old_status, raw_target,
                    'Cannot open a session that has already ended',
                )

        session.status = raw_target
        audit = AuditEntry(
            actor_user_id=actor.id,
            action='session_status_changed',
            target_type='session',
            target_id=session.id,
            result='accepted',
            old_state=old_status,
            new_state=raw_target,
            reason=f'Organizer changed session status from {old_status} to {raw_target}',
        )
        db.session.add(audit)
        db.session.commit()
        return _result(True, old_status, raw_target)

    except Exception:
        db.session.rollback()
        return _result(False, None, requested, 'Database error while changing session status')
