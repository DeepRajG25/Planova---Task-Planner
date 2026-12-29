from flask import Blueprint, g, jsonify, render_template, request, send_file

from ..errors import AppError
from ..routes.auth import login_required
from ..services import collabspace_service as svc

bp = Blueprint('collabspace', __name__)


# ---------------------------------------------------------------------------
# HTML Pages
# ---------------------------------------------------------------------------
@bp.route('/collabspace', methods=['GET'])
@login_required
def hub_page():
    return render_template('collabspace/hub.html', options=svc.get_collabspace_options())


@bp.route('/collabspace/<int:space_id>', methods=['GET'])
@login_required
def space_page(space_id):
    return render_template(
        'collabspace/space.html',
        space_id=space_id,
        options=svc.get_collabspace_options(),
    )


# ---------------------------------------------------------------------------
# Hub, Discovery & Spaces
# ---------------------------------------------------------------------------
@bp.route('/api/collabspace/options', methods=['GET'])
@login_required
def options():
    return jsonify(svc.get_collabspace_options())


@bp.route('/api/collabspace/overview', methods=['GET'])
@login_required
def hub_overview():
    return jsonify(svc.get_hub_overview(g.current_user.id))


@bp.route('/api/collabspace/discover', methods=['GET'])
@login_required
def discover():
    return jsonify(svc.discover_spaces(
        g.current_user.id,
        q=request.args.get('q', ''),
        category=request.args.get('category', ''),
    ))


@bp.route('/api/collabspace/files', methods=['GET'])
@login_required
def all_shared_files():
    return jsonify(svc.list_shared_files_across_spaces(
        g.current_user.id,
        q=request.args.get('q', ''),
    ))


@bp.route('/api/collabspace/spaces', methods=['GET'])
@login_required
def my_spaces():
    return jsonify(svc.list_my_spaces(g.current_user.id))


@bp.route('/api/collabspace/spaces', methods=['POST'])
@login_required
def create_space():
    data = request.get_json(silent=True)
    if data is None:
        raise AppError('JSON payload is required.', 400)
    return jsonify(svc.create_space(g.current_user.id, data)), 201


@bp.route('/api/collabspace/spaces/<int:space_id>', methods=['GET'])
@login_required
def space_detail(space_id):
    return jsonify(svc.get_space_detail(g.current_user.id, space_id))


@bp.route('/api/collabspace/spaces/<int:space_id>', methods=['PATCH'])
@login_required
def update_space(space_id):
    data = request.get_json(silent=True)
    if data is None:
        raise AppError('JSON payload is required.', 400)
    return jsonify(svc.update_space(g.current_user.id, space_id, data))


@bp.route('/api/collabspace/spaces/<int:space_id>', methods=['DELETE'])
@login_required
def delete_space(space_id):
    svc.delete_space(g.current_user.id, space_id)
    return jsonify({'message': 'CollabSpace deleted.'}), 200


# ---------------------------------------------------------------------------
# Join Requests & Membership
# ---------------------------------------------------------------------------
@bp.route('/api/collabspace/spaces/<int:space_id>/join-requests', methods=['POST'])
@login_required
def request_join(space_id):
    data = request.get_json(silent=True) or {}
    return jsonify(svc.request_to_join(g.current_user.id, space_id, data.get('message', ''))), 201


@bp.route('/api/collabspace/spaces/<int:space_id>/join-requests/cancel', methods=['POST'])
@login_required
def cancel_join(space_id):
    return jsonify(svc.cancel_join_request(g.current_user.id, space_id))


@bp.route('/api/collabspace/spaces/<int:space_id>/members', methods=['GET'])
@login_required
def members(space_id):
    return jsonify(svc.list_members_and_requests(g.current_user.id, space_id))


@bp.route('/api/collabspace/spaces/<int:space_id>/join-requests/<int:req_id>/<decision>', methods=['POST'])
@login_required
def review_join(space_id, req_id, decision):
    return jsonify(svc.review_join_request(g.current_user.id, space_id, req_id, decision))


@bp.route('/api/collabspace/spaces/<int:space_id>/members/invite', methods=['POST'])
@login_required
def invite_member(space_id):
    data = request.get_json(silent=True)
    if data is None or not data.get('user_id'):
        raise AppError('user_id is required.', 400)
    return jsonify(svc.invite_member(
        g.current_user.id,
        space_id,
        int(data['user_id']),
        role=str(data.get('role') or 'member').strip().lower(),
    )), 201


@bp.route('/api/collabspace/spaces/<int:space_id>/members/<int:target_user_id>/role', methods=['PATCH'])
@login_required
def change_role(space_id, target_user_id):
    data = request.get_json(silent=True)
    if data is None or not data.get('role'):
        raise AppError('role is required.', 400)
    return jsonify(svc.update_member_role(
        g.current_user.id,
        space_id,
        target_user_id,
        str(data['role']).strip().lower(),
    ))


