import threading
import time
from datetime import date, datetime
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from werkzeug.security import check_password_hash
from .. import db
from ..errors import AppError
from ..models import BirthdayReminder, CalendarEvent, Feedback, FocusSession, Goal, Note, Notification, Task, User
from ..validators import sanitize_text, validate_email
from .auth_service import VALID_AVATARS

_IDEMPOTENCY_LOCK = threading.Lock()
_RECENT_REQUESTS: dict[tuple[int, str, str], float] = {}
_IDEMPOTENCY_TTL_SECONDS = 120.0


def _claim_idempotency_key(user_id: int, scope: str, key: str | None) -> bool:
    """Return True if key is unused (or None); False if key was already used recently."""
    if not key:
        return True
    now = time.monotonic()
    compound = (user_id, scope, key)
    with _IDEMPOTENCY_LOCK:
        expired = [k for k, ts in _RECENT_REQUESTS.items() if now - ts > _IDEMPOTENCY_TTL_SECONDS]
        for k in expired:
            del _RECENT_REQUESTS[k]
        if compound in _RECENT_REQUESTS:
            return False
        _RECENT_REQUESTS[compound] = now
        return True


def _release_idempotency_key(user_id: int, scope: str, key: str | None) -> None:
    if not key:
        return
    with _IDEMPOTENCY_LOCK:
        _RECENT_REQUESTS.pop((user_id, scope, key), None)


def clear_idempotency_cache() -> None:
    """Test helper to reset in-memory idempotency keys between tests."""
    with _IDEMPOTENCY_LOCK:
        _RECENT_REQUESTS.clear()


def profile_to_dict(user: User) -> dict:
    avatar_id = user.avatar if user.avatar in VALID_AVATARS else VALID_AVATARS[0]
    return {
        'id': user.id,
        'full_name': user.full_name or '',
        'username': user.username,
        'email': user.email,
        'date_of_birth': user.date_of_birth.isoformat() if user.date_of_birth else None,
        'avatar': avatar_id,
        'avatar_url': f'/static/img/avatars/{avatar_id}.svg',
        'theme': user.theme if user.theme in ('dark', 'light') else 'dark',
        'timezone': user.timezone or 'UTC',
        'is_admin': bool(user.is_admin),
        'created_at': user.created_at.isoformat() if user.created_at else None,
    }


def _parse_dob(raw_dob) -> date | None:
    if raw_dob is None:
        return None
    text = str(raw_dob).strip()
    if not text:
        return None
    try:
        parsed = datetime.strptime(text, '%Y-%m-%d').date()
    except ValueError:
        raise AppError('Please enter a valid date of birth.', 400)
    if parsed > date.today() or parsed < date(1900, 1, 1):
        raise AppError('Please enter a valid date of birth.', 400)
    return parsed


def get_profile(user_id: int) -> dict:
    user = db.session.get(User, user_id)
    if not user:
        raise AppError('User not found.', 404)
    return profile_to_dict(user)


