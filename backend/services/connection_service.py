from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from .. import db
from ..errors import AppError
from ..models import Connection, ConnectionRequest, User, utcnow_naive
from ..validators import sanitize_text
from .notification_service import (
    notify_connection_request_accepted,
    notify_connection_request_cancelled,
    notify_connection_request_declined,
    notify_connection_request_received,
)

VALID_REQUEST_STATUSES = ('Pending', 'Accepted', 'Declined', 'Cancelled')


def canonical_pair(user_a_id: int, user_b_id: int) -> tuple[int, int]:
    return (min(user_a_id, user_b_id), max(user_a_id, user_b_id))


def are_users_connected(user_a_id: int, user_b_id: int) -> bool:
    if user_a_id == user_b_id:
        return True
    low, high = canonical_pair(user_a_id, user_b_id)
    return Connection.query.filter_by(user_low_id=low, user_high_id=high).first() is not None


def _safe_avatar_url(viewer_id: int, target_user: User, is_connected: bool) -> str:
    """Expose uploaded custom pictures only to the user or accepted connections."""
    if (viewer_id == target_user.id or is_connected) and target_user.avatar == 'custom':
        return f'/api/profile/avatar/{target_user.id}'
    if (viewer_id == target_user.id or is_connected) and target_user.custom_avatar_data:
        return target_user.avatar_url
    avatar_id = target_user.avatar if target_user.avatar not in (None, 'custom') else 'avatar-01'
    return f'/static/img/avatars/{avatar_id}.svg'


def public_user_dict(
    viewer_id: int,
    target_user: User,
    connection_status: str = 'none',
    request_id: int | None = None,
    connected_at=None,
) -> dict:
    """Serialize public-only user fields without private email, DOB, or internal settings."""
    is_connected = connection_status == 'connected'
    return {
        'id': target_user.id,
        'display_name': target_user.full_name or target_user.username,
        'full_name': target_user.full_name or '',
        'username': target_user.username,
        'avatar_url': _safe_avatar_url(viewer_id, target_user, is_connected),
        'joined_label': target_user.created_at.strftime('%b %Y') if target_user.created_at else '',
        'connection_status': connection_status,
        'request_id': request_id,
        'connected_at': connected_at.isoformat() if connected_at else None,
    }


def _relation_maps_for_user(user_id: int) -> tuple[dict[int, Connection], dict[int, ConnectionRequest], dict[int, ConnectionRequest]]:
    connections = Connection.query.filter(
        or_(Connection.user_low_id == user_id, Connection.user_high_id == user_id)
    ).all()
    conn_map: dict[int, Connection] = {}
    for c in connections:
        other_id = c.user_high_id if c.user_low_id == user_id else c.user_low_id
        conn_map[other_id] = c

    pending_reqs = ConnectionRequest.query.filter(
        ConnectionRequest.status == 'Pending',
        or_(ConnectionRequest.sender_id == user_id, ConnectionRequest.recipient_id == user_id),
    ).all()
    outgoing_map: dict[int, ConnectionRequest] = {}
    incoming_map: dict[int, ConnectionRequest] = {}
    for req in pending_reqs:
        if req.sender_id == user_id:
            outgoing_map[req.recipient_id] = req
        else:
            incoming_map[req.sender_id] = req
    return conn_map, incoming_map, outgoing_map


def search_people(viewer_id: int, raw_query: str | None = None) -> list[dict]:
    """Search registered users by username or display name with public fields and relation state."""
    cleaned = sanitize_text(raw_query or '', max_length=80, allow_newlines=False)
    query = User.query.filter(User.id != viewer_id)
    if cleaned:
        like = f'%{cleaned}%'
        query = query.filter(or_(User.username.ilike(like), User.full_name.ilike(like)))

    users = query.order_by(User.username.asc()).limit(30).all()
    conn_map, incoming_map, outgoing_map = _relation_maps_for_user(viewer_id)

    results = []
    for u in users:
        if u.id in conn_map:
            status = 'connected'
            req_id = None
            conn_at = conn_map[u.id].connected_at
        elif u.id in incoming_map:
            status = 'pending_incoming'
            req_id = incoming_map[u.id].id
            conn_at = None
        elif u.id in outgoing_map:
            status = 'pending_outgoing'
            req_id = outgoing_map[u.id].id
            conn_at = None
        else:
            status = 'none'
            req_id = None
            conn_at = None
        results.append(public_user_dict(viewer_id, u, status, req_id, conn_at))
    return results


