import calendar as py_calendar
import uuid
from datetime import date, datetime, time, timedelta
from sqlalchemy import case, func, or_
from .. import db
from ..errors import AppError
from ..models import Goal, Task
from ..validators import parse_iso_datetime, sanitize_text
from .calendar_service import get_user_now
from .notification_service import notify_task_completion_milestone

VALID_PRIORITIES = ('Critical', 'High', 'Medium', 'Low')
PRIORITY_LABELS = {'Critical': 'P1', 'High': 'P2', 'Medium': 'P3', 'Low': 'P4'}
PRIORITY_ORDER = {'Critical': 1, 'High': 2, 'Medium': 3, 'Low': 4}
PRIORITY_WEIGHTS = {'Critical': 400, 'High': 300, 'Medium': 200, 'Low': 100}
VALID_STATUSES = ('Pending', 'In Progress', 'Completed', 'Overdue')
DEFAULT_CATEGORIES = ('Academics', 'Personal', 'Work', 'Projects', 'Health', 'Other')
VALID_RECURRENCE_RULES = ('daily', 'weekly', 'monthly')
RECURRENCE_LABELS = {'daily': 'Daily', 'weekly': 'Weekly', 'monthly': 'Monthly'}


def normalize_recurrence_rule(val) -> str | None:
    """Normalize an optional recurrence setting to None, 'daily', 'weekly', or 'monthly'."""
    cleaned = sanitize_text(val or '', max_length=40, allow_newlines=False).lower()
    if not cleaned or cleaned in ('none', 'does not repeat', 'never'):
        return None
    if cleaned not in VALID_RECURRENCE_RULES:
        raise AppError('Repeat setting must be none, daily, weekly, or monthly', 400)
    return cleaned


def _add_months_anchored(base_date: date, anchor_day: int, months: int) -> date:
    total_months = base_date.year * 12 + (base_date.month - 1) + months
    target_year, zero_month = divmod(total_months, 12)
    target_month = zero_month + 1
    max_day = py_calendar.monthrange(target_year, target_month)[1]
    return date(target_year, target_month, min(anchor_day, max_day))


def next_recurrence_date(current_date: date, anchor_date: date, rule: str) -> date:
    """Compute the single immediately following occurrence date, clamping month-end days safely."""
    if rule == 'daily':
        return current_date + timedelta(days=1)
    if rule == 'weekly':
        return current_date + timedelta(days=7)
    if rule == 'monthly':
        return _add_months_anchored(current_date, anchor_date.day, 1)
    raise ValueError(f'Unsupported recurrence rule: {rule}')