@bp.route('/api/collabspace/spaces/<int:space_id>/members/<int:target_user_id>', methods=['DELETE'])
@login_required
def remove_member(space_id, target_user_id):
    svc.remove_or_leave_member(g.current_user.id, space_id, target_user_id)
    return jsonify({'message': 'Membership updated.'}), 200


# ---------------------------------------------------------------------------
# Feed Posts, Acknowledgements & Comments
# ---------------------------------------------------------------------------
@bp.route('/api/collabspace/spaces/<int:space_id>/posts', methods=['GET'])
@login_required
def list_posts(space_id):
    return jsonify(svc.list_posts(
        g.current_user.id,
        space_id,
        category=request.args.get('category', ''),
        q=request.args.get('q', ''),
    ))


@bp.route('/api/collabspace/spaces/<int:space_id>/posts', methods=['POST'])
@login_required
def create_post(space_id):
    data = request.get_json(silent=True)
    if data is None:
        raise AppError('JSON payload is required.', 400)
    return jsonify(svc.create_post(g.current_user.id, space_id, data)), 201


@bp.route('/api/collabspace/spaces/<int:space_id>/posts/<int:post_id>', methods=['PATCH'])
@login_required
def update_post(space_id, post_id):
    data = request.get_json(silent=True)
    if data is None:
        raise AppError('JSON payload is required.', 400)
    return jsonify(svc.update_post(g.current_user.id, space_id, post_id, data))


@bp.route('/api/collabspace/spaces/<int:space_id>/posts/<int:post_id>', methods=['DELETE'])
@login_required
def delete_post(space_id, post_id):
    svc.delete_post(g.current_user.id, space_id, post_id)
    return jsonify({'message': 'Post deleted.'}), 200


@bp.route('/api/collabspace/spaces/<int:space_id>/posts/<int:post_id>/pin', methods=['POST'])
@login_required
def pin_post(space_id, post_id):
    data = request.get_json(silent=True) or {}
    return jsonify(svc.toggle_pin_post(g.current_user.id, space_id, post_id, bool(data.get('pin', True))))


@bp.route('/api/collabspace/spaces/<int:space_id>/posts/<int:post_id>/acknowledge', methods=['POST'])
@login_required
def acknowledge_post(space_id, post_id):
    return jsonify(svc.toggle_acknowledge_post(g.current_user.id, space_id, post_id))


@bp.route('/api/collabspace/spaces/<int:space_id>/posts/<int:post_id>/comments', methods=['GET'])
@login_required
def list_comments(space_id, post_id):
    return jsonify(svc.list_comments(g.current_user.id, space_id, post_id))


@bp.route('/api/collabspace/spaces/<int:space_id>/posts/<int:post_id>/comments', methods=['POST'])
@login_required
def add_comment(space_id, post_id):
    data = request.get_json(silent=True)
    if data is None:
        raise AppError('JSON payload is required.', 400)
    return jsonify(svc.add_comment(g.current_user.id, space_id, post_id, data)), 201


@bp.route('/api/collabspace/spaces/<int:space_id>/comments/<int:comment_id>', methods=['PATCH'])
@login_required
def update_comment(space_id, comment_id):
    data = request.get_json(silent=True)
    if data is None:
        raise AppError('JSON payload is required.', 400)
    return jsonify(svc.update_comment(g.current_user.id, space_id, comment_id, data))


@bp.route('/api/collabspace/spaces/<int:space_id>/comments/<int:comment_id>', methods=['DELETE'])
@login_required
def delete_comment(space_id, comment_id):
    svc.delete_comment(g.current_user.id, space_id, comment_id)
    return jsonify({'message': 'Comment deleted.'}), 200


# ---------------------------------------------------------------------------
# Files
# ---------------------------------------------------------------------------
@bp.route('/api/collabspace/spaces/<int:space_id>/files', methods=['GET'])
@login_required
def space_files(space_id):
    return jsonify(svc.list_space_files(g.current_user.id, space_id, q=request.args.get('q', '')))


@bp.route('/api/collabspace/spaces/<int:space_id>/files', methods=['POST'])
@login_required
def upload_file(space_id):
    file_obj = request.files.get('file')
    post_id_raw = request.form.get('post_id')
    post_id = int(post_id_raw) if post_id_raw and post_id_raw.isdigit() else None
    return jsonify(svc.upload_space_file(g.current_user.id, space_id, file_obj, post_id=post_id)), 201


@bp.route('/api/collabspace/files/<int:file_id>/download', methods=['GET'])
@login_required
def download_file(file_id):
    record, path = svc.get_authorized_file_path(g.current_user.id, file_id)
    return send_file(
        path,
        mimetype=record.mime_type,
        as_attachment=True,
        download_name=record.original_filename,
    )


