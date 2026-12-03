from datetime import datetime, time, timedelta
from flask import Blueprint, render_template, jsonify, g
from sqlalchemy import func
from ..routes.auth import login_required
from ..routes.tasks import VALID_PRIORITIES, compute_urgency_score, task_to_dict
from ..models import Task

bp = Blueprint('dashboard', __name__)


@bp.route('/')
@login_required
def index():
    """Render the main dashboard template."""
    return render_template('dashboard.html')


@bp.route('/summary', methods=['GET'])
@login_required
def summary():
    """Return dynamic dashboard statistics, priority breakdown, upcoming deadlines, Today's Focus, and weekly trend."""
    user_id = g.current_user.id
    now = datetime.now()
    all_tasks = Task.query.filter_by(user_id=user_id).all()

    total = len(all_tasks)
    completed = sum(1 for t in all_tasks if t.status == 'Completed')
    pending = total - completed
    overdue = sum(1 for t in all_tasks if t.deadline and t.deadline < now and t.status != 'Completed')
    critical_active = sum(1 for t in all_tasks if t.priority == 'Critical' and t.status != 'Completed')
    high_active = sum(1 for t in all_tasks if t.priority == 'High' and t.status != 'Completed')

    priority_distribution = {}
    for level in VALID_PRIORITIES:
        matching = [t for t in all_tasks if t.priority == level]
        active_cnt = sum(1 for t in matching if t.status != 'Completed')
        priority_distribution[level] = {
            'total': len(matching),
            'active': active_cnt,
            'completed': len(matching) - active_cnt,
        }

    # Upcoming deadlines: next 5 incomplete tasks with a deadline
    upcoming_raw = [
        t for t in all_tasks
        if t.status != 'Completed' and t.deadline is not None
    ]
    upcoming_raw.sort(key=lambda t: t.deadline)
    upcoming_deadlines = []
    for t in upcoming_raw[:5]:
        item = task_to_dict(t, now)
        hours_left = (t.deadline - now).total_seconds() / 3600.0
        item['approaching'] = hours_left <= 48
        upcoming_deadlines.append(item)

    # Today's Focus: top 5 active tasks sorted by predictable urgency score descending
    active_tasks = [t for t in all_tasks if t.status != 'Completed']
    active_tasks.sort(
        key=lambda t: (
            -compute_urgency_score(t, now),
            t.deadline or datetime.max,
            -(t.created_at.timestamp() if t.created_at else 0),
        )
    )
    todays_focus = [task_to_dict(t, now) for t in active_tasks[:5]]

    # Weekly productivity trend: tasks actually completed over the last 7 days
    days = []
    counts = []
    completion_expr = func.coalesce(Task.completed_at, Task.updated_at, Task.deadline, Task.created_at)
    for i in range(6, -1, -1):
        day = (now - timedelta(days=i)).date()
        day_start = datetime.combine(day, time.min)
        day_end = day_start + timedelta(days=1)
        cnt = Task.query.filter(
            Task.user_id == user_id,
            Task.status == 'Completed',
            completion_expr >= day_start,
            completion_expr < day_end,
        ).count()
        days.append(day.strftime('%a'))
        counts.append(cnt)

    return jsonify({
        'total_tasks': total,
        'completed_tasks': completed,
        'pending_tasks': pending,
        'overdue_tasks': overdue,
        'critical_tasks': critical_active,
        'high_tasks': high_active,
        'priority_distribution': priority_distribution,
        'upcoming_deadlines': upcoming_deadlines,
        'todays_focus': todays_focus,
        'weekly': {
            'labels': days,
            'data': counts,
            'total_completed_last_7_days': sum(counts),
        },
    })


@bp.route('/tasks')
@login_required
def tasks_page():
    """Render the Task Management UI."""
    return render_template('tasks.html')
