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
        g.current_user = User.query.get(user_id)
    else:
        g.current_user = None

def login_required(view):
    """Simple decorator used by other blueprints (dashboard, tasks, …)."""
    def wrapped_view(*args, **kwargs):
        if g.current_user is None:
            return redirect(url_for('auth.login_page'))
        return view(*args, **kwargs)
    wrapped_view.__name__ = view.__name__
    return wrapped_view

# ----------------------------------------------------------------------
# HTML login page (simple form – beginner friendly)
# ----------------------------------------------------------------------
@bp.route('/login', methods=['GET'])
def login_page():
    return render_template('login.html')

# ----------------------------------------------------------------------
# Register – JSON API
# ----------------------------------------------------------------------
@bp.route('/register', methods=['POST'])
def register():
    data = request.get_json()
    if not data:
        return jsonify({'error': 'Missing JSON body'}), 400
    username = data.get('username')
    email = data.get('email')
    password = data.get('password')
    if not (username and email and password):
        return jsonify({'error': 'username, email, and password required'}), 400
    # ensure uniqueness
    if User.query.filter((User.username == username) | (User.email == email)).first():
        return jsonify({'error': 'User with that username or email already exists'}), 409
    pwd_hash = generate_password_hash(password)
    user = User(username=username, email=email, password_hash=pwd_hash)
    db.session.add(user)
    db.session.commit()
    return jsonify({'message': 'User registered'}), 201

# ----------------------------------------------------------------------
# Login – JSON API (also works for HTML form POST)
# ----------------------------------------------------------------------
@bp.route('/login', methods=['POST'])
def login():
    # support JSON and form‑encoded payloads
    if request.is_json:
        payload = request.get_json()
        username = payload.get('username')
        password = payload.get('password')
    else:
        username = request.form.get('username')
        password = request.form.get('password')
    if not (username and password):
        return jsonify({'error': 'username and password required'}), 400
    user = User.query.filter_by(username=username).first()
    if user and check_password_hash(user.password_hash, password):
        session.clear()
        session['user_id'] = user.id
        return jsonify({'message': 'Logged in'}), 200
    return jsonify({'error': 'Invalid credentials'}), 401

# ----------------------------------------------------------------------
# Logout – clears the session
# ----------------------------------------------------------------------
@bp.route('/logout', methods=['GET'])
def logout():
    session.clear()
    return redirect(url_for('auth.login_page'))

