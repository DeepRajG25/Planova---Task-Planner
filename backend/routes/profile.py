from flask import Blueprint, g, jsonify, render_template, request, session
from ..errors import AppError
from ..routes.auth import login_required
from ..services.auth_service import VALID_AVATARS
from ..services.profile_service import delete_account, get_profile, update_profile

bp = Blueprint('profile', __name__)


@bp.route('/profile', methods=['GET'])
@login_required
def profile_page():
    """Render the Profile & Account Settings page."""
    return render_template('profile.html', profile=get_profile(g.current_user.id), avatars=VALID_AVATARS)


@bp.route('/api/profile/', methods=['GET'])
@bp.route('/api/profile', methods=['GET'])
@login_required
def read_profile():
    """Return the authenticated user's profile details."""
    return jsonify(get_profile(g.current_user.id))


@bp.route('/api/profile/', methods=['PATCH'])
@bp.route('/api/profile', methods=['PATCH'])
@login_required
def patch_profile():
    """Update the authenticated user's profile fields."""
    data = request.get_json(silent=True)
    if data is None:
        raise AppError('JSON payload is required', 400)
    return jsonify(update_profile(g.current_user.id, data)), 200


@bp.route('/api/profile/', methods=['DELETE'])
@bp.route('/api/profile', methods=['DELETE'])
@login_required
def remove_account():
    """Verify password and permanently delete the authenticated user's account."""
    data = request.get_json(silent=True)
    if data is None:
        raise AppError('Password confirmation payload is required', 400)
    result = delete_account(g.current_user.id, data)
    # Invalidate active session only after DB deletion commits
    session.clear()
    return jsonify(result), 200
