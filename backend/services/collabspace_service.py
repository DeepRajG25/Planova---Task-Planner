"""Unified business logic for Planova CollabSpace (communities, feeds, tasks, projects, files, polls, moderation)."""

import json
from io import BytesIO
import os
import re
import uuid
from datetime import date, datetime, timedelta

from flask import current_app
from sqlalchemy import func, or_
from sqlalchemy.exc import IntegrityError
from werkzeug.utils import secure_filename

from .. import db
from ..errors import AppError
from ..models import (
    CollabPersonalTaskLink,
    CollabProject,
    CollabSpace,
    CollabSpaceActivity,
    CollabSpaceFile,
    CollabSpaceJoinRequest,
    CollabSpaceMembership,
    CollabSpacePoll,
    CollabSpacePost,
    CollabSpaceReport,
    PollOption,
    PollVote,
    PostAcknowledgement,
    PostComment,
    SharedTask,
    Task,
    User,
    utcnow_naive,
)
from ..validators import sanitize_text, validate_hex_color
from .notification_service import create_notification, is_notification_enabled

SPACE_CATEGORIES = (
    'Academic',
    'Study Group',
    'Project Team',
    'Professional',
    'General Community',
    'Club / Organization',
)

POST_CATEGORIES = (
    'Assignment',
    'Exam',
    'Announcement',
    'Event',
    'Resource',
    'Discussion',
)

TASK_STATUSES = ('To Do', 'In Progress', 'Completed', 'Cancelled')
TASK_PRIORITIES = ('Critical', 'High', 'Medium', 'Low')
PROJECT_STATUSES = ('Planning', 'Active', 'On Hold', 'Completed', 'Archived')
ROLES = ('owner', 'admin', 'moderator', 'member')
ROLE_RANK = {'member': 1, 'moderator': 2, 'admin': 3, 'owner': 4}

MAX_FILE_BYTES = 5 * 1024 * 1024  # 5 MB
ALLOWED_FILE_EXTENSIONS = {
    '.pdf': 'application/pdf',
    '.doc': 'application/msword',
    '.docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
    '.ppt': 'application/vnd.ms-powerpoint',
    '.pptx': 'application/vnd.openxmlformats-officedocument.presentationml.presentation',
    '.xls': 'application/vnd.ms-excel',
    '.xlsx': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    '.csv': 'text/csv',
    '.jpg': 'image/jpeg',
    '.jpeg': 'image/jpeg',
    '.png': 'image/png',
    '.webp': 'image/webp',
}
ALLOWED_MIME_PREFIXES_OR_VALUES = set(ALLOWED_FILE_EXTENSIONS.values()) | {
    'application/octet-stream',
    'text/plain',
    'application/csv',
}


def _max_file_bytes() -> int:
    return 4 * 1024 * 1024 if os.getenv('VERCEL') else MAX_FILE_BYTES


def get_collabspace_options() -> dict:
    return {
        'space_categories': list(SPACE_CATEGORIES),
        'post_categories': list(POST_CATEGORIES),
        'task_statuses': list(TASK_STATUSES),
        'task_priorities': list(TASK_PRIORITIES),
        'project_statuses': list(PROJECT_STATUSES),
        'roles': list(ROLES),
        'allowed_extensions': sorted(ALLOWED_FILE_EXTENSIONS.keys()),
        'max_file_mb': _max_file_bytes() // (1024 * 1024),
    }


def _upload_dir() -> str:
    base = os.path.join(current_app.instance_path, 'collabspace_uploads')
    os.makedirs(base, exist_ok=True)
    return base


def _remove_legacy_file(record) -> None:
    # Hosted files live in PostgreSQL; never write to the Vercel filesystem.
    if os.getenv('VERCEL') or record.file_data is not None:
        return
    path = os.path.join(_upload_dir(), os.path.basename(record.stored_filename))
    try:
        os.remove(path)
    except OSError:
        pass


def _slugify(name: str) -> str:
    base = re.sub(r'[^a-z0-9]+', '-', name.lower()).strip('-')[:60] or 'space'
    return f'{base}-{uuid.uuid4().hex[:6]}'


def _parse_optional_date(val, field_name: str) -> date | None:
    if val is None or str(val).strip() == '':
        return None
    try:
        return datetime.strptime(str(val).strip()[:10], '%Y-%m-%d').date()
    except ValueError:
        raise AppError(f'Invalid {field_name}. Use YYYY-MM-DD format.', 400)


def _user_brief(user: User | None) -> dict | None:
    if not user:
        return None
    return {
        'id': user.id,
        'username': user.username,
        'full_name': user.full_name or user.username,
        'avatar_url': user.avatar_url,
    }


def _safe_json_loads(raw: str | None, fallback):
    if not raw:
        return fallback
    try:
        return json.loads(raw)
    except (ValueError, TypeError):
        return fallback


def _log_activity(space_id: int, actor_id: int | None, action: str, summary: str, target_type: str | None = None, target_id: int | None = None):
    db.session.add(CollabSpaceActivity(
        space_id=space_id,
        actor_id=actor_id,
        action=action[:60],
        summary=summary[:300],
        target_type=target_type,
        target_id=target_id,
    ))


def _notify(user_id: int, title: str, description: str, link: str, dedupe_key: str | None = None):
    if not is_notification_enabled(user_id, 'collabspace_updates'):
        return
    create_notification(
        user_id=user_id,
        title=title[:140],
        description=description[:500],
        category='collabspace',
        link=link,
        dedupe_key=dedupe_key,
        commit=False,
    )


def _get_space(space_id: int) -> CollabSpace:
    space = db.session.get(CollabSpace, space_id)
    if not space:
        raise AppError('CollabSpace not found.', 404)
    return space


def _get_membership(space_id: int, user_id: int) -> CollabSpaceMembership | None:
    return CollabSpaceMembership.query.filter_by(space_id=space_id, user_id=user_id).first()


def _require_member(space_id: int, user_id: int) -> tuple[CollabSpace, CollabSpaceMembership]:
    space = _get_space(space_id)
    mem = _get_membership(space_id, user_id)
    if not mem:
        raise AppError('Membership required to access this space.', 403)
    return space, mem


def _require_role(space_id: int, user_id: int, min_role: str) -> tuple[CollabSpace, CollabSpaceMembership]:
    space, mem = _require_member(space_id, user_id)
    if ROLE_RANK.get(mem.role, 0) < ROLE_RANK.get(min_role, 99):
        raise AppError(f'Requires {min_role} permission or higher.', 403)
    return space, mem


def _space_to_dict(space: CollabSpace, viewer_id: int, membership: CollabSpaceMembership | None = None, join_status: str | None = None) -> dict:
    member_count = CollabSpaceMembership.query.filter_by(space_id=space.id).count()
    tags_list = [t.strip() for t in (space.tags or '').split(',') if t.strip()]
    return {
        'id': space.id,
        'slug': space.slug,
        'name': space.name,
        'description': space.description or '',
        'category': space.category,
        'tags': tags_list,
        'tags_raw': space.tags or '',
        'guidelines': space.guidelines or '',
        'icon_color': space.icon_color or '#7b2cbf',
        'owner_id': space.owner_id,
        'is_archived': bool(space.is_archived),
        'allow_member_tasks': bool(space.allow_member_tasks),
        'allow_member_polls': bool(space.allow_member_polls),
        'member_count': member_count,
        'my_role': membership.role if membership else None,
        'is_member': bool(membership),
        'join_status': 'member' if membership else (join_status or 'none'),
        'created_at': space.created_at.isoformat() if space.created_at else None,
        'updated_at': space.updated_at.isoformat() if space.updated_at else None,
    }


