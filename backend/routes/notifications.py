from flask import Blueprint, g, jsonify, request
from ..routes.auth import login_required
from ..services.notification_service import (
    list_user_notifications,
    mark_all_notifications_read,
    mark_notification_read,
)

bp = Blueprint('notifications', __name__)


@bp.route('/', methods=['GET'])
@login_required
def list_notifications():
    """Return latest notifications and unread count for the authenticated user."""
    try:
        limit = int(request.args.get('limit', 20))
    except (TypeError, ValueError):
        limit = 20
    return jsonify(list_user_notifications(g.current_user.id, limit=limit))


@bp.route('/<int:notif_id>/read', methods=['PATCH', 'POST'])
@login_required
def mark_read(notif_id):
    """Mark a single notification belonging to the current user as read."""
    return jsonify(mark_notification_read(g.current_user.id, notif_id))


@bp.route('/mark-all-read', methods=['POST'])
@login_required
def mark_all_read():
    """Mark all unread notifications belonging to the current user as read."""
    return jsonify(mark_all_notifications_read(g.current_user.id))
