"""EventSync — Check-in Service Layer.

Contains all check-in business logic moved out of the checker route.
Provides a transactional, concurrent-safe check-in operation.
Authorized callers must supply an authenticated checker user object.
"""

from datetime import datetime, timezone

from app import db
from app.models import Checkin, CheckinToken, Participant, Session, AuditEntry
from sqlalchemy.exc import IntegrityError
from sqlalchemy import text
from werkzeug.security import check_password_hash


def _is_expired(expires_at):
    """Check if a datetime is expired, handling naive and aware datetimes."""
    if expires_at is None:
        return False
    now = datetime.now(timezone.utc)
    if expires_at.tzinfo is not None:
        return expires_at < now
    else:
        return expires_at < now.replace(tzinfo=None)


def validate_token(code: str, participant: Participant) -> dict:
    """Validate a check-in token/code against a participant.

    Uses hash comparison: the submitted code is hashed and compared
    to the stored token_hash in the database.

    Returns a dict with:
    - 'status': 'accepted' or 'rejected'
    - 'reason': human-readable error message if rejected, None if accepted
    """
    if participant is None:
        return {"status": "rejected", "reason": "Unknown participant"}

    tokens = CheckinToken.query.filter_by(participant_id=participant.id).all()
    if not tokens:
        return {'status': 'rejected', 'reason': 'No check-in token found for participant'}

    hash_matched = False
    for token in tokens:
        if check_password_hash(token.token_hash, code):
            hash_matched = True
            if token.revoked_at is not None:
                return {'status': 'rejected', 'reason': 'Check-in code has been revoked'}
            if _is_expired(token.expires_at):
                return {'status': 'rejected', 'reason': 'Check-in code has expired'}
            return {'status': 'accepted', 'reason': None}

    if hash_matched:
        return {'status': 'rejected', 'reason': 'Check-in code state invalid'}
    return {'status': 'rejected', 'reason': 'Invalid check-in token'}


def validate_session(session_id: int) -> dict:
    """Validate that a session is eligible for check-in."""
    from app.models import Session as SessionModel

    session = SessionModel.query.get(session_id)
    if not session:
        return {'status': 'rejected', 'reason': 'Invalid session ID'}

    if session.status != 'open':
        return {'status': 'rejected', 'reason': 'Session is not open for check-in'}

    if _is_expired(session.ends_at):
        return {'status': 'rejected', 'reason': 'Session check-in window has closed'}

    return {'status': 'accepted', 'reason': None}


def check_capacity(session: Session) -> dict:
    """Best-effort check if session has capacity for another check-in.

    This provides early UI feedback but is NOT a concurrency guarantee.
    The database constraint and IntegrityError handling in
    perform_checkin provide the actual concurrency safety.
    """
    current_checkins = Checkin.query.filter_by(
        session_id=session.id, status='accepted'
    ).count()
    accepted = current_checkins < session.capacity

    if not accepted:
        return {'accepted': False, 'current_count': current_checkins,
                'max_capacity': session.capacity,
                'reason': 'Session at maximum capacity'}

    return {'accepted': True, 'current_count': current_checkins,
            'max_capacity': session.capacity, 'reason': None}


def find_existing_checkin(session_id: int, participant_id: int) -> dict:
    """Check if participant already has a check-in for this session."""
    existing = Checkin.query.filter_by(
        session_id=session_id, participant_id=participant_id
    ).first()

    if existing:
        return {'existing': existing, 'status': 'rejected',
                'reason': 'Participant already checked into this session'}

    return {'existing': None, 'status': 'accepted', 'reason': None}