# ---------------------------------------------------------------------------
# Hub Overview & Discovery
# ---------------------------------------------------------------------------
def get_hub_overview(user_id: int) -> dict:
    memberships = CollabSpaceMembership.query.filter_by(user_id=user_id).all()
    space_ids = [m.space_id for m in memberships]
    role_by_space = {m.space_id: m.role for m in memberships}
    mem_by_space = {m.space_id: m for m in memberships}

    if not space_ids:
        return {
            'my_spaces': [],
            'joined_count': 0,
            'pending_join_requests': 0,
            'recent_announcements': [],
            'assigned_tasks': [],
            'upcoming_deadlines': [],
            'recent_activity': [],
        }

    spaces = (
        CollabSpace.query.filter(CollabSpace.id.in_(space_ids))
        .order_by(CollabSpace.updated_at.desc())
        .all()
    )
    space_name_map = {s.id: s.name for s in spaces}

    admin_space_ids = [sid for sid, role in role_by_space.items() if ROLE_RANK.get(role, 0) >= ROLE_RANK['admin']]
    pending_reqs = (
        CollabSpaceJoinRequest.query.filter(
            CollabSpaceJoinRequest.space_id.in_(admin_space_ids),
            CollabSpaceJoinRequest.status == 'Pending',
        ).count()
        if admin_space_ids else 0
    )

    recent_posts = (
        CollabSpacePost.query.filter(
            CollabSpacePost.space_id.in_(space_ids),
            CollabSpacePost.is_hidden.is_(False),
            CollabSpacePost.category.in_(('Announcement', 'Assignment', 'Exam', 'Event')),
        )
        .order_by(CollabSpacePost.created_at.desc())
        .limit(6)
        .all()
    )

    today = date.today()
    assigned_tasks = (
        SharedTask.query.filter(
            SharedTask.space_id.in_(space_ids),
            SharedTask.assignee_id == user_id,
            SharedTask.status.in_(('To Do', 'In Progress')),
        )
        .order_by(SharedTask.due_date.asc().nulls_last(), SharedTask.created_at.desc())
        .limit(8)
        .all()
    )

    upcoming_tasks = (
        SharedTask.query.filter(
            SharedTask.space_id.in_(space_ids),
            SharedTask.due_date.isnot(None),
            SharedTask.due_date >= today,
            SharedTask.status.in_(('To Do', 'In Progress')),
        )
        .order_by(SharedTask.due_date.asc())
        .limit(6)
        .all()
    )

    activities = (
        CollabSpaceActivity.query.filter(CollabSpaceActivity.space_id.in_(space_ids))
        .order_by(CollabSpaceActivity.created_at.desc())
        .limit(10)
        .all()
    )

    return {
        'my_spaces': [_space_to_dict(s, user_id, membership=mem_by_space.get(s.id)) for s in spaces],
        'joined_count': len(spaces),
        'pending_join_requests': pending_reqs,
        'recent_announcements': [
            {
                'id': p.id,
                'space_id': p.space_id,
                'space_name': space_name_map.get(p.space_id, ''),
                'category': p.category,
                'title': p.title,
                'author': _user_brief(p.author),
                'created_at': p.created_at.isoformat(),
            }
            for p in recent_posts
        ],
        'assigned_tasks': [_task_to_dict(t, user_id, space_name=space_name_map.get(t.space_id, '')) for t in assigned_tasks],
        'upcoming_deadlines': [_task_to_dict(t, user_id, space_name=space_name_map.get(t.space_id, '')) for t in upcoming_tasks],
        'recent_activity': [
            {
                'id': a.id,
                'space_id': a.space_id,
                'space_name': space_name_map.get(a.space_id, ''),
                'action': a.action,
                'summary': a.summary,
                'actor': _user_brief(a.actor),
                'created_at': a.created_at.isoformat(),
            }
            for a in activities
        ],
    }


def discover_spaces(user_id: int, q: str = '', category: str = '') -> list[dict]:
    query = CollabSpace.query.filter_by(is_archived=False)
    if category and category in SPACE_CATEGORIES:
        query = query.filter_by(category=category)
    cleaned_q = sanitize_text(q, max_length=120, allow_newlines=False)
    if cleaned_q:
        like = f'%{cleaned_q}%'
        query = query.filter(or_(
            CollabSpace.name.ilike(like),
            CollabSpace.description.ilike(like),
            CollabSpace.tags.ilike(like),
        ))
    spaces = query.order_by(CollabSpace.created_at.desc()).limit(60).all()

    mem_map = {
        m.space_id: m
        for m in CollabSpaceMembership.query.filter_by(user_id=user_id).all()
    }
    pending_map = {
        r.space_id: r.status
        for r in CollabSpaceJoinRequest.query.filter_by(user_id=user_id, status='Pending').all()
    }
    return [
        _space_to_dict(s, user_id, membership=mem_map.get(s.id), join_status=pending_map.get(s.id, 'none'))
        for s in spaces
    ]


def list_my_spaces(user_id: int) -> list[dict]:
    mems = CollabSpaceMembership.query.filter_by(user_id=user_id).all()
    if not mems:
        return []
    mem_map = {m.space_id: m for m in mems}
    spaces = (
        CollabSpace.query.filter(CollabSpace.id.in_(list(mem_map.keys())))
        .order_by(CollabSpace.updated_at.desc())
        .all()
    )
    return [_space_to_dict(s, user_id, membership=mem_map[s.id]) for s in spaces]


def list_shared_files_across_spaces(user_id: int, q: str = '') -> list[dict]:
    space_ids = [m.space_id for m in CollabSpaceMembership.query.filter_by(user_id=user_id).all()]
    if not space_ids:
        return []
    query = CollabSpaceFile.query.filter(
        CollabSpaceFile.space_id.in_(space_ids),
        CollabSpaceFile.is_hidden.is_(False),
    )
    cleaned_q = sanitize_text(q, max_length=120, allow_newlines=False)
    if cleaned_q:
        query = query.filter(CollabSpaceFile.original_filename.ilike(f'%{cleaned_q}%'))
    files = query.order_by(CollabSpaceFile.created_at.desc()).limit(100).all()
    space_names = {
        s.id: s.name
        for s in CollabSpace.query.filter(CollabSpace.id.in_(space_ids)).all()
    }
    return [_file_to_dict(f, space_name=space_names.get(f.space_id, '')) for f in files]


# ---------------------------------------------------------------------------
# Space CRUD & Settings
# ---------------------------------------------------------------------------
def create_space(user_id: int, data: dict) -> dict:
    name = sanitize_text(data.get('name'), max_length=140, allow_newlines=False)
    if not name:
        raise AppError('Space name is required.', 400)
    category = sanitize_text(data.get('category') or 'General Community', max_length=60, allow_newlines=False)
    if category not in SPACE_CATEGORIES:
        raise AppError(f'Invalid category. Choose from: {", ".join(SPACE_CATEGORIES)}.', 400)
    description = sanitize_text(data.get('description'), max_length=2000)
    tags = sanitize_text(data.get('tags'), max_length=255, allow_newlines=False)
    guidelines = sanitize_text(data.get('guidelines'), max_length=2000)
    icon_color = validate_hex_color(data.get('icon_color'), default='#7b2cbf')

    space = CollabSpace(
        slug=_slugify(name),
        name=name,
        description=description or None,
        category=category,
        tags=tags or None,
        guidelines=guidelines or None,
        icon_color=icon_color,
        owner_id=user_id,
        allow_member_tasks=bool(data.get('allow_member_tasks', True)),
        allow_member_polls=bool(data.get('allow_member_polls', True)),
    )
    db.session.add(space)
    db.session.flush()
    mem = CollabSpaceMembership(space_id=space.id, user_id=user_id, role='owner')
    db.session.add(mem)
    _log_activity(space.id, user_id, 'space_created', f'Created CollabSpace "{name}".', 'space', space.id)
    db.session.commit()
    return _space_to_dict(space, user_id, membership=mem)


