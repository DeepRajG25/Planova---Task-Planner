import json
from datetime import datetime, time, timedelta
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from .. import db
from ..errors import AppError
from ..models import BirthdayReminder, Notification, Task, User, utcnow_naive
from .calendar_service import get_user_now, get_user_today, next_birthday_occurrence, parse_reminder_days_json

DEFAULT_NOTIFICATION_PREFS = {
    'deadline_reminders': True,
    'overdue_alerts': True,
    'task_completions': True,
    'milestones': True,
    'connections': True,
    'birthdays': True,
    'routine_reminders': True,
    'meal_reminders': True,
    'collabspace_updates': True,
}


def get_notification_preferences(user_id: int) -> dict[str, bool]:
    """Return merged user notification preferences (all enabled by default)."""
    prefs = dict(DEFAULT_NOTIFICATION_PREFS)
    user = db.session.get(User, user_id)
    if user and user.notification_prefs:
        try:
            stored = json.loads(user.notification_prefs)
            if isinstance(stored, dict):
                for key in DEFAULT_NOTIFICATION_PREFS:
                    if key in stored:
                        prefs[key] = bool(stored[key])
        except (ValueError, TypeError):
            pass
    return prefs


def update_notification_preferences(user_id: int, data: dict) -> dict[str, bool]:
    """Validate and persist per-user notification preference toggles."""
    user = db.session.get(User, user_id)
    if not user:
        raise AppError('User not found', 404)
    if not isinstance(data, dict):
        raise AppError('Preferences payload must be a JSON object', 400)

    prefs = get_notification_preferences(user_id)
    for key, val in data.items():
        if key not in DEFAULT_NOTIFICATION_PREFS:
            raise AppError(f'Unknown notification preference: {key}', 400)
        if not isinstance(val, bool):
            raise AppError(f'Preference "{key}" must be a boolean', 400)
        prefs[key] = val

    user.notification_prefs = json.dumps(prefs)
    db.session.commit()
    return prefs


def is_notification_enabled(user_id: int, pref_key: str) -> bool:
    return get_notification_preferences(user_id).get(pref_key, True)


def notification_to_dict(notif: Notification) -> dict:
    """Serialize a Notification row into API JSON format."""
    title = notif.title or notif.message
    description = notif.description or ''
    return {
        'id': notif.id,
        'title': title,
        'description': description,
        'message': notif.message,
        'category': notif.category or 'system',
        'link': notif.link,
        'read': bool(notif.read),
        'read_at': notif.read_at.isoformat() if notif.read_at else None,
        'created_at': notif.created_at.isoformat() if notif.created_at else None,
    }


def create_notification(
    user_id: int,
    title: str,
    description: str = '',
    category: str = 'system',
    link: str | None = None,
    dedupe_key: str | None = None,
    commit: bool = True,
) -> Notification | None:
    """Create a user-scoped notification with optional deduplication key."""
    if dedupe_key:
        existing = Notification.query.filter_by(user_id=user_id, dedupe_key=dedupe_key).first()
        if existing:
            return None

    notif = Notification(
        user_id=user_id,
        title=title[:140],
        description=description or None,
        message=title[:255],
        category=(category or 'system')[:40],
        link=link[:255] if link else None,
        dedupe_key=dedupe_key[:120] if dedupe_key else None,
        read=False,
    )
    db.session.add(notif)
    if commit:
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            return None
    return notif


def sync_task_deadline_notifications(user_id: int) -> int:
    """Generate idempotent notifications for overdue and due-soon (<24h) active tasks."""
    from .task_service import sync_recurring_tasks
    sync_recurring_tasks(user_id)

    prefs = get_notification_preferences(user_id)
    allow_overdue = prefs.get('overdue_alerts', True)
    allow_upcoming = prefs.get('deadline_reminders', True)
    if not allow_overdue and not allow_upcoming:
        return 0

    now = get_user_now(user_id)
    soon_cutoff = now + timedelta(hours=24)

    active_with_deadline = (
        Task.query.filter(
            Task.user_id == user_id,
            Task.status != 'Completed',
            Task.deadline.isnot(None),
            Task.deadline <= soon_cutoff,
        )
        .order_by(Task.deadline.asc())
        .limit(15)
        .all()
    )

    today_str = now.date().isoformat()
    created_count = 0

    for task in active_with_deadline:
        rec_note = f' Recurring ({task.recurrence_rule.title()}).' if task.recurrence_rule else ''
        if task.deadline < now:
            if not allow_overdue:
                continue
            dedupe = f'task-overdue-{task.id}-{task.deadline.date().isoformat()}-{today_str}'
            title = f'Overdue Task: {task.title}'
            desc = f'Deadline passed ({task.deadline.strftime("%b %d, %Y %I:%M %p")}). Priority: {task.priority}.{rec_note}'
            cat = 'overdue'
            link = '/tasks?filter=overdue'
        else:
            if not allow_upcoming:
                continue
            dedupe = f'task-duesoon-{task.id}-{task.deadline.strftime("%Y%m%d%H%M")}'
            title = f'Upcoming Deadline: {task.title}'
            desc = f'Due soon on {task.deadline.strftime("%b %d, %Y %I:%M %p")}. Priority: {task.priority}.{rec_note}'
            cat = 'deadline'
            link = '/tasks?filter=today'

        if not Notification.query.filter_by(user_id=user_id, dedupe_key=dedupe).first():
            notif = create_notification(
                user_id=user_id,
                title=title,
                description=desc,
                category=cat,
                link=link,
                dedupe_key=dedupe,
                commit=False,
            )
            if notif:
                created_count += 1

    if created_count:
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            return 0
    return created_count