def perform_checkin(
    session_id: int,
    participant: Participant,
    checker: object,
    code: str,
) -> dict:
    """Perform a complete check-in operation atomically.

    This is the core service function that handles:
    - Token validation (hash comparison of participant code)
    - Session eligibility (status, check-in window)
    - Duplicate check-in prevention (database unique constraint on
      (session_id, participant_id))
    - Capacity enforcement (database-level count check within
      transaction; best-effort pre-flight)
    - Check-in record creation
    - Audit logging
    - Transaction atomicity with IntegrityError handling

    The function uses a single database transaction. On IntegrityError
    (duplicate check-in from concurrent submissions of the same
    participant+session), it rolls back and returns a rejected result
    without raising an exception.

    For capacity enforcement: after all validations pass, the function
    checks the current accepted check-in count against capacity within
    a transaction. If two concurrent submissions both find count < capacity,
    the second to commit will see the first's checkin and reject.

    Returns a dict with:
    - 'success': bool
    - 'checkin': the created Checkin row (if successful)
    - 'audit_result': 'accepted', 'rejected', or 'failed'
    - 'reason': human-readable explanation
    """
    from app.models import Session as SessionModel

    session = SessionModel.query.get(session_id)
    if not session:
        return {
            'success': False,
            'checkin': None,
            'audit_result': 'failed',
            'reason': 'Invalid session ID',
        }

    # --- Pre-flight best-effort capacity check (informational only) ---
    # This provides early UI feedback but is NOT a concurrency guarantee.
    # See the transactional capacity check below.
    _ = check_capacity(session)

    # --- Rejection paths that do NOT modify checkin records ---
    # Step 1: Validate token (hash comparison of participant code)
    token_result = validate_token(code, participant)
    if token_result['status'] != 'accepted':
        audit = AuditEntry(
            actor_user_id=checker.id if checker else None,
            action='checkin_rejected',
            target_type='checkin',
            target_id=None,
            result='rejected',
            old_state=None,
            new_state=None,
            reason=token_result['reason'],
        )
        db.session.add(audit)
        db.session.commit()
        return {
            'success': False,
            'checkin': None,
            'audit_result': 'rejected',
            'reason': token_result['reason'],
        }

    # Step 2: Validate session eligibility
    session_result = validate_session(session_id)
    if session_result['status'] != 'accepted':
        audit = AuditEntry(
            actor_user_id=checker.id if checker else None,
            action='checkin_rejected',
            target_type='checkin',
            target_id=None,
            result='rejected',
            old_state=None,
            new_state=None,
            reason=session_result['reason'],
        )
        db.session.add(audit)
        db.session.commit()
        return {
            'success': False,
            'checkin': None,
            'audit_result': 'rejected',
            'reason': session_result['reason'],
        }

    # Step 3: Check for existing check-in (duplicate protection)
    existing_result = find_existing_checkin(session.id, participant.id)
    if existing_result['status'] != 'accepted':
        audit = AuditEntry(
            actor_user_id=checker.id if checker else None,
            action='checkin_rejected',
            target_type='checkin',
            target_id=None,
            result='rejected',
            old_state=None,
            new_state=None,
            reason=existing_result['reason'],
        )
        db.session.add(audit)
        db.session.commit()
        return {
            'success': False,
            'checkin': None,
            'audit_result': 'rejected',
            'reason': existing_result['reason'],
        }

    # --- Acceptance path: capacity check + check-in insert in one transaction ---
    # Step 4: Acquire SQLite write lock immediately with BEGIN IMMEDIATE.
    # This prevents two concurrent transactions from both observing count < capacity
    # when the session is actually at capacity. The transaction serializer ensures
    # only one can proceed; the other will re-read the count after lock acquisition
    # and find count >= capacity.
    try:
        # Begin an immediate transaction to acquire write lock early.
        # This is the SQLite-recommended pattern for serializable concurrent access.
        # Execution is wrapped in text() since db.session.execute expects a
        # Statement or text literal for DDL/DCL statements.
        db.session.execute(text("BEGIN IMMEDIATE"))

        # Re-check capacity inside the transaction. After acquiring the lock,
        # any previous committed check-ins are visible, so the count is accurate.
        current_checkins = Checkin.query.filter_by(
            session_id=session.id, status='accepted'
        ).count()
        if current_checkins >= session.capacity:
            # Session is at capacity from the perspective of this lock holder.
            # Record audit entry for rejected check-in due to capacity.
            # Commit the audit entry so it persists; no need to rollback since
            # commit finalizes the transaction. The checkin record creation
            # will be rolled back by the outer transaction boundary.
            audit = AuditEntry(
                actor_user_id=checker.id if checker else None,
                action='checkin_rejected',
                target_type='checkin',
                target_id=None,
                result='rejected',
                old_state=None,
                new_state=None,
                reason='Session at maximum capacity',
            )
            db.session.add(audit)
            db.session.commit()
            return {
                'success': False,
                'checkin': None,
                'audit_result': 'rejected',
                'reason': 'Session at maximum capacity',
            }

        # Create the check-in record
        checkin = Checkin(
            session_id=session_id,
            participant_id=participant.id,
            checked_in_by=checker.id if checker else None,
            status='accepted',
        )
        db.session.add(checkin)

        # Flush to assign the checkin.id before creating audit entry
        db.session.flush()

        # Record audit entry for accepted check-in
        audit = AuditEntry(
            actor_user_id=checker.id if checker else None,
            action='checkin_accepted',
            target_type='checkin',
            target_id=checkin.id,
            result='accepted',
            old_state=None,
            new_state=f'participant {participant.display_name} checked into {session.title}',
            reason='Valid check-in',
        )
        db.session.add(audit)

        # Commit both records together. The unique constraint on
        # (session_id, participant_id) protects against duplicate check-ins
        # by the same participant that might have been inserted by a
        # different transaction context.
        db.session.commit()

        return {
            'success': True,
            'checkin': checkin,
            'audit_result': 'accepted',
            'reason': 'Valid check-in',
        }

    except IntegrityError:
        # Duplicate check-in: another transaction inserted the same
        # (session_id, participant_id) before this one. Roll back and
        # reject cleanly without exposing raw database errors.
        db.session.rollback()
        return {
            'success': False,
            'checkin': None,
            'audit_result': 'rejected',
            'reason': 'Participant already checked into this session',
        }

    except Exception:
        # Unexpected database error: roll back and return generic failure.
        # Do not classify as duplicate.
        db.session.rollback()
        return {
            'success': False,
            'checkin': None,
            'audit_result': 'failed',
            'reason': 'Database error during check-in',
        }