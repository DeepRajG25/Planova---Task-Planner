import random
from sqlalchemy import func, or_
from werkzeug.security import check_password_hash, generate_password_hash
from .. import db
from ..errors import AppError
from ..models import User
from ..validators import sanitize_text, validate_email

VALID_AVATARS = tuple(f'avatar-{i:02d}' for i in range(1, 16))


def register_user(data: dict) -> User:
    """Validate and register a new user account with a randomly assigned avatar."""
    full_name = sanitize_text(data.get('full_name') or data.get('name') or '', max_length=120, allow_newlines=False)
    username = sanitize_text(data.get('username') or '', max_length=80, allow_newlines=False)
    raw_email = data.get('email') or ''
    password = data.get('password') or ''

    if not (username and raw_email and password):
        raise AppError('name, username, email, and password are required', 400)

    email = validate_email(raw_email)

    if not full_name:
        full_name = username

    if User.query.filter((User.username == username) | (User.email == email)).first():
        raise AppError('User with that username or email already exists', 409)

    user = User(
        full_name=full_name,
        username=username,
        email=email,
        avatar=random.choice(VALID_AVATARS),
        password_hash=generate_password_hash(password),
        is_admin=False,
    )
    db.session.add(user)
    db.session.commit()
    return user


def authenticate_user(username: str, password: str) -> User:
    """Verify user credentials and return the User or raise AppError(401)."""
    identifier = sanitize_text(username, max_length=120, allow_newlines=False)
    if not (identifier and isinstance(password, str) and password):
        raise AppError('username or email and password required', 400)

    # Preserve exact username matches for accounts with case-sensitive names.
    user = User.query.filter_by(username=identifier).first()
    if user is None:
        normalized = identifier.lower()
        matches = User.query.filter(or_(
            func.lower(User.username) == normalized,
            func.lower(User.email) == normalized,
        )).limit(2).all()
        if len(matches) == 1:
            user = matches[0]
    if not user or not check_password_hash(user.password_hash, password):
        raise AppError('Invalid credentials', 401)
    return user
