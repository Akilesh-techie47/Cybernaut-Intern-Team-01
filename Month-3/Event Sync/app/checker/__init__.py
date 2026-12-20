"""
EventSync — Checker Blueprint.

Handles the checker operations terminal: open session overview, session
verification terminal and participant check-in. Access restricted to checker.
"""

from functools import wraps

from flask import (Blueprint, flash, redirect, render_template, request, session as flask_session,
                   url_for)
from flask_login import current_user, login_required

from app import db
from app.models import AuditEntry, Checkin, Event, Participant, Session
from app.checker.forms import CheckinForm

from app.services.checkin_service import (
    perform_checkin,
    validate_session,
)


def checker_required(f):
    """Decorator to restrict routes to checker role only."""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not current_user.is_authenticated or current_user.role != 'checker':
            flash('Access denied. Checker role required.', 'danger')
            return redirect(url_for('auth.denied'))
        return f(*args, **kwargs)
    return decorated_function


checker = Blueprint('checker', __name__)


# Server-side feedback classification. The banner shown after a redirect is
# stored in the signed Flask session so it cannot be forged via the URL.
FEEDBACK = {
    'accepted': {
        'variant': 'success', 'icon': 'check-circle', 'title': 'Check-in accepted',
        'message': 'The participant is checked in and counted in this session.',
    },
    'duplicate': {
        'variant': 'warning', 'icon': 'shield-alert', 'title': 'Duplicate check-in blocked',
        'message': 'This participant already has an accepted check-in for this session. The attendance count did not change.',
    },
    'capacity': {
        'variant': 'error', 'icon': 'users', 'title': 'Session at maximum capacity',
        'message': 'All seats in this session are filled. No check-in record was created.',
    },
    'invalid_code': {
        'variant': 'error', 'icon': 'x-circle', 'title': 'Invalid participant code',
        'message': 'The code does not match a valid check-in token. No check-in record was created.',
    },
    'unknown_code': {
        'variant': 'error', 'icon': 'help-circle', 'title': 'Unknown participant code',
        'message': 'No participant matches this code. Check the code and try again.',
    },
    'expired': {
        'variant': 'warning', 'icon': 'clock', 'title': 'Code expired',
        'message': 'This check-in code has passed its expiry time. Ask the organizer to issue a fresh code.',
    },
    'revoked': {
        'variant': 'warning', 'icon': 'shield-off', 'title': 'Code revoked',
        'message': 'This check-in code was revoked and can no longer be used.',
    },
    'closed': {
        'variant': 'error', 'icon': 'lock', 'title': 'Session not accepting check-ins',
        'message': 'This session is closed, cancelled or outside its check-in window.',
    },
    'error': {
        'variant': 'error', 'icon': 'alert-triangle', 'title': 'Check-in could not be completed',
        'message': 'A database error interrupted the check-in. Nothing was recorded — please retry.',
    },
    'rejected': {
        'variant': 'error', 'icon': 'alert-circle', 'title': 'Check-in rejected',
        'message': 'The server rejected this check-in. No attendance count changed.',
    },
}


def _classify_result(success, reason):
    """Map a service-layer result to a distinct feedback state."""
    if success:
        return 'accepted'
    text = (reason or '').lower()
    if 'already checked' in text or 'duplicate' in text:
        return 'duplicate'
    if 'maximum capacity' in text or 'capacity' in text:
        return 'capacity'
    if 'window has closed' in text or 'not open' in text or 'invalid session' in text:
        return 'closed'
    if 'code has expired' in text or 'expired' in text:
        return 'expired'
    if 'revoked' in text:
        return 'revoked'
    if 'unknown participant' in text:
        return 'unknown_code'
    if 'token' in text or 'invalid check-in' in text:
        return 'invalid_code'
    if 'database error' in text:
        return 'error'
    return 'rejected'


def _session_card(session):
    """Presentation data derived from persisted check-in rows."""
    checked_in = Checkin.query.filter_by(session_id=session.id, status='accepted').count()
    capacity = session.capacity or 0
    return {
        'session': session,
        'event': session.event,
        'checked_in': checked_in,
        'remaining': max(0, capacity - checked_in),
        'capacity': capacity,
        'pct': min(100, int(round((checked_in / capacity) * 100))) if capacity else 0,
        'full': checked_in >= capacity,
    }


def _enrich_checkin(checkin):
    """Safe display fields for recent check-ins (authorized checker only)."""
    participant = checkin.participant_obj
    actor = checkin.checked_in_by_user
    return {
        'id': checkin.id,
        'display_name': participant.display_name if participant else 'Unknown participant',
        'checked_in_at': checkin.checked_in_at,
        'actor': actor.username if actor else 'System',
    }


