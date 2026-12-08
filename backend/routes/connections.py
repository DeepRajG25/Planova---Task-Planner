from flask import Blueprint, g, jsonify, render_template, request
from ..errors import AppError
from ..routes.auth import login_required
from ..services.connection_service import (
    get_connections_overview,
    get_public_profile,
    remove_connection,
    respond_to_connection_request,
    search_people,
    send_connection_request,
)

bp = Blueprint('connections', __name__)


@bp.route('/connections', methods=['GET'])
@login_required
def connections_page():
    """Render the Find People & Connections management UI."""
    return render_template('connections.html')


@bp.route('/api/connections/', methods=['GET'])
@bp.route('/api/connections', methods=['GET'])
@login_required
def list_connections():
    """Return active connections plus incoming & outgoing pending requests."""
    q = request.args.get('q', '')
    return jsonify(get_connections_overview(g.current_user.id, search_query=q))


@bp.route('/api/connections/search', methods=['GET'])
@login_required
def search_users():
    """Search registered Planova users by username or display name (public fields only)."""
    q = request.args.get('q', '')
    return jsonify(search_people(g.current_user.id, raw_query=q))


@bp.route('/api/connections/users/<int:target_user_id>', methods=['GET'])
@login_required
def read_public_profile(target_user_id):
    """Return a user's safe public profile view."""
    return jsonify(get_public_profile(g.current_user.id, target_user_id))


@bp.route('/api/connections/requests', methods=['POST'])
@login_required
def create_request():
    """Send a connection request to another user."""
    data = request.get_json(silent=True)
    if data is None:
        raise AppError('JSON payload is required', 400)
    return jsonify(send_connection_request(g.current_user.id, data.get('recipient_id'))), 201


@bp.route('/api/connections/requests/<int:req_id>/accept', methods=['POST'])
@login_required
def accept_request(req_id):
    """Accept an incoming pending connection request."""
    return jsonify(respond_to_connection_request(g.current_user.id, req_id, 'accept')), 200


@bp.route('/api/connections/requests/<int:req_id>/decline', methods=['POST'])
@login_required
def decline_request(req_id):
    """Decline an incoming pending connection request."""
    return jsonify(respond_to_connection_request(g.current_user.id, req_id, 'decline')), 200


@bp.route('/api/connections/requests/<int:req_id>/cancel', methods=['POST'])
@bp.route('/api/connections/requests/<int:req_id>', methods=['DELETE'])
@login_required
def cancel_request(req_id):
    """Cancel a pending outgoing connection request sent by current user."""
    return jsonify(respond_to_connection_request(g.current_user.id, req_id, 'cancel')), 200


@bp.route('/api/connections/<int:other_user_id>', methods=['DELETE'])
@login_required
def delete_connection(other_user_id):
    """Remove an established connection."""
    return jsonify(remove_connection(g.current_user.id, other_user_id)), 200