def get_space_detail(user_id: int, space_id: int) -> dict:
    space, mem = _require_member(space_id, user_id)
    posts = (
        CollabSpacePost.query.filter_by(space_id=space_id, is_hidden=False)
        .order_by(CollabSpacePost.is_pinned.desc(), CollabSpacePost.created_at.desc())
        .limit(6)
        .all()
    )
    projects = CollabProject.query.filter_by(space_id=space_id).order_by(CollabProject.created_at.desc()).limit(5).all()
    tasks_pending = (
        SharedTask.query.filter(
            SharedTask.space_id == space_id,
            SharedTask.status.in_(('To Do', 'In Progress')),
        )
        .order_by(SharedTask.due_date.asc().nulls_last())
        .limit(6)
        .all()
    )
    files = (
        CollabSpaceFile.query.filter_by(space_id=space_id, is_hidden=False)
        .order_by(CollabSpaceFile.created_at.desc())
        .limit(5)
        .all()
    )
    activities = (
        CollabSpaceActivity.query.filter_by(space_id=space_id)
        .order_by(CollabSpaceActivity.created_at.desc())
        .limit(10)
        .all()
    )
    pending_join_count = (
        CollabSpaceJoinRequest.query.filter_by(space_id=space_id, status='Pending').count()
        if ROLE_RANK.get(mem.role, 0) >= ROLE_RANK['admin'] else 0
    )
    open_reports_count = (
        CollabSpaceReport.query.filter_by(space_id=space_id, status='Open').count()
        if ROLE_RANK.get(mem.role, 0) >= ROLE_RANK['moderator'] else 0
    )
    return {
        'space': _space_to_dict(space, user_id, membership=mem),
        'pinned_posts': [_post_to_dict(p, user_id, mem) for p in posts if p.is_pinned],
        'recent_posts': [_post_to_dict(p, user_id, mem) for p in posts],
        'active_projects': [_project_to_dict(pr) for pr in projects],
        'pending_tasks': [_task_to_dict(t, user_id) for t in tasks_pending],
        'recent_files': [_file_to_dict(f) for f in files],
        'recent_activity': [
            {
                'id': a.id,
                'action': a.action,
                'summary': a.summary,
                'actor': _user_brief(a.actor),
                'created_at': a.created_at.isoformat(),
            }
            for a in activities
        ],
        'pending_join_count': pending_join_count,
        'open_reports_count': open_reports_count,
    }


def update_space(user_id: int, space_id: int, data: dict) -> dict:
    space, mem = _require_role(space_id, user_id, 'admin')
    if 'name' in data:
        name = sanitize_text(data.get('name'), max_length=140, allow_newlines=False)
        if not name:
            raise AppError('Space name cannot be empty.', 400)
        space.name = name
    if 'description' in data:
        space.description = sanitize_text(data.get('description'), max_length=2000) or None
    if 'category' in data:
        cat = sanitize_text(data.get('category'), max_length=60, allow_newlines=False)
        if cat not in SPACE_CATEGORIES:
            raise AppError('Invalid category.', 400)
        space.category = cat
    if 'tags' in data:
        space.tags = sanitize_text(data.get('tags'), max_length=255, allow_newlines=False) or None
    if 'guidelines' in data:
        space.guidelines = sanitize_text(data.get('guidelines'), max_length=2000) or None
    if 'icon_color' in data:
        space.icon_color = validate_hex_color(data.get('icon_color'), default=space.icon_color)
    if 'allow_member_tasks' in data:
        space.allow_member_tasks = bool(data.get('allow_member_tasks'))
    if 'allow_member_polls' in data:
        space.allow_member_polls = bool(data.get('allow_member_polls'))
    if 'is_archived' in data:
        if mem.role != 'owner':
            raise AppError('Only the space owner can archive or unarchive this space.', 403)
        space.is_archived = bool(data.get('is_archived'))
    space.updated_at = utcnow_naive()
    _log_activity(space.id, user_id, 'space_updated', f'Updated space settings for "{space.name}".', 'space', space.id)
    db.session.commit()
    return _space_to_dict(space, user_id, membership=mem)


def delete_space(user_id: int, space_id: int) -> None:
    space, mem = _require_role(space_id, user_id, 'owner')
    # Clean up uploaded physical files
    files = CollabSpaceFile.query.filter_by(space_id=space.id).all()
    for f in files:
        _remove_legacy_file(f)
    db.session.delete(space)
    db.session.commit()


# ---------------------------------------------------------------------------
# Join Requests & Membership Management
# ---------------------------------------------------------------------------
def request_to_join(user_id: int, space_id: int, message: str = '') -> dict:
    space = _get_space(space_id)
    if space.is_archived:
        raise AppError('This space is archived and not accepting new members.', 400)
    if _get_membership(space_id, user_id):
        raise AppError('You are already a member of this space.', 409)
    existing = CollabSpaceJoinRequest.query.filter_by(space_id=space_id, user_id=user_id, status='Pending').first()
    if existing:
        raise AppError('You already have a pending join request for this space.', 409)
    req = CollabSpaceJoinRequest(
        space_id=space_id,
        user_id=user_id,
        message=sanitize_text(message, max_length=300) or None,
        status='Pending',
    )
    db.session.add(req)
    db.session.flush()

    requester = db.session.get(User, user_id)
    admins = CollabSpaceMembership.query.filter(
        CollabSpaceMembership.space_id == space_id,
        CollabSpaceMembership.role.in_(('owner', 'admin')),
    ).all()
    for adm in admins:
        _notify(
            adm.user_id,
            f'Join request for {space.name}',
            f'{requester.full_name or requester.username} requested to join {space.name}.',
            f'/collabspace/{space.id}?tab=members',
            dedupe_key=f'collab-join-{req.id}-u{adm.user_id}',
        )
    db.session.commit()
    return {'id': req.id, 'space_id': space_id, 'status': req.status}


def cancel_join_request(user_id: int, space_id: int) -> dict:
    req = CollabSpaceJoinRequest.query.filter_by(space_id=space_id, user_id=user_id, status='Pending').first()
    if not req:
        raise AppError('No pending join request found.', 404)
    req.status = 'Cancelled'
    req.responded_at = utcnow_naive()
    db.session.commit()
    return {'id': req.id, 'status': req.status}


def list_members_and_requests(user_id: int, space_id: int) -> dict:
    space, mem = _require_member(space_id, user_id)
    members = (
        CollabSpaceMembership.query.filter_by(space_id=space_id)
        .order_by(CollabSpaceMembership.joined_at.asc())
        .all()
    )
    members.sort(key=lambda m: -ROLE_RANK.get(m.role, 0))
    pending_requests = []
    if ROLE_RANK.get(mem.role, 0) >= ROLE_RANK['admin']:
        reqs = (
            CollabSpaceJoinRequest.query.filter_by(space_id=space_id, status='Pending')
            .order_by(CollabSpaceJoinRequest.created_at.asc())
            .all()
        )
        pending_requests = [
            {
                'id': r.id,
                'user': _user_brief(r.user),
                'message': r.message or '',
                'status': r.status,
                'created_at': r.created_at.isoformat(),
            }
            for r in reqs
        ]
    return {
        'my_role': mem.role,
        'members': [
            {
                'id': m.id,
                'user': _user_brief(m.user),
                'role': m.role,
                'joined_at': m.joined_at.isoformat(),
            }
            for m in members
        ],
        'pending_requests': pending_requests,
    }


def review_join_request(actor_id: int, space_id: int, request_id: int, decision: str) -> dict:
    space, _ = _require_role(space_id, actor_id, 'admin')
    req = CollabSpaceJoinRequest.query.filter_by(id=request_id, space_id=space_id, status='Pending').first()
    if not req:
        raise AppError('Pending join request not found.', 404)
    if decision == 'approve':
        req.status = 'Approved'
        req.reviewed_by_id = actor_id
        req.responded_at = utcnow_naive()
        if not _get_membership(space_id, req.user_id):
            db.session.add(CollabSpaceMembership(space_id=space_id, user_id=req.user_id, role='member'))
        _notify(
            req.user_id,
            f'Approved to join {space.name}',
            f'Your request to join {space.name} has been approved!',
            f'/collabspace/{space.id}',
            dedupe_key=f'collab-join-approved-{req.id}',
        )
        _log_activity(space.id, actor_id, 'member_joined', f'Approved {req.user.full_name or req.user.username} to join.', 'user', req.user_id)
    elif decision == 'reject':
        req.status = 'Rejected'
        req.reviewed_by_id = actor_id
        req.responded_at = utcnow_naive()
        _notify(
            req.user_id,
            f'Join request declined for {space.name}',
            f'Your request to join {space.name} was not approved.',
            '/collabspace',
            dedupe_key=f'collab-join-rejected-{req.id}',
        )
    else:
        raise AppError('Decision must be approve or reject.', 400)
    db.session.commit()
    return {'id': req.id, 'status': req.status}


