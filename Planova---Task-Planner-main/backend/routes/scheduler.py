from flask import Blueprint, g, jsonify, render_template, request

from ..errors import AppError
from ..routes.auth import login_required
from ..services.scheduler_service import (
    bulk_create_routines as svc_bulk_create_routines,
    create_routine as svc_create_routine,
    delete_routine as svc_delete_routine,
    get_routine as svc_get_routine,
    get_scheduler_options as svc_get_scheduler_options,
    get_scheduler_overview as svc_get_scheduler_overview,
    get_weekly_meal_plan as svc_get_weekly_meal_plan,
    list_occurrences as svc_list_occurrences,
    list_routines as svc_list_routines,
    toggle_routine_active as svc_toggle_routine_active,
    update_occurrence as svc_update_occurrence,
    update_occurrence_status as svc_update_occurrence_status,
    update_routine as svc_update_routine,
)

bp = Blueprint('scheduler', __name__)


@bp.route('/scheduler', methods=['GET'])
@login_required
def scheduler_page():
    """Render the Scheduler & Meal Planner UI."""
    return render_template('scheduler.html', options=svc_get_scheduler_options())


@bp.route('/api/scheduler/options', methods=['GET'])
@login_required
def scheduler_options():
    return jsonify(svc_get_scheduler_options())


@bp.route('/api/scheduler/overview', methods=['GET'])
@login_required
def scheduler_overview():
    return jsonify(svc_get_scheduler_overview(g.current_user.id))


@bp.route('/api/scheduler/routines', methods=['GET'])
@login_required
def list_routines():
    active_only = request.args.get('active_only') in ('1', 'true', 'yes')
    return jsonify(svc_list_routines(
        g.current_user.id,
        entry_type=request.args.get('entry_type'),
        category=request.args.get('category'),
        active_only=active_only,
    ))


@bp.route('/api/scheduler/routines', methods=['POST'])
@login_required
def create_routine():
    data = request.get_json(silent=True)
    if data is None:
        raise AppError('JSON payload is required.', 400)
    return jsonify(svc_create_routine(g.current_user.id, data)), 201


@bp.route('/api/scheduler/routines/bulk', methods=['POST'])
@login_required
def bulk_create_routines():
    data = request.get_json(silent=True)
    if data is None:
        raise AppError('JSON payload is required.', 400)
    items = data.get('items') if isinstance(data, dict) else data
    check_conflicts = True
    if isinstance(data, dict) and 'check_conflicts' in data:
        check_conflicts = bool(data.get('check_conflicts'))
    return jsonify(svc_bulk_create_routines(g.current_user.id, items, check_conflicts=check_conflicts)), 201


@bp.route('/api/scheduler/routines/<int:routine_id>', methods=['GET'])
@login_required
def get_routine(routine_id):
    return jsonify(svc_get_routine(g.current_user.id, routine_id))


@bp.route('/api/scheduler/routines/<int:routine_id>', methods=['PATCH'])
@login_required
def update_routine(routine_id):
    data = request.get_json(silent=True)
    if data is None:
        raise AppError('JSON payload is required.', 400)
    return jsonify(svc_update_routine(g.current_user.id, routine_id, data))


@bp.route('/api/scheduler/routines/<int:routine_id>', methods=['DELETE'])
@login_required
def delete_routine(routine_id):
    svc_delete_routine(g.current_user.id, routine_id)
    return jsonify({'message': f'Routine {routine_id} deleted.'}), 200


@bp.route('/api/scheduler/routines/<int:routine_id>/pause', methods=['POST'])
@login_required
def pause_routine(routine_id):
    return jsonify(svc_toggle_routine_active(g.current_user.id, routine_id, False))


@bp.route('/api/scheduler/routines/<int:routine_id>/resume', methods=['POST'])
@login_required
def resume_routine(routine_id):
    return jsonify(svc_toggle_routine_active(g.current_user.id, routine_id, True))


@bp.route('/api/scheduler/occurrences', methods=['GET'])
@login_required
def list_occurrences():
    include_paused = request.args.get('include_paused') in ('1', 'true', 'yes')
    return jsonify(svc_list_occurrences(
        g.current_user.id,
        request.args.get('start'),
        request.args.get('end'),
        entry_type=request.args.get('entry_type'),
        category=request.args.get('category'),
        status=request.args.get('status'),
        include_paused=include_paused,
    ))


@bp.route('/api/scheduler/occurrences/<int:occurrence_id>', methods=['PATCH'])
@login_required
def update_occurrence(occurrence_id):
    data = request.get_json(silent=True)
    if data is None:
        raise AppError('JSON payload is required.', 400)
    return jsonify(svc_update_occurrence(g.current_user.id, occurrence_id, data))


@bp.route('/api/scheduler/occurrences/<int:occurrence_id>/complete', methods=['POST'])
@login_required
def complete_occurrence(occurrence_id):
    return jsonify(svc_update_occurrence_status(g.current_user.id, occurrence_id, 'Completed'))


@bp.route('/api/scheduler/occurrences/<int:occurrence_id>/skip', methods=['POST'])
@login_required
def skip_occurrence(occurrence_id):
    return jsonify(svc_update_occurrence_status(g.current_user.id, occurrence_id, 'Skipped'))


@bp.route('/api/scheduler/occurrences/<int:occurrence_id>/reset', methods=['POST'])
@login_required
def reset_occurrence(occurrence_id):
    return jsonify(svc_update_occurrence_status(g.current_user.id, occurrence_id, 'Pending'))


@bp.route('/api/scheduler/meals/weekly', methods=['GET'])
@login_required
def weekly_meal_plan():
    return jsonify(svc_get_weekly_meal_plan(g.current_user.id, request.args.get('week_start')))
