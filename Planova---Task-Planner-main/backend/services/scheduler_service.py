"""Business logic for Planova's Scheduler & Meal Planner module."""

import calendar as pycal
import json
import re
from datetime import date, datetime, time, timedelta

from sqlalchemy.exc import IntegrityError

from .. import db
from ..errors import AppError
from ..models import Notification, Routine, RoutineOccurrence, utcnow_naive
from ..validators import sanitize_text
from .calendar_service import get_user_today

ROUTINE_CATEGORIES = (
    'Personal',
    'Health & Fitness',
    'Academics',
    'Household',
    'Work',
    'Finance',
    'Meals',
    'Other',
)

MEAL_TYPES = (
    'Breakfast',
    'Lunch',
    'Evening Snacks',
    'Dinner',
    'Custom Meal',
)

RECURRENCE_TYPES = ('weekly', 'monthly')
OCCURRENCE_STATUSES = ('Pending', 'Completed', 'Skipped')
ENTRY_TYPES = ('routine', 'meal')

WEEKDAY_NAMES = (
    'Monday',
    'Tuesday',
    'Wednesday',
    'Thursday',
    'Friday',
    'Saturday',
    'Sunday',
)
WEEKDAY_SHORT = ('Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun')

CATEGORY_COLORS = {
    'Personal': '#7b2cbf',
    'Health & Fitness': '#047f52',
    'Academics': '#2563eb',
    'Household': '#0d9488',
    'Work': '#4f46e5',
    'Finance': '#b45309',
    'Meals': '#d97706',
    'Other': '#50606e',
}
MEAL_COLOR = '#d97706'
ROUTINE_DEFAULT_COLOR = '#7b2cbf'

DEFAULT_WINDOW_DAYS = 90
TIME_RE = re.compile(r'^([01]\d|2[0-3]):([0-5]\d)$')


def get_scheduler_options() -> dict:
    """Return predefined metadata options for Scheduler UI controls."""
    return {
        'categories': list(ROUTINE_CATEGORIES),
        'meal_types': list(MEAL_TYPES),
        'weekdays': [
            {'value': idx, 'name': WEEKDAY_NAMES[idx], 'short': WEEKDAY_SHORT[idx]}
            for idx in range(7)
        ],
        'category_colors': dict(CATEGORY_COLORS),
        'meal_color': MEAL_COLOR,
    }


def _parse_iso_date(val, field_name: str, required: bool = False) -> date | None:
    if val is None or str(val).strip() == '':
        if required:
            raise AppError(f'{field_name} is required.', 400)
        return None
    text = str(val).strip()
    try:
        return datetime.strptime(text[:10], '%Y-%m-%d').date()
    except ValueError:
        raise AppError(f'Invalid {field_name}. Use YYYY-MM-DD format.', 400)


def _validate_time_str(val, field_name: str, required: bool = False) -> str | None:
    if val is None or str(val).strip() == '':
        if required:
            raise AppError(f'{field_name} is required.', 400)
        return None
    text = str(val).strip()
    if not TIME_RE.match(text):
        raise AppError(f'Invalid {field_name}. Use HH:MM (24-hour) format.', 400)
    return text


def _time_to_minutes(t: str | None) -> int | None:
    if not t:
        return None
    h, m = t.split(':')
    return int(h) * 60 + int(m)


def _validate_time_range(start_time: str | None, end_time: str | None) -> None:
    if end_time and not start_time:
        raise AppError('Start time is required when an end time is provided.', 400)
    if start_time and end_time:
        if _time_to_minutes(end_time) <= _time_to_minutes(start_time):
            raise AppError('End time must be after start time.', 400)


def _validate_weekdays(raw) -> list[int]:
    if not isinstance(raw, list) or not raw:
        raise AppError('Select at least one weekday.', 400)
    result = []
    for item in raw:
        if isinstance(item, bool):
            raise AppError('Invalid weekday value.', 400)
        try:
            idx = int(item)
        except (TypeError, ValueError):
            raise AppError('Invalid weekday value.', 400)
        if idx < 0 or idx > 6:
            raise AppError('Weekday must be between 0 (Monday) and 6 (Sunday).', 400)
        if idx not in result:
            result.append(idx)
    result.sort()
    return result


