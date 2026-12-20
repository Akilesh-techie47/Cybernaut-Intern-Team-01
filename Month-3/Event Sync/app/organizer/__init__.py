"""
EventSync — Organizer Blueprint.

Handles organizer dashboard, event/session management, participant directory
and the audit log. Access restricted to organizer role.
"""

from datetime import datetime, timedelta, timezone
from functools import wraps

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy import or_

from app import db
from app.models import AuditEntry, Checkin, CheckinToken, Event, Participant, Session, User
from app.services.session_service import allowed_next_statuses, transition_session


def organizer_required(f):
    """Decorator to restrict routes to organizer role only."""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not current_user.is_authenticated or current_user.role != 'organizer':
            flash('Access denied. Organizer role required.', 'danger')
            return redirect(url_for('auth.denied'))
        return f(*args, **kwargs)
    return decorated_function


organizer = Blueprint('organizer', __name__)


# ---------------------------------------------------------------------------
# Read-only view-model helpers (never mutate data)
# ---------------------------------------------------------------------------

def _utc_naive(value):
    """Return a naive UTC datetime for safe comparison with SQLite rows."""
    if value is None:
        return None
    if value.tzinfo is not None:
        return value.astimezone(timezone.utc).replace(tzinfo=None)
    return value


def _token_state(token):
    """Describe the state of a participant's most recent check-in token."""
    if token is None:
        return 'none'
    if token.revoked_at is not None:
        return 'revoked'
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    expires = _utc_naive(token.expires_at)
    if expires is not None and expires < now:
        return 'expired'
    return 'valid'


def _session_card(session):
    """Build a presentation dict for a session using persisted check-ins."""
    checked_in = Checkin.query.filter_by(
        session_id=session.id, status='accepted'
    ).count()
    capacity = session.capacity or 0
    remaining = max(0, capacity - checked_in)
    pct = int(round((checked_in / capacity) * 100)) if capacity else 0
    return {
        'session': session,
        'checked_in': checked_in,
        'remaining': remaining,
        'capacity': capacity,
        'pct': min(100, pct),
        'over_capacity': checked_in >= capacity,
        'next_statuses': allowed_next_statuses(session.status),
        'event_name': session.event.name if session.event else '',
        'event_status': session.event.status if session.event else '',
    }


def _event_card(event):
    """Build a presentation dict for an event using persisted rows."""
    sessions = Session.query.filter_by(event_id=event.id).all()
    capacity = sum(s.capacity or 0 for s in sessions)
    checked_in = Checkin.query.filter(
        Checkin.session_id.in_([s.id for s in sessions] or [0]),
        Checkin.status == 'accepted',
    ).count()
    return {
        'event': event,
        'session_count': len(sessions),
        'open_count': sum(1 for s in sessions if s.status == 'open'),
        'capacity': capacity,
        'checked_in': checked_in,
        'pct': min(100, int(round((checked_in / capacity) * 100))) if capacity else 0,
    }


def _parse_local_datetime(value):
    """Parse an HTML datetime-local value into a naive UTC-naive datetime."""
    if not value:
        return None
    parsed = datetime.fromisoformat(value)
    return _utc_naive(parsed)


# ---------------------------------------------------------------------------
# Dashboard
# ---------------------------------------------------------------------------

