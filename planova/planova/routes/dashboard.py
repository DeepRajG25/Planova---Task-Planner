import os
from datetime import datetime, timedelta
from flask import Blueprint, render_template, jsonify, g
from ..routes.auth import login_required
from ..models import Task

bp = Blueprint('dashboard', __name__)

@bp.route('/')
@login_required
def index():
    # Render the main dashboard template
    return render_template('dashboard.html')

# ----------------------------------------------------------------------
# Dashboard summary API – returns counts & chart data in JSON
# ----------------------------------------------------------------------
@bp.route('/summary', methods=['GET'])
@login_required
def summary():
    user_id = g.current_user.id
    total = Task.query.filter_by(user_id=user_id).count()
    completed = Task.query.filter_by(user_id=user_id, status='Completed').count()
    pending = total - completed
    # Overdue: deadline in past and not completed
    now = datetime.utcnow()
    overdue = Task.query.filter(Task.user_id == user_id,
                                Task.deadline < now,
                                Task.status != 'Completed').count()
    # Weekly task completion trend (last 7 days)
    days = []
    counts = []
    for i in range(6, -1, -1):
        day = (now - timedelta(days=i)).date()
        cnt = Task.query.filter(Task.user_id == user_id,
                                Task.status == 'Completed',
                                Task.deadline >= day,
                                Task.deadline < day + timedelta(days=1)).count()
        days.append(day.strftime('%a'))  # e.g., Mon, Tue
        counts.append(cnt)
    return jsonify({
        'total_tasks': total,
        'completed_tasks': completed,
        'pending_tasks': pending,
        'overdue_tasks': overdue,
        'weekly': {'labels': days, 'data': counts}
    })

# ----------------------------------------------------------------------
# UI page for the Task list (linked from the nav)
# ----------------------------------------------------------------------
@bp.route('/tasks')
@login_required
def tasks_page():
    return render_template('tasks.html')