def validate_recurrence_config(recurrence_type: str, config: dict | None) -> dict:
    """Validate and normalize structured weekly or monthly recurrence rules."""
    if recurrence_type not in RECURRENCE_TYPES:
        raise AppError('Recurrence type must be "weekly" or "monthly".', 400)
    if not isinstance(config, dict):
        raise AppError('Recurrence configuration must be a JSON object.', 400)

    if recurrence_type == 'weekly':
        weekdays = _validate_weekdays(config.get('weekdays'))
        interval_raw = config.get('interval_weeks', 1)
        try:
            interval_weeks = int(interval_raw)
        except (TypeError, ValueError):
            raise AppError('interval_weeks must be a positive integer.', 400)
        if isinstance(interval_raw, bool) or interval_weeks < 1 or interval_weeks > 52:
            raise AppError('interval_weeks must be between 1 and 52.', 400)

        specific_week_raw = config.get('specific_week_start')
        specific_week_start = None
        if specific_week_raw:
            parsed = _parse_iso_date(specific_week_raw, 'specific_week_start')
            # Normalize to Monday of that week
            specific_week_start = (parsed - timedelta(days=parsed.weekday())).isoformat()

        normalized = {
            'weekdays': weekdays,
            'interval_weeks': interval_weeks,
        }
        if specific_week_start:
            normalized['specific_week_start'] = specific_week_start
        return normalized

    # Monthly recurrence
    mode = str(config.get('mode') or 'day_of_month').strip()
    interval_raw = config.get('interval_months', 1)
    try:
        interval_months = int(interval_raw)
    except (TypeError, ValueError):
        raise AppError('interval_months must be a positive integer.', 400)
    if isinstance(interval_raw, bool) or interval_months < 1 or interval_months > 24:
        raise AppError('interval_months must be between 1 and 24.', 400)

    if mode == 'day_of_month':
        raw_day = config.get('day')
        if str(raw_day).strip().lower() == 'last':
            return {
                'mode': 'day_of_month',
                'day': 'last',
                'interval_months': interval_months,
            }
        try:
            day_num = int(raw_day)
        except (TypeError, ValueError):
            raise AppError('Monthly day must be an integer between 1 and 31, or "last".', 400)
        if isinstance(raw_day, bool) or day_num < 1 or day_num > 31:
            raise AppError('Monthly day must be between 1 and 31, or "last".', 400)
        return {
            'mode': 'day_of_month',
            'day': day_num,
            'interval_months': interval_months,
        }

    if mode == 'nth_weekday':
        try:
            week_num = int(config.get('week'))
            weekday = int(config.get('weekday'))
        except (TypeError, ValueError):
            raise AppError('Monthly week-based pattern requires integer week and weekday.', 400)
        if isinstance(config.get('week'), bool) or week_num not in (1, 2, 3, 4, 5, -1):
            raise AppError('Monthly week must be 1, 2, 3, 4, 5, or -1 (last).', 400)
        if isinstance(config.get('weekday'), bool) or weekday < 0 or weekday > 6:
            raise AppError('Weekday must be between 0 (Monday) and 6 (Sunday).', 400)
        return {
            'mode': 'nth_weekday',
            'week': week_num,
            'weekday': weekday,
            'interval_months': interval_months,
        }

    raise AppError('Monthly recurrence mode must be "day_of_month" or "nth_weekday".', 400)


def parse_recurrence_config(raw: str | None) -> dict:
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else {}
    except (TypeError, ValueError):
        return {}


def _add_months(year: int, month: int, delta: int) -> tuple[int, int]:
    total = (year * 12 + (month - 1)) + delta
    return total // 12, (total % 12) + 1


def _monthly_occurrence_for_month(year: int, month: int, cfg: dict) -> date | None:
    """Compute the monthly occurrence date in (year, month), or None if nonexistent (e.g. 5th weekday)."""
    _, last_day = pycal.monthrange(year, month)
    mode = cfg.get('mode', 'day_of_month')
    if mode == 'day_of_month':
        day = cfg.get('day', 1)
        if day == 'last':
            return date(year, month, last_day)
        try:
            target_day = min(int(day), last_day)
        except (TypeError, ValueError):
            return None
        return date(year, month, max(1, target_day))

    if mode == 'nth_weekday':
        weekday = int(cfg.get('weekday', 0))
        week = int(cfg.get('week', 1))
        matching_days = [
            date(year, month, d)
            for d in range(1, last_day + 1)
            if date(year, month, d).weekday() == weekday
        ]
        if week == -1:
            return matching_days[-1] if matching_days else None
        idx = week - 1
        if 0 <= idx < len(matching_days):
            return matching_days[idx]
        # Months without a 5th occurrence of the chosen weekday are skipped safely.
        return None
    return None


