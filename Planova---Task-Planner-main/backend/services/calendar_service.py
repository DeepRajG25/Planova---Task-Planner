import calendar as py_calendar
import json
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from sqlalchemy import func
from .. import db
from ..errors import AppError
from ..models import BirthdayReminder, CalendarEvent, Notification, Task, User
from ..validators import parse_iso_datetime, sanitize_text, validate_hex_color

PRIORITY_COLORS = {
    'Critical': '#dc2626',
    'High': '#ea580c',
    'Medium': '#2563eb',
    'Low': '#16a34a',
}

BIRTHDAY_COLOR = '#eab308'
VALID_BIRTHDAY_REMINDER_DAYS = (0, 1, 3, 7)


def get_user_now(user_id: int, tz_override: str | None = None) -> datetime:
    """Return current naive local datetime in the user's configured timezone."""
    user = db.session.get(User, user_id)
    tz_name = (user.timezone if user and user.timezone else '').strip()
    override = (tz_override or '').strip()

    chosen_tz = None
    if tz_name and tz_name.upper() != 'UTC':
        chosen_tz = tz_name
    elif override:
        chosen_tz = override
    elif tz_name:
        chosen_tz = tz_name

    if chosen_tz:
        try:
            return datetime.now(ZoneInfo(chosen_tz)).replace(tzinfo=None)
        except ZoneInfoNotFoundError:
            pass
    return datetime.now()


def get_user_today(user_id: int, tz_override: str | None = None) -> date:
    """Return today's date in the user's configured timezone (fallback to local date)."""
    return get_user_now(user_id, tz_override=tz_override).date()


def birthday_date_for_year(dob: date, year: int) -> date:
    """Compute a birthday's calendar date in a given year, handling Feb 29 leap-year birthdays."""
    if dob.month == 2 and dob.day == 29 and not py_calendar.isleap(year):
        return date(year, 2, 28)
    return date(year, dob.month, dob.day)


def next_birthday_occurrence(dob: date, today: date) -> tuple[date, int]:
    """Return (next_occurrence_date, days_remaining) relative to today."""
    candidate = birthday_date_for_year(dob, today.year)
    if candidate < today:
        candidate = birthday_date_for_year(dob, today.year + 1)
    return candidate, (candidate - today).days


def parse_reminder_days_json(raw: str | None) -> list[int]:
    if not raw:
        return [0]
    try:
        parsed = json.loads(raw)
        if not isinstance(parsed, list):
            return [0]
        return sorted({int(x) for x in parsed if int(x) in VALID_BIRTHDAY_REMINDER_DAYS})
    except (ValueError, TypeError):
        return [0]


def _validate_reminder_days(raw) -> list[int]:
    if raw is None:
        return [0]
    if not isinstance(raw, list):
        raise AppError('reminder_days must be a list of day offsets (0, 1, 3, 7)', 400)
    cleaned = set()
    for val in raw:
        if isinstance(val, bool):
            raise AppError('Invalid reminder preference value', 400)
        try:
            num = int(val)
        except (TypeError, ValueError):
            raise AppError('Invalid reminder preference value', 400)
        if num not in VALID_BIRTHDAY_REMINDER_DAYS:
            raise AppError('Reminder preferences must be chosen from 0, 1, 3, or 7 days before', 400)
        cleaned.add(num)
    if not cleaned:
        raise AppError('Please select at least one reminder preference', 400)
    return sorted(cleaned)


def _validate_birth_date(raw, today: date) -> date:
    if not raw:
        raise AppError('Date of birth is required', 400)
    text = str(raw).strip()
    try:
        dob = datetime.strptime(text, '%Y-%m-%d').date()
    except ValueError:
        raise AppError('Please enter a valid date of birth (YYYY-MM-DD)', 400)
    if dob > today:
        raise AppError('Date of birth cannot be in the future', 400)
    if dob < date(1900, 1, 1):
        raise AppError('Please enter a valid date of birth on or after 1900-01-01', 400)
    return dob


def birthday_to_dict(b: BirthdayReminder, user_today: date | None = None) -> dict:
    today = user_today or date.today()
    occ, days_left = next_birthday_occurrence(b.date_of_birth, today)
    return {
        'id': b.id,
        'person_name': b.person_name,
        'date_of_birth': b.date_of_birth.isoformat(),
        'notes': b.notes or '',
        'reminder_days': parse_reminder_days_json(b.reminder_days),
        'next_occurrence': occ.isoformat(),
        'days_remaining': days_left,
        'recurring': 'Yearly',
        'created_at': b.created_at.isoformat() if b.created_at else None,
        'updated_at': b.updated_at.isoformat() if b.updated_at else None,
    }