def notify_task_completion_milestone(user_id: int, task: Task | None = None) -> None:
    """Create task completion and cumulative/weekly milestone notifications respecting preferences."""
    prefs = get_notification_preferences(user_id)
    allow_completions = prefs.get('task_completions', True)
    allow_milestones = prefs.get('milestones', True)

    user_now = get_user_now(user_id)
    completed_count = Task.query.filter_by(user_id=user_id, status='Completed').count()
    milestones = {1, 5, 10, 25, 50, 100}

    # First completed task merges completion + milestone 1 into one notification
    if completed_count == 1:
        if allow_milestones or allow_completions:
            task_name = task.title if task else 'your first task'
            title = f'Milestone Reached: 1 Completed — {task.title}' if task else 'Milestone Reached: 1 Completed'
            desc = (
                f'You completed "{task_name}" ({task.category or "Other"} · {task.priority}) and reached your first task milestone in Planova.'
                if task
                else 'Great momentum — you have completed your first task in Planova.'
            )
            create_notification(
                user_id=user_id,
                title=title,
                description=desc,
                category='milestone',
                link='/tasks?filter=completed',
                dedupe_key='milestone-completed-1',
            )
        return

    if task is not None and allow_completions:
        done_dt = task.completed_at or user_now
        rec_note = f' · Recurring ({task.recurrence_rule.title()})' if task.recurrence_rule else ''
        create_notification(
            user_id=user_id,
            title=f'Task Completed: {task.title}',
            description=f'Marked "{task.title}" ({task.category or "Other"} · {task.priority}{rec_note}) as completed on {done_dt.strftime("%b %d, %Y %I:%M %p")}.',
            category='task',
            link='/tasks?filter=completed',
            dedupe_key=f'task-completed-{task.id}-{int(done_dt.timestamp())}',
        )

    if allow_milestones and completed_count in milestones:
        create_notification(
            user_id=user_id,
            title=f'Milestone Reached: {completed_count} Completed',
            description=f'Great momentum — you have completed {completed_count} tasks in Planova.',
            category='milestone',
            link='/',
            dedupe_key=f'milestone-completed-{completed_count}',
        )

    if allow_milestones:
        week_start_date = user_now.date() - timedelta(days=user_now.date().weekday())
        week_start = datetime.combine(week_start_date, time.min)
        week_end_excl = week_start + timedelta(days=7)
        comp_expr = func.coalesce(Task.completed_at, Task.updated_at, Task.created_at)
        weekly_completed = Task.query.filter(
            Task.user_id == user_id,
            Task.status == 'Completed',
            comp_expr >= week_start,
            comp_expr < week_end_excl,
        ).count()
        if weekly_completed in {5, 10, 20, 30}:
            iso_year, iso_week, _ = user_now.date().isocalendar()
            create_notification(
                user_id=user_id,
                title=f'Weekly Milestone: {weekly_completed} Tasks Completed This Week',
                description=f'Weekly productivity milestone unlocked — {weekly_completed} tasks completed in Week {iso_week}, {iso_year}.',
                category='milestone',
                link='/',
                dedupe_key=f'weekly-milestone-{iso_year}-W{iso_week:02d}-{weekly_completed}',
            )


def notify_connection_request_received(
    recipient_user_id: int,
    sender_user_id: int,
    sender_name: str,
    request_id: int | str | None = None,
) -> Notification | None:
    """Notify a user when another user sends them a connection request."""
    if not is_notification_enabled(recipient_user_id, 'connections'):
        return None
    suffix = request_id if request_id is not None else sender_user_id
    return create_notification(
        user_id=recipient_user_id,
        title=f'New Connection Request from {sender_name}',
        description=f'{sender_name} wants to connect with you on Planova.',
        category='connection',
        link='/connections',
        dedupe_key=f'conn-req-{recipient_user_id}-{suffix}',
    )