def invite_member(actor_id: int, space_id: int, target_user_id: int, role: str = 'member') -> dict:
    space, actor_mem = _require_role(space_id, actor_id, 'admin')
    if role not in ('member', 'moderator', 'admin'):
        raise AppError('Invalid role for invitation.', 400)
    if role == 'admin' and actor_mem.role != 'owner':
        raise AppError('Only the owner can add admins.', 403)
    target_user = db.session.get(User, target_user_id)
    if not target_user:
        raise AppError('User not found.', 404)
    if _get_membership(space_id, target_user_id):
        raise AppError('User is already a member of this space.', 409)
    mem = CollabSpaceMembership(space_id=space_id, user_id=target_user_id, role=role)
    db.session.add(mem)
    _notify(
        target_user_id,
        f'Added to {space.name}',
        f'You were added to CollabSpace "{space.name}" as {role}.',
        f'/collabspace/{space.id}',
    )
    _log_activity(space.id, actor_id, 'member_invited', f'Added {target_user.full_name or target_user.username} as {role}.', 'user', target_user_id)
    db.session.commit()
    return {'user': _user_brief(target_user), 'role': role}


def update_member_role(actor_id: int, space_id: int, target_user_id: int, new_role: str) -> dict:
    space, actor_mem = _require_role(space_id, actor_id, 'admin')
    if new_role not in ROLES:
        raise AppError('Invalid role.', 400)
    target_mem = _get_membership(space_id, target_user_id)
    if not target_mem:
        raise AppError('Member not found.', 404)
    if target_mem.role == 'owner':
        raise AppError('Cannot change the owner role directly. Transfer ownership instead.', 400)
    if new_role == 'owner':
        if actor_mem.role != 'owner':
            raise AppError('Only the owner can transfer ownership.', 403)
        actor_mem.role = 'admin'
        target_mem.role = 'owner'
        space.owner_id = target_user_id
    else:
        if new_role == 'admin' and actor_mem.role != 'owner':
            raise AppError('Only the owner can promote members to admin.', 403)
        target_mem.role = new_role
    _log_activity(space.id, actor_id, 'role_changed', f'Changed {target_mem.user.username} role to {new_role}.', 'user', target_user_id)
    db.session.commit()
    return {'user_id': target_user_id, 'role': target_mem.role}


def remove_or_leave_member(actor_id: int, space_id: int, target_user_id: int) -> None:
    space, actor_mem = _require_member(space_id, actor_id)
    target_mem = _get_membership(space_id, target_user_id)
    if not target_mem:
        raise AppError('Member not found.', 404)
    if target_mem.role == 'owner':
        raise AppError('Space owner cannot leave or be removed. Transfer ownership or delete the space.', 400)
    if actor_id != target_user_id:
        if ROLE_RANK.get(actor_mem.role, 0) < ROLE_RANK['admin']:
            raise AppError('Only admins or the owner can remove members.', 403)
        if ROLE_RANK.get(target_mem.role, 0) >= ROLE_RANK.get(actor_mem.role, 0):
            raise AppError('You cannot remove a member with equal or higher permissions.', 403)
        _notify(
            target_user_id,
            f'Removed from {space.name}',
            f'You are no longer a member of {space.name}.',
            '/collabspace',
        )
    db.session.delete(target_mem)
    _log_activity(space.id, actor_id, 'member_removed', f'{target_mem.user.username} left or was removed.', 'user', target_user_id)
    db.session.commit()


# ---------------------------------------------------------------------------
# Feed Posts, Acknowledgements & Comments
# ---------------------------------------------------------------------------
def _post_to_dict(post: CollabSpacePost, viewer_id: int, viewer_mem: CollabSpaceMembership) -> dict:
    total_members = CollabSpaceMembership.query.filter_by(space_id=post.space_id).count()
    acks = PostAcknowledgement.query.filter_by(post_id=post.id).all()
    ack_count = len(acks)
    acked_by_me = any(a.user_id == viewer_id for a in acks)
    can_see_ack_list = (post.author_id == viewer_id) or ROLE_RANK.get(viewer_mem.role, 0) >= ROLE_RANK['admin']
    comment_count = PostComment.query.filter_by(post_id=post.id, is_deleted=False).count()
    files = CollabSpaceFile.query.filter_by(post_id=post.id, is_hidden=False).all()
    return {
        'id': post.id,
        'space_id': post.space_id,
        'category': post.category,
        'title': post.title,
        'content': post.content or '',
        'metadata': _safe_json_loads(post.metadata_json, {}),
        'is_pinned': bool(post.is_pinned),
        'author': _user_brief(post.author),
        'can_edit': post.author_id == viewer_id,
        'can_delete': post.author_id == viewer_id or ROLE_RANK.get(viewer_mem.role, 0) >= ROLE_RANK['moderator'],
        'can_pin': ROLE_RANK.get(viewer_mem.role, 0) >= ROLE_RANK['moderator'],
        'ack_count': ack_count,
        'total_members': total_members,
        'acked_by_me': acked_by_me,
        'ack_pct': round((ack_count / total_members) * 100) if total_members else 0,
        'ack_users': [_user_brief(a.user) for a in acks] if can_see_ack_list else None,
        'comment_count': comment_count,
        'files': [_file_to_dict(f) for f in files],
        'edited_at': post.edited_at.isoformat() if post.edited_at else None,
        'created_at': post.created_at.isoformat(),
    }


def list_posts(user_id: int, space_id: int, category: str = '', q: str = '') -> list[dict]:
    _, mem = _require_member(space_id, user_id)
    query = CollabSpacePost.query.filter_by(space_id=space_id, is_hidden=False)
    if category and category in POST_CATEGORIES:
        query = query.filter_by(category=category)
    cleaned_q = sanitize_text(q, max_length=120, allow_newlines=False)
    if cleaned_q:
        like = f'%{cleaned_q}%'
        query = query.filter(or_(CollabSpacePost.title.ilike(like), CollabSpacePost.content.ilike(like)))
    posts = query.order_by(CollabSpacePost.is_pinned.desc(), CollabSpacePost.created_at.desc()).limit(100).all()
    return [_post_to_dict(p, user_id, mem) for p in posts]


def create_post(user_id: int, space_id: int, data: dict) -> dict:
    space, mem = _require_member(space_id, user_id)
    category = sanitize_text(data.get('category') or 'Announcement', max_length=40, allow_newlines=False)
    if category not in POST_CATEGORIES:
        raise AppError(f'Invalid post category. Choose from: {", ".join(POST_CATEGORIES)}.', 400)
    title = sanitize_text(data.get('title'), max_length=200, allow_newlines=False)
    if not title:
        raise AppError('Post title is required.', 400)
    content = sanitize_text(data.get('content'), max_length=5000)
    meta_raw = data.get('metadata') if isinstance(data.get('metadata'), dict) else {}
    safe_meta = {}
    for k in ('subject', 'deadline', 'exam_date', 'syllabus', 'venue', 'link', 'event_time'):
        if meta_raw.get(k):
            safe_meta[k] = sanitize_text(meta_raw.get(k), max_length=500, allow_newlines=(k == 'syllabus'))

    post = CollabSpacePost(
        space_id=space_id,
        author_id=user_id,
        category=category,
        title=title,
        content=content or None,
        metadata_json=json.dumps(safe_meta),
    )
    db.session.add(post)
    db.session.flush()
    _log_activity(space_id, user_id, 'post_created', f'Posted {category}: "{title}".', 'post', post.id)

    if category in ('Announcement', 'Assignment', 'Exam', 'Event'):
        members = CollabSpaceMembership.query.filter(
            CollabSpaceMembership.space_id == space_id,
            CollabSpaceMembership.user_id != user_id,
        ).all()
        for m in members:
            _notify(
                m.user_id,
                f'{category} in {space.name}',
                title,
                f'/collabspace/{space.id}?tab=feed',
                dedupe_key=f'collab-post-{post.id}-u{m.user_id}',
            )
    space.updated_at = utcnow_naive()
    db.session.commit()
    return _post_to_dict(post, user_id, mem)