def birthday_to_calendar_item(b: BirthdayReminder, occurrence: date, user_today: date) -> dict:
    days_left = (occurrence - user_today).days
    return {
        'id': f'birthday-{b.id}-{occurrence.year}',
        'birthday_id': b.id,
        'source': 'birthday',
        'title': f"{b.person_name}'s Birthday",
        'person_name': b.person_name,
        'date_of_birth': b.date_of_birth.isoformat(),
        'notes': b.notes or '',
        'description': b.notes or '',
        'reminder_days': parse_reminder_days_json(b.reminder_days),
        'occurrence_date': occurrence.isoformat(),
        'days_remaining': days_left,
        'recurring': 'Yearly',
        'start': f'{occurrence.isoformat()}T00:00:00',
        'end': f'{occurrence.isoformat()}T23:59:59',
        'category': 'Birthday',
        'color': BIRTHDAY_COLOR,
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
    from .task_service import sync_recurring_tasks
    sync_recurring_tasks(user_id)

    ev_query = CalendarEvent.query.filter_by(user_id=user_id, task_id=None)
    task_query = Task.query.filter(Task.user_id == user_id, Task.deadline.isnot(None))

    range_start_date = None
    range_end_date = None

    if start_str:
        try:
            range_start = parse_iso_datetime(start_str)
            range_start_date = range_start.date()
            ev_query = ev_query.filter(CalendarEvent.end >= range_start)
            task_query = task_query.filter(Task.deadline >= range_start)
        except ValueError:
            raise AppError('Invalid start date', 400)
    if end_str:
        try:
            parsed_end = parse_iso_datetime(end_str)
            if len(end_str.strip()) == 10:
                parsed_end = datetime.combine(parsed_end.date(), time(23, 59, 59))
            range_end_date = parsed_end.date()
            ev_query = ev_query.filter(CalendarEvent.start <= parsed_end)
            task_query = task_query.filter(Task.deadline <= parsed_end)
        except ValueError:
            raise AppError('Invalid end date', 400)

    items = [event_to_dict(ev) for ev in ev_query.order_by(CalendarEvent.start.asc()).all()]
    items.extend(task_to_calendar_item(t) for t in task_query.order_by(Task.deadline.asc()).all())

    # Include yearly recurring birthday occurrences inside requested date range
    user_today = get_user_today(user_id)
    eff_start = range_start_date or (user_today - timedelta(days=30))
    eff_end = range_end_date or (user_today + timedelta(days=365))
    birthdays = BirthdayReminder.query.filter_by(user_id=user_id).all()
    for b in birthdays:
        for year in range(eff_start.year, eff_end.year + 1):
            occ = birthday_date_for_year(b.date_of_birth, year)
            if eff_start <= occ <= eff_end:
                items.append(birthday_to_calendar_item(b, occ, user_today))

    # Include active Scheduler routine and meal occurrences without duplicating Task rows
    from ..models import Routine, RoutineOccurrence
    from .scheduler_service import ensure_user_occurrences, occurrence_to_calendar_item

    occ_start = range_start_date or (user_today - timedelta(days=30))
    occ_end = range_end_date or (user_today + timedelta(days=90))
    ensure_user_occurrences(user_id, window_start=occ_start, window_end=occ_end)
    routine_occs = (
        RoutineOccurrence.query.join(Routine, RoutineOccurrence.routine_id == Routine.id)
        .filter(
            RoutineOccurrence.user_id == user_id,
            Routine.is_active.is_(True),
            RoutineOccurrence.scheduled_date >= occ_start,
            RoutineOccurrence.scheduled_date <= occ_end,
        )
        .order_by(RoutineOccurrence.scheduled_date.asc(), RoutineOccurrence.start_time.asc())
        .all()
    )
    items.extend(occurrence_to_calendar_item(occ) for occ in routine_occs)

    # Include shared task deadlines from CollabSpaces the user has joined (read-only, no duplicate Task rows)
    from ..models import CollabSpace, CollabSpaceMembership, SharedTask
    joined_ids = [
        m.space_id for m in CollabSpaceMembership.query.filter_by(user_id=user_id).all()
    ]
    if joined_ids:
        shared_q = SharedTask.query.filter(
            SharedTask.space_id.in_(joined_ids),
            SharedTask.due_date.isnot(None),
            SharedTask.due_date >= occ_start,
            SharedTask.due_date <= occ_end,
            SharedTask.status != 'Cancelled',
        )
        space_names = {
            s.id: s.name for s in CollabSpace.query.filter(CollabSpace.id.in_(joined_ids)).all()
        }
        for st in shared_q.all():
            items.append({
                'id': f'collab-task-{st.id}',
                'source_id': st.id,
                'space_id': st.space_id,
                'source': 'event',
                'title': f'[{space_names.get(st.space_id, "CollabSpace")}] {st.title}',
                'description': st.description or '',
                'start': f'{st.due_date.isoformat()}T09:00:00',
                'end': f'{st.due_date.isoformat()}T09:30:00',
                'category': 'CollabSpace',
                'priority': st.priority,
                'status': st.status,
                'color': '#0e7490',
            })

    items.sort(key=lambda x: x['start'])
    return items


def list_upcoming_items(user_id: int) -> list[dict]:
    from .task_service import sync_recurring_tasks
    sync_recurring_tasks(user_id)

    now = datetime.now()
    today_start = datetime.combine(now.date(), time.min)
    user_today = get_user_today(user_id)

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

    birthdays = BirthdayReminder.query.filter_by(user_id=user_id).all()

    items = [event_to_dict(ev) for ev in events] + [task_to_calendar_item(t) for t in tasks]
    for b in birthdays:
        occ, _ = next_birthday_occurrence(b.date_of_birth, user_today)
        items.append(birthday_to_calendar_item(b, occ, user_today))

    # Include upcoming pending routine & meal occurrences (next 14 days)
    from ..models import Routine, RoutineOccurrence
    from .scheduler_service import ensure_user_occurrences, occurrence_to_calendar_item

    upcoming_end = user_today + timedelta(days=14)
    ensure_user_occurrences(user_id, window_start=user_today, window_end=upcoming_end)
    upcoming_occs = (
        RoutineOccurrence.query.join(Routine, RoutineOccurrence.routine_id == Routine.id)
        .filter(
            RoutineOccurrence.user_id == user_id,
            Routine.is_active.is_(True),
            RoutineOccurrence.scheduled_date >= user_today,
            RoutineOccurrence.scheduled_date <= upcoming_end,
            RoutineOccurrence.status == 'Pending',
        )
        .order_by(RoutineOccurrence.scheduled_date.asc(), RoutineOccurrence.start_time.asc())
        .limit(8)
        .all()
    )
    items.extend(occurrence_to_calendar_item(occ) for occ in upcoming_occs)

    items.sort(key=lambda x: x['start'])
    return items[:16]


def list_birthdays(user_id: int) -> list[dict]:
    user_today = get_user_today(user_id)
    rows = BirthdayReminder.query.filter_by(user_id=user_id).all()
    result = [birthday_to_dict(b, user_today) for b in rows]
    result.sort(key=lambda item: (item['days_remaining'], item['person_name'].lower()))
    return result


def create_birthday(user_id: int, data: dict) -> dict:
    person_name = sanitize_text(data.get('person_name') or '', max_length=120, allow_newlines=False)
    if not person_name:
        raise AppError("Person's name is required", 400)

    user_today = get_user_today(user_id)
    dob = _validate_birth_date(data.get('date_of_birth'), user_today)
    reminder_days = _validate_reminder_days(data.get('reminder_days'))
    notes = sanitize_text(data.get('notes') or '', max_length=1000) or None

    duplicate = BirthdayReminder.query.filter(
        BirthdayReminder.user_id == user_id,
        func.lower(BirthdayReminder.person_name) == person_name.lower(),
        BirthdayReminder.date_of_birth == dob,
    ).first()
    if duplicate:
        raise AppError('A birthday reminder for this person and date already exists', 409)

    b = BirthdayReminder(
        user_id=user_id,
        person_name=person_name,
        date_of_birth=dob,
        notes=notes,
        reminder_days=json.dumps(reminder_days),
    )
    db.session.add(b)
    db.session.commit()
    return birthday_to_dict(b, user_today)


def update_birthday(user_id: int, birthday_id: int, data: dict) -> dict:
    b = BirthdayReminder.query.filter_by(id=birthday_id, user_id=user_id).first_or_404()
    user_today = get_user_today(user_id)

    new_name = b.person_name
    new_dob = b.date_of_birth

    if 'person_name' in data:
        cleaned = sanitize_text(data.get('person_name') or '', max_length=120, allow_newlines=False)
        if not cleaned:
            raise AppError("Person's name cannot be empty", 400)
        new_name = cleaned

    if 'date_of_birth' in data:
        new_dob = _validate_birth_date(data.get('date_of_birth'), user_today)

    duplicate = BirthdayReminder.query.filter(
        BirthdayReminder.user_id == user_id,
        BirthdayReminder.id != b.id,
        func.lower(BirthdayReminder.person_name) == new_name.lower(),
        BirthdayReminder.date_of_birth == new_dob,
    ).first()
    if duplicate:
        raise AppError('Another birthday reminder for this person and date already exists', 409)

    b.person_name = new_name
    b.date_of_birth = new_dob

    if 'reminder_days' in data:
        b.reminder_days = json.dumps(_validate_reminder_days(data.get('reminder_days')))
    if 'notes' in data:
        b.notes = sanitize_text(data.get('notes') or '', max_length=1000) or None

    # Clear unread notifications tied to prior date/offsets so updates re-sync cleanly
    Notification.query.filter(
        Notification.user_id == user_id,
        Notification.dedupe_key.like(f'birthday-{b.id}-%'),
        Notification.read.is_(False),
    ).delete(synchronize_session=False)

    db.session.commit()
    return birthday_to_dict(b, user_today)


def delete_birthday(user_id: int, birthday_id: int) -> None:
    b = BirthdayReminder.query.filter_by(id=birthday_id, user_id=user_id).first_or_404()
    # Remove associated birthday notifications so deleted reminders never trigger/linger
    Notification.query.filter(
        Notification.user_id == user_id,
        Notification.dedupe_key.like(f'birthday-{b.id}-%'),
    ).delete(synchronize_session=False)
    db.session.delete(b)
    db.session.commit()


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
