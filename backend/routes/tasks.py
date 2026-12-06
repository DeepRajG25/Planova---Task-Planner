from flask import Blueprint, g, jsonify, request
from ..errors import AppError
from ..routes.auth import login_required
from ..services.task_service import (
    VALID_PRIORITIES,
    compute_urgency_score,
    create_task as svc_create_task,
    delete_task as svc_delete_task,
    list_categories as svc_list_categories,
    list_tasks as svc_list_tasks,
    task_to_dict,
    update_task as svc_update_task,
)

bp = Blueprint('tasks', __name__)

__all__ = ['bp', 'VALID_PRIORITIES', 'compute_urgency_score', 'task_to_dict']


@bp.route('/categories', methods=['GET'])
@login_required
def list_categories():
    """Return default categories plus any custom categories used by the user."""
    return jsonify(svc_list_categories(g.current_user.id))


@bp.route('/', methods=['GET'])
@login_required
def list_tasks():
    """List tasks with status, priority, category, search, date-wise filtering & smart sorting."""
    return jsonify(svc_list_tasks(g.current_user.id, request.args))


@bp.route('/', methods=['POST'])
@login_required
def create_task():
    """Create a new task with validated priority, category, and dates."""
    data = request.get_json(silent=True)
    if data is None:
        raise AppError('JSON payload is required', 400)
    return jsonify(svc_create_task(g.current_user.id, data)), 201


@bp.route('/<int:task_id>', methods=['PATCH'])
@login_required
def update_task(task_id):
    """Partially update an existing task owned by the current user."""
    data = request.get_json(silent=True)
    if data is None:
        raise AppError('JSON payload is required', 400)
    return jsonify(svc_update_task(g.current_user.id, task_id, data))


@bp.route('/<int:task_id>', methods=['DELETE'])
@login_required
def delete_task(task_id):
    """Delete a task owned by the current user."""
    svc_delete_task(g.current_user.id, task_id)
    return jsonify({'message': f'Task {task_id} deleted'}), 200