def iter_routine_dates(routine: Routine, range_start: date, range_end: date) -> list[date]:
    """Generate all scheduled dates for a routine inside [range_start, range_end] inclusive."""
    if range_end < range_start:
        return []
    eff_start = max(range_start, routine.start_date)
    eff_end = min(range_end, routine.end_date) if routine.end_date else range_end
    if eff_end < eff_start:
        return []

    cfg = parse_recurrence_config(routine.recurrence_config)
    dates: list[date] = []

    if routine.recurrence_type == 'weekly':
        weekdays = set(cfg.get('weekdays') or [])
        if not weekdays:
            return []
        interval_weeks = max(1, int(cfg.get('interval_weeks') or 1))
        specific_week_str = cfg.get('specific_week_start')

        if specific_week_str:
            try:
                spec_start = datetime.strptime(specific_week_str, '%Y-%m-%d').date()
                spec_end = spec_start + timedelta(days=6)
                eff_start = max(eff_start, spec_start)
                eff_end = min(eff_end, spec_end)
                if eff_end < eff_start:
                    return []
            except ValueError:
                return []

        anchor_monday = routine.start_date - timedelta(days=routine.start_date.weekday())
        cursor = eff_start
        while cursor <= eff_end:
            if cursor.weekday() in weekdays:
                if specific_week_str or interval_weeks == 1:
                    dates.append(cursor)
                else:
                    cursor_monday = cursor - timedelta(days=cursor.weekday())
                    weeks_since = (cursor_monday - anchor_monday).days // 7
                    if weeks_since >= 0 and weeks_since % interval_weeks == 0:
                        dates.append(cursor)
            cursor += timedelta(days=1)
        return dates

    if routine.recurrence_type == 'monthly':
        interval_months = max(1, int(cfg.get('interval_months') or 1))
        y, m = routine.start_date.year, routine.start_date.month
        # Advance in interval steps until we reach or pass eff_start's month
        guard = 0
        while (y, m) < (eff_start.year, eff_start.month) and guard < 2400:
            y, m = _add_months(y, m, interval_months)
            guard += 1

        while (y, m) <= (eff_end.year, eff_end.month) and guard < 2400:
            occ = _monthly_occurrence_for_month(y, m, cfg)
            if occ and eff_start <= occ <= eff_end:
                dates.append(occ)
            y, m = _add_months(y, m, interval_months)
            guard += 1
        return dates

    return []


def format_recurrence_summary(recurrence_type: str, cfg: dict) -> str:
    """Return a concise human-readable description of a routine's recurrence pattern."""
    if recurrence_type == 'weekly':
        weekdays = cfg.get('weekdays') or []
        day_labels = ', '.join(WEEKDAY_SHORT[d] for d in weekdays if 0 <= d <= 6)
        interval = int(cfg.get('interval_weeks') or 1)
        spec_week = cfg.get('specific_week_start')
        if spec_week:
            return f'Week of {spec_week}: {day_labels}'
        if interval == 1:
            return f'Every {day_labels}' if day_labels else 'Weekly'
        return f'Every {interval} weeks on {day_labels}'

    interval = int(cfg.get('interval_months') or 1)
    freq = 'Every month' if interval == 1 else f'Every {interval} months'
    mode = cfg.get('mode', 'day_of_month')
    if mode == 'day_of_month':
        day = cfg.get('day', 1)
        if day == 'last':
            return f'{freq} on the last day'
        day_num = int(day)
        suffix = 'th' if 11 <= day_num % 100 <= 13 else {1: 'st', 2: 'nd', 3: 'rd'}.get(day_num % 10, 'th')
        return f'{freq} on the {day_num}{suffix}'

    week_labels = {1: '1st', 2: '2nd', 3: '3rd', 4: '4th', 5: '5th', -1: 'last'}
    week_num = int(cfg.get('week', 1))
    weekday = int(cfg.get('weekday', 0))
    day_name = WEEKDAY_NAMES[weekday] if 0 <= weekday <= 6 else 'day'
    return f'{freq} on the {week_labels.get(week_num, "1st")} {day_name}'


def routine_to_dict(routine: Routine, include_upcoming: bool = False) -> dict:
    cfg = parse_recurrence_config(routine.recurrence_config)
    color = MEAL_COLOR if routine.entry_type == 'meal' else CATEGORY_COLORS.get(routine.category, ROUTINE_DEFAULT_COLOR)
    payload = {
        'id': routine.id,
        'title': routine.title,
        'description': routine.description or '',
        'category': routine.category,
        'entry_type': routine.entry_type,
        'meal_type': routine.meal_type,
        'recurrence_type': routine.recurrence_type,
        'recurrence_config': cfg,
        'recurrence_summary': format_recurrence_summary(routine.recurrence_type, cfg),
        'start_time': routine.start_time,
        'end_time': routine.end_time,
        'start_date': routine.start_date.isoformat() if routine.start_date else None,
        'end_date': routine.end_date.isoformat() if routine.end_date else None,
        'reminder_enabled': bool(routine.reminder_enabled),
        'reminder_minutes': int(routine.reminder_minutes or 15),
        'is_active': bool(routine.is_active),
        'color': color,
        'created_at': routine.created_at.isoformat() if routine.created_at else None,
        'updated_at': routine.updated_at.isoformat() if routine.updated_at else None,
    }
    if include_upcoming:
        today = get_user_today(routine.user_id)
        upcoming = (
            RoutineOccurrence.query.filter(
                RoutineOccurrence.routine_id == routine.id,
                RoutineOccurrence.scheduled_date >= today,
            )
            .order_by(RoutineOccurrence.scheduled_date.asc(), RoutineOccurrence.start_time.asc())
            .limit(10)
            .all()
        )
        payload['upcoming_occurrences'] = [occurrence_to_dict(occ, routine) for occ in upcoming]
    return payload


