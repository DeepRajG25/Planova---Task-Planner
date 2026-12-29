"""Centralized business logic for the Planova Super Admin Panel & Platform Analytics.

Privacy guarantees:
- Global analytics and user insight endpoints return strictly aggregate counts and
  safe account metadata. Personal task titles, descriptions, notes, private routines,
  meal plans, and private calendar event details are NEVER exposed.
- Every sensitive administrative action records an immutable AdminAuditLog entry.
"""

import json
import os
from datetime import date, datetime, timedelta

from flask import current_app
from sqlalchemy import func, or_, text

from .. import db
from ..errors import AppError
from ..models import (
    AdminAuditLog,
    AnalyticsEvent,
    CalendarEvent,
    CollabProject,
    CollabSpace,
    CollabSpaceFile,
    CollabSpaceJoinRequest,
    CollabSpaceMembership,
    CollabSpacePoll,
    CollabSpacePost,
    CollabSpaceReport,
    Feedback,
    PollVote,
    PostAcknowledgement,
    PostComment,
    Routine,
    RoutineOccurrence,
    SharedTask,
    Task,
    User,
    utcnow_naive,
)
from ..validators import sanitize_text


def log_admin_action(
    actor_id: int | None,
    action: str,
    target_type: str | None = None,
    target_id: int | None = None,
    reason: str | None = None,
    metadata: dict | None = None,
) -> AdminAuditLog:
    entry = AdminAuditLog(
        actor_id=actor_id,
        action=action[:80],
        target_type=target_type[:40] if target_type else None,
        target_id=target_id,
        reason=sanitize_text(reason, max_length=400) if reason else None,
        metadata_json=json.dumps(metadata or {}),
    )
    db.session.add(entry)
    return entry


def _pct_change(current: int, previous: int) -> float | None:
    if previous == 0:
        return None if current == 0 else 100.0
    return round(((current - previous) / previous) * 100.0, 1)


def _distinct_active_users_since(since_dt: datetime) -> int:
    """Count distinct users with qualifying real activity in [since_dt, now]."""
    active_ids: set[int] = set()
    for user_col, date_col in (
        (AnalyticsEvent.user_id, AnalyticsEvent.created_at),
        (Task.user_id, Task.created_at),
        (CalendarEvent.user_id, CalendarEvent.created_at),
        (Routine.user_id, Routine.created_at),
        (CollabSpacePost.author_id, CollabSpacePost.created_at),
        (SharedTask.created_by_id, SharedTask.created_at),
    ):
        for (uid,) in db.session.query(user_col).filter(date_col >= since_dt).distinct().all():
            if uid is not None:
                active_ids.add(uid)
    for (uid,) in db.session.query(User.id).filter(or_(User.last_login_at >= since_dt, User.last_active_at >= since_dt)).all():
        active_ids.add(uid)
    return len(active_ids)


def _check_db_status() -> dict:
    uri = current_app.config.get('SQLALCHEMY_DATABASE_URI', '')
    engine_name = 'SQLite' if uri.startswith('sqlite') else ('PostgreSQL' if 'postgres' in uri else 'SQL')
    ok = False
    error_msg = None
    try:
        db.session.execute(text('SELECT 1'))
        ok = True
    except Exception as exc:  # noqa: BLE001
        error_msg = str(exc)[:120]

    size_bytes = None
    if uri.startswith('sqlite:///'):
        db_path = uri[len('sqlite:///'):]
        if os.path.exists(db_path):
            try:
                size_bytes = os.path.getsize(db_path)
            except OSError:
                size_bytes = None

    migration_rev = None
    if ok:
        try:
            row = db.session.execute(text('SELECT version_num FROM alembic_version LIMIT 1')).first()
            migration_rev = row[0] if row else None
        except Exception:  # noqa: BLE001
            migration_rev = None

    return {
        'connected': ok,
        'engine': engine_name,
        'size_bytes': size_bytes,
        'migration_revision': migration_rev,
        'error': error_msg,
    }


def _date_range_bounds(days_param: str | int = 30) -> tuple[datetime, datetime, int]:
    try:
        days = int(days_param)
    except (TypeError, ValueError):
        days = 30
    days = max(1, min(days, 365))
    now = utcnow_naive()
    return now - timedelta(days=days), now, days