def update_post(user_id: int, space_id: int, post_id: int, data: dict) -> dict:
    _, mem = _require_member(space_id, user_id)
    post = CollabSpacePost.query.filter_by(id=post_id, space_id=space_id, is_hidden=False).first()
    if not post:
        raise AppError('Post not found.', 404)
    if post.author_id != user_id:
        raise AppError('You can only edit your own posts.', 403)
    if 'title' in data:
        title = sanitize_text(data.get('title'), max_length=200, allow_newlines=False)
        if not title:
            raise AppError('Post title cannot be empty.', 400)
        post.title = title
    if 'content' in data:
        post.content = sanitize_text(data.get('content'), max_length=5000) or None
    if 'category' in data:
        cat = sanitize_text(data.get('category'), max_length=40, allow_newlines=False)
        if cat not in POST_CATEGORIES:
            raise AppError('Invalid post category.', 400)
        post.category = cat
    post.edited_at = utcnow_naive()
    post.updated_at = utcnow_naive()
    db.session.commit()
    return _post_to_dict(post, user_id, mem)


def delete_post(user_id: int, space_id: int, post_id: int) -> None:
    _, mem = _require_member(space_id, user_id)
    post = CollabSpacePost.query.filter_by(id=post_id, space_id=space_id).first()
    if not post:
        raise AppError('Post not found.', 404)
    if post.author_id != user_id and ROLE_RANK.get(mem.role, 0) < ROLE_RANK['moderator']:
        raise AppError('You do not have permission to delete this post.', 403)
    _log_activity(space_id, user_id, 'post_deleted', f'Removed post "{post.title}".', 'post', post.id)
    db.session.delete(post)
    db.session.commit()


def toggle_pin_post(user_id: int, space_id: int, post_id: int, pin: bool) -> dict:
    _, mem = _require_role(space_id, user_id, 'moderator')
    post = CollabSpacePost.query.filter_by(id=post_id, space_id=space_id, is_hidden=False).first()
    if not post:
        raise AppError('Post not found.', 404)
    post.is_pinned = bool(pin)
    db.session.commit()
    return _post_to_dict(post, user_id, mem)


def toggle_acknowledge_post(user_id: int, space_id: int, post_id: int) -> dict:
    _, mem = _require_member(space_id, user_id)
    post = CollabSpacePost.query.filter_by(id=post_id, space_id=space_id, is_hidden=False).first()
    if not post:
        raise AppError('Post not found.', 404)
    existing = PostAcknowledgement.query.filter_by(post_id=post_id, user_id=user_id).first()
    if existing:
        db.session.delete(existing)
    else:
        db.session.add(PostAcknowledgement(post_id=post_id, user_id=user_id))
    db.session.commit()
    return _post_to_dict(post, user_id, mem)


def list_comments(user_id: int, space_id: int, post_id: int) -> list[dict]:
    _, mem = _require_member(space_id, user_id)
    post = CollabSpacePost.query.filter_by(id=post_id, space_id=space_id, is_hidden=False).first()
    if not post:
        raise AppError('Post not found.', 404)
    rows = (
        PostComment.query.filter_by(post_id=post_id, is_deleted=False)
        .order_by(PostComment.created_at.asc())
        .all()
    )
    can_mod = ROLE_RANK.get(mem.role, 0) >= ROLE_RANK['moderator']
    by_id = {}
    roots = []
    for c in rows:
        item = {
            'id': c.id,
            'post_id': c.post_id,
            'parent_comment_id': c.parent_comment_id,
            'author': _user_brief(c.author),
            'content': c.content,
            'can_edit': c.author_id == user_id,
            'can_delete': c.author_id == user_id or can_mod,
            'edited_at': c.edited_at.isoformat() if c.edited_at else None,
            'created_at': c.created_at.isoformat(),
            'replies': [],
        }
        by_id[c.id] = item
    for c in rows:
        item = by_id[c.id]
        if c.parent_comment_id and c.parent_comment_id in by_id:
            by_id[c.parent_comment_id]['replies'].append(item)
        else:
            roots.append(item)
    return roots


def add_comment(user_id: int, space_id: int, post_id: int, data: dict) -> dict:
    space, mem = _require_member(space_id, user_id)
    post = CollabSpacePost.query.filter_by(id=post_id, space_id=space_id, is_hidden=False).first()
    if not post:
        raise AppError('Post not found.', 404)
    content = sanitize_text(data.get('content'), max_length=2000)
    if not content:
        raise AppError('Comment text is required.', 400)
    parent_id = data.get('parent_comment_id')
    parent = None
    if parent_id:
        parent = PostComment.query.filter_by(id=int(parent_id), post_id=post_id, is_deleted=False).first()
        if not parent:
            raise AppError('Parent comment not found.', 404)
        # Keep strictly one-level replies
        if parent.parent_comment_id is not None:
            parent_id = parent.parent_comment_id

    comment = PostComment(
        post_id=post_id,
        parent_comment_id=parent_id,
        author_id=user_id,
        content=content,
    )
    db.session.add(comment)
    db.session.flush()

    if parent and parent.author_id != user_id:
        _notify(
            parent.author_id,
            f'Reply on {space.name}',
            f'Someone replied to your comment on "{post.title}".',
            f'/collabspace/{space.id}?tab=feed',
            dedupe_key=f'collab-reply-{comment.id}',
        )
    elif not parent and post.author_id != user_id:
        _notify(
            post.author_id,
            f'New comment on "{post.title}"',
            content[:140],
            f'/collabspace/{space.id}?tab=feed',
            dedupe_key=f'collab-comment-{comment.id}',
        )
    db.session.commit()
    return {
        'id': comment.id,
        'post_id': comment.post_id,
        'parent_comment_id': comment.parent_comment_id,
        'author': _user_brief(comment.author),
        'content': comment.content,
        'can_edit': True,
        'can_delete': True,
        'created_at': comment.created_at.isoformat(),
        'replies': [],
    }


def update_comment(user_id: int, space_id: int, comment_id: int, data: dict) -> dict:
    _require_member(space_id, user_id)
    comment = (
        PostComment.query.join(CollabSpacePost, PostComment.post_id == CollabSpacePost.id)
        .filter(PostComment.id == comment_id, CollabSpacePost.space_id == space_id, PostComment.is_deleted.is_(False))
        .first()
    )
    if not comment:
        raise AppError('Comment not found.', 404)
    if comment.author_id != user_id:
        raise AppError('You can only edit your own comments.', 403)
    content = sanitize_text(data.get('content'), max_length=2000)
    if not content:
        raise AppError('Comment text cannot be empty.', 400)
    comment.content = content
    comment.edited_at = utcnow_naive()
    db.session.commit()
    return {'id': comment.id, 'content': comment.content, 'edited_at': comment.edited_at.isoformat()}


def delete_comment(user_id: int, space_id: int, comment_id: int) -> None:
    _, mem = _require_member(space_id, user_id)
    comment = (
        PostComment.query.join(CollabSpacePost, PostComment.post_id == CollabSpacePost.id)
        .filter(PostComment.id == comment_id, CollabSpacePost.space_id == space_id)
        .first()
    )
    if not comment:
        raise AppError('Comment not found.', 404)
    if comment.author_id != user_id and ROLE_RANK.get(mem.role, 0) < ROLE_RANK['moderator']:
        raise AppError('You do not have permission to delete this comment.', 403)
    comment.is_deleted = True
    db.session.commit()


# ---------------------------------------------------------------------------
# Secure File Sharing
# ---------------------------------------------------------------------------
def _file_to_dict(f: CollabSpaceFile, space_name: str | None = None) -> dict:
    return {
        'id': f.id,
        'space_id': f.space_id,
        'space_name': space_name or '',
        'post_id': f.post_id,
        'original_filename': f.original_filename,
        'mime_type': f.mime_type,
        'size_bytes': f.size_bytes,
        'uploader': _user_brief(f.uploader),
        'download_url': f'/api/collabspace/files/{f.id}/download',
        'created_at': f.created_at.isoformat(),
    }


def list_space_files(user_id: int, space_id: int, q: str = '') -> list[dict]:
    _require_member(space_id, user_id)
    query = CollabSpaceFile.query.filter_by(space_id=space_id, is_hidden=False)
    cleaned_q = sanitize_text(q, max_length=120, allow_newlines=False)
    if cleaned_q:
        query = query.filter(CollabSpaceFile.original_filename.ilike(f'%{cleaned_q}%'))
    files = query.order_by(CollabSpaceFile.created_at.desc()).all()
    return [_file_to_dict(f) for f in files]