@organizer.route('/dashboard')
@organizer.route('/')
@login_required
@organizer_required
def dashboard():
    """Organizer command center with database-derived statistics."""
    events = Event.query.order_by(Event.created_at.desc()).all()
    sessions = Session.query.order_by(Session.starts_at.asc()).all()

    session_cards = [_session_card(s) for s in sessions]
    active_cards = [c for c in session_cards if c['session'].status in ('open', 'scheduled')]
    status_order = {'open': 0, 'scheduled': 1, 'closed': 2, 'cancelled': 3}
    active_cards.sort(key=lambda c: (status_order.get(c['session'].status, 9), c['session'].starts_at))

    accepted_checkins = Checkin.query.filter_by(status='accepted').count()
    participant_count = Participant.query.count()
    open_cards = [c for c in session_cards if c['session'].status == 'open']
    open_capacity = sum(c['capacity'] for c in open_cards)
    open_checked_in = sum(c['checked_in'] for c in open_cards)

    stats = {
        'events': len(events),
        'published_events': sum(1 for e in events if e.status == 'published'),
        'sessions': len(sessions),
        'open_sessions': len(open_cards),
        'participants': participant_count,
        'checkins': accepted_checkins,
        'open_capacity': open_capacity,
        'open_checked_in': open_checked_in,
        'open_fill': min(100, int(round((open_checked_in / open_capacity) * 100))) if open_capacity else 0,
    }

    # Accepted check-ins over the last 7 UTC days (real persisted rows only).
    today = datetime.now(timezone.utc).replace(tzinfo=None, hour=0, minute=0, second=0, microsecond=0)
    start_day = today - timedelta(days=6)
    recent_checkins = Checkin.query.filter(
        Checkin.status == 'accepted',
        Checkin.checked_in_at >= start_day,
    ).all()
    buckets = {start_day + timedelta(days=i): 0 for i in range(7)}
    for checkin in recent_checkins:
        day = _utc_naive(checkin.checked_in_at)
        if day is not None:
            key = day.replace(hour=0, minute=0, second=0, microsecond=0)
            if key in buckets:
                buckets[key] += 1
    max_count = max(buckets.values()) if buckets else 0
    checkins_by_day = []
    for day in sorted(buckets):
        count = buckets[day]
        checkins_by_day.append({
            'label': day.strftime('%a'),
            'date': day.strftime('%b %d'),
            'count': count,
            'height': int(round((count / max_count) * 100)) if max_count else 0,
        })
    week_total = sum(buckets.values())

    # Recent audit activity (safe fields only).
    users = {u.id: u.username for u in User.query.all()}
    recent_activity = []
    for entry in AuditEntry.query.order_by(AuditEntry.created_at.desc()).limit(7).all():
        recent_activity.append({
            'entry': entry,
            'actor': users.get(entry.actor_user_id, 'System'),
        })

    return render_template(
        'organizer/dashboard.html',
        events=events,
        stats=stats,
        active_cards=active_cards[:6],
        checkins_by_day=checkins_by_day,
        week_total=week_total,
        recent_activity=recent_activity,
        current_user=current_user,
    )


# ---------------------------------------------------------------------------
# Events
# ---------------------------------------------------------------------------

@organizer.route('/events')
@login_required
@organizer_required
def events():
    """List all events with server-side search and status filter."""
    q = (request.args.get('q') or '').strip()
    status = (request.args.get('status') or '').strip()
    query = Event.query
    if q:
        like = f'%{q}%'
        query = query.filter(or_(
            Event.name.ilike(like),
            Event.venue.ilike(like),
            Event.description.ilike(like),
        ))
    if status in ('draft', 'published', 'completed', 'cancelled'):
        query = query.filter_by(status=status)
    events_list = query.order_by(Event.created_at.desc()).all()
    event_cards = [_event_card(e) for e in events_list]
    return render_template(
        'organizer/events.html',
        events=events_list,
        event_cards=event_cards,
        q=q,
        status=status,
        current_user=current_user,
    )


@organizer.route('/events/new', methods=['GET', 'POST'])
@login_required
@organizer_required
def new_event():
    """Create a new event with server-side validation."""
    if request.method == 'POST':
        name = (request.form.get('name') or '').strip()
        description = (request.form.get('description') or '').strip()
        venue = (request.form.get('venue') or '').strip()
        starts_at = request.form.get('starts_at')
        ends_at = request.form.get('ends_at')

        errors = []
        start_dt = None
        end_dt = None
        if not name:
            errors.append('Event name is required.')
        if not starts_at or not ends_at:
            errors.append('Start and end time are required.')
        else:
            try:
                start_dt = _parse_local_datetime(starts_at)
                end_dt = _parse_local_datetime(ends_at)
                if end_dt <= start_dt:
                    errors.append('End time must be after start time.')
            except (ValueError, TypeError):
                errors.append('Invalid date/time format.')

        if errors:
            for message in errors:
                flash(message, 'danger')
            return render_template(
                'organizer/new_event.html',
                form_data=request.form,
                current_user=current_user,
            )

        event = Event(
            name=name,
            description=description,
            venue=venue,
            starts_at=start_dt,
            ends_at=end_dt,
            status='published',
            created_by=current_user.id,
        )
        db.session.add(event)
        db.session.commit()
        flash('Event created successfully!', 'success')
        return redirect(url_for('organizer.events'))

    return render_template('organizer/new_event.html', form_data=None, current_user=current_user)