def notify_connection_request_accepted(
    requester_user_id: int,
    accepter_user_id: int,
    accepter_name: str,
    request_id: int | str | None = None,
) -> Notification | None:
    """Notify a requester when their connection request is accepted."""
    if not is_notification_enabled(requester_user_id, 'connections'):
        return None
    suffix = request_id if request_id is not None else accepter_user_id
    return create_notification(
        user_id=requester_user_id,
        title=f'{accepter_name} Accepted Your Connection Request',
        description=f'{accepter_name} accepted your connection request. You are now connected on Planova.',
        category='connection',
        link='/connections',
        dedupe_key=f'conn-acc-{requester_user_id}-{suffix}',
    )


def notify_new_connection(
    user_id: int,
    connected_user_id: int,
    connected_name: str,
    connection_id: int | str | None = None,
) -> Notification | None:
    """Notify a user when they become connected with another Planova member."""
    if not is_notification_enabled(user_id, 'connections'):
        return None
    suffix = connection_id if connection_id is not None else connected_user_id
    return create_notification(
        user_id=user_id,
        title=f'Connected with {connected_name}',
        description=f'You are now connected with {connected_name} on Planova.',
        category='connection',
        link='/connections',
        dedupe_key=f'conn-new-{user_id}-{suffix}',
    )


def notify_connection_request_declined(
    requester_user_id: int,
    decliner_user_id: int,
    decliner_name: str,
    request_id: int | str | None = None,
) -> Notification | None:
    """Optionally notify a requester when their connection request is declined."""
    if not is_notification_enabled(requester_user_id, 'connections'):
        return None
    suffix = request_id if request_id is not None else decliner_user_id
    return create_notification(
        user_id=requester_user_id,
        title='Connection Request Declined',
        description=f'{decliner_name} declined your connection request.',
        category='connection',
        link='/connections',
        dedupe_key=f'conn-dec-{requester_user_id}-{suffix}',
    )


def notify_connection_request_cancelled(
    recipient_user_id: int,
    sender_user_id: int,
    sender_name: str,
    request_id: int | str | None = None,
) -> Notification | None:
    """Optionally notify a recipient when a pending connection request is cancelled."""
    if not is_notification_enabled(recipient_user_id, 'connections'):
        return None
    suffix = request_id if request_id is not None else sender_user_id
    return create_notification(
        user_id=recipient_user_id,
        title='Connection Request Cancelled',
        description=f'{sender_name} cancelled their pending connection request.',
        category='connection',
        link='/connections',
        dedupe_key=f'conn-can-{recipient_user_id}-{suffix}',
    )


def sync_birthday_notifications(user_id: int) -> int:
    """Generate idempotent birthday reminder notifications respecting user timezone & preferences."""
    if not is_notification_enabled(user_id, 'birthdays'):
        return 0
    user_today = get_user_today(user_id)
    birthdays = BirthdayReminder.query.filter_by(user_id=user_id).all()
    if not birthdays:
        return 0

    created_count = 0
    for b in birthdays:
        occ_date, days_left = next_birthday_occurrence(b.date_of_birth, user_today)
        prefs = parse_reminder_days_json(b.reminder_days)
        if days_left not in prefs:
            continue

        dedupe = f'birthday-{b.id}-{occ_date.isoformat()}-d{days_left}'
        if Notification.query.filter_by(user_id=user_id, dedupe_key=dedupe).first():
            continue

        if days_left == 0:
            title = f"🎂 Today is {b.person_name}'s Birthday!"
            desc = f"Celebrate and wish {b.person_name} a happy birthday today ({occ_date.strftime('%b %d')})."
        elif days_left == 1:
            title = f"🎂 {b.person_name}'s Birthday is Tomorrow"
            desc = f"Reminder: {b.person_name}'s birthday is in 1 day ({occ_date.strftime('%b %d')})."
        else:
            title = f"🎂 Upcoming Birthday: {b.person_name}"
            desc = f"Reminder: {b.person_name}'s birthday is in {days_left} days ({occ_date.strftime('%b %d')})."

        notif = create_notification(
            user_id=user_id,
            title=title,
            description=desc,
            category='birthday',
            link='/calendar',
            dedupe_key=dedupe,
            commit=False,
        )
        if notif:
            created_count += 1

    if created_count:
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            return 0
    return created_count


