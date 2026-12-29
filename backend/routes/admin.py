from flask import Blueprint, g, jsonify, render_template, request

from ..errors import AppError
from ..routes.auth import admin_required
from ..services import admin_service as admin_svc
from ..services.feedback_service import get_admin_analytics

bp = Blueprint('admin', __name__)


# ---------------------------------------------------------------------------
# Unified Admin Panel & Existing Feedback Analytics Pages
# ---------------------------------------------------------------------------
@bp.route('/admin', methods=['GET'])
@admin_required
def admin_panel_page():
    """Render the centralized Planova Admin Panel."""
    return render_template('admin/panel.html')


@bp.route('/admin/feedback', methods=['GET'])
@admin_required
def admin_feedback_page():
    """Render the Admin Feedback Analytics Dashboard (preserved for compatibility)."""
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


# ---------------------------------------------------------------------------
# Overview & Platform / Feature / CollabSpace / Productivity Analytics
# ---------------------------------------------------------------------------
@bp.route('/api/admin/overview', methods=['GET'])
@admin_required
def overview():
    return jsonify(admin_svc.get_admin_overview())


@bp.route('/api/admin/analytics/platform', methods=['GET'])
@admin_required
def platform_analytics():
    return jsonify(admin_svc.get_platform_analytics(request.args.get('days', 30)))


@bp.route('/api/admin/analytics/features', methods=['GET'])
@admin_required
def feature_analytics():
    return jsonify(admin_svc.get_feature_analytics())


@bp.route('/api/admin/analytics/collabspace', methods=['GET'])
@admin_required
def collabspace_analytics():
    return jsonify(admin_svc.get_collabspace_analytics())


@bp.route('/api/admin/analytics/productivity', methods=['GET'])
@admin_required
def productivity_insights():
    return jsonify(admin_svc.get_productivity_insights())


# ---------------------------------------------------------------------------
# User Management
# ---------------------------------------------------------------------------
@bp.route('/api/admin/users', methods=['GET'])
@admin_required
def users_list():
    return jsonify(admin_svc.list_users(
        q=request.args.get('q', ''),
        status=request.args.get('status', ''),
        role=request.args.get('role', ''),
        page=request.args.get('page', 1),
        per_page=request.args.get('per_page', 15),
    ))


@bp.route('/api/admin/users/<int:target_user_id>', methods=['GET'])
@admin_required
def user_detail(target_user_id):
    return jsonify(admin_svc.get_user_detail(target_user_id))


@bp.route('/api/admin/users/<int:target_user_id>/suspend', methods=['POST'])
@admin_required
def suspend_user(target_user_id):
    data = request.get_json(silent=True) or {}
    return jsonify(admin_svc.suspend_user(g.current_user.id, target_user_id, data.get('reason', '')))


@bp.route('/api/admin/users/<int:target_user_id>/reactivate', methods=['POST'])
@admin_required
def reactivate_user(target_user_id):
    return jsonify(admin_svc.reactivate_user(g.current_user.id, target_user_id))


@bp.route('/api/admin/users/<int:target_user_id>/role', methods=['PATCH'])
@admin_required
def update_user_role(target_user_id):
    data = request.get_json(silent=True)
    if data is None or 'is_admin' not in data:
        raise AppError('is_admin boolean is required.', 400)
    return jsonify(admin_svc.update_user_admin_role(
        g.current_user.id,
        target_user_id,
        bool(data.get('is_admin')),
        reason=data.get('reason', ''),
    ))


# ---------------------------------------------------------------------------
# Reports & Moderation
# ---------------------------------------------------------------------------
@bp.route('/api/admin/moderation/reports', methods=['GET'])
@admin_required
def moderation_reports():
    return jsonify(admin_svc.list_all_reports(status=request.args.get('status', '')))


@bp.route('/api/admin/moderation/reports/<int:report_id>/resolve', methods=['POST'])
@admin_required
def resolve_report(report_id):
    data = request.get_json(silent=True) or {}
    return jsonify(admin_svc.resolve_platform_report(
        g.current_user.id,
        report_id,
        action=data.get('action', 'dismiss'),
        note=data.get('note', ''),
    ))


# ---------------------------------------------------------------------------
# System Monitoring & Immutable Audit Logs
# ---------------------------------------------------------------------------
@bp.route('/api/admin/monitoring', methods=['GET'])
@admin_required
def monitoring():
    return jsonify(admin_svc.get_system_monitoring())


@bp.route('/api/admin/audit-logs', methods=['GET'])
@admin_required
def audit_logs():
    return jsonify(admin_svc.list_audit_logs(
        action=request.args.get('action', ''),
        page=request.args.get('page', 1),
        per_page=request.args.get('per_page', 25),
    ))


# ---------------------------------------------------------------------------
# Notification Center (Global Broadcasts)
# ---------------------------------------------------------------------------
@bp.route('/api/admin/notifications/broadcasts', methods=['GET'])
@admin_required
def list_broadcasts():
    from ..services.broadcast_service import list_broadcasts as svc_list
    return jsonify(svc_list())


@bp.route('/api/admin/notifications/broadcasts', methods=['POST'])
@admin_required
def create_broadcast():
    from ..services.broadcast_service import create_broadcast as svc_create
    data = request.get_json(silent=True)
    if data is None:
        raise AppError('JSON payload is required.', 400)
    return jsonify(svc_create(g.current_user.id, data)), 201


@bp.route('/api/admin/notifications/broadcasts/<int:broadcast_id>', methods=['GET'])
@admin_required
def broadcast_detail(broadcast_id):
    from ..services.broadcast_service import get_broadcast_detail as svc_detail
    return jsonify(svc_detail(broadcast_id))


@bp.route('/api/admin/notifications/broadcasts/<int:broadcast_id>/cancel', methods=['POST'])
@admin_required
def cancel_broadcast(broadcast_id):
    from ..services.broadcast_service import cancel_broadcast as svc_cancel
    return jsonify(svc_cancel(g.current_user.id, broadcast_id))
