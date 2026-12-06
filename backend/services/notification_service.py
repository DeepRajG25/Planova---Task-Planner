from datetime import datetime, timedelta
from sqlalchemy.exc import IntegrityError
from .. import db
from ..models import Notification, Task, utcnow_naive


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


def sync_task_deadline_notifications(user_id: int) -> None:
    """Generate idempotent notifications for overdue and due-soon (<24h) active tasks."""
    now = datetime.now()
    soon_cutoff = now + timedelta(hours=24)

    active_with_deadline = (
        Task.query.filter(
            Task.user_id == user_id,
            Task.status != 'Completed',
            Task.deadline.isnot(None),
            Task.deadline <= soon_cutoff,
        )
        .order_by(Task.deadline.asc())
        .limit(10)
        .all()
    )

    today_str = now.date().isoformat()
    created_any = False

    for task in active_with_deadline:
        if task.deadline < now:
            dedupe = f'task-overdue-{task.id}-{today_str}'
            title = f'Overdue Task: {task.title}'
            desc = f'Deadline passed ({task.deadline.strftime("%b %d, %Y")}). Priority: {task.priority}.'
            cat = 'deadline'
        else:
            dedupe = f'task-duesoon-{task.id}-{task.deadline.date().isoformat()}'
            title = f'Due Soon: {task.title}'
            desc = f'Scheduled deadline on {task.deadline.strftime("%b %d, %Y %I:%M %p")}. Priority: {task.priority}.'
            cat = 'deadline'

        if not Notification.query.filter_by(user_id=user_id, dedupe_key=dedupe).first():
            notif = create_notification(
                user_id=user_id,
                title=title,
                description=desc,
                category=cat,
                link='/tasks',
                dedupe_key=dedupe,
                commit=False,
            )
            if notif:
                created_any = True

    if created_any:
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()


def notify_task_completion_milestone(user_id: int) -> None:
    """Create a real milestone notification when a user hits completion milestones."""
    completed_count = Task.query.filter_by(user_id=user_id, status='Completed').count()
    milestones = {1, 5, 10, 25, 50, 100}
    if completed_count in milestones:
        label = 'first task' if completed_count == 1 else f'{completed_count} tasks'
        create_notification(
            user_id=user_id,
            title=f'Milestone Reached: {completed_count} Completed',
            description=f'Great momentum — you have completed your {label} in Planova.',
            category='task',
            link='/',
            dedupe_key=f'milestone-completed-{completed_count}',
        )


def list_user_notifications(user_id: int, limit: int = 20) -> dict:
    """Sync real task deadline alerts and return latest notifications + unread count."""
    sync_task_deadline_notifications(user_id)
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
