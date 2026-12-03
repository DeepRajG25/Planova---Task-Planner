from functools import wraps
from flask import Blueprint, request, jsonify, session, redirect, url_for, render_template, g
from werkzeug.security import generate_password_hash, check_password_hash
from .. import db
from ..models import User

bp = Blueprint('auth', __name__)


# ----------------------------------------------------------------------
# Helper – load the current user into ``g`` for templates
# ----------------------------------------------------------------------
@bp.before_app_request
def load_current_user():
    user_id = session.get('user_id')
    if user_id:
        g.current_user = db.session.get(User, user_id)
    else:
        g.current_user = None


def login_required(view):
    """Protect HTML routes with login redirect and API routes with 401 JSON."""
    @wraps(view)
    def wrapped_view(*args, **kwargs):
        if g.current_user is None:
            if request.path.startswith('/api/') or request.path == '/summary' or request.is_json:
                return jsonify({'error': 'Authentication required'}), 401
            return redirect(url_for('auth.login_page'))
        return view(*args, **kwargs)
    return wrapped_view


# ----------------------------------------------------------------------
# HTML login / register page
# ----------------------------------------------------------------------
@bp.route('/login', methods=['GET'])
def login_page():
    if g.current_user is not None:
        return redirect(url_for('dashboard.index'))
    return render_template('login.html')


# ----------------------------------------------------------------------
# Register – JSON API
# ----------------------------------------------------------------------
@bp.route('/register', methods=['POST'])
def register():
    data = request.get_json(silent=True) or {}
    full_name = (data.get('full_name') or data.get('name') or '').strip()
    username = (data.get('username') or '').strip()
    email = (data.get('email') or '').strip().lower()
    password = data.get('password') or ''

    if not (username and email and password):
        return jsonify({'error': 'name, username, email, and password are required'}), 400
    if not full_name:
        full_name = username

    if User.query.filter((User.username == username) | (User.email == email)).first():
        return jsonify({'error': 'User with that username or email already exists'}), 409

    pwd_hash = generate_password_hash(password)
    user = User(
        full_name=full_name,
        username=username,
        email=email,
        password_hash=pwd_hash,
    )
    db.session.add(user)
    db.session.commit()
    return jsonify({
        'message': 'User registered',
        'user': {
            'id': user.id,
            'full_name': user.full_name,
            'username': user.username,
            'email': user.email,
        }
    }), 201


# ----------------------------------------------------------------------
# Login – JSON API (also works for HTML form POST)
# ----------------------------------------------------------------------
@bp.route('/login', methods=['POST'])
def login():
    if request.is_json:
        payload = request.get_json(silent=True) or {}
        username = (payload.get('username') or '').strip()
        password = payload.get('password') or ''
    else:
        username = (request.form.get('username') or '').strip()
        password = request.form.get('password') or ''

    if not (username and password):
        return jsonify({'error': 'username and password required'}), 400

    user = User.query.filter_by(username=username).first()
    if user and check_password_hash(user.password_hash, password):
        session.clear()
        session['user_id'] = user.id
        return jsonify({'message': 'Logged in', 'full_name': user.full_name or user.username}), 200
    return jsonify({'error': 'Invalid credentials'}), 401


# ----------------------------------------------------------------------
# Logout – clears the session
# ----------------------------------------------------------------------
@bp.route('/logout', methods=['GET'])
def logout():
    session.clear()
    return redirect(url_for('auth.login_page'))