def sync_routine_notifications(user_id: int) -> int:
    """Generate deduplicated reminders for upcoming and missed routines/meals."""
    from ..models import Routine, RoutineOccurrence
    from .scheduler_service import ensure_user_occurrences

    allow_routines = is_notification_enabled(user_id, 'routine_reminders')
    allow_meals = is_notification_enabled(user_id, 'meal_reminders')
    if not allow_routines and not allow_meals:
        return 0

    user_now = get_user_now(user_id)
    user_today = user_now.date()
    ensure_user_occurrences(user_id, window_start=user_today, window_end=user_today)

    rows = (
        RoutineOccurrence.query.join(Routine, RoutineOccurrence.routine_id == Routine.id)
        .filter(
            RoutineOccurrence.user_id == user_id,
            Routine.is_active.is_(True),
            Routine.reminder_enabled.is_(True),
            RoutineOccurrence.scheduled_date == user_today,
            RoutineOccurrence.status == 'Pending',
        )
        .all()
    )
    if not rows:
        return 0

    created_count = 0
    for occ in rows:
        routine = occ.routine
        is_meal = routine.entry_type == 'meal'
        if is_meal and not allow_meals:
            continue
        if not is_meal and not allow_routines:
            continue

        start_time_str = occ.start_time or routine.start_time
        if not start_time_str:
            continue
        try:
            hh, mm = start_time_str.split(':')
            sched_dt = datetime.combine(occ.scheduled_date, time(int(hh), int(mm)))
        except (ValueError, TypeError):
            continue

        minutes_until = (sched_dt - user_now).total_seconds() / 60.0
        rem_mins = max(0, int(routine.reminder_minutes or 15))
        title_label = occ.title_override or routine.title
        link = f'/scheduler?routine={routine.id}'

        if 0 <= minutes_until <= rem_mins:
            dedupe = f'routine-{routine.id}-occ-{occ.id}-soon'
            label_prefix = 'Meal reminder' if is_meal else 'Routine reminder'
            notif = create_notification(
                user_id=user_id,
                title=f'{label_prefix}: {title_label}',
                description=f'Scheduled at {start_time_str} today ({routine.category}).',
                category='meal' if is_meal else 'routine',
                link=link,
                dedupe_key=dedupe,
                commit=False,
            )
            if notif:
                created_count += 1
        elif minutes_until < -30:
            dedupe = f'routine-{routine.id}-occ-{occ.id}-missed'
            label_prefix = 'Missed meal' if is_meal else 'Missed routine'
            notif = create_notification(
                user_id=user_id,
                title=f'{label_prefix}: {title_label}',
                description=f'Was scheduled at {start_time_str} today and is still pending.',
                category='meal' if is_meal else 'routine',
                link=link,
                dedupe_key=dedupe,
                commit=False,
            )
            if notif:
                created_count += 1

    if created_count:
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            return 0
    return created_count


def run_scheduled_notification_sync() -> dict:
    """Synchronize deadline, birthday, routine, and scheduled broadcast notifications."""
    from .broadcast_service import dispatch_due_broadcasts
    total_created = dispatch_due_broadcasts()
    user_ids = [row[0] for row in db.session.query(User.id).all()]
    for uid in user_ids:
        total_created += sync_task_deadline_notifications(uid)
        total_created += sync_birthday_notifications(uid)
        total_created += sync_routine_notifications(uid)
    return {
        'users_synced': len(user_ids),
        'created_notifications': total_created,
    }


def list_user_notifications(user_id: int, limit: int = 20) -> dict:
    """Sync real task deadline, birthday, routine, and scheduled broadcast alerts."""
    from .broadcast_service import dispatch_due_broadcasts
    dispatch_due_broadcasts()
    sync_task_deadline_notifications(user_id)
    sync_birthday_notifications(user_id)
    sync_routine_notifications(user_id)
    capped_limit = max(1, min(int(limit), 50))
    items = (
        Notification.query.filter_by(user_id=user_id)
        .order_by(Notification.created_at.desc(), Notification.id.desc())
        .limit(capped_limit)
        .all()
    )
    unread_count = Notification.query.filter_by(user_id=user_id, read=False).count()
    return {
        'notifications': [notification_to_dict(n) for n in items],
        'unread_count': unread_count,
    }


def mark_notification_read(user_id: int, notif_id: int) -> dict:
    """Mark a single notification owned by the user as read."""
    notif = Notification.query.filter_by(id=notif_id, user_id=user_id).first_or_404()
    if not notif.read:
        notif.read = True
        notif.read_at = utcnow_naive()
        db.session.commit()
    unread_count = Notification.query.filter_by(user_id=user_id, read=False).count()
    return {
        'notification': notification_to_dict(notif),
        'unread_count': unread_count,
    }


def mark_all_notifications_read(user_id: int) -> dict:
    """Mark all unread notifications for the user as read."""
    now = utcnow_naive()
    updated = (
        Notification.query.filter_by(user_id=user_id, read=False)
        .update({'read': True, 'read_at': now}, synchronize_session=False)
    )
    db.session.commit()
    return {
        'marked_read': updated,
        'unread_count': 0,
    }