def update_profile(user_id: int, data: dict) -> dict:
    if not isinstance(data, dict):
        raise AppError('Unable to update your profile.', 400)

    idempotency_key = sanitize_text(data.get('idempotency_key'), max_length=64, allow_newlines=False) or None
    if not _claim_idempotency_key(user_id, 'profile_update', idempotency_key):
        raise AppError('Duplicate update request detected. Please wait a moment.', 409)

    user = db.session.get(User, user_id)
    if not user:
        _release_idempotency_key(user_id, 'profile_update', idempotency_key)
        raise AppError('User not found.', 404)

    changed_fields = []

    try:
        if 'full_name' in data:
            new_full_name = sanitize_text(data.get('full_name'), max_length=120, allow_newlines=False)
            if not new_full_name:
                raise AppError('Full name cannot be empty.', 400)
            if new_full_name != (user.full_name or ''):
                user.full_name = new_full_name
                changed_fields.append('full_name')

        if 'username' in data:
            new_username = sanitize_text(data.get('username'), max_length=80, allow_newlines=False)
            if len(new_username) < 3 or any(ch.isspace() for ch in new_username):
                raise AppError('Username must be at least 3 characters without spaces.', 400)
            if new_username != user.username:
                conflict = User.query.filter(User.username == new_username, User.id != user.id).first()
                if conflict:
                    raise AppError('This username is already taken.', 409)
                user.username = new_username
                changed_fields.append('username')

        if 'email' in data:
            try:
                new_email = validate_email(data.get('email') or '')
            except AppError:
                raise AppError('Please enter a valid email address.', 400)
            if new_email != user.email:
                conflict = User.query.filter(User.email == new_email, User.id != user.id).first()
                if conflict:
                    raise AppError('This email address is already registered.', 409)
                user.email = new_email
                changed_fields.append('email')

        if 'date_of_birth' in data:
            new_dob = _parse_dob(data.get('date_of_birth'))
            if new_dob != user.date_of_birth:
                user.date_of_birth = new_dob
                changed_fields.append('date_of_birth')

        if 'avatar' in data:
            new_avatar = sanitize_text(data.get('avatar'), max_length=32, allow_newlines=False)
            if new_avatar not in VALID_AVATARS:
                raise AppError('Please choose a valid profile picture.', 400)
            if new_avatar != user.avatar:
                user.avatar = new_avatar
                changed_fields.append('avatar')

        if 'theme' in data:
            new_theme = sanitize_text(data.get('theme'), max_length=20, allow_newlines=False).lower()
            if new_theme not in ('dark', 'light'):
                raise AppError('Theme must be dark or light.', 400)
            if new_theme != user.theme:
                user.theme = new_theme
                changed_fields.append('theme')

        db.session.commit()
    except AppError:
        db.session.rollback()
        _release_idempotency_key(user_id, 'profile_update', idempotency_key)
        raise
    except IntegrityError:
        db.session.rollback()
        _release_idempotency_key(user_id, 'profile_update', idempotency_key)
        raise AppError('Unable to update your profile.', 409)
    except SQLAlchemyError:
        db.session.rollback()
        _release_idempotency_key(user_id, 'profile_update', idempotency_key)
        raise AppError('Something went wrong. Please try again.', 500)

    if changed_fields == ['username']:
        message = 'Username changed successfully!'
    elif changed_fields == ['email']:
        message = 'Email updated successfully!'
    elif changed_fields == ['date_of_birth']:
        message = 'Date of birth updated successfully!'
    elif changed_fields == ['avatar']:
        message = 'Profile picture updated successfully!'
    elif changed_fields == ['theme']:
        message = f'Switched to {user.theme} theme!'
    else:
        message = 'Profile updated successfully!'

    return {
        'message': message,
        'changed_fields': changed_fields,
        'user': profile_to_dict(user),
    }


def delete_account(user_id: int, data: dict) -> dict:
    if not isinstance(data, dict):
        raise AppError('Password confirmation is required to delete your account.', 400)

    idempotency_key = sanitize_text(data.get('idempotency_key'), max_length=64, allow_newlines=False) or None
    if not _claim_idempotency_key(user_id, 'account_delete', idempotency_key):
        raise AppError('Account deletion is already being processed.', 409)

    password = data.get('password') or ''
    if not password:
        _release_idempotency_key(user_id, 'account_delete', idempotency_key)
        raise AppError('Please enter your password to confirm account deletion.', 400)

    user = db.session.get(User, user_id)
    if not user:
        _release_idempotency_key(user_id, 'account_delete', idempotency_key)
        raise AppError('Account not found.', 404)

    if not check_password_hash(user.password_hash, password):
        _release_idempotency_key(user_id, 'account_delete', idempotency_key)
        raise AppError('Incorrect password. Account was not deleted.', 403)

    try:
        # Preserve anonymous feedback aggregates while removing personal linkage
        Feedback.query.filter_by(user_id=user.id).update(
            {'user_id': None, 'is_anonymous': True},
            synchronize_session=False,
        )
        Task.query.filter_by(user_id=user.id).update(
            {'calendar_event_id': None},
            synchronize_session=False,
        )
        CalendarEvent.query.filter_by(user_id=user.id).delete(synchronize_session=False)
        BirthdayReminder.query.filter_by(user_id=user.id).delete(synchronize_session=False)
        Task.query.filter_by(user_id=user.id).delete(synchronize_session=False)
        Goal.query.filter_by(user_id=user.id).delete(synchronize_session=False)
        Notification.query.filter_by(user_id=user.id).delete(synchronize_session=False)
        FocusSession.query.filter_by(user_id=user.id).delete(synchronize_session=False)
        Note.query.filter_by(user_id=user.id).delete(synchronize_session=False)
        db.session.delete(user)
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        _release_idempotency_key(user_id, 'account_delete', idempotency_key)
        raise AppError(
            "We couldn't delete your account. Please try again or contact support.",
            500,
            details={'title': 'Account Deletion Failed'},
        )

    return {
        'title': 'Account Deleted',
        'message': 'Your Planova account has been successfully deleted. Thank you for being part of Planova.',
    }
