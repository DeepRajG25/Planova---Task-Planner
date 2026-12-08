from datetime import datetime, time, timedelta
from sqlalchemy import case, func, or_
from .. import db
from ..errors import AppError
from ..models import Goal, Task
from ..validators import parse_iso_datetime, sanitize_text
from .notification_service import notify_task_completion_milestone

VALID_PRIORITIES = ('Critical', 'High', 'Medium', 'Low')
PRIORITY_LABELS = {'Critical': 'P1', 'High': 'P2', 'Medium': 'P3', 'Low': 'P4'}
PRIORITY_ORDER = {'Critical': 1, 'High': 2, 'Medium': 3, 'Low': 4}
PRIORITY_WEIGHTS = {'Critical': 400, 'High': 300, 'Medium': 200, 'Low': 100}
VALID_STATUSES = ('Pending', 'In Progress', 'Completed', 'Overdue')
DEFAULT_CATEGORIES = ('Academics', 'Personal', 'Work', 'Projects', 'Health', 'Other')


def compute_urgency_score(task: Task, now: datetime | None = None) -> int:
    """Compute a predictable urgency score combining task priority and deadline proximity."""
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


def normalize_category(val) -> str:
    cat = sanitize_text(val or '', max_length=60, allow_newlines=False)
    return cat or 'Other'


def task_to_dict(task: Task, now: datetime | None = None) -> dict:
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


def _validate_goal_ownership(user_id: int, goal_id):
    if goal_id is None:
        return None
    goal = Goal.query.filter_by(id=goal_id, user_id=user_id).first()
    if not goal:
        raise AppError('Referenced goal does not exist', 400)
    return goal.id


