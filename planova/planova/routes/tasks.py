from datetime import datetime, time
from flask import Blueprint, jsonify, request, g
from sqlalchemy import case, func, or_
from .. import db
from ..models import Task
from ..routes.auth import login_required

bp = Blueprint('tasks', __name__)

VALID_PRIORITIES = ('Critical', 'High', 'Medium', 'Low')
PRIORITY_LABELS = {'Critical': 'P1', 'High': 'P2', 'Medium': 'P3', 'Low': 'P4'}
PRIORITY_ORDER = {'Critical': 1, 'High': 2, 'Medium': 3, 'Low': 4}
PRIORITY_WEIGHTS = {'Critical': 400, 'High': 300, 'Medium': 200, 'Low': 100}
VALID_STATUSES = ('Pending', 'In Progress', 'Completed', 'Overdue')
DEFAULT_CATEGORIES = ('Academics', 'Personal', 'Work', 'Projects', 'Health', 'Other')


def compute_urgency_score(task: Task, now: datetime | None = None) -> int:
    """
    Compute a predictable urgency score combining task priority and deadline proximity.

    - Completed tasks receive -1000 so active tasks always rank ahead of finished ones.
    - Base priority weight: Critical=400, High=300, Medium=200, Low=100.
    - Deadline proximity bonus (active tasks):
        * Overdue (< now):       +350
        * Due within 24 hours:   +250
        * Due within 3 days:     +150
        * Due within 7 days:     +75
        * Due later (> 7 days):  +20
        * No deadline:           +0
    """
    if task.status == 'Completed':
        return -1000

    now = now or datetime.now()
    score = PRIORITY_WEIGHTS.get(task.priority, 200)

    if task.deadline:
        delta_hours = (task.deadline - now).total_seconds() / 3600.0
        if delta_hours < 0:
            score += 350
        elif delta_hours <= 24:
            score += 250
        elif delta_hours <= 72:
            score += 150
        elif delta_hours <= 168:
            score += 75
        else:
            score += 20

    return score


def _parse_datetime(val, end_of_day_if_date_only=False):
    """Parse ISO date or datetime string safely; return None if empty."""
    if not val:
        return None
    text = str(val).strip()
    if not text:
        return None
    if len(text) == 10:  # YYYY-MM-DD
        parsed_date = datetime.strptime(text, '%Y-%m-%d').date()
        return datetime.combine(parsed_date, time(23, 59, 59) if end_of_day_if_date_only else time.min)
    return datetime.fromisoformat(text)


def _normalize_category(val) -> str:
    cat = (val or '').strip()
    if not cat:
        return 'Other'
    return cat[:60]


def task_to_dict(task: Task, now: datetime | None = None):
    """Convert a Task model to a JSON-serializable dict."""
    now = now or datetime.now()
    is_overdue = bool(task.deadline and task.deadline < now and task.status != 'Completed')
    return {
        'id': task.id,
        'title': task.title,
        'description': task.description,
        'created_at': task.created_at.isoformat() if task.created_at else None,
        'updated_at': task.updated_at.isoformat() if task.updated_at else None,
        'completed_at': task.completed_at.isoformat() if task.completed_at else None,
        'start_date': task.start_date.isoformat() if task.start_date else None,
        'deadline': task.deadline.isoformat() if task.deadline else None,
        'status': task.status,
        'priority': task.priority,
        'priority_code': PRIORITY_LABELS.get(task.priority, 'P3'),
        'category': task.category or 'Other',
        'urgency_score': compute_urgency_score(task, now),
        'is_overdue': is_overdue,
        'urgency': task.urgency,
        'importance': task.importance,
        'recurrence_rule': task.recurrence_rule,
        'goal_id': task.goal_id,
    }


@bp.route('/categories', methods=['GET'])
@login_required
def list_categories():
    """Return default categories plus any custom categories used by the user."""
    rows = (
        db.session.query(Task.category)
        .filter(Task.user_id == g.current_user.id, Task.category.isnot(None))
        .distinct()
        .all()
    )
    categories = list(DEFAULT_CATEGORIES)
    seen = {c.lower() for c in categories}
    custom = []
    for (cat,) in rows:
        cleaned = (cat or '').strip()
        if cleaned and cleaned.lower() not in seen:
            seen.add(cleaned.lower())
            custom.append(cleaned)
    custom.sort(key=str.lower)
    return jsonify(categories + custom)