@checker.route('/dashboard')
@checker.route('/')
@login_required
@checker_required
def dashboard():
    """Checker operations overview: open sessions and live activity."""
    sessions = Session.query.filter_by(status='open').order_by(Session.starts_at.asc()).all()
    cards = [_session_card(s) for s in sessions]

    total_capacity = sum(c['capacity'] for c in cards)
    total_checked_in = sum(c['checked_in'] for c in cards)
    stats = {
        'open_sessions': len(cards),
        'capacity': total_capacity,
        'checked_in': total_checked_in,
        'remaining': max(0, total_capacity - total_checked_in),
        'fill': min(100, int(round((total_checked_in / total_capacity) * 100))) if total_capacity else 0,
    }

    session_ids = [s.id for s in sessions]
    recent_feed = []
    if session_ids:
        recent = Checkin.query.filter(
            Checkin.session_id.in_(session_ids), Checkin.status == 'accepted'
        ).order_by(Checkin.checked_in_at.desc()).limit(8).all()
        recent_feed = [_enrich_checkin(c) for c in recent]

    return render_template(
        'checker/dashboard.html',
        sessions=sessions,
        cards=cards,
        stats=stats,
        recent_feed=recent_feed,
        current_user=current_user,
    )


@checker.route('/session/<int:session_id>')
@login_required
@checker_required
def session_detail(session_id):
    """Session verification terminal for check-in."""
    session = Session.query.get_or_404(session_id)
    validation = validate_session(session_id)
    can_checkin = validation['status'] == 'accepted'
    card = _session_card(session)
    event = Event.query.get(session.event_id)

    recent = Checkin.query.filter_by(
        session_id=session.id, status='accepted'
    ).order_by(Checkin.checked_in_at.desc()).limit(8).all()
    recent_checkins = [_enrich_checkin(c) for c in recent]

    open_sessions = Session.query.filter_by(status='open').order_by(Session.starts_at.asc()).limit(6).all()

    # One-time server-generated feedback stored in the signed session cookie.
    feedback = None
    stored = flask_session.pop('checkin_feedback', None)
    if stored and stored.get('session_id') == session.id:
        code = stored.get('code') or 'rejected'
        info = FEEDBACK.get(code, FEEDBACK['rejected'])
        feedback = {
            'code': code,
            'variant': info['variant'],
            'icon': info['icon'],
            'title': info['title'],
            'message': info['message'],
            'reason': stored.get('reason') or '',
        }

    return render_template(
        'checker/session_detail.html',
        session=session,
        event=event,
        card=card,
        can_checkin=can_checkin,
        closed_reason=validation.get('reason'),
        recent_checkins=recent_checkins,
        open_sessions=open_sessions,
        feedback=feedback,
        current_user=current_user,
    )


@checker.route('/checkin', methods=['POST'])
@login_required
@checker_required
def checkin():
    """Process a participant check-in.

    Delegates all business logic to the check-in service layer.
    The service handles token validation, session eligibility,
    duplicate prevention, capacity enforcement, and audit logging.
    """
    form = CheckinForm()
    if not form.validate_on_submit():
        flash('Invalid form submission.', 'danger')
        return redirect(url_for('checker.dashboard'))

    code = form.code.data.strip()
    session_id = form.session_id.data

    # Look up participant by code before delegating to service.
    participant = Participant.query.filter_by(participant_code=code).first()
    if not participant:
        flash('Unknown participant code.', 'danger')
        flask_session['checkin_feedback'] = {
            'session_id': session_id,
            'code': 'unknown_code',
            'reason': 'Unknown participant code',
        }
        if Session.query.get(session_id):
            return redirect(url_for('checker.session_detail', session_id=session_id))
        return redirect(url_for('checker.dashboard'))

    result = perform_checkin(session_id, participant, current_user, code)
    feedback_code = _classify_result(result['success'], result.get('reason'))
    flask_session['checkin_feedback'] = {
        'session_id': session_id,
        'code': feedback_code,
        'reason': result.get('reason') or '',
    }

    if result['success']:
        flash('Check-in accepted!', 'success')
        return redirect(url_for('checker.session_detail', session_id=session_id))

    flash(f'Check-in rejected: {result["reason"]}', 'danger')
    if Session.query.get(session_id):
        return redirect(url_for('checker.session_detail', session_id=session_id))
    return redirect(url_for('checker.dashboard'))
