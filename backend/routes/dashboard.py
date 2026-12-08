from flask import Blueprint, g, jsonify, render_template
from ..routes.auth import login_required
from ..services.feedback_service import get_feedback_options
from ..services.task_service import get_dashboard_summary

bp = Blueprint('dashboard', __name__)


@bp.route('/')
@login_required
def index():
    """Render the main dashboard template."""
    return render_template('dashboard.html', feedback_options=get_feedback_options())


@bp.route('/summary', methods=['GET'])
@login_required
def summary():
    """Return dynamic dashboard statistics, priority breakdown, upcoming deadlines, Today's Focus, and weekly trend."""
    return jsonify(get_dashboard_summary(g.current_user.id))


@bp.route('/tasks')
@login_required
def tasks_page():
    """Render the Task Management UI."""
    return render_template('tasks.html')