def occurrence_to_dict(occ: RoutineOccurrence, routine: Routine | None = None) -> dict:
    r = routine or occ.routine
    color = MEAL_COLOR if r.entry_type == 'meal' else CATEGORY_COLORS.get(r.category, ROUTINE_DEFAULT_COLOR)
    return {
        'id': occ.id,
        'routine_id': occ.routine_id,
        'title': occ.title_override or r.title,
        'routine_title': r.title,
        'description': r.description or '',
        'category': r.category,
        'entry_type': r.entry_type,
        'meal_type': r.meal_type,
        'scheduled_date': occ.scheduled_date.isoformat(),
        'start_time': occ.start_time if occ.start_time is not None else r.start_time,
        'end_time': occ.end_time if occ.end_time is not None else r.end_time,
        'notes': occ.notes or '',
        'status': occ.status,
        'completed_at': occ.completed_at.isoformat() if occ.completed_at else None,
        'is_active': bool(r.is_active),
        'recurrence_type': r.recurrence_type,
        'recurrence_summary': format_recurrence_summary(
            r.recurrence_type, parse_recurrence_config(r.recurrence_config)
        ),
        'color': color,
    }


def occurrence_to_calendar_item(occ: RoutineOccurrence, routine: Routine | None = None) -> dict:
    r = routine or occ.routine
    is_meal = r.entry_type == 'meal'
    start_time_str = occ.start_time or r.start_time or '09:00'
    end_time_str = occ.end_time or r.end_time
    start_dt_str = f'{occ.scheduled_date.isoformat()}T{start_time_str}:00'
    if end_time_str:
        end_dt_str = f'{occ.scheduled_date.isoformat()}T{end_time_str}:00'
    else:
        end_dt_str = start_dt_str
    color = MEAL_COLOR if is_meal else CATEGORY_COLORS.get(r.category, ROUTINE_DEFAULT_COLOR)
    return {
        'id': f'{"meal" if is_meal else "routine"}-{occ.id}',
        'source_id': occ.id,
        'routine_id': occ.routine_id,
        'source': 'meal' if is_meal else 'routine',
        'type': 'meal' if is_meal else 'routine',
        'title': occ.title_override or r.title,
        'description': r.description or '',
        'notes': occ.notes or '',
        'start': start_dt_str,
        'end': end_dt_str,
        'scheduled_date': occ.scheduled_date.isoformat(),
        'start_time': occ.start_time or r.start_time,
        'end_time': occ.end_time or r.end_time,
        'category': r.category,
        'meal_type': r.meal_type,
        'status': occ.status,
        'color': color,
        'recurrence_summary': format_recurrence_summary(
            r.recurrence_type, parse_recurrence_config(r.recurrence_config)
        ),
    }


def generate_occurrences_for_routine(
    routine: Routine,
    window_start: date | None = None,
    window_end: date | None = None,
    commit: bool = True,
) -> int:
    """Idempotently generate upcoming RoutineOccurrence rows within a rolling window."""
    if not routine.is_active:
        return 0
    today = get_user_today(routine.user_id)
    eff_start = window_start or today
    eff_end = window_end or (today + timedelta(days=DEFAULT_WINDOW_DAYS))
    dates = iter_routine_dates(routine, eff_start, eff_end)
    if not dates:
        return 0

    existing_dates = {
        row[0]
        for row in db.session.query(RoutineOccurrence.scheduled_date)
        .filter(
            RoutineOccurrence.routine_id == routine.id,
            RoutineOccurrence.scheduled_date >= eff_start,
            RoutineOccurrence.scheduled_date <= eff_end,
        )
        .all()
    }

    created = 0
    for d in dates:
        if d in existing_dates:
            continue
        db.session.add(
            RoutineOccurrence(
                routine_id=routine.id,
                user_id=routine.user_id,
                scheduled_date=d,
                start_time=routine.start_time,
                end_time=routine.end_time,
                status='Pending',
            )
        )
        created += 1

    if created and commit:
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            return 0
    return created


def ensure_user_occurrences(
    user_id: int,
    window_start: date | None = None,
    window_end: date | None = None,
) -> int:
    """Ensure all active routines for a user have occurrences generated for the requested window."""
    today = get_user_today(user_id)
    eff_start = window_start or (today - timedelta(days=7))
    eff_end = window_end or (today + timedelta(days=DEFAULT_WINDOW_DAYS))
    routines = Routine.query.filter_by(user_id=user_id, is_active=True).all()
    total_created = 0
    for routine in routines:
        total_created += generate_occurrences_for_routine(
            routine,
            window_start=eff_start,
            window_end=eff_end,
            commit=False,
        )
    if total_created:
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            return 0
    return total_created