@organizer.route('/events/<int:event_id>')
@login_required
@organizer_required
def event_detail(event_id):
    """Event detail page with session breakdown."""
    event = Event.query.get_or_404(event_id)
    sessions = Session.query.filter_by(event_id=event.id).order_by(Session.starts_at.asc()).all()
    session_cards = [_session_card(s) for s in sessions]
    totals = {
        'sessions': len(sessions),
        'capacity': sum(c['capacity'] for c in session_cards),
        'checked_in': sum(c['checked_in'] for c in session_cards),
        'open': sum(1 for c in session_cards if c['session'].status == 'open'),
    }
    return render_template(
        'organizer/event_detail.html',
        event=event,
        sessions=sessions,
        session_cards=session_cards,
        totals=totals,
        current_user=current_user,
    )


@organizer.route('/events/<int:event_id>/edit', methods=['GET', 'POST'])
@login_required
@organizer_required
def edit_event(event_id):
    """Edit an existing event."""
    event = Event.query.get_or_404(event_id)

    if request.method == 'POST':
        name = (request.form.get('name') or '').strip()
        description = request.form.get('description')
        venue = request.form.get('venue')
        starts_at = request.form.get('starts_at')
        ends_at = request.form.get('ends_at')

        # Validate required fields
        if not name:
            flash('Event name is required.', 'danger')
            return render_template('organizer/edit_event.html', event=event, current_user=current_user)

        if not starts_at or not ends_at:
            flash('Start and end time are required.', 'danger')
            return render_template('organizer/edit_event.html', event=event, current_user=current_user)

        # Validate date logic: ends_at must be after starts_at
        try:
            start_dt = _parse_local_datetime(starts_at)
            end_dt = _parse_local_datetime(ends_at)
            if end_dt <= start_dt:
                flash('End time must be after start time.', 'danger')
                return render_template('organizer/edit_event.html', event=event, current_user=current_user)
        except (ValueError, TypeError):
            flash('Invalid date/time format.', 'danger')
            return render_template('organizer/edit_event.html', event=event, current_user=current_user)

        # Update event fields
        event.name = name
        event.description = description
        event.venue = venue
        event.starts_at = start_dt
        event.ends_at = end_dt

        db.session.commit()
        flash('Event updated successfully!', 'success')
        return redirect(url_for('organizer.event_detail', event_id=event.id))

    return render_template('organizer/edit_event.html', event=event, current_user=current_user)


@organizer.route('/events/<int:event_id>/toggle', methods=['POST'])
@login_required
@organizer_required
def toggle_event_status(event_id):
    """Publish or cancel an event."""
    event = Event.query.get_or_404(event_id)

    if event.status == 'published':
        event.status = 'cancelled'
        flash('Event cancelled.', 'info')
    else:
        event.status = 'published'
        flash('Event published.', 'info')

    db.session.commit()
    return redirect(url_for('organizer.event_detail', event_id=event.id))


# ---------------------------------------------------------------------------
# Sessions
# ---------------------------------------------------------------------------

