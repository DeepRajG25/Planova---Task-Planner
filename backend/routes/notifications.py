import hmac
import os
from flask import Blueprint, g, jsonify, request
from ..errors import AppError
from ..routes.auth import login_required
from ..services.notification_service import (
    get_notification_preferences,
    list_user_notifications,
    mark_all_notifications_read,
    mark_notification_read,
    run_scheduled_notification_sync,
    update_notification_preferences,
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


@bp.route('/preferences', methods=['GET'])
@login_required
def read_preferences():
    """Return notification preferences for the authenticated user."""
    return jsonify(get_notification_preferences(g.current_user.id))


@bp.route('/preferences', methods=['PATCH', 'PUT'])
@login_required
def save_preferences():
    """Update notification preferences for the authenticated user."""
    data = request.get_json(silent=True)
    if data is None:
        raise AppError('JSON payload is required', 400)
    return jsonify(update_notification_preferences(g.current_user.id, data)), 200


@bp.route('/cron', methods=['GET', 'POST'])
def cron_sync():
    """Scheduled webhook/cron endpoint for background deadline & birthday notification sync."""
    cron_secret = (os.getenv('CRON_SECRET') or '').strip()
    auth_header = (request.headers.get('Authorization') or '').strip()
    token_ok = bool(cron_secret and auth_header == f'Bearer {cron_secret}' and hmac.compare_digest(auth_header, f'Bearer {cron_secret}'))

    if not token_ok:
        if g.current_user is None:
            return jsonify({'error': 'Authentication required'}), 401
        if not g.current_user.is_admin:
            return jsonify({'error': 'Administrator or valid cron authorization required'}), 403

    return jsonify(run_scheduled_notification_sync()), 200