def _normalize_routine_payload(data: dict, user_id: int, existing: Routine | None = None) -> dict:
    if not isinstance(data, dict):
        raise AppError('JSON payload is required.', 400)

    entry_type = (
        str(data.get('entry_type', existing.entry_type if existing else 'routine')).strip().lower()
    )
    if entry_type not in ENTRY_TYPES:
        raise AppError('entry_type must be "routine" or "meal".', 400)

    title_raw = data.get('title', existing.title if existing else '')
    title = sanitize_text(title_raw, max_length=200, allow_newlines=False)
    if not title:
        raise AppError('Title is required.', 400)

    description = sanitize_text(
        data.get('description', existing.description if existing else ''),
        max_length=1500,
    )

    if entry_type == 'meal':
        category = 'Meals'
        meal_type_raw = sanitize_text(
            data.get('meal_type', existing.meal_type if existing else 'Breakfast'),
            max_length=40,
            allow_newlines=False,
        )
        if meal_type_raw not in MEAL_TYPES:
            raise AppError(f'Invalid meal_type. Choose one of: {", ".join(MEAL_TYPES)}.', 400)
        meal_type = meal_type_raw
    else:
        meal_type = None
        category = sanitize_text(
            data.get('category', existing.category if existing else 'Personal'),
            max_length=60,
            allow_newlines=False,
        )
        if category not in ROUTINE_CATEGORIES:
            raise AppError(f'Invalid category. Choose one of: {", ".join(ROUTINE_CATEGORIES)}.', 400)

    recurrence_type = (
        str(data.get('recurrence_type', existing.recurrence_type if existing else 'weekly'))
        .strip()
        .lower()
    )
    if 'recurrence_config' in data:
        rec_cfg = validate_recurrence_config(recurrence_type, data.get('recurrence_config'))
    elif existing:
        rec_cfg = validate_recurrence_config(
            recurrence_type, parse_recurrence_config(existing.recurrence_config)
        )
    else:
        raise AppError('recurrence_config is required.', 400)

    start_time = (
        _validate_time_str(data.get('start_time'), 'start_time')
        if 'start_time' in data
        else (existing.start_time if existing else None)
    )
    end_time = (
        _validate_time_str(data.get('end_time'), 'end_time')
        if 'end_time' in data
        else (existing.end_time if existing else None)
    )
    _validate_time_range(start_time, end_time)

    today = get_user_today(user_id)
    if 'start_date' in data:
        start_date = _parse_iso_date(data.get('start_date'), 'start_date', required=True)
    elif existing:
        start_date = existing.start_date
    else:
        start_date = today

    if 'end_date' in data:
        end_date = _parse_iso_date(data.get('end_date'), 'end_date', required=False)
    elif existing:
        end_date = existing.end_date
    else:
        end_date = None

    if end_date and end_date < start_date:
        raise AppError('End date cannot be earlier than start date.', 400)

    reminder_enabled = (
        bool(data.get('reminder_enabled'))
        if 'reminder_enabled' in data
        else (bool(existing.reminder_enabled) if existing else False)
    )
    reminder_minutes_raw = (
        data.get('reminder_minutes')
        if 'reminder_minutes' in data
        else (existing.reminder_minutes if existing else 15)
    )
    try:
        reminder_minutes = int(reminder_minutes_raw)
    except (TypeError, ValueError):
        raise AppError('reminder_minutes must be an integer.', 400)
    if isinstance(reminder_minutes_raw, bool) or reminder_minutes < 0 or reminder_minutes > 1440:
        raise AppError('reminder_minutes must be between 0 and 1440.', 400)

    is_active = (
        bool(data.get('is_active'))
        if 'is_active' in data
        else (bool(existing.is_active) if existing else True)
    )

    return {
        'title': title,
        'description': description or None,
        'category': category,
        'entry_type': entry_type,
        'meal_type': meal_type,
        'recurrence_type': recurrence_type,
        'recurrence_config': json.dumps(rec_cfg),
        'start_time': start_time,
        'end_time': end_time,
        'start_date': start_date,
        'end_date': end_date,
        'reminder_enabled': reminder_enabled,
        'reminder_minutes': reminder_minutes,
        'is_active': is_active,
    }


def _check_routine_ownership(user_id: int, routine_id: int) -> Routine:
    routine = Routine.query.filter_by(id=routine_id, user_id=user_id).first()
    if not routine:
        raise AppError('Routine not found.', 404)
    return routine


def create_routine(user_id: int, data: dict) -> dict:
    fields = _normalize_routine_payload(data, user_id)
    routine = Routine(user_id=user_id, **fields)
    db.session.add(routine)
    db.session.flush()
    today = get_user_today(user_id)
    win_start = min(today, routine.start_date)
    win_end = max(today + timedelta(days=DEFAULT_WINDOW_DAYS), routine.start_date + timedelta(days=30))
    if routine.is_active:
        generate_occurrences_for_routine(routine, window_start=win_start, window_end=win_end, commit=False)
    db.session.commit()
    return routine_to_dict(routine, include_upcoming=True)