def upload_space_file(user_id: int, space_id: int, file_storage, post_id: int | None = None) -> dict:
    _require_member(space_id, user_id)
    if not file_storage or not file_storage.filename:
        raise AppError('No file selected.', 400)
    safe_name = secure_filename(file_storage.filename)
    if not safe_name:
        raise AppError('Invalid filename.', 400)
    _, ext = os.path.splitext(safe_name.lower())
    if ext not in ALLOWED_FILE_EXTENSIONS:
        raise AppError(
            f'Unsupported file type "{ext}". Allowed: {", ".join(sorted(ALLOWED_FILE_EXTENSIONS.keys()))}',
            400,
        )
    limit = _max_file_bytes()
    content = file_storage.read(limit + 1)
    size = len(content)
    if size == 0:
        raise AppError('Uploaded file is empty.', 400)
    if size > limit:
        raise AppError(f'File exceeds maximum allowed size of {limit // (1024 * 1024)} MB.', 400)

    mime = (file_storage.mimetype or ALLOWED_FILE_EXTENSIONS[ext]).lower()
    if mime not in ALLOWED_MIME_PREFIXES_OR_VALUES:
        raise AppError('File MIME type does not match allowed formats.', 400)
    canonical_mime = ALLOWED_FILE_EXTENSIONS[ext]

    if post_id is not None:
        post = CollabSpacePost.query.filter_by(id=post_id, space_id=space_id, is_hidden=False).first()
        if not post:
            raise AppError('Associated post not found in this space.', 404)

    stored_name = f'{uuid.uuid4().hex}{ext}'
    record = CollabSpaceFile(
        space_id=space_id,
        post_id=post_id,
        uploaded_by_id=user_id,
        original_filename=safe_name[:255],
        stored_filename=stored_name,
        mime_type=canonical_mime,
        size_bytes=size,
        file_data=content,
    )
    db.session.add(record)
    db.session.flush()
    _log_activity(space_id, user_id, 'file_uploaded', f'Shared file "{record.original_filename}".', 'file', record.id)
    db.session.commit()
    return _file_to_dict(record)


def get_authorized_file_path(user_id: int, file_id: int) -> tuple[CollabSpaceFile, str | BytesIO]:
    record = db.session.get(CollabSpaceFile, file_id)
    if not record or record.is_hidden:
        raise AppError('File not found.', 404)
    _require_member(record.space_id, user_id)
    if record.file_data is not None:
        return record, BytesIO(record.file_data)
    if os.getenv('VERCEL'):
        raise AppError('Legacy file must be imported into the database before download.', 404)
    safe_base = os.path.basename(record.stored_filename)
    full_path = os.path.abspath(os.path.join(_upload_dir(), safe_base))
    if not full_path.startswith(os.path.abspath(_upload_dir())):
        raise AppError('Invalid file path.', 403)
    if not os.path.exists(full_path):
        raise AppError('File is no longer available.', 404)
    return record, full_path


def delete_space_file(user_id: int, file_id: int) -> None:
    record = db.session.get(CollabSpaceFile, file_id)
    if not record:
        raise AppError('File not found.', 404)
    _, mem = _require_member(record.space_id, user_id)
    if record.uploaded_by_id != user_id and ROLE_RANK.get(mem.role, 0) < ROLE_RANK['moderator']:
        raise AppError('You do not have permission to delete this file.', 403)
    _remove_legacy_file(record)
    db.session.delete(record)
    db.session.commit()


# ---------------------------------------------------------------------------
# Polls & Anonymous Voting
# ---------------------------------------------------------------------------
def _poll_to_dict(poll: CollabSpacePoll, viewer_id: int, viewer_mem: CollabSpaceMembership) -> dict:
    now = utcnow_naive()
    is_expired = bool(poll.expires_at and poll.expires_at <= now)
    closed = bool(poll.is_closed or is_expired)
    options = PollOption.query.filter_by(poll_id=poll.id).order_by(PollOption.position.asc()).all()
    votes = PollVote.query.filter_by(poll_id=poll.id).all()
    total_votes = len(votes)
    counts = {}
    my_vote_option_id = None
    for v in votes:
        counts[v.option_id] = counts.get(v.option_id, 0) + 1
        if v.user_id == viewer_id:
            my_vote_option_id = v.option_id

    return {
        'id': poll.id,
        'space_id': poll.space_id,
        'question': poll.question,
        'creator': _user_brief(poll.creator),
        'expires_at': poll.expires_at.isoformat() if poll.expires_at else None,
        'is_closed': closed,
        'my_vote_option_id': my_vote_option_id,
        'total_votes': total_votes,
        'can_close': (not closed) and (poll.created_by_id == viewer_id or ROLE_RANK.get(viewer_mem.role, 0) >= ROLE_RANK['moderator']),
        'options': [
            {
                'id': opt.id,
                'text': opt.text,
                'votes': counts.get(opt.id, 0),
                'percentage': round((counts.get(opt.id, 0) / total_votes) * 100) if total_votes else 0,
            }
            for opt in options
        ],
        'created_at': poll.created_at.isoformat(),
    }


def list_polls(user_id: int, space_id: int) -> list[dict]:
    _, mem = _require_member(space_id, user_id)
    polls = CollabSpacePoll.query.filter_by(space_id=space_id).order_by(CollabSpacePoll.created_at.desc()).all()
    return [_poll_to_dict(p, user_id, mem) for p in polls]


def create_poll(user_id: int, space_id: int, data: dict) -> dict:
    space, mem = _require_member(space_id, user_id)
    if not space.allow_member_polls and ROLE_RANK.get(mem.role, 0) < ROLE_RANK['admin']:
        raise AppError('Only admins can create polls in this space.', 403)
    question = sanitize_text(data.get('question'), max_length=300, allow_newlines=False)
    if not question:
        raise AppError('Poll question is required.', 400)
    raw_options = data.get('options')
    if not isinstance(raw_options, list):
        raise AppError('Provide at least two poll options.', 400)
    options = [sanitize_text(o, max_length=200, allow_newlines=False) for o in raw_options]
    options = [o for o in options if o]
    if len(options) < 2:
        raise AppError('A poll must have at least 2 non-empty options.', 400)
    if len(options) > 10:
        raise AppError('A poll can have at most 10 options.', 400)

    expires_at = None
    if data.get('expires_at'):
        try:
            expires_at = datetime.fromisoformat(str(data.get('expires_at')).strip().replace('Z', ''))
        except ValueError:
            exp_date = _parse_optional_date(data.get('expires_at'), 'expires_at')
            if exp_date:
                expires_at = datetime.combine(exp_date, datetime.max.time()).replace(microsecond=0)

    poll = CollabSpacePoll(space_id=space_id, created_by_id=user_id, question=question, expires_at=expires_at)
    db.session.add(poll)
    db.session.flush()
    for idx, opt_text in enumerate(options):
        db.session.add(PollOption(poll_id=poll.id, text=opt_text, position=idx))
    _log_activity(space_id, user_id, 'poll_created', f'Created poll: "{question}".', 'poll', poll.id)
    db.session.commit()
    return _poll_to_dict(poll, user_id, mem)


def vote_poll(user_id: int, space_id: int, poll_id: int, option_id: int | None) -> dict:
    _, mem = _require_member(space_id, user_id)
    poll = CollabSpacePoll.query.filter_by(id=poll_id, space_id=space_id).first()
    if not poll:
        raise AppError('Poll not found.', 404)
    if poll.is_closed or (poll.expires_at and poll.expires_at <= utcnow_naive()):
        raise AppError('This poll is closed.', 400)

    existing = PollVote.query.filter_by(poll_id=poll_id, user_id=user_id).first()
    if option_id is None:
        if existing:
            db.session.delete(existing)
            db.session.commit()
        return _poll_to_dict(poll, user_id, mem)

    option = PollOption.query.filter_by(id=int(option_id), poll_id=poll_id).first()
    if not option:
        raise AppError('Poll option not found.', 404)
    if existing:
        existing.option_id = option.id
    else:
        db.session.add(PollVote(poll_id=poll_id, option_id=option.id, user_id=user_id))
    db.session.commit()
    return _poll_to_dict(poll, user_id, mem)