def list_categories(user_id: int) -> list[str]:
    rows = (
        db.session.query(Task.category)
        .filter(Task.user_id == user_id, Task.category.isnot(None))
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
    return categories + custom


def list_tasks(user_id: int, args) -> list[dict]:
    """Filter and sort tasks belonging to user_id."""
    query = Task.query.filter_by(user_id=user_id)
    now = datetime.now()
    today_start = datetime.combine(now.date(), time.min)
    today_end = datetime.combine(now.date(), time(23, 59, 59))

    preset = (args.get('filter') or '').strip().lower()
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
        query = query.filter(Task.deadline.isnot(None), Task.deadline < now, Task.status != 'Completed')
    elif preset == 'completed':
        query = query.filter(Task.status == 'Completed')
    elif preset == 'high_priority':
        query = query.filter(Task.priority.in_(['Critical', 'High']))

    from_date = args.get('from_date')
    to_date = args.get('to_date')
    if from_date:
        try:
            start_dt = parse_iso_datetime(from_date, end_of_day_if_date_only=False)
            query = query.filter(
                or_(
                    Task.deadline >= start_dt,
                    (Task.deadline.is_(None)) & (Task.start_date >= start_dt),
                )
            )
        except ValueError:
            raise AppError('Invalid from_date format (expected YYYY-MM-DD)', 400)
    if to_date:
        try:
            end_dt = parse_iso_datetime(to_date, end_of_day_if_date_only=True)
            query = query.filter(
                or_(
                    Task.deadline <= end_dt,
                    (Task.deadline.is_(None)) & (Task.start_date <= end_dt),
                )
            )
        except ValueError:
            raise AppError('Invalid to_date format (expected YYYY-MM-DD)', 400)

    status = args.get('status')
    if status:
        query = query.filter_by(status=status)

    priority = args.get('priority')
    if priority:
        query = query.filter_by(priority=priority)

    category = (args.get('category') or '').strip()
    if category:
        query = query.filter(func.lower(func.coalesce(Task.category, 'Other')) == category.lower())

    search = args.get('search')
    if search:
        like = f"%{search.strip()}%"
        query = query.filter(Task.title.ilike(like) | Task.description.ilike(like))

    sort = (args.get('sort') or 'created_at').strip()
    direction = (args.get('dir') or 'desc').strip().lower()

    if sort == 'urgency':
        tasks = query.all()
        tasks.sort(
            key=lambda t: (
                -compute_urgency_score(t, now),
                t.deadline or datetime.max,
                -(t.created_at.timestamp() if t.created_at else 0),
            )
        )
        return [task_to_dict(t, now) for t in tasks]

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

    return [task_to_dict(t, now) for t in query.all()]


def create_task(user_id: int, data: dict) -> dict:
    title = sanitize_text(data.get('title') or '', max_length=200, allow_newlines=False)
    if not title:
        raise AppError('title is required', 400)

    priority = data.get('priority') or 'Medium'
    if priority not in VALID_PRIORITIES:
        raise AppError(f'priority must be one of {", ".join(VALID_PRIORITIES)}', 400)

    status = data.get('status') or 'Pending'
    if status not in VALID_STATUSES:
        raise AppError(f'status must be one of {", ".join(VALID_STATUSES)}', 400)

    raw_deadline = data.get('deadline')
    raw_deadline_time = sanitize_text(data.get('deadline_time'), max_length=20, allow_newlines=False)
    if raw_deadline_time and not raw_deadline:
        raise AppError('Please select a deadline date before setting a deadline time.', 400)
    if isinstance(raw_deadline, str) and raw_deadline.strip() and ('T' not in raw_deadline and '-' not in raw_deadline and ':' in raw_deadline):
        raise AppError('Please select a deadline date before setting a deadline time.', 400)

    try:
        start_date = parse_iso_datetime(data.get('start_date'), end_of_day_if_date_only=False)
        deadline = parse_iso_datetime(raw_deadline, end_of_day_if_date_only=True)
    except ValueError:
        raise AppError('Invalid date format (expected ISO date or datetime)', 400)

    if start_date and deadline and deadline < start_date:
        raise AppError('Deadline cannot be earlier than start date', 400)

    goal_id = _validate_goal_ownership(user_id, data.get('goal_id'))
    description = sanitize_text(data.get('description') or '', max_length=2000) or None

    now = datetime.now()
    task = Task(
        user_id=user_id,
        title=title,
        description=description,
        start_date=start_date,
        deadline=deadline,
        status=status,
        priority=priority,
        category=normalize_category(data.get('category')),
        updated_at=now,
        completed_at=now if status == 'Completed' else None,
        urgency=bool(data.get('urgency', False)),
        importance=bool(data.get('importance', False)),
        recurrence_rule=sanitize_text(data.get('recurrence_rule'), max_length=100, allow_newlines=False) or None,
        goal_id=goal_id,
    )
    db.session.add(task)
    db.session.commit()
    if status == 'Completed':
        notify_task_completion_milestone(user_id)
    return task_to_dict(task, now)


def update_task(user_id: int, task_id: int, data: dict) -> dict:
    task = Task.query.filter_by(id=task_id, user_id=user_id).first_or_404()

    if 'title' in data:
        title = sanitize_text(data['title'] or '', max_length=200, allow_newlines=False)
        if not title:
            raise AppError('title cannot be empty', 400)
        task.title = title
    if 'description' in data:
        task.description = sanitize_text(data['description'] or '', max_length=2000) or None

    new_start = task.start_date
    new_deadline = task.deadline
    if 'start_date' in data:
        try:
            new_start = parse_iso_datetime(data['start_date'], end_of_day_if_date_only=False)
        except ValueError:
            raise AppError('Invalid start_date format', 400)
    if 'deadline_time' in data and sanitize_text(data.get('deadline_time'), max_length=20, allow_newlines=False):
        if 'deadline' in data and not data.get('deadline'):
            raise AppError('Please select a deadline date before setting a deadline time.', 400)
        if 'deadline' not in data and not task.deadline:
            raise AppError('Please select a deadline date before setting a deadline time.', 400)
    if 'deadline' in data:
        raw_dl = data['deadline']
        if isinstance(raw_dl, str) and raw_dl.strip() and ('T' not in raw_dl and '-' not in raw_dl and ':' in raw_dl):
            raise AppError('Please select a deadline date before setting a deadline time.', 400)
        try:
            new_deadline = parse_iso_datetime(raw_dl, end_of_day_if_date_only=True)
        except ValueError:
            raise AppError('Invalid deadline format', 400)

    if new_start and new_deadline and new_deadline < new_start:
        raise AppError('Deadline cannot be earlier than start date', 400)
    task.start_date = new_start
    task.deadline = new_deadline

    now = datetime.now()
    became_completed = False
    if 'status' in data:
        if data['status'] not in VALID_STATUSES:
            raise AppError(f'status must be one of {", ".join(VALID_STATUSES)}', 400)
        new_status = data['status']
        if new_status == 'Completed' and task.status != 'Completed':
            task.completed_at = now
            became_completed = True
        elif new_status != 'Completed':
            task.completed_at = None
        task.status = new_status

    if 'priority' in data:
        if data['priority'] not in VALID_PRIORITIES:
            raise AppError(f'priority must be one of {", ".join(VALID_PRIORITIES)}', 400)
        task.priority = data['priority']
    if 'category' in data:
        task.category = normalize_category(data['category'])
    if 'urgency' in data:
        task.urgency = bool(data['urgency'])
    if 'importance' in data:
        task.importance = bool(data['importance'])
    if 'recurrence_rule' in data:
        task.recurrence_rule = sanitize_text(data['recurrence_rule'], max_length=100, allow_newlines=False) or None
    if 'goal_id' in data:
        task.goal_id = _validate_goal_ownership(user_id, data['goal_id'])

    task.updated_at = now
    db.session.commit()
    if became_completed:
        notify_task_completion_milestone(user_id)
    return task_to_dict(task, now)


def delete_task(user_id: int, task_id: int) -> None:
    task = Task.query.filter_by(id=task_id, user_id=user_id).first_or_404()
    db.session.delete(task)
    db.session.commit()


def get_dashboard_summary(user_id: int) -> dict:
    """Compute dashboard statistics, focus list, upcoming deadlines, priority breakdown, and weekly completions."""
    now = datetime.now()
    all_tasks = Task.query.filter_by(user_id=user_id).all()

    total = len(all_tasks)
    completed = sum(1 for t in all_tasks if t.status == 'Completed')
    pending = total - completed
    overdue = sum(1 for t in all_tasks if t.deadline and t.deadline < now and t.status != 'Completed')
    critical_active = sum(1 for t in all_tasks if t.priority == 'Critical' and t.status != 'Completed')
    high_active = sum(1 for t in all_tasks if t.priority == 'High' and t.status != 'Completed')

    priority_distribution = {}
    for level in VALID_PRIORITIES:
        matching = [t for t in all_tasks if t.priority == level]
        active_cnt = sum(1 for t in matching if t.status != 'Completed')
        priority_distribution[level] = {
            'total': len(matching),
            'active': active_cnt,
            'completed': len(matching) - active_cnt,
        }

    upcoming_raw = [t for t in all_tasks if t.status != 'Completed' and t.deadline is not None]
    upcoming_raw.sort(key=lambda t: t.deadline)
    upcoming_deadlines = []
    for t in upcoming_raw[:5]:
        item = task_to_dict(t, now)
        hours_left = (t.deadline - now).total_seconds() / 3600.0
        item['approaching'] = hours_left <= 48
        upcoming_deadlines.append(item)

    active_tasks = [t for t in all_tasks if t.status != 'Completed']
    active_tasks.sort(
        key=lambda t: (
            -compute_urgency_score(t, now),
            t.deadline or datetime.max,
            -(t.created_at.timestamp() if t.created_at else 0),
        )
    )
    todays_focus = [task_to_dict(t, now) for t in active_tasks[:5]]

    days = []
    counts = []
    completion_expr = func.coalesce(Task.completed_at, Task.updated_at, Task.deadline, Task.created_at)
    for i in range(6, -1, -1):
        day = (now - timedelta(days=i)).date()
        day_start = datetime.combine(day, time.min)
        day_end = day_start + timedelta(days=1)
        cnt = Task.query.filter(
            Task.user_id == user_id,
            Task.status == 'Completed',
            completion_expr >= day_start,
            completion_expr < day_end,
        ).count()
        days.append(day.strftime('%a'))
        counts.append(cnt)

    return {
        'total_tasks': total,
        'completed_tasks': completed,
        'pending_tasks': pending,
        'overdue_tasks': overdue,
        'critical_tasks': critical_active,
        'high_tasks': high_active,
        'priority_distribution': priority_distribution,
        'upcoming_deadlines': upcoming_deadlines,
        'todays_focus': todays_focus,
        'weekly': {
            'labels': days,
            'data': counts,
            'total_completed_last_7_days': sum(counts),
        },
    }
