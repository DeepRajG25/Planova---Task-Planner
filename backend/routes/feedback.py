from flask import Blueprint, g, jsonify, render_template, request
from ..errors import AppError
from ..routes.auth import login_required
from ..services.feedback_service import get_feedback_options, submit_feedback

bp = Blueprint('feedback', __name__)


@bp.route('/feedback', methods=['GET'])
@login_required
def feedback_page():
    """Render the Feedback & Suggestions page."""
    return render_template('feedback.html', options=get_feedback_options())


@bp.route('/api/feedback/options', methods=['GET'])
@login_required
def feedback_options():
    """Return feedback criteria and selectable options metadata."""
    return jsonify(get_feedback_options())


@bp.route('/api/feedback/', methods=['POST'])
@bp.route('/api/feedback', methods=['POST'])
@login_required
def create_feedback():
    """Validate and store a user's feedback submission."""
    data = request.get_json(silent=True)
    if data is None:
        raise AppError('JSON payload is required', 400)
    result = submit_feedback(g.current_user.id, data)
    return jsonify({'message': 'Thank you for your feedback!', 'feedback': result}), 201