# ---------------------------------------------------------------------------
# Overview KPIs
# ---------------------------------------------------------------------------
def get_admin_overview() -> dict:
    now = utcnow_naive()
    d1 = now - timedelta(days=1)
    d7 = now - timedelta(days=7)
    d30 = now - timedelta(days=30)
    d60 = now - timedelta(days=60)

    total_users = User.query.count()
    new_users_30d = User.query.filter(User.created_at >= d30).count()
    new_users_prev_30d = User.query.filter(User.created_at >= d60, User.created_at < d30).count()

    dau = _distinct_active_users_since(d1)
    wau = _distinct_active_users_since(d7)
    mau = _distinct_active_users_since(d30)
    inactive_users = max(0, total_users - mau)
    suspended_users = User.query.filter_by(is_suspended=True).count()

    total_tasks = Task.query.count()
    completed_tasks = Task.query.filter_by(status='Completed').count()
    total_routines = Routine.query.count()
    total_spaces = CollabSpace.query.count()
    total_projects = CollabProject.query.count()
    total_shared_tasks = SharedTask.query.count()
    total_posts = CollabSpacePost.query.count()
    total_files = CollabSpaceFile.query.count()
    pending_reports = CollabSpaceReport.query.filter_by(status='Open').count()
    total_feedback = Feedback.query.count()

    recent_regs = User.query.order_by(User.created_at.desc()).limit(5).all()
    recent_audits = AdminAuditLog.query.order_by(AdminAuditLog.created_at.desc()).limit(6).all()
    db_status = _check_db_status()

    return {
        'kpis': {
            'total_users': total_users,
            'new_users_30d': new_users_30d,
            'new_users_change_pct': _pct_change(new_users_30d, new_users_prev_30d),
            'dau': dau,
            'wau': wau,
            'mau': mau,
            'inactive_users': inactive_users,
            'suspended_users': suspended_users,
            'total_tasks': total_tasks,
            'completed_tasks': completed_tasks,
            'total_routines': total_routines,
            'total_spaces': total_spaces,
            'total_projects': total_projects,
            'total_shared_tasks': total_shared_tasks,
            'total_posts': total_posts,
            'total_files': total_files,
            'pending_reports': pending_reports,
            'total_feedback': total_feedback,
        },
        'database': db_status,
        'recent_registrations': [
            {
                'id': u.id,
                'username': u.username,
                'full_name': u.full_name or u.username,
                'created_at': u.created_at.isoformat() if u.created_at else None,
            }
            for u in recent_regs
        ],
        'recent_audit_logs': [_audit_to_dict(a) for a in recent_audits],
    }