@bp.route('/api/collabspace/files/<int:file_id>', methods=['DELETE'])
@login_required
def delete_file(file_id):
    svc.delete_space_file(g.current_user.id, file_id)
    return jsonify({'message': 'File deleted.'}), 200


# ---------------------------------------------------------------------------
# Polls
# ---------------------------------------------------------------------------
@bp.route('/api/collabspace/spaces/<int:space_id>/polls', methods=['GET'])
@login_required
def list_polls(space_id):
    return jsonify(svc.list_polls(g.current_user.id, space_id))


@bp.route('/api/collabspace/spaces/<int:space_id>/polls', methods=['POST'])
@login_required
def create_poll(space_id):
    data = request.get_json(silent=True)
    if data is None:
        raise AppError('JSON payload is required.', 400)
    return jsonify(svc.create_poll(g.current_user.id, space_id, data)), 201


@bp.route('/api/collabspace/spaces/<int:space_id>/polls/<int:poll_id>/vote', methods=['POST'])
@login_required
def vote_poll(space_id, poll_id):
    data = request.get_json(silent=True) or {}
    opt_id = data.get('option_id')
    return jsonify(svc.vote_poll(g.current_user.id, space_id, poll_id, int(opt_id) if opt_id is not None else None))


@bp.route('/api/collabspace/spaces/<int:space_id>/polls/<int:poll_id>/close', methods=['POST'])
@login_required
def close_poll(space_id, poll_id):
    return jsonify(svc.close_poll(g.current_user.id, space_id, poll_id))


# ---------------------------------------------------------------------------
# Projects & Shared Tasks
# ---------------------------------------------------------------------------
@bp.route('/api/collabspace/spaces/<int:space_id>/projects', methods=['GET'])
@login_required
def list_projects(space_id):
    return jsonify(svc.list_projects(g.current_user.id, space_id))


@bp.route('/api/collabspace/spaces/<int:space_id>/projects', methods=['POST'])
@login_required
def create_project(space_id):
    data = request.get_json(silent=True)
    if data is None:
        raise AppError('JSON payload is required.', 400)
    return jsonify(svc.create_project(g.current_user.id, space_id, data)), 201


@bp.route('/api/collabspace/spaces/<int:space_id>/projects/<int:project_id>', methods=['PATCH'])
@login_required
def update_project(space_id, project_id):
    data = request.get_json(silent=True)
    if data is None:
        raise AppError('JSON payload is required.', 400)
    return jsonify(svc.update_project(g.current_user.id, space_id, project_id, data))


@bp.route('/api/collabspace/spaces/<int:space_id>/tasks', methods=['GET'])
@login_required
def list_tasks(space_id):
    pid = request.args.get('project_id')
    aid = request.args.get('assignee_id')
    return jsonify(svc.list_shared_tasks(
        g.current_user.id,
        space_id,
        status=request.args.get('status', ''),
        priority=request.args.get('priority', ''),
        project_id=int(pid) if pid and pid.isdigit() else None,
        assignee_id=int(aid) if aid and aid.isdigit() else None,
    ))


@bp.route('/api/collabspace/spaces/<int:space_id>/tasks', methods=['POST'])
@login_required
def create_task(space_id):
    data = request.get_json(silent=True)
    if data is None:
        raise AppError('JSON payload is required.', 400)
    return jsonify(svc.create_shared_task(g.current_user.id, space_id, data)), 201


@bp.route('/api/collabspace/spaces/<int:space_id>/tasks/<int:task_id>', methods=['PATCH'])
@login_required
def update_task(space_id, task_id):
    data = request.get_json(silent=True)
    if data is None:
        raise AppError('JSON payload is required.', 400)
    return jsonify(svc.update_shared_task(g.current_user.id, space_id, task_id, data))


@bp.route('/api/collabspace/spaces/<int:space_id>/tasks/<int:task_id>/add-to-my-tasks', methods=['POST'])
@login_required
def add_to_my_tasks(space_id, task_id):
    return jsonify(svc.add_shared_task_to_personal(g.current_user.id, space_id, task_id)), 201


# ---------------------------------------------------------------------------
# Moderation & Reports
# ---------------------------------------------------------------------------
@bp.route('/api/collabspace/spaces/<int:space_id>/reports', methods=['POST'])
@login_required
def create_report(space_id):
    data = request.get_json(silent=True)
    if data is None:
        raise AppError('JSON payload is required.', 400)
    return jsonify(svc.create_report(g.current_user.id, space_id, data)), 201


@bp.route('/api/collabspace/spaces/<int:space_id>/reports', methods=['GET'])
@login_required
def list_reports(space_id):
    return jsonify(svc.list_reports(g.current_user.id, space_id))


@bp.route('/api/collabspace/spaces/<int:space_id>/reports/<int:report_id>/resolve', methods=['POST'])
@login_required
def resolve_report(space_id, report_id):
    data = request.get_json(silent=True) or {}
    return jsonify(svc.resolve_report(g.current_user.id, space_id, report_id, data))