@organizer.route('/events/<int:event_id>/sessions/new', methods=['GET', 'POST'])
@login_required
@organizer_required
def new_session(event_id):
    """Create a new session under an event."""
    event = Event.query.get_or_404(event_id)

    if request.method == 'POST':
        title = (request.form.get('title') or '').strip()
        description = (request.form.get('description') or '').strip()
        capacity = request.form.get('capacity')
        starts_at = request.form.get('starts_at')
        ends_at = request.form.get('ends_at')

        errors = []
        capacity_int = None
        start_dt = None
        end_dt = None

        if not title:
            errors.append('Session title is required.')
        if not capacity:
            errors.append('Capacity is required.')
        else:
            try:
                capacity_int = int(capacity)
                if capacity_int <= 0:
                    errors.append('Capacity must be a positive integer.')
            except (ValueError, TypeError):
                errors.append('Capacity must be a valid integer.')

        if not starts_at or not ends_at:
            errors.append('Start and end time are required.')
        else:
            try:
                start_dt = _parse_local_datetime(starts_at)
                end_dt = _parse_local_datetime(ends_at)
                if end_dt <= start_dt:
                    errors.append('End time must be after start time.')
            except (ValueError, TypeError):
                errors.append('Invalid date/time format.')

        if not errors and Session.query.filter_by(event_id=event.id, title=title).first():
            errors.append(f'Session title "{title}" already exists for this event.')

        if errors:
            for message in errors:
                flash(message, 'danger')
            return render_template(
                'organizer/new_session.html',
                event=event,
                form_data=request.form,
                current_user=current_user,
            )

        session = Session(
            title=title,
            description=description,
            event_id=event.id,
            capacity=capacity_int,
            starts_at=start_dt,
            ends_at=end_dt,
            status='scheduled',
        )
        db.session.add(session)
        db.session.commit()
        flash('Session created successfully!', 'success')
        return redirect(url_for('organizer.event_detail', event_id=event.id))

    return render_template('organizer/new_session.html', event=event, form_data=None, current_user=current_user)


@organizer.route('/sessions/<int:session_id>')
@login_required
@organizer_required
def session_detail(session_id):
    """Session detail page with attendance breakdown."""
    session = Session.query.get_or_404(session_id)
    event = Event.query.get_or_404(session.event_id)
    checkins = Checkin.query.filter_by(
        session_id=session.id, status='accepted'
    ).order_by(Checkin.checked_in_at.desc()).all()
    card = _session_card(session)
    return render_template(
        'organizer/session_detail.html',
        session=session,
        event=event,
        checkins=checkins,
        card=card,
        next_statuses=allowed_next_statuses(session.status),
        current_user=current_user,
    )


@organizer.route('/sessions/<int:session_id>/edit', methods=['GET', 'POST'])
@login_required
@organizer_required
def edit_session(session_id):
    """Edit an existing session."""
    session = Session.query.get_or_404(session_id)
    event = Event.query.get_or_404(session.event_id)

    if request.method == 'POST':
        title = (request.form.get('title') or '').strip()
        description = request.form.get('description')
        capacity = request.form.get('capacity')
        starts_at = request.form.get('starts_at')
        ends_at = request.form.get('ends_at')

        errors = []
        capacity_int = None
        start_dt = None
        end_dt = None

        if not title:
            errors.append('Session title is required.')
        try:
            capacity_int = int(capacity)
            if capacity_int <= 0:
                errors.append('Capacity must be a positive integer.')
        except (ValueError, TypeError):
            errors.append('Capacity must be a valid integer.')

        if not starts_at or not ends_at:
            errors.append('Start and end time are required.')
        else:
            try:
                start_dt = _parse_local_datetime(starts_at)
                end_dt = _parse_local_datetime(ends_at)
                if end_dt <= start_dt:
                    errors.append('End time must be after start time.')
            except (ValueError, TypeError):
                errors.append('Invalid date/time format.')

        if not errors and title != session.title:
            duplicate = Session.query.filter_by(event_id=event.id, title=title).first()
            if duplicate:
                errors.append(f'Session title "{title}" already exists for this event.')

        if errors:
            for message in errors:
                flash(message, 'danger')
            return render_template(
                'organizer/edit_session.html',
                session=session,
                event=event,
                next_statuses=allowed_next_statuses(session.status),
                current_user=current_user,
            )

        session.title = title
        session.description = description
        session.capacity = capacity_int
        session.starts_at = start_dt
        session.ends_at = end_dt

        db.session.commit()
        flash('Session updated successfully!', 'success')
        return redirect(url_for('organizer.session_detail', session_id=session.id))

    return render_template(
        'organizer/edit_session.html',
        session=session,
        event=event,
        next_statuses=allowed_next_statuses(session.status),
        current_user=current_user,
    )