def next_future_recurrence_date(current_date: date, anchor_date: date, rule: str, after_date: date) -> date:
    """Compute the first occurrence strictly after max(current_date, after_date) in O(1)."""
    cutoff = max(current_date, after_date)
    if rule == 'daily':
        return cutoff + timedelta(days=1)
    if rule == 'weekly':
        if current_date >= cutoff:
            return current_date + timedelta(days=7)
        weeks = ((cutoff - current_date).days // 7) + 1
        return current_date + timedelta(days=7 * weeks)
    if rule == 'monthly':
        months_diff = (cutoff.year - current_date.year) * 12 + (cutoff.month - current_date.month)
        step = max(1, months_diff)
        candidate = _add_months_anchored(current_date, anchor_date.day, step)
        if candidate <= cutoff:
            candidate = _add_months_anchored(current_date, anchor_date.day, step + 1)
        return candidate
    return next_recurrence_date(current_date, anchor_date, rule)


def latest_elapsed_recurrence_date(current_date: date, anchor_date: date, rule: str, up_to_date: date) -> date:
    """Return the latest scheduled occurrence <= up_to_date without creating intermediate duplicates."""
    if rule == 'daily':
        return max(current_date, up_to_date)
    if rule == 'weekly':
        if up_to_date <= current_date:
            return current_date
        weeks = (up_to_date - current_date).days // 7
        return current_date + timedelta(days=7 * weeks)
    if rule == 'monthly':
        if up_to_date <= current_date:
            return current_date
        months_diff = (up_to_date.year - current_date.year) * 12 + (up_to_date.month - current_date.month)
        candidate = _add_months_anchored(current_date, anchor_date.day, months_diff)
        if candidate > up_to_date and months_diff > 0:
            candidate = _add_months_anchored(current_date, anchor_date.day, months_diff - 1)
        return candidate
    return current_date


def _task_scheduled_date(task: Task, fallback_date: date) -> date:
    if task.deadline:
        return task.deadline.date()
    if task.start_date:
        return task.start_date.date()
    return task.recurrence_anchor_date or (task.created_at.date() if task.created_at else fallback_date)


def _shift_task_dates(task: Task, target_primary_date: date) -> tuple[datetime | None, datetime | None]:
    """Shift start_date and deadline onto target_primary_date while preserving times and day span."""
    if task.deadline is not None:
        new_deadline = datetime.combine(target_primary_date, task.deadline.time())
        if task.start_date is not None:
            span_days = (task.deadline.date() - task.start_date.date()).days
            new_start = datetime.combine(target_primary_date - timedelta(days=span_days), task.start_date.time())
        else:
            new_start = None
        return new_start, new_deadline

    if task.start_date is not None:
        return datetime.combine(target_primary_date, task.start_date.time()), None

    return datetime.combine(target_primary_date, time.min), None


def _spawn_next_occurrence_for_completed(task: Task, user_today: date, now: datetime) -> Task | None:
    """Generate the next Pending occurrence for a completed recurring task at most once."""
    rule = normalize_recurrence_rule(task.recurrence_rule)
    if not rule or task.recurrence_spawned:
        return None

    series_id = task.recurrence_series_id or str(uuid.uuid4())
    task.recurrence_series_id = series_id

    existing_active = Task.query.filter(
        Task.user_id == task.user_id,
        Task.recurrence_series_id == series_id,
        Task.status != 'Completed',
        Task.id != task.id,
    ).first()
    if existing_active:
        task.recurrence_spawned = True
        return None

    base_date = _task_scheduled_date(task, user_today)
    anchor_date = task.recurrence_anchor_date or base_date
    task.recurrence_anchor_date = anchor_date

    next_date = next_future_recurrence_date(base_date, anchor_date, rule, user_today)
    new_start, new_deadline = _shift_task_dates(task, next_date)

    duplicate_on_date = Task.query.filter(
        Task.user_id == task.user_id,
        Task.recurrence_series_id == series_id,
        Task.id != task.id,
        Task.deadline == new_deadline,
        Task.start_date == new_start,
    ).first()
    if duplicate_on_date:
        task.recurrence_spawned = True
        return None

    next_task = Task(
        user_id=task.user_id,
        title=task.title,
        description=task.description,
        start_date=new_start,
        deadline=new_deadline,
        status='Pending',
        priority=task.priority,
        category=task.category,
        updated_at=now,
        completed_at=None,
        urgency=task.urgency,
        importance=task.importance,
        recurrence_rule=rule,
        recurrence_series_id=series_id,
        recurrence_anchor_date=anchor_date,
        recurrence_spawned=False,
        goal_id=task.goal_id,
    )
    task.recurrence_spawned = True
    db.session.add(next_task)
    return next_task


def sync_recurring_tasks(user_id: int, tz_override: str | None = None) -> None:
    """Advance incomplete recurring tasks whose period ended without duplicating completed history."""
    recurring = Task.query.filter(
        Task.user_id == user_id,
        Task.recurrence_rule.isnot(None),
    ).all()
    if not recurring:
        return

    user_now = get_user_now(user_id, tz_override=tz_override)
    user_today = user_now.date()
    changed = False

    active_series_ids = {
        t.recurrence_series_id
        for t in recurring
        if t.recurrence_series_id and t.status != 'Completed'
    }

    for task in recurring:
        try:
            rule = normalize_recurrence_rule(task.recurrence_rule)
        except AppError:
            continue
        if not rule:
            continue

        if not task.recurrence_series_id:
            task.recurrence_series_id = str(uuid.uuid4())
            changed = True

        base_date = _task_scheduled_date(task, user_today)
        anchor_date = task.recurrence_anchor_date or base_date
        if task.recurrence_anchor_date is None:
            task.recurrence_anchor_date = anchor_date
            changed = True

        if task.status != 'Completed':
            next_period = next_recurrence_date(base_date, anchor_date, rule)
            if user_today >= next_period:
                latest_slot = latest_elapsed_recurrence_date(base_date, anchor_date, rule, user_today)
                if latest_slot > base_date:
                    new_start, new_deadline = _shift_task_dates(task, latest_slot)
                    task.start_date = new_start
                    task.deadline = new_deadline
                    if task.status == 'Overdue':
                        task.status = 'Pending'
                    task.updated_at = user_now
                    changed = True
        elif not task.recurrence_spawned and task.recurrence_series_id not in active_series_ids:
            next_period = next_recurrence_date(base_date, anchor_date, rule)
            if user_today >= next_period:
                spawned = _spawn_next_occurrence_for_completed(task, user_today, user_now)
                if spawned:
                    active_series_ids.add(task.recurrence_series_id)
                    changed = True

    if changed:
        db.session.commit()


def _scheduled_in_range_filter(start_dt: datetime, end_dt_exclusive: datetime):
    """Match tasks whose deadline (or start_date when undated) falls in [start_dt, end_dt_exclusive)."""
    return or_(
        (Task.deadline.isnot(None)) & (Task.deadline >= start_dt) & (Task.deadline < end_dt_exclusive),
        (Task.deadline.is_(None))
        & (Task.start_date.isnot(None))
        & (Task.start_date >= start_dt)
        & (Task.start_date < end_dt_exclusive),
    )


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
        'recurrence_label': RECURRENCE_LABELS.get(task.recurrence_rule) if task.recurrence_rule else None,
        'recurrence_series_id': task.recurrence_series_id,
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
    tz_override = args.get('tz')
    sync_recurring_tasks(user_id, tz_override=tz_override)

    query = Task.query.filter_by(user_id=user_id)
    now = datetime.now()
    user_today = get_user_now(user_id, tz_override=tz_override).date()
    today_start = datetime.combine(user_today, time.min)
    tomorrow_start = today_start + timedelta(days=1)

    status = args.get('status')
    preset = (args.get('filter') or '').strip().lower()
    if preset == 'today':
        query = query.filter(_scheduled_in_range_filter(today_start, tomorrow_start))
    elif preset == 'tomorrow':
        day_after_tomorrow = tomorrow_start + timedelta(days=1)
        query = query.filter(_scheduled_in_range_filter(tomorrow_start, day_after_tomorrow))
        if status != 'Completed':
            query = query.filter(Task.status != 'Completed')
    elif preset == 'this_week':
        week_start_date = user_today - timedelta(days=user_today.weekday())
        week_start = datetime.combine(week_start_date, time.min)
        week_end_excl = week_start + timedelta(days=7)
        query = query.filter(_scheduled_in_range_filter(week_start, week_end_excl))
        if status != 'Completed':
            query = query.filter(Task.status != 'Completed')
    elif preset == 'this_month':
        month_start_date = user_today.replace(day=1)
        last_day = py_calendar.monthrange(user_today.year, user_today.month)[1]
        month_start = datetime.combine(month_start_date, time.min)
        month_end_excl = datetime.combine(user_today.replace(day=last_day) + timedelta(days=1), time.min)
        query = query.filter(_scheduled_in_range_filter(month_start, month_end_excl))
        if status != 'Completed':
            query = query.filter(Task.status != 'Completed')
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
    recurrence_rule = normalize_recurrence_rule(data.get('recurrence_rule'))
    user_today = get_user_now(user_id, tz_override=data.get('tz')).date()

    series_id = None
    anchor_date = None
    if recurrence_rule:
        series_id = str(uuid.uuid4())
        if start_date is None and deadline is None:
            start_date = datetime.combine(user_today, time.min)
        anchor_date = deadline.date() if deadline else start_date.date()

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
        recurrence_rule=recurrence_rule,
        recurrence_series_id=series_id,
        recurrence_anchor_date=anchor_date,
        recurrence_spawned=False,
        goal_id=goal_id,
    )
    db.session.add(task)
    spawned = None
    if status == 'Completed' and recurrence_rule:
        db.session.flush()
        spawned = _spawn_next_occurrence_for_completed(task, user_today, now)
    db.session.commit()
    if status == 'Completed':
        notify_task_completion_milestone(user_id, task=task)
    result = task_to_dict(task, now)
    if spawned:
        result['next_occurrence'] = task_to_dict(spawned, now)
    return result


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

    user_today = get_user_now(user_id, tz_override=data.get('tz')).date()
    date_changed = 'deadline' in data or 'start_date' in data
    if 'recurrence_rule' in data:
        old_rule = task.recurrence_rule
        new_rule = normalize_recurrence_rule(data.get('recurrence_rule'))
        task.recurrence_rule = new_rule
        if new_rule:
            if not task.recurrence_series_id:
                task.recurrence_series_id = str(uuid.uuid4())
            if task.deadline is None and task.start_date is None:
                task.start_date = datetime.combine(user_today, time.min)
            if new_rule != old_rule or date_changed or task.recurrence_anchor_date is None:
                task.recurrence_anchor_date = (task.deadline or task.start_date).date()
    elif date_changed and task.recurrence_rule and (task.deadline or task.start_date):
        task.recurrence_anchor_date = (task.deadline or task.start_date).date()

    if 'goal_id' in data:
        task.goal_id = _validate_goal_ownership(user_id, data['goal_id'])

    task.updated_at = now
    spawned = None
    if became_completed and task.recurrence_rule:
        spawned = _spawn_next_occurrence_for_completed(task, user_today, now)
    db.session.commit()
    if became_completed:
        notify_task_completion_milestone(user_id, task=task)
    result = task_to_dict(task, now)
    if spawned:
        result['next_occurrence'] = task_to_dict(spawned, now)
    return result