def close_poll(user_id: int, space_id: int, poll_id: int) -> dict:
    _, mem = _require_member(space_id, user_id)
    poll = CollabSpacePoll.query.filter_by(id=poll_id, space_id=space_id).first()
    if not poll:
        raise AppError('Poll not found.', 404)
    if poll.created_by_id != user_id and ROLE_RANK.get(mem.role, 0) < ROLE_RANK['moderator']:
        raise AppError('Only the poll creator or a moderator can close this poll.', 403)
    poll.is_closed = True
    db.session.commit()
    return _poll_to_dict(poll, user_id, mem)


# ---------------------------------------------------------------------------
# Projects & Shared Tasks
# ---------------------------------------------------------------------------
def _project_to_dict(project: CollabProject) -> dict:
    tasks = SharedTask.query.filter_by(project_id=project.id).all()
    today = date.today()
    total = len(tasks)
    completed = sum(1 for t in tasks if t.status == 'Completed')
    overdue = sum(1 for t in tasks if t.due_date and t.due_date < today and t.status in ('To Do', 'In Progress'))
    pending = sum(1 for t in tasks if t.status in ('To Do', 'In Progress'))
    pct = round((completed / total) * 100) if total else 0
    return {
        'id': project.id,
        'space_id': project.space_id,
        'name': project.name,
        'description': project.description or '',
        'status': project.status,
        'priority': project.priority,
        'lead': _user_brief(project.lead),
        'member_ids': _safe_json_loads(project.member_ids_json, []),
        'start_date': project.start_date.isoformat() if project.start_date else None,
        'due_date': project.due_date.isoformat() if project.due_date else None,
        'total_tasks': total,
        'completed_tasks': completed,
        'pending_tasks': pending,
        'overdue_tasks': overdue,
        'progress_pct': pct,
        'created_at': project.created_at.isoformat(),
    }


def list_projects(user_id: int, space_id: int) -> list[dict]:
    _require_member(space_id, user_id)
    projects = CollabProject.query.filter_by(space_id=space_id).order_by(CollabProject.created_at.desc()).all()
    return [_project_to_dict(p) for p in projects]


def create_project(user_id: int, space_id: int, data: dict) -> dict:
    _require_member(space_id, user_id)
    name = sanitize_text(data.get('name'), max_length=160, allow_newlines=False)
    if not name:
        raise AppError('Project name is required.', 400)
    status = sanitize_text(data.get('status') or 'Active', max_length=20, allow_newlines=False)
    if status not in PROJECT_STATUSES:
        raise AppError('Invalid project status.', 400)
    priority = sanitize_text(data.get('priority') or 'Medium', max_length=20, allow_newlines=False)
    if priority not in TASK_PRIORITIES:
        raise AppError('Invalid priority.', 400)
    start_date = _parse_optional_date(data.get('start_date'), 'start_date')
    due_date = _parse_optional_date(data.get('due_date'), 'due_date')
    if start_date and due_date and due_date < start_date:
        raise AppError('Due date cannot be before start date.', 400)

    lead_id = data.get('lead_id') or user_id
    if not _get_membership(space_id, int(lead_id)):
        raise AppError('Project lead must be a member of this space.', 400)

    raw_members = data.get('member_ids') if isinstance(data.get('member_ids'), list) else [int(lead_id)]
    valid_member_ids = []
    for uid in raw_members:
        try:
            uid_int = int(uid)
        except (TypeError, ValueError):
            continue
        if _get_membership(space_id, uid_int) and uid_int not in valid_member_ids:
            valid_member_ids.append(uid_int)

    project = CollabProject(
        space_id=space_id,
        lead_id=int(lead_id),
        created_by_id=user_id,
        name=name,
        description=sanitize_text(data.get('description'), max_length=2000) or None,
        status=status,
        priority=priority,
        start_date=start_date,
        due_date=due_date,
        member_ids_json=json.dumps(valid_member_ids),
    )
    db.session.add(project)
    db.session.flush()
    _log_activity(space_id, user_id, 'project_created', f'Created project "{name}".', 'project', project.id)
    db.session.commit()
    return _project_to_dict(project)


def update_project(user_id: int, space_id: int, project_id: int, data: dict) -> dict:
    _, mem = _require_member(space_id, user_id)
    project = CollabProject.query.filter_by(id=project_id, space_id=space_id).first()
    if not project:
        raise AppError('Project not found.', 404)
    if 'name' in data:
        name = sanitize_text(data.get('name'), max_length=160, allow_newlines=False)
        if not name:
            raise AppError('Project name cannot be empty.', 400)
        project.name = name
    if 'description' in data:
        project.description = sanitize_text(data.get('description'), max_length=2000) or None
    if 'status' in data:
        st = sanitize_text(data.get('status'), max_length=20, allow_newlines=False)
        if st not in PROJECT_STATUSES:
            raise AppError('Invalid project status.', 400)
        project.status = st
    if 'priority' in data:
        pr = sanitize_text(data.get('priority'), max_length=20, allow_newlines=False)
        if pr not in TASK_PRIORITIES:
            raise AppError('Invalid priority.', 400)
        project.priority = pr
    if 'start_date' in data:
        project.start_date = _parse_optional_date(data.get('start_date'), 'start_date')
    if 'due_date' in data:
        project.due_date = _parse_optional_date(data.get('due_date'), 'due_date')
    if 'member_ids' in data and isinstance(data.get('member_ids'), list):
        valid = [int(u) for u in data['member_ids'] if _get_membership(space_id, int(u))]
        project.member_ids_json = json.dumps(list(dict.fromkeys(valid)))
    db.session.commit()
    return _project_to_dict(project)


def _task_to_dict(task: SharedTask, viewer_id: int, space_name: str | None = None) -> dict:
    linked = CollabPersonalTaskLink.query.filter_by(shared_task_id=task.id, user_id=viewer_id).first()
    today = date.today()
    is_overdue = bool(task.due_date and task.due_date < today and task.status in ('To Do', 'In Progress'))
    return {
        'id': task.id,
        'space_id': task.space_id,
        'space_name': space_name or '',
        'project_id': task.project_id,
        'title': task.title,
        'description': task.description or '',
        'priority': task.priority,
        'status': task.status,
        'assignee': _user_brief(task.assignee),
        'creator': _user_brief(task.creator),
        'start_date': task.start_date.isoformat() if task.start_date else None,
        'due_date': task.due_date.isoformat() if task.due_date else None,
        'is_overdue': is_overdue,
        'linked_personal_task_id': linked.personal_task_id if linked else None,
        'created_at': task.created_at.isoformat(),
    }


def list_shared_tasks(user_id: int, space_id: int, status: str = '', priority: str = '', project_id: int | None = None, assignee_id: int | None = None) -> list[dict]:
    _require_member(space_id, user_id)
    query = SharedTask.query.filter_by(space_id=space_id)
    if status and status in TASK_STATUSES:
        query = query.filter_by(status=status)
    if priority and priority in TASK_PRIORITIES:
        query = query.filter_by(priority=priority)
    if project_id:
        query = query.filter_by(project_id=int(project_id))
    if assignee_id:
        query = query.filter_by(assignee_id=int(assignee_id))
    rows = query.order_by(SharedTask.due_date.asc().nulls_last(), SharedTask.created_at.desc()).all()
    return [_task_to_dict(t, user_id) for t in rows]


