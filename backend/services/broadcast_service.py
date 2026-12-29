"""Global Admin Notification Center service (reuses existing Notification table)."""

import json
from datetime import datetime, timedelta

from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError

from .. import db
from ..errors import AppError
from ..models import Notification, NotificationBroadcast, User, utcnow_naive
from ..validators import sanitize_text
from .admin_service import log_admin_action
from .notification_service import create_notification

BROADCAST_TYPES = (
    'Announcement',
    'Maintenance',
    'Feature Update',
    'Important Alert',
    'General Information',
)
BROADCAST_PRIORITIES = ('Normal', 'High', 'Urgent')
AUDIENCE_TYPES = ('all', 'active', 'inactive', 'admins', 'selected')


def _validate_action_url(raw: str | None) -> str | None:
    cleaned = sanitize_text(raw, max_length=255, allow_newlines=False)
    if not cleaned:
        return None
    if cleaned.startswith('/') and not cleaned.startswith('//'):
        return cleaned
    lower = cleaned.lower()
    if lower.startswith('https://') or lower.startswith('http://'):
        return cleaned
    raise AppError('Action URL must start with "/", "https://", or "http://".', 400)


def _resolve_recipient_ids(audience_type: str, target_user_ids: list[int] | None = None) -> list[int]:
    if audience_type == 'all':
        return [uid for (uid,) in db.session.query(User.id).filter_by(is_suspended=False).all()]
    if audience_type == 'active':
        cutoff = utcnow_naive() - timedelta(days=30)
        return [
            uid for (uid,) in db.session.query(User.id)
            .filter(User.is_suspended.is_(False))
            .filter(or_(User.last_active_at >= cutoff, User.last_login_at >= cutoff))
            .all()
        ]
    if audience_type == 'inactive':
        cutoff = utcnow_naive() - timedelta(days=30)
        return [
            uid for (uid,) in db.session.query(User.id)
            .filter(User.is_suspended.is_(False))
            .filter(or_(User.last_active_at.is_(None), User.last_active_at < cutoff))
            .all()
        ]
    if audience_type == 'admins':
        return [
            uid for (uid,) in db.session.query(User.id)
            .filter_by(is_admin=True, is_suspended=False)
            .all()
        ]
    if audience_type == 'selected':
        if not target_user_ids:
            return []
        unique_ids = sorted({int(uid) for uid in target_user_ids if str(uid).isdigit()})
        if not unique_ids:
            return []
        return [
            uid for (uid,) in db.session.query(User.id)
            .filter(User.id.in_(unique_ids), User.is_suspended.is_(False))
            .all()
        ]
    raise AppError('Invalid audience type.', 400)


def _deliver_broadcast(broadcast: NotificationBroadcast) -> int:
    try:
        target_ids = json.loads(broadcast.target_user_ids_json or '[]')
    except (ValueError, TypeError):
        target_ids = []
    recipients = _resolve_recipient_ids(broadcast.audience_type, target_ids)
    if not recipients:
        broadcast.status = 'Empty'
        broadcast.recipient_count = 0
        broadcast.sent_at = utcnow_naive()
        return 0

    prefix = f'[{broadcast.notification_type}] ' if broadcast.notification_type != 'Announcement' else ''
    full_title = f'{prefix}{broadcast.title}'[:140]
    created = 0
    for uid in recipients:
        dedupe = f'broadcast-{broadcast.id}-u{uid}'
        notif = create_notification(
            user_id=uid,
            title=full_title,
            description=broadcast.message,
            category='announcement',
            link=broadcast.action_url,
            dedupe_key=dedupe,
            commit=False,
        )
        if notif:
            created += 1

    broadcast.recipient_count = Notification.query.filter(
        Notification.dedupe_key.like(f'broadcast-{broadcast.id}-u%')
    ).count() or created
    broadcast.sent_at = utcnow_naive()
    broadcast.status = 'Sent'
    return created


def dispatch_due_broadcasts() -> int:
    """Deliver any scheduled broadcasts whose scheduled_at has arrived."""
    now = utcnow_naive()
    due = NotificationBroadcast.query.filter(
        NotificationBroadcast.status == 'Scheduled',
        NotificationBroadcast.scheduled_at.isnot(None),
        NotificationBroadcast.scheduled_at <= now,
    ).all()
    if not due:
        return 0

    total_created = 0
    for b in due:
        total_created += _deliver_broadcast(b)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return 0
    return total_created