@bp.route('/', methods=['GET'])
@login_required
def list_tasks():
    """List tasks with status, priority, category, search, date-wise filtering & smart sorting."""
    user_id = g.current_user.id
    query = Task.query.filter_by(user_id=user_id)

    now = datetime.now()
    today_start = datetime.combine(now.date(), time.min)
    today_end = datetime.combine(now.date(), time(23, 59, 59))

    # --- Quick / Date-wise presets ------------------------------------
    preset = (request.args.get('filter') or '').strip().lower()
    if preset == 'today':
        query = query.filter(
            or_(
                (Task.deadline >= today_start) & (Task.deadline <= today_end),
                (Task.deadline.is_(None)) & (Task.start_date >= today_start) & (Task.start_date <= today_end),
            )
        )
    elif preset == 'upcoming':
        query = query.filter(Task.deadline >= today_start, Task.status != 'Completed')
    elif preset == 'overdue':
        query = query.filter(Task.deadline < now, Task.status != 'Completed')
    elif preset == 'completed':
        query = query.filter(Task.status == 'Completed')
    elif preset == 'high_priority':
        query = query.filter(Task.priority.in_(['Critical', 'High']))

    # --- Explicit date-range filter (from_date / to_date) -------------
    from_date = request.args.get('from_date')
    to_date = request.args.get('to_date')
    if from_date:
        try:
            start_dt = _parse_datetime(from_date, end_of_day_if_date_only=False)
            query = query.filter(
                or_(
                    Task.deadline >= start_dt,
                    (Task.deadline.is_(None)) & (Task.start_date >= start_dt),
                )
            )
        except ValueError:
            return jsonify({'error': 'Invalid from_date format (expected YYYY-MM-DD)'}), 400
    if to_date:
        try:
            end_dt = _parse_datetime(to_date, end_of_day_if_date_only=True)
            query = query.filter(
                or_(
                    Task.deadline <= end_dt,
                    (Task.deadline.is_(None)) & (Task.start_date <= end_dt),
                )
            )
        except ValueError:
            return jsonify({'error': 'Invalid to_date format (expected YYYY-MM-DD)'}), 400

    # --- Attribute filters --------------------------------------------
    status = request.args.get('status')
    if status:
        query = query.filter_by(status=status)

    priority = request.args.get('priority')
    if priority:
        query = query.filter_by(priority=priority)

    category = (request.args.get('category') or '').strip()
    if category:
        query = query.filter(func.lower(func.coalesce(Task.category, 'Other')) == category.lower())

    search = request.args.get('search')
    if search:
        like = f"%{search.strip()}%"
        query = query.filter(Task.title.ilike(like) | Task.description.ilike(like))

    # --- Smart Sorting ------------------------------------------------
    sort = (request.args.get('sort') or 'created_at').strip()
    direction = (request.args.get('dir') or 'desc').strip().lower()

    if sort == 'urgency':
        tasks = query.all()
        tasks.sort(
            key=lambda t: (
                -compute_urgency_score(t, now),
                t.deadline or datetime.max,
                -(t.created_at.timestamp() if t.created_at else 0),
            )
        )
        return jsonify([task_to_dict(t, now) for t in tasks])

    rank_expr = case(PRIORITY_ORDER, value=Task.priority, else_=99)
    if sort == 'priority':
        primary = rank_expr.desc() if direction == 'desc' else rank_expr.asc()
        query = query.order_by(primary, Task.deadline.is_(None), Task.deadline.asc(), Task.created_at.desc())
    elif sort == 'deadline':
        col = Task.deadline.desc() if direction == 'desc' else Task.deadline.asc()
        query = query.order_by(Task.deadline.is_(None), col, rank_expr.asc())
    elif sort == 'updated_at':
        ts_expr = func.coalesce(Task.updated_at, Task.created_at)
        query = query.order_by(ts_expr.asc() if direction == 'asc' else ts_expr.desc())
    elif sort in {'created_at', 'status'}:
        column = getattr(Task, sort)
        query = query.order_by(column.asc() if direction == 'asc' else column.desc())
    else:
        query = query.order_by(Task.created_at.desc())

    tasks = query.all()
    return jsonify([task_to_dict(t, now) for t in tasks])