def list_routines(
    user_id: int,
    entry_type: str | None = None,
    category: str | None = None,
    active_only: bool = False,
) -> list[dict]:
    query = Routine.query.filter_by(user_id=user_id)
    if entry_type in ENTRY_TYPES:
        query = query.filter_by(entry_type=entry_type)
    if category and category in ROUTINE_CATEGORIES:
        query = query.filter_by(category=category)
    if active_only:
        query = query.filter_by(is_active=True)
    routines = query.order_by(Routine.is_active.desc(), Routine.start_time.asc(), Routine.title.asc()).all()
    return [routine_to_dict(r) for r in routines]


def get_routine(user_id: int, routine_id: int) -> dict:
    routine = _check_routine_ownership(user_id, routine_id)
    if routine.is_active:
        generate_occurrences_for_routine(routine)
    return routine_to_dict(routine, include_upcoming=True)


def update_routine(user_id: int, routine_id: int, data: dict) -> dict:
    routine = _check_routine_ownership(user_id, routine_id)
    apply_scope = str(data.get('apply_scope', 'future')).strip().lower()
    if apply_scope not in ('future', 'series'):
        raise AppError('apply_scope must be "future" or "series".', 400)

    fields = _normalize_routine_payload(data, user_id, existing=routine)
    for key, val in fields.items():
        setattr(routine, key, val)
    routine.updated_at = utcnow_naive()

    today = get_user_today(user_id)
    win_end = today + timedelta(days=DEFAULT_WINDOW_DAYS)

    # Reconcile pending occurrences without touching Completed/Skipped history
    cutoff_date = today if apply_scope == 'future' else routine.start_date
    valid_dates = set(iter_routine_dates(routine, cutoff_date, win_end)) if routine.is_active else set()

    pending_occs = RoutineOccurrence.query.filter(
        RoutineOccurrence.routine_id == routine.id,
        RoutineOccurrence.scheduled_date >= cutoff_date,
        RoutineOccurrence.status == 'Pending',
    ).all()
    for occ in pending_occs:
        if not routine.is_active or occ.scheduled_date not in valid_dates:
            db.session.delete(occ)
        else:
            occ.start_time = routine.start_time
            occ.end_time = routine.end_time

    db.session.flush()
    if routine.is_active:
        generate_occurrences_for_routine(routine, window_start=cutoff_date, window_end=win_end, commit=False)
    db.session.commit()
    return routine_to_dict(routine, include_upcoming=True)


def toggle_routine_active(user_id: int, routine_id: int, is_active: bool) -> dict:
    routine = _check_routine_ownership(user_id, routine_id)
    routine.is_active = bool(is_active)
    routine.updated_at = utcnow_naive()
    if routine.is_active:
        generate_occurrences_for_routine(routine, commit=False)
    db.session.commit()
    return routine_to_dict(routine, include_upcoming=True)


def delete_routine(user_id: int, routine_id: int) -> None:
    routine = _check_routine_ownership(user_id, routine_id)
    # Remove any routine-linked notifications and cascade delete occurrences
    Notification.query.filter(
        Notification.user_id == user_id,
        Notification.dedupe_key.like(f'routine-{routine.id}-%'),
    ).delete(synchronize_session=False)
    RoutineOccurrence.query.filter_by(routine_id=routine.id, user_id=user_id).delete(
        synchronize_session=False
    )
    db.session.delete(routine)
    db.session.commit()


def list_occurrences(
    user_id: int,
    start_str: str | None,
    end_str: str | None,
    entry_type: str | None = None,
    category: str | None = None,
    status: str | None = None,
    include_paused: bool = False,
) -> list[dict]:
    today = get_user_today(user_id)
    start_date = _parse_iso_date(start_str, 'start') or (today - timedelta(days=today.weekday()))
    end_date = _parse_iso_date(end_str, 'end') or (start_date + timedelta(days=6))
    if end_date < start_date:
        raise AppError('End date cannot be earlier than start date.', 400)
    if (end_date - start_date).days > 180:
        raise AppError('Date range cannot exceed 180 days.', 400)

    ensure_user_occurrences(user_id, window_start=start_date, window_end=end_date)

    query = (
        RoutineOccurrence.query.join(Routine, RoutineOccurrence.routine_id == Routine.id)
        .filter(
            RoutineOccurrence.user_id == user_id,
            RoutineOccurrence.scheduled_date >= start_date,
            RoutineOccurrence.scheduled_date <= end_date,
        )
    )
    if not include_paused:
        query = query.filter(Routine.is_active.is_(True))
    if entry_type in ENTRY_TYPES:
        query = query.filter(Routine.entry_type == entry_type)
    if category and category in ROUTINE_CATEGORIES:
        query = query.filter(Routine.category == category)
    if status in OCCURRENCE_STATUSES:
        query = query.filter(RoutineOccurrence.status == status)

    rows = query.order_by(
        RoutineOccurrence.scheduled_date.asc(),
        RoutineOccurrence.start_time.asc(),
        RoutineOccurrence.id.asc(),
    ).all()
    return [occurrence_to_dict(occ) for occ in rows]


