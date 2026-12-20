"""
EventSync — Participant Blueprint.

Handles participant dashboard: view own code, check-in status, token validity
and available sessions. Only the authenticated participant's own records are
ever loaded.
"""

from datetime import datetime, timezone

from flask import Blueprint, flash, redirect, render_template, url_for
from flask_login import current_user, login_required

from app import db
from app.models import Checkin, CheckinToken, Event, Participant, Session


participant = Blueprint('participant', __name__)


def _token_state(token):
    """Describe the state of the participant's most recent token."""
    if token is None:
        return 'none'
    if token.revoked_at is not None:
        return 'revoked'
    expires = token.expires_at
    now = datetime.now(timezone.utc)
    if expires is not None:
        if expires.tzinfo is None:
            expires = expires.replace(tzinfo=timezone.utc)
        if expires < now:
            return 'expired'
    return 'valid'


def _latest_token(participant_obj):
    if participant_obj is None:
        return None
    return CheckinToken.query.filter_by(participant_id=participant_obj.id).order_by(
        CheckinToken.created_at.desc()
    ).first()


@participant.route('/dashboard')
@participant.route('/')
@login_required
def dashboard():
    """Participant dashboard: own digital pass, sessions and attendance."""
    # Enforce participant role
    if current_user.role != 'participant':
        flash('Access denied. Participant role required.', 'danger')
        return redirect(url_for('auth.denied'))

    # Find participant by current user id (one-to-one linkage)
    participant_obj = Participant.query.filter_by(user_id=current_user.id).first()

    checked_in = False
    session_title = None
    if participant_obj:
        # Check if this participant has an accepted check-in
        checkin = Checkin.query.filter_by(participant_id=participant_obj.id, status='accepted').first()
        if checkin:
            checked_in = True
            session_title = checkin.session_obj.title if checkin.session_obj else None

    events = Event.query.filter_by(status='published').order_by(Event.starts_at.asc()).all()
    event_ids = [e.id for e in events]
    event_map = {e.id: e for e in events}

    token = _latest_token(participant_obj)
    token_state = _token_state(token)

    own_session_ids = set()
    checkin_history = []
    if participant_obj:
        own_checkins = Checkin.query.filter_by(
            participant_id=participant_obj.id, status='accepted'
        ).order_by(Checkin.checked_in_at.desc()).all()
        for c in own_checkins:
            own_session_ids.add(c.session_id)
            sess = c.session_obj
            ev = event_map.get(sess.event_id) if sess else None
            checkin_history.append({
                'checkin': c,
                'session': sess,
                'event': ev,
                'session_title': sess.title if sess else 'Session',
                'event_name': ev.name if ev else 'Event',
            })

    # Sessions belonging to published events only.
    sessions = []
    if event_ids:
        rows = Session.query.filter(
            Session.event_id.in_(event_ids),
            Session.status.in_(('open', 'scheduled')),
        ).order_by(Session.starts_at.asc()).all()
        for s in rows:
            sessions.append({
                'session': s,
                'event': event_map.get(s.event_id),
                'attended': s.id in own_session_ids,
            })

    # The featured pass event: the event of the next available session, else first event.
    featured_event = None
    if sessions and sessions[0]['event']:
        featured_event = sessions[0]['event']
    elif events:
        featured_event = events[0]

    return render_template(
        'participant/dashboard.html',
        participant=participant_obj,
        checked_in=checked_in,
        session_title=session_title,
        events=events,
        sessions=sessions,
        checkin_history=checkin_history,
        token=token,
        token_state=token_state,
        featured_event=featured_event,
        current_user=current_user,
    )


@participant.route('/code')
@login_required
def code_page():
    """Show participant's code - enforces participant ownership."""
    # Enforce participant role
    if current_user.role != 'participant':
        flash('Access denied. Participant role required.', 'danger')
        return redirect(url_for('auth.denied'))

    participant_obj = Participant.query.filter_by(user_id=current_user.id).first()

    if not participant_obj:
        flash('No participant code found.', 'danger')
        return redirect(url_for('participant.dashboard'))

    token = _latest_token(participant_obj)
    token_state = _token_state(token)
    return render_template(
        'participant/code.html',
        participant=participant_obj,
        token=token,
        token_state=token_state,
        current_user=current_user,
    )
