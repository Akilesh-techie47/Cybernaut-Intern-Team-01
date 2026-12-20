"""
EventSync — API Blueprint.

Provides authorized JSON session summary for live dashboard polling.
Counts are always derived from persisted accepted check-in rows.
"""

from datetime import datetime, timezone
from functools import wraps

from flask import Blueprint, jsonify
from flask_login import current_user, login_required

from app.models import Checkin, Session


api = Blueprint('api', __name__)


def organizer_or_checker_required(f):
    """Decorator to restrict API routes to organizer or checker roles."""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not current_user.is_authenticated or current_user.role not in ('organizer', 'checker'):
            return jsonify({'error': 'Forbidden: organizer or checker role required.'}), 403
        return f(*args, **kwargs)
    return decorated_function


@api.route('/sessions/<int:session_id>/summary')
@login_required
@organizer_or_checker_required
def summary(session_id):
    """Return session check-in summary as JSON for polling."""
    session = Session.query.get_or_404(session_id)

    # Derive counts from persisted check-in records
    current_checkins = Checkin.query.filter_by(session_id=session.id, status='accepted').count()

    # Latest accepted check-ins. Display names are visible only to the
    # authorized organizer/checker roles that can already see this page;
    # codes, hashes and other private data are never included.
    latest = Checkin.query.filter_by(session_id=session.id, status='accepted')\
        .order_by(Checkin.checked_in_at.desc(), Checkin.id.desc())\
        .limit(8).all()

    latest_checkins = []
    for c in latest:
        participant = c.participant_obj
        latest_checkins.append({
            'checkin_id': c.id,
            'checked_in_at': c.checked_in_at.isoformat() if c.checked_in_at else None,
            'display_name': participant.display_name if participant else 'Unknown participant',
        })

    summary = {
        'session_id': session.id,
        'session_status': session.status,
        'capacity': session.capacity,
        'checked_in': current_checkins,
        'remaining': max(0, session.capacity - current_checkins),
        'last_updated': datetime.now(timezone.utc).isoformat(),
        'latest_checkins': latest_checkins,
    }

    return jsonify(summary)