@organizer.route('/sessions/<int:session_id>/status', methods=['POST'])
@login_required
@organizer_required
def change_session_status(session_id):
    """Apply a validated organizer-controlled session status transition."""
    target = (request.form.get('status') or '').strip().lower()
    result = transition_session(session_id, target, current_user)

    if result.get('not_found'):
        abort(404)
    if result.get('unauthorized'):
        flash(result.get('reason') or 'Access denied.', 'danger')
        return redirect(url_for('auth.denied'))
    if result['success']:
        flash(
            f"Session status changed from {result['old_status']} to {result['new_status']}.",
            'success',
        )
    else:
        flash(f"Session status was not changed: {result['reason']}", 'danger')
    return redirect(url_for('organizer.session_detail', session_id=session_id))


# ---------------------------------------------------------------------------
# Participants directory (read-only)
# ---------------------------------------------------------------------------

@organizer.route('/participants')
@login_required
@organizer_required
def participants():
    """Read-only participant directory with search."""
    q = (request.args.get('q') or '').strip()
    query = Participant.query
    if q:
        like = f'%{q}%'
        query = query.filter(or_(
            Participant.display_name.ilike(like),
            Participant.participant_code.ilike(like),
        ))
    participants_list = query.order_by(Participant.display_name.asc()).all()
    users = {u.id: u.username for u in User.query.all()}

    rows = []
    for p in participants_list:
        token = CheckinToken.query.filter_by(participant_id=p.id).order_by(
            CheckinToken.created_at.desc()
        ).first()
        rows.append({
            'participant': p,
            'username': users.get(p.user_id),
            'token_state': _token_state(token),
            'token': token,
            'checkin_count': Checkin.query.filter_by(
                participant_id=p.id, status='accepted'
            ).count(),
        })
    return render_template(
        'organizer/participants.html',
        rows=rows,
        q=q,
        current_user=current_user,
    )


# ---------------------------------------------------------------------------
# Audit log (read-only)
# ---------------------------------------------------------------------------

@organizer.route('/audit')
@login_required
@organizer_required
def audit():
    """Append-only audit log with server-side filters."""
    result_filter = (request.args.get('result') or '').strip()
    action_filter = (request.args.get('action') or '').strip()
    q = (request.args.get('q') or '').strip()

    query = AuditEntry.query
    if result_filter in ('accepted', 'rejected', 'failed'):
        query = query.filter_by(result=result_filter)
    if action_filter:
        query = query.filter_by(action=action_filter)
    if q:
        like = f'%{q}%'
        query = query.filter(or_(
            AuditEntry.reason.ilike(like),
            AuditEntry.new_state.ilike(like),
            AuditEntry.old_state.ilike(like),
        ))
    entries = query.order_by(AuditEntry.created_at.desc()).limit(300).all()
    actions = [
        row[0] for row in db.session.query(AuditEntry.action).distinct().order_by(AuditEntry.action).all()
    ]
    users = {u.id: u.username for u in User.query.all()}
    counts = {
        'total': AuditEntry.query.count(),
        'accepted': AuditEntry.query.filter_by(result='accepted').count(),
        'rejected': AuditEntry.query.filter_by(result='rejected').count(),
        'failed': AuditEntry.query.filter_by(result='failed').count(),
    }
    return render_template(
        'organizer/audit.html',
        entries=entries,
        actions=actions,
        users=users,
        counts=counts,
        result_filter=result_filter,
        action_filter=action_filter,
        q=q,
        current_user=current_user,
    )