# ---------------------------------------------------------------------------
# User Management (privacy-controlled)
# ---------------------------------------------------------------------------
def list_users(
    q: str = '',
    status: str = '',
    role: str = '',
    page: int = 1,
    per_page: int = 15,
) -> dict:
    page = max(1, int(page))
    per_page = max(1, min(int(per_page), 100))
    query = User.query

    cleaned = sanitize_text(q, max_length=120, allow_newlines=False)
    if cleaned:
        if cleaned.isdigit():
            query = query.filter(or_(User.id == int(cleaned), User.username.ilike(f'%{cleaned}%')))
        else:
            like = f'%{cleaned}%'
            query = query.filter(or_(
                User.username.ilike(like),
                User.full_name.ilike(like),
                User.email.ilike(like),
            ))

    if status == 'suspended':
        query = query.filter_by(is_suspended=True)
    elif status == 'active':
        query = query.filter_by(is_suspended=False)
    elif status == 'inactive':
        cutoff = utcnow_naive() - timedelta(days=30)
        query = query.filter(or_(User.last_active_at.is_(None), User.last_active_at < cutoff))
    elif status == 'never_logged_in':
        query = query.filter(User.last_login_at.is_(None))

    if role == 'admin':
        query = query.filter_by(is_admin=True)
    elif role == 'user':
        query = query.filter_by(is_admin=False)

    total = query.count()
    users = query.order_by(User.created_at.desc(), User.id.desc()).offset((page - 1) * per_page).limit(per_page).all()

    items = []
    for u in users:
        joined_spaces = CollabSpaceMembership.query.filter_by(user_id=u.id).count()
        items.append({
            'id': u.id,
            'username': u.username,
            'full_name': u.full_name or u.username,
            'email': u.email,
            'avatar_url': u.avatar_url,
            'role': 'super_admin' if u.is_admin else 'user',
            'is_admin': bool(u.is_admin),
            'is_suspended': bool(u.is_suspended),
            'suspended_reason': u.suspended_reason or '',
            'joined_spaces': joined_spaces,
            'last_login_at': u.last_login_at.isoformat() if u.last_login_at else None,
            'last_active_at': u.last_active_at.isoformat() if u.last_active_at else None,
            'created_at': u.created_at.isoformat() if u.created_at else None,
        })

    return {
        'users': items,
        'total': total,
        'page': page,
        'per_page': per_page,
        'pages': max(1, (total + per_page - 1) // per_page),
    }


def get_user_detail(target_user_id: int) -> dict:
    u = db.session.get(User, target_user_id)
    if not u:
        raise AppError('User not found.', 404)

    # Counts only — NEVER expose private task titles, descriptions, routines, or calendar notes.
    tasks_total = Task.query.filter_by(user_id=u.id).count()
    tasks_completed = Task.query.filter_by(user_id=u.id, status='Completed').count()
    events_count = CalendarEvent.query.filter_by(user_id=u.id).count()
    routines_count = Routine.query.filter_by(user_id=u.id).count()
    spaces_count = CollabSpaceMembership.query.filter_by(user_id=u.id).count()
    shared_assigned = SharedTask.query.filter_by(assignee_id=u.id).count()
    shared_completed = SharedTask.query.filter_by(assignee_id=u.id, status='Completed').count()
    posts_count = CollabSpacePost.query.filter_by(author_id=u.id).count()
    login_count = AnalyticsEvent.query.filter_by(user_id=u.id, event_type='user_login').count()
    recent_audits = (
        AdminAuditLog.query.filter_by(target_type='user', target_id=u.id)
        .order_by(AdminAuditLog.created_at.desc())
        .limit(10)
        .all()
    )

    return {
        'user': {
            'id': u.id,
            'username': u.username,
            'full_name': u.full_name or u.username,
            'email': u.email,
            'avatar_url': u.avatar_url,
            'is_admin': bool(u.is_admin),
            'is_suspended': bool(u.is_suspended),
            'suspended_at': u.suspended_at.isoformat() if u.suspended_at else None,
            'suspended_reason': u.suspended_reason or '',
            'last_login_at': u.last_login_at.isoformat() if u.last_login_at else None,
            'last_active_at': u.last_active_at.isoformat() if u.last_active_at else None,
            'created_at': u.created_at.isoformat() if u.created_at else None,
        },
        'usage': {
            'login_events': login_count,
            'tasks_created': tasks_total,
            'tasks_completed': tasks_completed,
            'calendar_events': events_count,
            'routines_created': routines_count,
            'joined_spaces': spaces_count,
            'shared_tasks_assigned': shared_assigned,
            'shared_tasks_completed': shared_completed,
            'collabspace_posts': posts_count,
        },
        'audit_history': [_audit_to_dict(a) for a in recent_audits],
    }


def suspend_user(actor_id: int, target_user_id: int, reason: str) -> dict:
    cleaned = sanitize_text(reason, max_length=300, allow_newlines=False)
    if not cleaned:
        raise AppError('A suspension reason is required.', 400)
    target = db.session.get(User, target_user_id)
    if not target:
        raise AppError('User not found.', 404)
    if target.id == actor_id:
        raise AppError('You cannot suspend your own account.', 400)
    if target.is_admin:
        raise AppError('Revoke Super Admin privileges before suspending an administrator.', 400)

    target.is_suspended = True
    target.suspended_at = utcnow_naive()
    target.suspended_reason = cleaned
    target.suspended_by_id = actor_id
    log_admin_action(actor_id, 'user_suspended', 'user', target.id, reason=cleaned)
    db.session.commit()
    return {'id': target.id, 'is_suspended': True, 'reason': cleaned}


def reactivate_user(actor_id: int, target_user_id: int) -> dict:
    target = db.session.get(User, target_user_id)
    if not target:
        raise AppError('User not found.', 404)
    target.is_suspended = False
    target.suspended_at = None
    target.suspended_reason = None
    target.suspended_by_id = None
    log_admin_action(actor_id, 'user_reactivated', 'user', target.id, reason='Account reactivated')
    db.session.commit()
    return {'id': target.id, 'is_suspended': False}


def update_user_admin_role(actor_id: int, target_user_id: int, grant_admin: bool, reason: str = '') -> dict:
    target = db.session.get(User, target_user_id)
    if not target:
        raise AppError('User not found.', 404)
    if not grant_admin and target.is_admin:
        admin_count = User.query.filter_by(is_admin=True).count()
        if admin_count <= 1:
            raise AppError('Cannot revoke the last remaining Super Admin.', 400)
    target.is_admin = bool(grant_admin)
    action = 'super_admin_assigned' if grant_admin else 'super_admin_revoked'
    log_admin_action(actor_id, action, 'user', target.id, reason=reason or 'Admin role updated via Admin Panel')
    db.session.commit()
    return {'id': target.id, 'is_admin': bool(target.is_admin)}


# ---------------------------------------------------------------------------
# Platform, Feature, CollabSpace & Productivity Analytics
# ---------------------------------------------------------------------------
def get_platform_analytics(days_param=30) -> dict:
    start_dt, now, days = _date_range_bounds(days_param)
    users = User.query.filter(User.created_at >= start_dt).all()
    buckets: dict[str, int] = {}
    cursor = start_dt.date()
    end_d = now.date()
    while cursor <= end_d:
        buckets[cursor.isoformat()] = 0
        cursor += timedelta(days=1)
    for u in users:
        if u.created_at:
            key = u.created_at.date().isoformat()
            if key in buckets:
                buckets[key] += 1

    total_users = User.query.count()
    cohort_start = now - timedelta(days=30)
    cohort_users = User.query.filter(User.created_at <= cohort_start).all()
    cohort_returned = 0
    for u in cohort_users:
        if (u.last_active_at and u.last_active_at >= u.created_at + timedelta(days=7)) or (
            u.last_login_at and u.last_login_at >= u.created_at + timedelta(days=7)
        ):
            cohort_returned += 1
    retention_pct = round((cohort_returned / len(cohort_users)) * 100, 1) if cohort_users else None

    return {
        'range_days': days,
        'registrations': {
            'labels': list(buckets.keys()),
            'counts': list(buckets.values()),
            'total_in_range': sum(buckets.values()),
        },
        'active_users': {
            'dau': _distinct_active_users_since(now - timedelta(days=1)),
            'wau': _distinct_active_users_since(now - timedelta(days=7)),
            'mau': _distinct_active_users_since(now - timedelta(days=30)),
            'total_users': total_users,
        },
        'retention': {
            'cohort_size_30d': len(cohort_users),
            'returned_after_7d': cohort_returned,
            'rate_pct': retention_pct,
            'definition': 'Users registered >=30 days ago who had login or tracked activity >=7 days after signup.',
        },
    }


def get_feature_analytics() -> dict:
    total_users = max(1, User.query.count())
    has_users = User.query.count() > 0

    def _entry(name: str, actions: int, unique_users: int) -> dict:
        return {
            'feature': name,
            'actions': actions,
            'unique_users': unique_users,
            'adoption_pct': round((unique_users / total_users) * 100, 1) if has_users else 0.0,
        }

    return {
        'total_users': User.query.count(),
        'features': [
            _entry(
                'Tasks',
                Task.query.count(),
                db.session.query(func.count(func.distinct(Task.user_id))).scalar() or 0,
            ),
            _entry(
                'Calendar',
                CalendarEvent.query.count(),
                db.session.query(func.count(func.distinct(CalendarEvent.user_id))).scalar() or 0,
            ),
            _entry(
                'Scheduler',
                Routine.query.count(),
                db.session.query(func.count(func.distinct(Routine.user_id))).scalar() or 0,
            ),
            _entry(
                'CollabSpace',
                CollabSpacePost.query.count() + SharedTask.query.count() + CollabProject.query.count(),
                db.session.query(func.count(func.distinct(CollabSpaceMembership.user_id))).scalar() or 0,
            ),
            _entry(
                'Feedback',
                Feedback.query.count(),
                db.session.query(func.count(func.distinct(Feedback.user_id))).filter(Feedback.user_id.isnot(None)).scalar() or 0,
            ),
        ],
    }


def get_collabspace_analytics() -> dict:
    spaces = CollabSpace.query.all()
    total_spaces = len(spaces)
    active_spaces = sum(1 for s in spaces if not s.is_archived)
    archived_spaces = total_spaces - active_spaces
    total_memberships = CollabSpaceMembership.query.count()
    avg_members = round(total_memberships / total_spaces, 1) if total_spaces else 0.0

    ranked = []
    for s in spaces:
        m_cnt = CollabSpaceMembership.query.filter_by(space_id=s.id).count()
        p_cnt = CollabSpacePost.query.filter_by(space_id=s.id).count()
        t_cnt = SharedTask.query.filter_by(space_id=s.id).count()
        pr_cnt = CollabProject.query.filter_by(space_id=s.id).count()
        score = p_cnt * 2 + t_cnt * 2 + pr_cnt * 3 + m_cnt
        ranked.append({
            'id': s.id,
            'name': s.name,
            'category': s.category,
            'is_archived': bool(s.is_archived),
            'member_count': m_cnt,
            'post_count': p_cnt,
            'shared_task_count': t_cnt,
            'project_count': pr_cnt,
            'activity_score': score,
        })
    ranked.sort(key=lambda x: -x['activity_score'])

    return {
        'stats': {
            'total_spaces': total_spaces,
            'active_spaces': active_spaces,
            'archived_spaces': archived_spaces,
            'total_memberships': total_memberships,
            'avg_members_per_space': avg_members,
            'pending_join_requests': CollabSpaceJoinRequest.query.filter_by(status='Pending').count(),
            'total_posts': CollabSpacePost.query.count(),
            'total_comments': PostComment.query.filter_by(is_deleted=False).count(),
            'total_acknowledgements': PostAcknowledgement.query.count(),
            'total_polls': CollabSpacePoll.query.count(),
            'total_poll_votes': PollVote.query.count(),
            'total_files': CollabSpaceFile.query.count(),
            'total_shared_tasks': SharedTask.query.count(),
            'completed_shared_tasks': SharedTask.query.filter_by(status='Completed').count(),
            'total_projects': CollabProject.query.count(),
            'open_reports': CollabSpaceReport.query.filter_by(status='Open').count(),
        },
        'top_spaces': ranked[:15],
        'ranking_note': 'Activity score = (posts × 2) + (shared tasks × 2) + (projects × 3) + members.',
    }


def get_productivity_insights() -> dict:
    # Strictly aggregate counts — zero private task titles or personal routines.
    total_tasks = Task.query.count()
    completed_tasks = Task.query.filter_by(status='Completed').count()
    pending_tasks = total_tasks - completed_tasks
    now = datetime.now()
    overdue_tasks = Task.query.filter(Task.deadline.isnot(None), Task.deadline < now, Task.status != 'Completed').count()

    priority_counts = {}
    for p in ('Critical', 'High', 'Medium', 'Low'):
        priority_counts[p] = Task.query.filter_by(priority=p).count()

    occ_total = RoutineOccurrence.query.count()
    occ_completed = RoutineOccurrence.query.filter_by(status='Completed').count()
    occ_skipped = RoutineOccurrence.query.filter_by(status='Skipped').count()

    shared_total = SharedTask.query.count()
    shared_completed = SharedTask.query.filter_by(status='Completed').count()
    today = date.today()
    shared_overdue = SharedTask.query.filter(
        SharedTask.due_date.isnot(None),
        SharedTask.due_date < today,
        SharedTask.status.in_(('To Do', 'In Progress')),
    ).count()

    return {
        'tasks': {
            'total': total_tasks,
            'completed': completed_tasks,
            'pending': pending_tasks,
            'overdue': overdue_tasks,
            'completion_rate_pct': round((completed_tasks / total_tasks) * 100, 1) if total_tasks else 0.0,
            'priority_distribution': priority_counts,
        },
        'calendar': {
            'events_created': CalendarEvent.query.count(),
        },
        'scheduler': {
            'routines_created': Routine.query.count(),
            'occurrences_total': occ_total,
            'occurrences_completed': occ_completed,
            'occurrences_skipped': occ_skipped,
            'completion_rate_pct': round((occ_completed / occ_total) * 100, 1) if occ_total else 0.0,
        },
        'collabspace_tasks': {
            'total': shared_total,
            'completed': shared_completed,
            'overdue': shared_overdue,
            'completion_rate_pct': round((shared_completed / shared_total) * 100, 1) if shared_total else 0.0,
        },
    }


# ---------------------------------------------------------------------------
# Centralized Moderation Queue
# ---------------------------------------------------------------------------
def list_all_reports(status: str = '') -> list[dict]:
    query = CollabSpaceReport.query
    if status in ('Open', 'Dismissed', 'Actioned'):
        query = query.filter_by(status=status)
    rows = query.order_by(CollabSpaceReport.created_at.desc()).limit(100).all()
    space_ids = {r.space_id for r in rows}
    space_names = {s.id: s.name for s in CollabSpace.query.filter(CollabSpace.id.in_(space_ids)).all()} if space_ids else {}
    return [
        {
            'id': r.id,
            'space_id': r.space_id,
            'space_name': space_names.get(r.space_id, ''),
            'target_type': r.target_type,
            'target_id': r.target_id,
            'reason': r.reason,
            'status': r.status,
            'reporter_username': r.reporter.username if r.reporter else None,
            'resolution_note': r.resolution_note or '',
            'created_at': r.created_at.isoformat(),
            'resolved_at': r.resolved_at.isoformat() if r.resolved_at else None,
        }
        for r in rows
    ]


def resolve_platform_report(actor_id: int, report_id: int, action: str, note: str = '') -> dict:
    from .collabspace_service import resolve_report as _cs_resolve
    report = db.session.get(CollabSpaceReport, report_id)
    if not report:
        raise AppError('Report not found.', 404)
    action_norm = (action or 'dismiss').strip().lower()
    note_clean = sanitize_text(note, max_length=300)

    if action_norm == 'restore':
        if report.target_type == 'post':
            post = db.session.get(CollabSpacePost, report.target_id)
            if post:
                post.is_hidden = False
        elif report.target_type == 'comment':
            c = db.session.get(PostComment, report.target_id)
            if c:
                c.is_deleted = False
        elif report.target_type == 'file':
            f = db.session.get(CollabSpaceFile, report.target_id)
            if f:
                f.is_hidden = False
        report.status = 'Dismissed'
        report.resolved_by_id = actor_id
        report.resolution_note = note_clean or 'Content restored by Super Admin'
        report.resolved_at = utcnow_naive()
    elif action_norm in ('dismiss', 'hide'):
        if action_norm == 'dismiss':
            report.status = 'Dismissed'
        else:
            if report.target_type == 'post':
                post = db.session.get(CollabSpacePost, report.target_id)
                if post:
                    post.is_hidden = True
            elif report.target_type == 'comment':
                c = db.session.get(PostComment, report.target_id)
                if c:
                    c.is_deleted = True
            elif report.target_type == 'file':
                f = db.session.get(CollabSpaceFile, report.target_id)
                if f:
                    f.is_hidden = True
            report.status = 'Actioned'
        report.resolved_by_id = actor_id
        report.resolution_note = note_clean or None
        report.resolved_at = utcnow_naive()
    else:
        raise AppError('Action must be dismiss, hide, or restore.', 400)

    log_admin_action(
        actor_id,
        f'report_{action_norm}',
        'report',
        report.id,
        reason=note_clean or f'Report resolved with action "{action_norm}"',
        metadata={'target_type': report.target_type, 'target_id': report.target_id, 'space_id': report.space_id},
    )
    db.session.commit()
    return {'id': report.id, 'status': report.status}


# ---------------------------------------------------------------------------
# System Monitoring (honest real data — never leaks secrets/paths)
# ---------------------------------------------------------------------------
def get_system_monitoring() -> dict:
    db_info = _check_db_status()
    file_count = CollabSpaceFile.query.count()
    total_upload_bytes = db.session.query(func.coalesce(func.sum(CollabSpaceFile.size_bytes), 0)).scalar() or 0
    return {
        'application': {
            'status': 'running',
            'error_count': None,
            'avg_latency_ms': None,
            'note': 'Request latency and error counters are unavailable until APM/metrics middleware is enabled.',
        },
        'database': db_info,
        'storage': {
            'uploaded_files_count': file_count,
            'total_size_bytes': int(total_upload_bytes),
        },
    }


# ---------------------------------------------------------------------------
# Immutable Audit Logs
# ---------------------------------------------------------------------------
def _audit_to_dict(a: AdminAuditLog) -> dict:
    return {
        'id': a.id,
        'actor': a.actor.username if a.actor else 'CLI / System',
        'action': a.action,
        'target_type': a.target_type,
        'target_id': a.target_id,
        'reason': a.reason or '',
        'created_at': a.created_at.isoformat() if a.created_at else None,
    }


def list_audit_logs(action: str = '', page: int = 1, per_page: int = 25) -> dict:
    page = max(1, int(page))
    per_page = max(1, min(int(per_page), 100))
    query = AdminAuditLog.query
    if action:
        query = query.filter_by(action=action.strip())
    total = query.count()
    rows = query.order_by(AdminAuditLog.created_at.desc(), AdminAuditLog.id.desc()).offset((page - 1) * per_page).limit(per_page).all()
    return {
        'logs': [_audit_to_dict(r) for r in rows],
        'total': total,
        'page': page,
        'per_page': per_page,
        'pages': max(1, (total + per_page - 1) // per_page),
    }