@bp.route('/', methods=['POST'])
@login_required
def create_task():
    """Create a new task with validated priority, category, and dates."""
    data = request.get_json(silent=True) or {}
    title = (data.get('title') or '').strip()
    if not title:
        return jsonify({'error': 'title is required'}), 400

    priority = data.get('priority') or 'Medium'
    if priority not in VALID_PRIORITIES:
        return jsonify({'error': f'priority must be one of {", ".join(VALID_PRIORITIES)}'}), 400

    status = data.get('status') or 'Pending'
    if status not in VALID_STATUSES:
        return jsonify({'error': f'status must be one of {", ".join(VALID_STATUSES)}'}), 400

    try:
        start_date = _parse_datetime(data.get('start_date'), end_of_day_if_date_only=False)
        deadline = _parse_datetime(data.get('deadline'), end_of_day_if_date_only=True)
    except ValueError:
        return jsonify({'error': 'Invalid date format (expected ISO date or datetime)'}), 400

    if start_date and deadline and deadline < start_date:
        return jsonify({'error': 'Deadline cannot be earlier than start date'}), 400

    now = datetime.now()
    task = Task(
        user_id=g.current_user.id,
        title=title,
        description=(data.get('description') or '').strip() or None,
        start_date=start_date,
        deadline=deadline,
        status=status,
        priority=priority,
        category=_normalize_category(data.get('category')),
        updated_at=now,
        completed_at=now if status == 'Completed' else None,
        urgency=bool(data.get('urgency', False)),
        importance=bool(data.get('importance', False)),
        recurrence_rule=data.get('recurrence_rule'),
        goal_id=data.get('goal_id'),
    )
    db.session.add(task)
    db.session.commit()
    return jsonify(task_to_dict(task, now)), 201


@bp.route('/<int:task_id>', methods=['PATCH'])
@login_required
def update_task(task_id):
    """Partially update an existing task owned by the current user."""
    task = Task.query.filter_by(id=task_id, user_id=g.current_user.id).first_or_404()
    data = request.get_json(silent=True) or {}

    if 'title' in data:
        title = (data['title'] or '').strip()
        if not title:
            return jsonify({'error': 'title cannot be empty'}), 400
        task.title = title
    if 'description' in data:
        task.description = (data['description'] or '').strip() or None

    new_start = task.start_date
    new_deadline = task.deadline
    if 'start_date' in data:
        try:
            new_start = _parse_datetime(data['start_date'], end_of_day_if_date_only=False)
        except ValueError:
            return jsonify({'error': 'Invalid start_date format'}), 400
    if 'deadline' in data:
        try:
            new_deadline = _parse_datetime(data['deadline'], end_of_day_if_date_only=True)
        except ValueError:
            return jsonify({'error': 'Invalid deadline format'}), 400

    if new_start and new_deadline and new_deadline < new_start:
        return jsonify({'error': 'Deadline cannot be earlier than start date'}), 400
    task.start_date = new_start
    task.deadline = new_deadline

    now = datetime.now()
    if 'status' in data:
        if data['status'] not in VALID_STATUSES:
            return jsonify({'error': f'status must be one of {", ".join(VALID_STATUSES)}'}), 400
        new_status = data['status']
        if new_status == 'Completed' and task.status != 'Completed':
            task.completed_at = now
        elif new_status != 'Completed':
            task.completed_at = None
        task.status = new_status

    if 'priority' in data:
        if data['priority'] not in VALID_PRIORITIES:
            return jsonify({'error': f'priority must be one of {", ".join(VALID_PRIORITIES)}'}), 400
        task.priority = data['priority']
    if 'category' in data:
        task.category = _normalize_category(data['category'])
    if 'urgency' in data:
        task.urgency = bool(data['urgency'])
    if 'importance' in data:
        task.importance = bool(data['importance'])
    if 'recurrence_rule' in data:
        task.recurrence_rule = data['recurrence_rule']
    if 'goal_id' in data:
        task.goal_id = data['goal_id']

    task.updated_at = now
    db.session.commit()
    return jsonify(task_to_dict(task, now))


@bp.route('/<int:task_id>', methods=['DELETE'])
@login_required
def delete_task(task_id):
    """Delete a task owned by the current user."""
    task = Task.query.filter_by(id=task_id, user_id=g.current_user.id).first_or_404()
    db.session.delete(task)
    db.session.commit()
    return jsonify({'message': f'Task {task_id} deleted'}), 200