def delete_task(user_id: int, task_id: int) -> None:
    task = Task.query.filter_by(id=task_id, user_id=user_id).first_or_404()
    db.session.delete(task)
    db.session.commit()


def get_productivity(tasks, today, range_key, start=None, end=None, *, demo=False):
    """Count dated completions in a selected period and its preceding equal-length period."""
    if range_key == 'custom':
        try:
            first, last = date.fromisoformat(start or ''), date.fromisoformat(end or '')
        except ValueError:
            raise AppError('Enter valid start and end dates.', 400)
        if first > last or last > today or (last - first).days >= 90:
            raise AppError('Choose a valid date range of up to 90 days ending no later than today.', 400)
    elif range_key in ('7', '30', '90'):
        last = today
        first = last - timedelta(days=int(range_key) - 1)
    else:
        raise AppError('Invalid productivity range.', 400)

    duration = (last - first).days + 1
    if first.toordinal() <= duration:
        raise AppError('Date range is too early for a previous-period comparison.', 400)
    previous_first = first - timedelta(days=duration)
    daily = {}
    undated = 0
    for task in (() if demo else tasks):
        if task.status != 'Completed':
            continue
        if task.completed_at is None:
            undated += 1
            continue
        day = task.completed_at.date()
        if previous_first <= day <= last:
            daily[day] = daily.get(day, 0) + 1

    if demo:
        # Chart-only synthetic completions; never insert or change database records.
        sample = (3, 0, 5, 2, 4, 1, 3, 1, 2, 0, 2, 1, 3, 1)
        for age in range(min(today.toordinal(), 180)):
            day = today - timedelta(days=age)
            if previous_first <= day <= last:
                daily[day] = sample[age % len(sample)] if age < 14 else (age * 7 + age // 7) % 6

    step = 1 if duration <= 14 else 7
    buckets = []
    for offset in range(0, duration, step):
        count_days = min(step, duration - offset)
        bucket_start = first + timedelta(days=offset)
        bucket_end = bucket_start + timedelta(days=count_days - 1)
        buckets.append({
            'start': bucket_start.isoformat(), 'end': bucket_end.isoformat(),
            'count': sum(daily.get(bucket_start + timedelta(days=i), 0) for i in range(count_days)),
        })
    previous_total = sum(count for day, count in daily.items() if day < first)
    return {
        'start': first.isoformat(), 'end': last.isoformat(), 'days': duration,
        'buckets': buckets, 'total': sum(bucket['count'] for bucket in buckets),
        'previous_total': previous_total, 'previous_start': previous_first.isoformat(),
        'previous_end': (first - timedelta(days=1)).isoformat(), 'undated': undated, 'demo': demo,
    }


def get_dashboard_summary(user_id: int, range_key='7', start=None, end=None, *, demo=False) -> dict:
    """Compute dashboard statistics, focus list, upcoming deadlines, priority breakdown, and weekly completions."""
    sync_recurring_tasks(user_id)
    now = datetime.now()
    all_tasks = Task.query.filter_by(user_id=user_id).all()
    productivity = get_productivity(all_tasks, now.date(), range_key, start, end, demo=demo)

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

    from .scheduler_service import get_scheduler_overview
    from .collabspace_service import get_hub_overview as get_collab_overview
    scheduler_summary = get_scheduler_overview(user_id)
    collab_summary = get_collab_overview(user_id)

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
        'productivity': productivity,
        'weekly': {
            'labels': days,
            'data': counts,
            'total_completed_last_7_days': sum(counts),
        },
        'scheduler': scheduler_summary,
        'collabspace': {
            'joined_count': collab_summary['joined_count'],
            'pending_join_requests': collab_summary['pending_join_requests'],
            'assigned_tasks': collab_summary['assigned_tasks'][:5],
            'recent_announcements': collab_summary['recent_announcements'][:4],
        },
    }
