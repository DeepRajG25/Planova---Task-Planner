from flask import Blueprint, jsonify, render_template, request
from ..routes.auth import admin_required
from ..services.feedback_service import get_admin_analytics

bp = Blueprint('admin', __name__)


@bp.route('/admin/feedback', methods=['GET'])
@admin_required
def admin_feedback_page():
    """Render the Admin Feedback Analytics Dashboard."""
    return render_template('admin_feedback.html')


@bp.route('/api/admin/feedback/analytics', methods=['GET'])
@admin_required
def feedback_analytics():
    """Return dynamic feedback analytics computed from persisted database records."""
    granularity = (request.args.get('granularity') or 'day').strip().lower()
    try:
        page = int(request.args.get('page', 1))
    except (TypeError, ValueError):
        page = 1
    try:
        per_page = int(request.args.get('per_page', 10))
    except (TypeError, ValueError):
        per_page = 10

    return jsonify(get_admin_analytics(granularity=granularity, page=page, per_page=per_page))
