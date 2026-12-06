from datetime import datetime, time, timedelta
from .. import db
from ..errors import AppError
from ..models import CalendarEvent, Task
from ..validators import parse_iso_datetime, sanitize_text, validate_hex_color

PRIORITY_COLORS = {
    'Critical': '#dc2626',
    'High': '#ea580c',
    'Medium': '#2563eb',
    'Low': '#16a34a',
}


def event_to_dict(ev: CalendarEvent) -> dict:
    return {
        'id': ev.id,
        'source': 'event',
        'title': ev.title,
        'description': ev.description or '',
        'start': ev.start.isoformat(),
        'end': ev.end.isoformat(),
        'category': ev.category or 'General',
        'color': ev.color or '#1e3a8a',
    }


def task_to_calendar_item(task: Task) -> dict:
    return {
        'id': f'task-{task.id}',
        'task_id': task.id,
        'source': 'task',
        'title': task.title,
        'description': task.description or '',
        'start': task.deadline.isoformat(),
        'end': task.deadline.isoformat(),
        'category': task.category or 'Other',
        'priority': task.priority,
        'status': task.status,
        'color': PRIORITY_COLORS.get(task.priority, '#2563eb'),
    }


def list_calendar_items(user_id: int, start_str: str | None, end_str: str | None) -> list[dict]:
    ev_query = CalendarEvent.query.filter_by(user_id=user_id, task_id=None)
    task_query = Task.query.filter(Task.user_id == user_id, Task.deadline.isnot(None))

    if start_str:
        try:
            range_start = parse_iso_datetime(start_str)
            ev_query = ev_query.filter(CalendarEvent.end >= range_start)
            task_query = task_query.filter(Task.deadline >= range_start)
        except ValueError:
            raise AppError('Invalid start date', 400)
    if end_str:
        try:
            parsed_end = parse_iso_datetime(end_str)
            if len(end_str.strip()) == 10:
                parsed_end = datetime.combine(parsed_end.date(), time(23, 59, 59))
            ev_query = ev_query.filter(CalendarEvent.start <= parsed_end)
            task_query = task_query.filter(Task.deadline <= parsed_end)
        except ValueError:
            raise AppError('Invalid end date', 400)

    items = [event_to_dict(ev) for ev in ev_query.order_by(CalendarEvent.start.asc()).all()]
    items.extend(task_to_calendar_item(t) for t in task_query.order_by(Task.deadline.asc()).all())
    items.sort(key=lambda x: x['start'])
    return items


def list_upcoming_items(user_id: int) -> list[dict]:
    now = datetime.now()
    today_start = datetime.combine(now.date(), time.min)

    events = (
        CalendarEvent.query.filter(
            CalendarEvent.user_id == user_id,
            CalendarEvent.task_id.is_(None),
            CalendarEvent.end >= today_start,
        )
        .order_by(CalendarEvent.start.asc())
        .limit(10)
        .all()
    )

    tasks = (
        Task.query.filter(
            Task.user_id == user_id,
            Task.deadline.isnot(None),
            Task.deadline >= today_start,
            Task.status != 'Completed',
        )
        .order_by(Task.deadline.asc())
        .limit(10)
        .all()
    )

    items = [event_to_dict(ev) for ev in events] + [task_to_calendar_item(t) for t in tasks]
    items.sort(key=lambda x: x['start'])
    return items[:10]


def create_event(user_id: int, data: dict) -> dict:
    title = sanitize_text(data.get('title') or '', max_length=200, allow_newlines=False)
    if not title:
        raise AppError('title is required', 400)

    try:
        start = parse_iso_datetime(data.get('start'))
        end = parse_iso_datetime(data.get('end')) if data.get('end') else None
    except ValueError:
        raise AppError('Invalid start or end datetime', 400)

    if not start:
        raise AppError('start datetime is required', 400)
    if not end:
        end = start + timedelta(hours=1)
    if end < start:
        raise AppError('end time cannot be before start time', 400)

    ev = CalendarEvent(
        user_id=user_id,
        title=title,
        description=sanitize_text(data.get('description') or '', max_length=2000) or None,
        start=start,
        end=end,
        category=sanitize_text(data.get('category') or 'General', max_length=50, allow_newlines=False) or 'General',
        color=validate_hex_color(data.get('color'), '#1e3a8a'),
        task_id=None,
    )
    db.session.add(ev)
    db.session.commit()
    return event_to_dict(ev)


def update_event(user_id: int, event_id: int, data: dict) -> dict:
    ev = CalendarEvent.query.filter_by(id=event_id, user_id=user_id, task_id=None).first_or_404()

    if 'title' in data:
        title = sanitize_text(data['title'] or '', max_length=200, allow_newlines=False)
        if not title:
            raise AppError('title cannot be empty', 400)
        ev.title = title
    if 'description' in data:
        ev.description = sanitize_text(data['description'] or '', max_length=2000) or None
    if 'start' in data:
        try:
            parsed_start = parse_iso_datetime(data['start'])
        except ValueError:
            raise AppError('Invalid start datetime', 400)
        if not parsed_start:
            raise AppError('start datetime cannot be empty', 400)
        ev.start = parsed_start
    if 'end' in data:
        try:
            parsed_end = parse_iso_datetime(data['end'])
        except ValueError:
            raise AppError('Invalid end datetime', 400)
        if not parsed_end:
            raise AppError('end datetime cannot be empty', 400)
        ev.end = parsed_end
    if ev.end < ev.start:
        raise AppError('end time cannot be before start time', 400)
    if 'category' in data:
        ev.category = sanitize_text(data['category'] or 'General', max_length=50, allow_newlines=False) or 'General'
    if 'color' in data:
        ev.color = validate_hex_color(data['color'], '#1e3a8a')

    db.session.commit()
    return event_to_dict(ev)


def delete_event(user_id: int, event_id: int) -> None:
    ev = CalendarEvent.query.filter_by(id=event_id, user_id=user_id, task_id=None).first_or_404()
    db.session.delete(ev)
    db.session.commit()
