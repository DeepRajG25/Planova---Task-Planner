from functools import wraps
from flask import Blueprint, g, jsonify, redirect, render_template, request, session, url_for
from .. import db
from ..errors import AppError, is_api_request
from ..models import AnalyticsEvent, User, utcnow_naive
from ..services.auth_service import authenticate_user, register_user

bp = Blueprint('auth', __name__)


@bp.before_app_request
def load_current_user():
    user_id = session.get('user_id')
    if user_id:
        user = db.session.get(User, user_id)
        if user and getattr(user, 'is_suspended', False):
            session.clear()
            g.current_user = None
            return
        g.current_user = user
    else:
        g.current_user = None


def login_required(view):
    """Protect HTML routes with login redirect and API routes with 401 JSON."""
    @wraps(view)
    def wrapped_view(*args, **kwargs):
        if g.current_user is None:
            if is_api_request():
                return jsonify({'error': 'Authentication required'}), 401
            return redirect(url_for('auth.login_page'))
        return view(*args, **kwargs)
    return wrapped_view


def admin_required(view):
    """Require an authenticated administrator account (401 if unauth, 403 if non-admin)."""
    @wraps(view)
    def wrapped_view(*args, **kwargs):
        if g.current_user is None:
            if is_api_request():
                return jsonify({'error': 'Authentication required'}), 401
            return redirect(url_for('auth.login_page'))
        if not g.current_user.is_admin:
            if is_api_request():
                return jsonify({'error': 'Administrator access required'}), 403
            return render_template(
                'error.html',
                status_code=403,
                title='Access Denied',
                message='Administrator privileges are required to access feedback analytics.',
            ), 403
        return view(*args, **kwargs)
    return wrapped_view


@bp.route('/login', methods=['GET'])
def login_page():
    if g.current_user is not None:
        return redirect(url_for('dashboard.index'))
    return render_template('login.html')


@bp.route('/register', methods=['POST'])
def register():
    data = request.get_json(silent=True)
    if data is None:
        raise AppError('JSON payload is required', 400)
    user = register_user(data)
    return jsonify({
        'message': 'User registered',
        'user': {
            'id': user.id,
            'full_name': user.full_name,
            'username': user.username,
            'email': user.email,
            'avatar': user.avatar,
            'is_admin': bool(user.is_admin),
        },
    }), 201


@bp.route('/login', methods=['POST'])
def login():
    if request.is_json:
        payload = request.get_json(silent=True) or {}
        username = payload.get('username') or ''
        password = payload.get('password') or ''
    else:
        username = request.form.get('username') or ''
        password = request.form.get('password') or ''

    user = authenticate_user(username, password)
    if getattr(user, 'is_suspended', False):
        reason = user.suspended_reason or 'Contact an administrator for assistance.'
        return jsonify({'error': f'Account suspended. {reason}'}), 403
    now = utcnow_naive()
    user.last_login_at = now
    user.last_active_at = now
    db.session.add(AnalyticsEvent(event_type='user_login', user_id=user.id, entity_type='user', entity_id=user.id, created_at=now))
    db.session.commit()
    session.clear()
    session['user_id'] = user.id
    return jsonify({
        'message': 'Logged in',
        'full_name': user.full_name or user.username,
        'theme': user.theme if user.theme in ('light', 'dark') else 'light',
        'is_admin': bool(user.is_admin),
    }), 200


@bp.route('/logout', methods=['GET', 'POST'])
def logout():
    session.clear()
    return redirect(url_for('auth.login_page'))