def _broadcast_to_dict(b: NotificationBroadcast, include_message: bool = False) -> dict:
    # Live read count computed strictly from persisted Notification rows
    read_count = Notification.query.filter(
        Notification.dedupe_key.like(f'broadcast-{b.id}-u%'),
        Notification.read.is_(True),
    ).count()
    actual_recipients = Notification.query.filter(
        Notification.dedupe_key.like(f'broadcast-{b.id}-u%'),
    ).count()
    data = {
        'id': b.id,
        'title': b.title,
        'notification_type': b.notification_type,
        'priority': b.priority,
        'audience_type': b.audience_type,
        'action_url': b.action_url or '',
        'scheduled_at': b.scheduled_at.isoformat() if b.scheduled_at else None,
        'sent_at': b.sent_at.isoformat() if b.sent_at else None,
        'status': b.status,
        'recipient_count': actual_recipients if b.status == 'Sent' else b.recipient_count,
        'read_count': read_count,
        'created_by': b.created_by.username if b.created_by else 'System',
        'created_at': b.created_at.isoformat() if b.created_at else None,
    }
    if include_message:
        data['message'] = b.message
    return data


def create_broadcast(actor_id: int, data: dict) -> dict:
    title = sanitize_text(data.get('title'), max_length=140, allow_newlines=False)
    if not title:
        raise AppError('Notification title is required.', 400)
    message = sanitize_text(data.get('message'), max_length=2000)
    if not message:
        raise AppError('Notification message is required.', 400)
    notif_type = sanitize_text(data.get('notification_type') or 'Announcement', max_length=40, allow_newlines=False)
    if notif_type not in BROADCAST_TYPES:
        raise AppError(f'Invalid notification type. Choose from: {", ".join(BROADCAST_TYPES)}.', 400)
    priority = sanitize_text(data.get('priority') or 'Normal', max_length=20, allow_newlines=False)
    if priority not in BROADCAST_PRIORITIES:
        raise AppError('Priority must be Normal, High, or Urgent.', 400)
    audience = sanitize_text(data.get('audience_type') or 'all', max_length=40, allow_newlines=False).lower()
    if audience not in AUDIENCE_TYPES:
        raise AppError('Invalid audience type.', 400)

    raw_selected = data.get('target_user_ids') or []
    if isinstance(raw_selected, str):
        raw_selected = [p.strip() for p in raw_selected.split(',') if p.strip()]
    selected_ids = []
    if audience == 'selected':
        for item in raw_selected:
            if not str(item).isdigit():
                raise AppError('Selected user IDs must be numeric.', 400)
            selected_ids.append(int(item))
        selected_ids = sorted(set(selected_ids))

    action_url = _validate_action_url(data.get('action_url'))

    scheduled_at = None
    raw_sched = (data.get('scheduled_at') or '').strip()
    if raw_sched:
        try:
            scheduled_at = datetime.fromisoformat(raw_sched.replace('Z', ''))
        except ValueError:
            raise AppError('Invalid scheduled_at datetime format.', 400)

    is_scheduled = bool(scheduled_at and scheduled_at > utcnow_naive())
    broadcast = NotificationBroadcast(
        title=title,
        message=message,
        notification_type=notif_type,
        priority=priority,
        audience_type=audience,
        target_user_ids_json=json.dumps(selected_ids),
        action_url=action_url,
        scheduled_at=scheduled_at if is_scheduled else None,
        status='Scheduled' if is_scheduled else 'Sent',
        created_by_id=actor_id,
    )
    db.session.add(broadcast)
    db.session.flush()

    if not is_scheduled:
        _deliver_broadcast(broadcast)
        action_name = 'broadcast_sent'
    else:
        action_name = 'broadcast_scheduled'

    log_admin_action(
        actor_id,
        action_name,
        'broadcast',
        broadcast.id,
        reason=f'{notif_type} ({audience}): {title}',
        metadata={'recipients': broadcast.recipient_count, 'status': broadcast.status},
    )
    db.session.commit()
    return _broadcast_to_dict(broadcast, include_message=True)


def list_broadcasts() -> list[dict]:
    dispatch_due_broadcasts()
    rows = NotificationBroadcast.query.order_by(NotificationBroadcast.created_at.desc()).limit(100).all()
    return [_broadcast_to_dict(b) for b in rows]


def get_broadcast_detail(broadcast_id: int) -> dict:
    dispatch_due_broadcasts()
    b = db.session.get(NotificationBroadcast, broadcast_id)
    if not b:
        raise AppError('Broadcast not found.', 404)
    return _broadcast_to_dict(b, include_message=True)


def cancel_broadcast(actor_id: int, broadcast_id: int) -> dict:
    b = db.session.get(NotificationBroadcast, broadcast_id)
    if not b:
        raise AppError('Broadcast not found.', 404)
    if b.status != 'Scheduled':
        raise AppError('Only scheduled broadcasts can be cancelled.', 400)
    b.status = 'Cancelled'
    log_admin_action(actor_id, 'broadcast_cancelled', 'broadcast', b.id, reason=f'Cancelled scheduled broadcast "{b.title}"')
    db.session.commit()
    return _broadcast_to_dict(b, include_message=True)