def _check_occurrence_ownership(user_id: int, occurrence_id: int) -> RoutineOccurrence:
    occ = RoutineOccurrence.query.filter_by(id=occurrence_id, user_id=user_id).first()
    if not occ:
        raise AppError('Routine occurrence not found.', 404)
    return occ


def update_occurrence_status(user_id: int, occurrence_id: int, status: str) -> dict:
    if status not in OCCURRENCE_STATUSES:
        raise AppError('Status must be Pending, Completed, or Skipped.', 400)
    occ = _check_occurrence_ownership(user_id, occurrence_id)
    occ.status = status
    occ.completed_at = utcnow_naive() if status == 'Completed' else None
    db.session.commit()
    return occurrence_to_dict(occ)


def update_occurrence(user_id: int, occurrence_id: int, data: dict) -> dict:
    if not isinstance(data, dict):
        raise AppError('JSON payload is required.', 400)
    occ = _check_occurrence_ownership(user_id, occurrence_id)

    new_start = _validate_time_str(data['start_time'], 'start_time') if 'start_time' in data else occ.start_time
    new_end = _validate_time_str(data['end_time'], 'end_time') if 'end_time' in data else occ.end_time
    _validate_time_range(new_start, new_end)
    occ.start_time = new_start
    occ.end_time = new_end

    if 'title' in data:
        cleaned_title = sanitize_text(data.get('title'), max_length=200, allow_newlines=False)
        occ.title_override = cleaned_title or None
    if 'notes' in data:
        cleaned_notes = sanitize_text(data.get('notes'), max_length=1000)
        occ.notes = cleaned_notes or None
    if 'status' in data:
        new_status = str(data.get('status') or '').strip()
        if new_status not in OCCURRENCE_STATUSES:
            raise AppError('Status must be Pending, Completed, or Skipped.', 400)
        occ.status = new_status
        occ.completed_at = utcnow_naive() if new_status == 'Completed' else None

    db.session.commit()
    return occurrence_to_dict(occ)


def _times_overlap(s1: str | None, e1: str | None, s2: str | None, e2: str | None) -> bool:
    if not s1 or not s2:
        return False
    m_s1 = _time_to_minutes(s1)
    m_e1 = _time_to_minutes(e1) if e1 else m_s1 + 30
    m_s2 = _time_to_minutes(s2)
    m_e2 = _time_to_minutes(e2) if e2 else m_s2 + 30
    return m_s1 < m_e2 and m_s2 < m_e1


def bulk_create_routines(user_id: int, items: list[dict], check_conflicts: bool = True) -> dict:
    """Validate and atomically create a weekly timetable of routines, detecting time conflicts."""
    if not isinstance(items, list) or not items:
        raise AppError('Provide at least one routine entry for bulk scheduling.', 400)
    if len(items) > 50:
        raise AppError('Bulk creation supports up to 50 entries at once.', 400)

    normalized_entries: list[dict] = []
    for idx, raw in enumerate(items, start=1):
        try:
            fields = _normalize_routine_payload(raw, user_id)
        except AppError as exc:
            raise AppError(f'Entry #{idx}: {exc.message}', exc.status_code)
        normalized_entries.append(fields)

    if check_conflicts:
        # Check intra-batch time conflicts on overlapping weekdays
        conflicts = []
        for i in range(len(normalized_entries)):
            a = normalized_entries[i]
            if a['recurrence_type'] != 'weekly':
                continue
            a_days = set(parse_recurrence_config(a['recurrence_config']).get('weekdays') or [])
            for j in range(i + 1, len(normalized_entries)):
                b = normalized_entries[j]
                if b['recurrence_type'] != 'weekly':
                    continue
                b_days = set(parse_recurrence_config(b['recurrence_config']).get('weekdays') or [])
                shared = sorted(a_days & b_days)
                if shared and _times_overlap(a['start_time'], a['end_time'], b['start_time'], b['end_time']):
                    day_names = ', '.join(WEEKDAY_SHORT[d] for d in shared)
                    conflicts.append(
                        f'"{a["title"]}" ({a["start_time"]}) overlaps "{b["title"]}" ({b["start_time"]}) on {day_names}.'
                    )
        if conflicts:
            raise AppError(
                'Schedule conflicts detected.',
                409,
                details={'conflicts': conflicts},
            )

    created_routines: list[Routine] = []
    today = get_user_today(user_id)
    for fields in normalized_entries:
        routine = Routine(user_id=user_id, **fields)
        db.session.add(routine)
        created_routines.append(routine)

    db.session.flush()
    for routine in created_routines:
        if routine.is_active:
            win_start = min(today, routine.start_date)
            win_end = max(today + timedelta(days=DEFAULT_WINDOW_DAYS), routine.start_date + timedelta(days=30))
            generate_occurrences_for_routine(routine, window_start=win_start, window_end=win_end, commit=False)
    db.session.commit()

    return {
        'created_count': len(created_routines),
        'routines': [routine_to_dict(r) for r in created_routines],
    }