def get_connections_overview(user_id: int, search_query: str | None = None) -> dict:
    """Return user's active connections, incoming pending requests, and outgoing pending requests."""
    cleaned = sanitize_text(search_query or '', max_length=80, allow_newlines=False).lower()

    conn_rows = (
        Connection.query.filter(
            or_(Connection.user_low_id == user_id, Connection.user_high_id == user_id)
        )
        .order_by(Connection.connected_at.desc())
        .all()
    )
    connections = []
    for row in conn_rows:
        other = row.user_high if row.user_low_id == user_id else row.user_low
        if not other:
            continue
        if cleaned:
            haystack = f'{other.username} {other.full_name or ""}'.lower()
            if cleaned not in haystack:
                continue
        connections.append(
            public_user_dict(
                user_id,
                other,
                connection_status='connected',
                connected_at=row.connected_at,
            )
        )

    incoming_rows = (
        ConnectionRequest.query.filter_by(recipient_id=user_id, status='Pending')
        .order_by(ConnectionRequest.created_at.desc())
        .all()
    )
    incoming_requests = [
        {
            'id': req.id,
            'status': req.status,
            'created_at': req.created_at.isoformat() if req.created_at else None,
            'user': public_user_dict(user_id, req.sender, 'pending_incoming', req.id),
        }
        for req in incoming_rows
        if req.sender
    ]

    outgoing_rows = (
        ConnectionRequest.query.filter_by(sender_id=user_id, status='Pending')
        .order_by(ConnectionRequest.created_at.desc())
        .all()
    )
    outgoing_requests = [
        {
            'id': req.id,
            'status': req.status,
            'created_at': req.created_at.isoformat() if req.created_at else None,
            'user': public_user_dict(user_id, req.recipient, 'pending_outgoing', req.id),
        }
        for req in outgoing_rows
        if req.recipient
    ]

    return {
        'connections': connections,
        'incoming_requests': incoming_requests,
        'outgoing_requests': outgoing_requests,
    }


def get_public_profile(viewer_id: int, target_user_id: int) -> dict:
    """Return safe public profile details for another Planova user."""
    target = db.session.get(User, target_user_id)
    if not target:
        raise AppError('User not found.', 404)
    if target.id == viewer_id:
        return public_user_dict(viewer_id, target, 'self')

    conn_map, incoming_map, outgoing_map = _relation_maps_for_user(viewer_id)
    if target.id in conn_map:
        return public_user_dict(viewer_id, target, 'connected', None, conn_map[target.id].connected_at)
    if target.id in incoming_map:
        return public_user_dict(viewer_id, target, 'pending_incoming', incoming_map[target.id].id)
    if target.id in outgoing_map:
        return public_user_dict(viewer_id, target, 'pending_outgoing', outgoing_map[target.id].id)
    return public_user_dict(viewer_id, target, 'none')