def create_shared_task(user_id: int, space_id: int, data: dict) -> dict:
    space, mem = _require_member(space_id, user_id)
    if not space.allow_member_tasks and ROLE_RANK.get(mem.role, 0) < ROLE_RANK['admin']:
        raise AppError('Only admins can create shared tasks in this space.', 403)
    title = sanitize_text(data.get('title'), max_length=200, allow_newlines=False)
    if not title:
        raise AppError('Task title is required.', 400)
    priority = sanitize_text(data.get('priority') or 'Medium', max_length=20, allow_newlines=False)
    if priority not in TASK_PRIORITIES:
        raise AppError('Invalid priority.', 400)
    status = sanitize_text(data.get('status') or 'To Do', max_length=20, allow_newlines=False)
    if status not in TASK_STATUSES:
        raise AppError('Invalid status.', 400)
    start_date = _parse_optional_date(data.get('start_date'), 'start_date')
    due_date = _parse_optional_date(data.get('due_date'), 'due_date')
    if start_date and due_date and due_date < start_date:
        raise AppError('Due date cannot be before start date.', 400)

    assignee_id = data.get('assignee_id')
    if assignee_id:
        assignee_id = int(assignee_id)
        if not _get_membership(space_id, assignee_id):
            raise AppError('Assignee must be a member of this space.', 400)

    project_id = data.get('project_id')
    if project_id:
        project_id = int(project_id)
        if not CollabProject.query.filter_by(id=project_id, space_id=space_id).first():
            raise AppError('Project not found in this space.', 404)

    task = SharedTask(
        space_id=space_id,
        project_id=project_id,
        created_by_id=user_id,
        assignee_id=assignee_id,
        title=title,
        description=sanitize_text(data.get('description'), max_length=2000) or None,
        priority=priority,
        status=status,
        start_date=start_date,
        due_date=due_date,
        completed_at=utcnow_naive() if status == 'Completed' else None,
    )
    db.session.add(task)
    db.session.flush()
    _log_activity(space_id, user_id, 'task_created', f'Created shared task "{title}".', 'task', task.id)
    if assignee_id and assignee_id != user_id:
        _notify(
            assignee_id,
            f'Task assigned in {space.name}',
            title,
            f'/collabspace/{space.id}?tab=tasks',
            dedupe_key=f'collab-task-assign-{task.id}-u{assignee_id}',
        )
    db.session.commit()
    return _task_to_dict(task, user_id)


def update_shared_task(user_id: int, space_id: int, task_id: int, data: dict) -> dict:
    space, mem = _require_member(space_id, user_id)
    task = SharedTask.query.filter_by(id=task_id, space_id=space_id).first()
    if not task:
        raise AppError('Shared task not found.', 404)
    if 'title' in data:
        title = sanitize_text(data.get('title'), max_length=200, allow_newlines=False)
        if not title:
            raise AppError('Task title cannot be empty.', 400)
        task.title = title
    if 'description' in data:
        task.description = sanitize_text(data.get('description'), max_length=2000) or None
    if 'priority' in data:
        pr = sanitize_text(data.get('priority'), max_length=20, allow_newlines=False)
        if pr not in TASK_PRIORITIES:
            raise AppError('Invalid priority.', 400)
        task.priority = pr
    if 'status' in data:
        st = sanitize_text(data.get('status'), max_length=20, allow_newlines=False)
        if st not in TASK_STATUSES:
            raise AppError('Invalid status.', 400)
        task.status = st
        task.completed_at = utcnow_naive() if st == 'Completed' else None
    if 'assignee_id' in data:
        new_assignee = int(data['assignee_id']) if data['assignee_id'] else None
        if new_assignee and new_assignee != task.assignee_id:
            if not _get_membership(space_id, new_assignee):
                raise AppError('Assignee must be a member of this space.', 400)
            if ROLE_RANK.get(mem.role, 0) < ROLE_RANK['moderator'] and task.created_by_id != user_id and task.assignee_id != user_id:
                raise AppError('Only the task creator, assignee, or moderator can reassign this task.', 403)
            task.assignee_id = new_assignee
            if new_assignee != user_id:
                _notify(
                    new_assignee,
                    f'Task reassigned in {space.name}',
                    task.title,
                    f'/collabspace/{space.id}?tab=tasks',
                )
        elif new_assignee is None:
            task.assignee_id = None
    if 'due_date' in data:
        task.due_date = _parse_optional_date(data.get('due_date'), 'due_date')
    if 'project_id' in data:
        pid = int(data['project_id']) if data['project_id'] else None
        if pid and not CollabProject.query.filter_by(id=pid, space_id=space_id).first():
            raise AppError('Project not found in this space.', 404)
        task.project_id = pid
    task.updated_at = utcnow_naive()
    db.session.commit()
    return _task_to_dict(task, user_id)


def add_shared_task_to_personal(user_id: int, space_id: int, task_id: int) -> dict:
    space, _ = _require_member(space_id, user_id)
    shared = SharedTask.query.filter_by(id=task_id, space_id=space_id).first()
    if not shared:
        raise AppError('Shared task not found.', 404)
    existing = CollabPersonalTaskLink.query.filter_by(shared_task_id=task_id, user_id=user_id).first()
    if existing:
        return {'already_added': True, 'personal_task_id': existing.personal_task_id}

    personal = Task(
        user_id=user_id,
        title=f'{shared.title}',
        description=f'From CollabSpace: {space.name}\n\n{shared.description or ""}'.strip(),
        priority=shared.priority,
        category='Work',
        status='Pending',
        start_date=datetime.combine(shared.start_date, datetime.min.time()) if shared.start_date else None,
        deadline=datetime.combine(shared.due_date, datetime.max.time()).replace(microsecond=0) if shared.due_date else None,
    )
    db.session.add(personal)
    db.session.flush()
    link = CollabPersonalTaskLink(shared_task_id=task_id, user_id=user_id, personal_task_id=personal.id)
    db.session.add(link)
    db.session.commit()
    return {'already_added': False, 'personal_task_id': personal.id}


# ---------------------------------------------------------------------------
# Moderation & Reporting
# ---------------------------------------------------------------------------
def create_report(user_id: int, space_id: int, data: dict) -> dict:
    _require_member(space_id, user_id)
    target_type = sanitize_text(data.get('target_type'), max_length=20, allow_newlines=False).lower()
    if target_type not in ('post', 'comment', 'file'):
        raise AppError('target_type must be post, comment, or file.', 400)
    target_id = data.get('target_id')
    if not target_id:
        raise AppError('target_id is required.', 400)
    reason = sanitize_text(data.get('reason'), max_length=400)
    if not reason:
        raise AppError('Please provide a reason for reporting.', 400)
    report = CollabSpaceReport(
        space_id=space_id,
        reporter_id=user_id,
        target_type=target_type,
        target_id=int(target_id),
        reason=reason,
        status='Open',
    )
    db.session.add(report)
    db.session.commit()
    return {'id': report.id, 'status': report.status}


def list_reports(user_id: int, space_id: int) -> list[dict]:
    _require_role(space_id, user_id, 'moderator')
    rows = CollabSpaceReport.query.filter_by(space_id=space_id).order_by(CollabSpaceReport.created_at.desc()).all()
    return [
        {
            'id': r.id,
            'target_type': r.target_type,
            'target_id': r.target_id,
            'reason': r.reason,
            'status': r.status,
            'reporter': _user_brief(r.reporter),
            'resolution_note': r.resolution_note or '',
            'created_at': r.created_at.isoformat(),
        }
        for r in rows
    ]


def resolve_report(user_id: int, space_id: int, report_id: int, data: dict) -> dict:
    _require_role(space_id, user_id, 'moderator')
    report = CollabSpaceReport.query.filter_by(id=report_id, space_id=space_id).first()
    if not report:
        raise AppError('Report not found.', 404)
    action = str(data.get('action') or 'dismiss').strip().lower()
    note = sanitize_text(data.get('note'), max_length=300)
    if action == 'dismiss':
        report.status = 'Dismissed'
    elif action == 'hide':
        if report.target_type == 'post':
            post = CollabSpacePost.query.filter_by(id=report.target_id, space_id=space_id).first()
            if post:
                post.is_hidden = True
        elif report.target_type == 'comment':
            comment = (
                PostComment.query.join(CollabSpacePost, PostComment.post_id == CollabSpacePost.id)
                .filter(PostComment.id == report.target_id, CollabSpacePost.space_id == space_id)
                .first()
            )
            if comment:
                comment.is_deleted = True
        elif report.target_type == 'file':
            f = CollabSpaceFile.query.filter_by(id=report.target_id, space_id=space_id).first()
            if f:
                f.is_hidden = True
        report.status = 'Actioned'
    else:
        raise AppError('Action must be dismiss or hide.', 400)
    report.resolved_by_id = user_id
    report.resolution_note = note or None
    report.resolved_at = utcnow_naive()
    _log_activity(space_id, user_id, 'moderation_action', f'Resolved report #{report.id} ({report.status}).', report.target_type, report.target_id)
    db.session.commit()
    return {'id': report.id, 'status': report.status}
