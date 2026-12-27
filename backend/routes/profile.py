from flask import Blueprint, Response, g, jsonify, render_template, request, session
from .. import db
from ..errors import AppError
from ..models import ProfilePhoto
from ..routes.auth import login_required
from ..services.auth_service import VALID_AVATARS
from ..services.profile_service import (
    delete_account,
    get_custom_profile_picture,
    get_profile,
    remove_custom_profile_picture,
    save_profile_photo,
    update_profile,
    upload_custom_profile_picture,
)
from ..services.photo_service import MAX_PHOTO_BYTES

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


@bp.route('/api/profile/avatar', methods=['POST'])
@login_required
def upload_avatar():
    """Upload or replace the authenticated user's custom profile picture."""
    file_storage = request.files.get('avatar_file') or request.files.get('file') or request.files.get('image')
    return jsonify(upload_custom_profile_picture(g.current_user.id, file_storage)), 200


@bp.route('/api/profile/avatar', methods=['DELETE'])
@login_required
def delete_avatar():
    """Remove custom profile picture and revert to assigned default avatar."""
    return jsonify(remove_custom_profile_picture(g.current_user.id)), 200


@bp.route('/api/profile/avatar', methods=['GET'])
@bp.route('/api/profile/avatar/<int:target_user_id>', methods=['GET'])
@login_required
def get_avatar_image(target_user_id: int | None = None):
    """Serve the authenticated user's uploaded custom profile picture."""
    uid = g.current_user.id if target_user_id is None else target_user_id
    image_bytes, mime_type = get_custom_profile_picture(g.current_user.id, uid)
    resp = Response(image_bytes, mimetype=mime_type)
    resp.headers['Cache-Control'] = 'private, no-store'
    resp.headers['X-Content-Type-Options'] = 'nosniff'
    return resp

@bp.route('/api/profile/photo', methods=['GET'])
@login_required
def profile_photo():
    photo = db.session.get(ProfilePhoto, g.current_user.id)
    if photo is None or g.current_user.avatar != 'custom':
        raise AppError('Profile photo not found.', 404)
    return Response(photo.data, mimetype='image/png', headers={'Cache-Control': 'no-store, private'})


@bp.route('/api/profile/photo', methods=['POST'])
@login_required
def upload_profile_photo():
    file = request.files.get('photo')
    if file is None:
        raise AppError('Choose a profile picture first.', 400)
    return jsonify(save_profile_photo(g.current_user.id, file.read(MAX_PHOTO_BYTES + 1)))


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
