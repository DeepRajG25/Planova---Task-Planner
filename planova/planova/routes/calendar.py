from datetime import datetime, time, timedelta
from flask import Blueprint, jsonify, render_template, request, g
from .. import db
from ..models import CalendarEvent, Task
from ..routes.auth import login_required

bp = Blueprint('calendar', __name__)

PRIORITY_COLORS = {
    'Critical': '#dc2626',
    'High': '#ea580c',
    'Medium': '#2563eb',
    'Low': '#16a34a',
}


def _parse_dt(val):
    if not val:
        return None
    text = str(val).strip()
    if len(text) == 10:
        return datetime.combine(datetime.strptime(text, '%Y-%m-%d').date(), time.min)
    return datetime.fromisoformat(text)


def event_to_dict(ev: CalendarEvent):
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


def task_to_calendar_item(task: Task):
    color = PRIORITY_COLORS.get(task.priority, '#2563eb')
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
        'color': color,
    }


@bp.route('/calendar', methods=['GET'])
@login_required
def calendar_page():
    """Render the Calendar & Scheduling UI."""
    return render_template('calendar.html')


@bp.route('/api/calendar/events', methods=['GET'])
@login_required
def list_calendar_items():
    """Return independent calendar events plus tasks with deadlines (without duplicating DB rows)."""
    user_id = g.current_user.id
    start_str = request.args.get('start')
    end_str = request.args.get('end')

    ev_query = CalendarEvent.query.filter_by(user_id=user_id, task_id=None)
    task_query = Task.query.filter(Task.user_id == user_id, Task.deadline.isnot(None))

    if start_str:
        try:
            range_start = _parse_dt(start_str)
            ev_query = ev_query.filter(CalendarEvent.end >= range_start)
            task_query = task_query.filter(Task.deadline >= range_start)
        except ValueError:
            return jsonify({'error': 'Invalid start date'}), 400
    if end_str:
        try:
            parsed_end = _parse_dt(end_str)
            if len(end_str.strip()) == 10:
                parsed_end = datetime.combine(parsed_end.date(), time(23, 59, 59))
            ev_query = ev_query.filter(CalendarEvent.start <= parsed_end)
            task_query = task_query.filter(Task.deadline <= parsed_end)
        except ValueError:
            return jsonify({'error': 'Invalid end date'}), 400

    items = [event_to_dict(ev) for ev in ev_query.order_by(CalendarEvent.start.asc()).all()]
    items.extend(task_to_calendar_item(t) for t in task_query.order_by(Task.deadline.asc()).all())
    items.sort(key=lambda x: x['start'])
    return jsonify(items)


@bp.route('/api/calendar/upcoming', methods=['GET'])
@login_required
def upcoming_items():
    """Return upcoming events and active task deadlines from now."""
    user_id = g.current_user.id
    now = datetime.now()
    today_start = datetime.combine(now.date(), time.min)

    events = CalendarEvent.query.filter(
        CalendarEvent.user_id == user_id,
        CalendarEvent.task_id.is_(None),
        CalendarEvent.end >= today_start,
    ).order_by(CalendarEvent.start.asc()).limit(10).all()

    tasks = Task.query.filter(
        Task.user_id == user_id,
        Task.deadline.isnot(None),
        Task.deadline >= today_start,
        Task.status != 'Completed',
    ).order_by(Task.deadline.asc()).limit(10).all()

    items = [event_to_dict(ev) for ev in events] + [task_to_calendar_item(t) for t in tasks]
    items.sort(key=lambda x: x['start'])
    return jsonify(items[:10])


@bp.route('/api/calendar/events', methods=['POST'])
@login_required
def create_event():
    """Create a standalone calendar event."""
    data = request.get_json(silent=True) or {}
    title = (data.get('title') or '').strip()
    if not title:
        return jsonify({'error': 'title is required'}), 400

    try:
        start = _parse_dt(data.get('start'))
        end = _parse_dt(data.get('end')) if data.get('end') else None
    except ValueError:
        return jsonify({'error': 'Invalid start or end datetime'}), 400

    if not start:
        return jsonify({'error': 'start datetime is required'}), 400
    if not end:
        end = start + timedelta(hours=1)
    if end < start:
        return jsonify({'error': 'end time cannot be before start time'}), 400

    ev = CalendarEvent(
        user_id=g.current_user.id,
        title=title,
        description=(data.get('description') or '').strip() or None,
        start=start,
        end=end,
        category=(data.get('category') or 'General').strip(),
        color=(data.get('color') or '#1e3a8a').strip(),
        task_id=None,
    )
    db.session.add(ev)
    db.session.commit()
    return jsonify(event_to_dict(ev)), 201


@bp.route('/api/calendar/events/<int:event_id>', methods=['PATCH'])
@login_required
def update_event(event_id):
    """Update a standalone calendar event owned by the current user."""
    ev = CalendarEvent.query.filter_by(id=event_id, user_id=g.current_user.id, task_id=None).first_or_404()
    data = request.get_json(silent=True) or {}

    if 'title' in data:
        title = (data['title'] or '').strip()
        if not title:
            return jsonify({'error': 'title cannot be empty'}), 400
        ev.title = title
    if 'description' in data:
        ev.description = (data['description'] or '').strip() or None
    if 'start' in data:
        try:
            ev.start = _parse_dt(data['start'])
        except ValueError:
            return jsonify({'error': 'Invalid start datetime'}), 400
    if 'end' in data:
        try:
            ev.end = _parse_dt(data['end'])
        except ValueError:
            return jsonify({'error': 'Invalid end datetime'}), 400
    if ev.end < ev.start:
        return jsonify({'error': 'end time cannot be before start time'}), 400
    if 'category' in data:
        ev.category = (data['category'] or 'General').strip()
    if 'color' in data:
        ev.color = (data['color'] or '#1e3a8a').strip()

    db.session.commit()
    return jsonify(event_to_dict(ev))


@bp.route('/api/calendar/events/<int:event_id>', methods=['DELETE'])
@login_required
def delete_event(event_id):
    """Delete a standalone calendar event."""
    ev = CalendarEvent.query.filter_by(id=event_id, user_id=g.current_user.id, task_id=None).first_or_404()
    db.session.delete(ev)
    db.session.commit()
    return jsonify({'message': f'Event {event_id} deleted'}), 200