def send_connection_request(sender_id: int, recipient_id) -> dict:
    """Create a Pending connection request from sender_id to recipient_id and notify recipient."""
    if isinstance(recipient_id, bool) or recipient_id is None:
        raise AppError('Valid recipient_id is required.', 400)
    try:
        target_id = int(recipient_id)
    except (TypeError, ValueError):
        raise AppError('Valid recipient_id is required.', 400)

    if target_id == sender_id:
        raise AppError('You cannot send a connection request to yourself.', 400)

    sender = db.session.get(User, sender_id)
    recipient = db.session.get(User, target_id)
    if not sender or not recipient:
        raise AppError('User not found.', 404)

    if are_users_connected(sender_id, target_id):
        raise AppError('You are already connected with this user.', 409)

    existing_same = ConnectionRequest.query.filter_by(
        sender_id=sender_id,
        recipient_id=target_id,
        status='Pending',
    ).first()
    if existing_same:
        raise AppError('You have already sent a connection request to this user.', 409)

    existing_reverse = ConnectionRequest.query.filter_by(
        sender_id=target_id,
        recipient_id=sender_id,
        status='Pending',
    ).first()
    if existing_reverse:
        raise AppError(
            'This user has already sent you a pending connection request. Accept it in Incoming Requests.',
            409,
        )

    req = ConnectionRequest(sender_id=sender_id, recipient_id=target_id, status='Pending')
    try:
        db.session.add(req)
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        raise AppError('Unable to send connection request. Please try again.', 500)

    sender_name = sender.full_name or sender.username
    notify_connection_request_received(target_id, sender_id, sender_name, request_id=req.id)

    return {
        'message': f'Connection request sent to {recipient.full_name or recipient.username}.',
        'request': {
            'id': req.id,
            'status': req.status,
            'created_at': req.created_at.isoformat() if req.created_at else None,
            'user': public_user_dict(sender_id, recipient, 'pending_outgoing', req.id),
        },
    }


def respond_to_connection_request(actor_id: int, request_id: int, action: str) -> dict:
    """Enforce status transitions and user permissions for accept, decline, or cancel."""
    req = db.session.get(ConnectionRequest, request_id)
    if not req:
        raise AppError('Connection request not found.', 404)

    if action in ('accept', 'decline') and req.recipient_id != actor_id:
        raise AppError('Only the intended recipient can respond to this request.', 403)
    if action == 'cancel' and req.sender_id != actor_id:
        raise AppError('Only the sender can cancel this connection request.', 403)

    if req.status != 'Pending':
        raise AppError(f'This connection request has already been {req.status.lower()}.', 409)

    now = utcnow_naive()
    sender = db.session.get(User, req.sender_id)
    recipient = db.session.get(User, req.recipient_id)
    sender_name = sender.full_name or sender.username if sender else 'User'
    recipient_name = recipient.full_name or recipient.username if recipient else 'User'

    if action == 'accept':
        low, high = canonical_pair(req.sender_id, req.recipient_id)
        if Connection.query.filter_by(user_low_id=low, user_high_id=high).first():
            req.status = 'Accepted'
            req.responded_at = now
            db.session.commit()
            raise AppError('You are already connected with this user.', 409)

        conn = Connection(
            user_low_id=low,
            user_high_id=high,
            initiated_by_id=req.sender_id,
            connected_at=now,
        )
        req.status = 'Accepted'
        req.responded_at = now
        try:
            db.session.add(conn)
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            raise AppError('Connection already exists.', 409)

        notify_connection_request_accepted(req.sender_id, req.recipient_id, recipient_name, request_id=req.id)
        return {
            'message': f'You are now connected with {sender_name}.',
            'status': req.status,
            'connection': public_user_dict(actor_id, sender, 'connected', connected_at=conn.connected_at),
        }

    if action == 'decline':
        req.status = 'Declined'
        req.responded_at = now
        db.session.commit()
        notify_connection_request_declined(req.sender_id, req.recipient_id, recipient_name, request_id=req.id)
        return {'message': 'Connection request declined.', 'status': req.status}

    if action == 'cancel':
        req.status = 'Cancelled'
        req.responded_at = now
        db.session.commit()
        notify_connection_request_cancelled(req.recipient_id, req.sender_id, sender_name, request_id=req.id)
        return {'message': 'Connection request cancelled.', 'status': req.status}

    raise AppError('Unsupported connection action.', 400)


def remove_connection(user_id: int, other_user_id: int) -> dict:
    """Remove an established connection cleanly between user_id and other_user_id."""
    if other_user_id == user_id:
        raise AppError('Invalid user specified.', 400)
    low, high = canonical_pair(user_id, other_user_id)
    conn = Connection.query.filter_by(user_low_id=low, user_high_id=high).first()
    if not conn:
        raise AppError('Connection not found.', 404)

    db.session.delete(conn)
    db.session.commit()
    return {'message': 'Connection removed successfully.'}