def get_weekly_meal_plan(user_id: int, week_start_str: str | None = None) -> dict:
    """Return a 7-day meal matrix organized by weekday and meal category."""
    today = get_user_today(user_id)
    if week_start_str:
        anchor = _parse_iso_date(week_start_str, 'week_start', required=True)
    else:
        anchor = today
    week_start = anchor - timedelta(days=anchor.weekday())
    week_end = week_start + timedelta(days=6)

    occs = list_occurrences(
        user_id,
        week_start.isoformat(),
        week_end.isoformat(),
        entry_type='meal',
    )

    days = []
    for offset in range(7):
        d = week_start + timedelta(days=offset)
        day_meals = [o for o in occs if o['scheduled_date'] == d.isoformat()]
        by_type = {mt: [] for mt in MEAL_TYPES}
        for m in day_meals:
            key = m['meal_type'] if m['meal_type'] in by_type else 'Custom Meal'
            by_type[key].append(m)
        days.append({
            'date': d.isoformat(),
            'weekday': offset,
            'name': WEEKDAY_NAMES[offset],
            'short': WEEKDAY_SHORT[offset],
            'meals': day_meals,
            'by_type': by_type,
        })

    return {
        'week_start': week_start.isoformat(),
        'week_end': week_end.isoformat(),
        'meal_types': list(MEAL_TYPES),
        'days': days,
    }


def get_scheduler_overview(user_id: int) -> dict:
    """Compute Scheduler & Dashboard summary metrics, today's routines/meals, and upcoming items."""
    today = get_user_today(user_id)
    week_start = today - timedelta(days=today.weekday())
    week_end = week_start + timedelta(days=6)
    upcoming_end = today + timedelta(days=14)

    ensure_user_occurrences(user_id, window_start=week_start, window_end=upcoming_end)

    active_routines_count = Routine.query.filter_by(user_id=user_id, is_active=True).count()
    week_rows = (
        RoutineOccurrence.query.join(Routine, RoutineOccurrence.routine_id == Routine.id)
        .filter(
            RoutineOccurrence.user_id == user_id,
            Routine.is_active.is_(True),
            RoutineOccurrence.scheduled_date >= week_start,
            RoutineOccurrence.scheduled_date <= week_end,
        )
        .order_by(RoutineOccurrence.scheduled_date.asc(), RoutineOccurrence.start_time.asc())
        .all()
    )

    today_str = today.isoformat()
    today_items = [occurrence_to_dict(o) for o in week_rows if o.scheduled_date.isoformat() == today_str]
    today_routines = [item for item in today_items if item['entry_type'] == 'routine']
    today_meals = [item for item in today_items if item['entry_type'] == 'meal']

    completed_this_week = sum(1 for o in week_rows if o.status == 'Completed')
    pending_this_week = sum(1 for o in week_rows if o.status == 'Pending')
    skipped_this_week = sum(1 for o in week_rows if o.status == 'Skipped')
    total_week = len(week_rows)
    completion_pct = round((completed_this_week / total_week) * 100) if total_week else 0

    upcoming_rows = (
        RoutineOccurrence.query.join(Routine, RoutineOccurrence.routine_id == Routine.id)
        .filter(
            RoutineOccurrence.user_id == user_id,
            Routine.is_active.is_(True),
            RoutineOccurrence.scheduled_date > today,
            RoutineOccurrence.scheduled_date <= upcoming_end,
            RoutineOccurrence.status == 'Pending',
        )
        .order_by(RoutineOccurrence.scheduled_date.asc(), RoutineOccurrence.start_time.asc())
        .limit(8)
        .all()
    )

    return {
        'today': today_str,
        'week_start': week_start.isoformat(),
        'week_end': week_end.isoformat(),
        'active_routines': active_routines_count,
        'todays_scheduled': len(today_items),
        'completed_this_week': completed_this_week,
        'pending_this_week': pending_this_week,
        'skipped_this_week': skipped_this_week,
        'total_this_week': total_week,
        'weekly_completion_pct': completion_pct,
        'upcoming_count': len(upcoming_rows),
        'todays_routines': today_routines,
        'todays_meals': today_meals,
        'upcoming_activities': [occurrence_to_dict(o) for o in upcoming_rows],
    }
