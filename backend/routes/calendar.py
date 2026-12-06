from flask import Blueprint, g, jsonify, render_template, request
from ..errors import AppError
from ..routes.auth import login_required
from ..services.calendar_service import (
    create_event as svc_create_event,
    delete_event as svc_delete_event,
    list_calendar_items as svc_list_calendar_items,
    list_upcoming_items as svc_list_upcoming_items,
    update_event as svc_update_event,
)

bp = Blueprint('calendar', __name__)


@bp.route('/calendar', methods=['GET'])
@login_required
def calendar_page():
    """Render the Calendar & Scheduling UI."""
    return render_template('calendar.html')


@bp.route('/api/calendar/events', methods=['GET'])
@login_required
def list_calendar_items():
    """Return independent calendar events plus tasks with deadlines (without duplicating DB rows)."""
    items = svc_list_calendar_items(
        g.current_user.id,
        request.args.get('start'),
        request.args.get('end'),
    )
    return jsonify(items)


@bp.route('/api/calendar/upcoming', methods=['GET'])
@login_required
def upcoming_items():
    """Return upcoming events and active task deadlines from now."""
    return jsonify(svc_list_upcoming_items(g.current_user.id))


@bp.route('/api/calendar/events', methods=['POST'])
@login_required
def create_event():
    """Create a standalone calendar event."""
    data = request.get_json(silent=True)
    if data is None:
        raise AppError('JSON payload is required', 400)
    return jsonify(svc_create_event(g.current_user.id, data)), 201


@bp.route('/api/calendar/events/<int:event_id>', methods=['PATCH'])
@login_required
def update_event(event_id):
    """Update a standalone calendar event owned by the current user."""
    data = request.get_json(silent=True)
    if data is None:
        raise AppError('JSON payload is required', 400)
    return jsonify(svc_update_event(g.current_user.id, event_id, data))


@bp.route('/api/calendar/events/<int:event_id>', methods=['DELETE'])
@login_required
def delete_event(event_id):
    """Delete a standalone calendar event."""
    svc_delete_event(g.current_user.id, event_id)
    return jsonify({'message': f'Event {event_id} deleted'}), 200
