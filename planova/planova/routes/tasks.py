from flask import Blueprint, jsonify, request, g
from datetime import datetime
from ..models import Task
from ..routes.auth import login_required

bp = Blueprint('tasks', __name__)

# ----------------------------------------------------------------------
# Helper: convert a Task model to a JSON‑serialisable dict
# ----------------------------------------------------------------------
def task_to_dict(task: Task):
    return {
        'id': task.id,
        'title': task.title,
        'description': task.description,
        'created_at': task.created_at.isoformat() if task.created_at else None,
        'start_date': task.start_date.isoformat() if task.start_date else None,
        'deadline': task.deadline.isoformat() if task.deadline else None,
        'status': task.status,
        'priority': task.priority,
        'urgency': task.urgency,
        'importance': task.importance,
        'recurrence_rule': task.recurrence_rule,
        'goal_id': task.goal_id,
    }

# ----------------------------------------------------------------------
# GET /api/tasks – list tasks (supports simple filtering & sorting)
# ----------------------------------------------------------------------
@bp.route('/', methods=['GET'])
@login_required
def list_tasks():
    user_id = g.current_user.id
    query = Task.query.filter_by(user_id=user_id)

    # --- Filtering ----------------------------------------------------
    status = request.args.get('status')
    if status:
        query = query.filter_by(status=status)
    priority = request.args.get('priority')
    if priority:
        query = query.filter_by(priority=priority)
    search = request.args.get('search')
    if search:
        like = f"%{search}%"
        query = query.filter(Task.title.ilike(like) | Task.description.ilike(like))

    # --- Sorting ------------------------------------------------------
    sort = request.args.get('sort')  # e.g. "deadline", "priority", "created_at"
    if sort in {'deadline', 'priority', 'created_at', 'status'}:
        direction = request.args.get('dir', 'asc')
        column = getattr(Task, sort)
        if direction == 'desc':
            column = column.desc()
        query = query.order_by(column)
    else:
        # default ordering: newest first
        query = query.order_by(Task.created_at.desc())

    tasks = query.all()
    return jsonify([task_to_dict(t) for t in tasks])

# ----------------------------------------------------------------------
# POST /api/tasks – create a new task
# ----------------------------------------------------------------------
@bp.route('/', methods=['POST'])
@login_required
def create_task():
    data = request.get_json() or {}
    title = data.get('title')
    if not title:
        return jsonify({'error': 'title is required'}), 400

    # Optional fields – we accept ISO‑8601 strings for dates
    def parse_dt(val):
        if not val:
            return None
        try:
            return datetime.fromisoformat(val)
        except ValueError:
            return None

    task = Task(
        user_id=g.current_user.id,
        title=title,
        description=data.get('description'),
        start_date=parse_dt(data.get('start_date')),
        deadline=parse_dt(data.get('deadline')),
        status=data.get('status', 'Pending'),
        priority=data.get('priority', 'Medium'),
        urgency=bool(data.get('urgency', False)),
        importance=bool(data.get('importance', False)),
        recurrence_rule=data.get('recurrence_rule'),
        goal_id=data.get('goal_id')
    )
    from .. import db
    db.session.add(task)
    db.session.commit()
    return jsonify(task_to_dict(task)), 201

# ----------------------------------------------------------------------
# PATCH /api/tasks/<int:task_id> – update fields of an existing task
# ----------------------------------------------------------------------
@bp.route('/<int:task_id>', methods=['PATCH'])
@login_required
def update_task(task_id):
    task = Task.query.filter_by(id=task_id, user_id=g.current_user.id).first_or_404()
    data = request.get_json() or {}

    # Update only provided fields
    if 'title' in data:
        task.title = data['title']
    if 'description' in data:
        task.description = data['description']
    if 'start_date' in data:
        task.start_date = datetime.fromisoformat(data['start_date']) if data['start_date'] else None
    if 'deadline' in data:
        task.deadline = datetime.fromisoformat(data['deadline']) if data['deadline'] else None
    if 'status' in data:
        task.status = data['status']
    if 'priority' in data:
        task.priority = data['priority']
    if 'urgency' in data:
        task.urgency = bool(data['urgency'])
    if 'importance' in data:
        task.importance = bool(data['importance'])
    if 'recurrence_rule' in data:
        task.recurrence_rule = data['recurrence_rule']
    if 'goal_id' in data:
        task.goal_id = data['goal_id']

    from .. import db
    db.session.commit()
    return jsonify(task_to_dict(task))

# ----------------------------------------------------------------------
# DELETE /api/tasks/<int:task_id> – remove a task
# ----------------------------------------------------------------------
@bp.route('/<int:task_id>', methods=['DELETE'])
@login_required
def delete_task(task_id):
    task = Task.query.filter_by(id=task_id, user_id=g.current_user.id).first_or_404()
    from .. import db
    db.session.delete(task)
    db.session.commit()
    return jsonify({'message': f'Task {task_id} deleted'}), 200
