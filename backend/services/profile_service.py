import os
import threading
import time
import uuid
from datetime import date, datetime
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from werkzeug.security import check_password_hash
from .. import db
from ..errors import AppError
from ..models import (
    BirthdayReminder,
    CalendarEvent,
    Connection,
    ConnectionRequest,
    Feedback,
    FocusSession,
    Goal,
    Note,
    Notification,
    ProfilePhoto,
    Routine,
    RoutineOccurrence,
    Task,
    User,
    utcnow_naive,
)
from ..validators import sanitize_text, validate_email
from .auth_service import VALID_AVATARS
from .photo_service import normalize_photo

_IDEMPOTENCY_LOCK = threading.Lock()
_RECENT_REQUESTS: dict[tuple[int, str, str], float] = {}
_IDEMPOTENCY_TTL_SECONDS = 120.0

MAX_PROFILE_IMAGE_BYTES = 2 * 1024 * 1024  # 2 MB limit
ALLOWED_IMAGE_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.webp'}
IMAGE_FORMAT_META = {
    'jpg': ('jpg', 'image/jpeg'),
    'png': ('png', 'image/png'),
    'webp': ('webp', 'image/webp'),
}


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
    avatar_id = user.avatar if user.avatar in (*VALID_AVATARS, 'custom') else VALID_AVATARS[0]
    has_custom = bool(user.custom_avatar_data) or avatar_id == 'custom'
    return {
        'id': user.id,
        'full_name': user.full_name or '',
        'username': user.username,
        'email': user.email,
        'date_of_birth': user.date_of_birth.isoformat() if user.date_of_birth else None,
        'avatar': avatar_id,
        'avatar_url': user.avatar_url if has_custom else f'/static/img/avatars/{avatar_id}.svg',
        'has_custom_avatar': has_custom,
        'custom_avatar_filename': user.custom_avatar_filename if has_custom else None,
        'theme': user.theme if user.theme in ('light', 'dark') else 'light',
        'timezone': user.timezone or 'UTC',
        'is_admin': bool(user.is_admin),
        'created_at': user.created_at.isoformat() if user.created_at else None,
    }


def _detect_image_format(data: bytes) -> str | None:
    """Verify binary image signature independently of filename/MIME headers."""
    if len(data) >= 24 and data.startswith(b'\x89PNG\r\n\x1a\n'):
        return 'png'
    if len(data) >= 12 and data.startswith(b'\xff\xd8\xff'):
        return 'jpg'
    if len(data) >= 12 and data[:4] == b'RIFF' and data[8:12] == b'WEBP':
        return 'webp'
    return None


def _validate_image_upload(user_id: int, file_storage) -> tuple[str, str, bytes]:
    if file_storage is None:
        raise AppError('Please select an image file to upload.', 400)

    raw_name = (file_storage.filename or '').strip()
    if not raw_name or '\x00' in raw_name or '/' in raw_name or '\\' in raw_name or '..' in raw_name:
        raise AppError('Invalid image filename.', 400)

    ext = os.path.splitext(raw_name)[1].lower()
    if ext not in ALLOWED_IMAGE_EXTENSIONS:
        raise AppError('Unsupported file format. Allowed formats: JPG, JPEG, PNG, and WEBP.', 400)

    raw_bytes = file_storage.stream.read(MAX_PROFILE_IMAGE_BYTES + 1)
    if not raw_bytes:
        raise AppError('Uploaded image file is empty.', 400)
    if len(raw_bytes) > MAX_PROFILE_IMAGE_BYTES:
        raise AppError('Profile picture must be 2 MB or smaller.', 400)

    detected_fmt = _detect_image_format(raw_bytes)
    if not detected_fmt:
        raise AppError('Invalid or corrupted image content. Please upload a valid JPG, JPEG, PNG, or WEBP image.', 400)

    ext_fmt = 'jpg' if ext in ('.jpg', '.jpeg') else ext.lstrip('.')
    if detected_fmt != ext_fmt:
        raise AppError('File extension does not match image content.', 400)

    canonical_ext, canonical_mime = IMAGE_FORMAT_META[detected_fmt]
    safe_filename = f'avatar_{user_id}_{uuid.uuid4().hex}.{canonical_ext}'
    return safe_filename, canonical_mime, raw_bytes


def upload_custom_profile_picture(user_id: int, file_storage) -> dict:
    user = db.session.get(User, user_id)
    if not user:
        raise AppError('User not found.', 404)

    safe_filename, mime_type, image_bytes = _validate_image_upload(user_id, file_storage)
    if user.avatar == 'custom':
        ProfilePhoto.query.filter_by(user_id=user.id).delete(synchronize_session=False)
        user.avatar = VALID_AVATARS[0]
    user.custom_avatar_filename = safe_filename
    user.custom_avatar_mime = mime_type
    user.custom_avatar_data = image_bytes
    user.custom_avatar_updated_at = utcnow_naive()
    try:
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        raise AppError('Unable to save your profile picture. Please try again.', 500)

    return {
        'message': 'Custom profile picture uploaded successfully!',
        'user': profile_to_dict(user),
    }


def remove_custom_profile_picture(user_id: int) -> dict:
    user = db.session.get(User, user_id)
    if not user:
        raise AppError('User not found.', 404)

    if user.avatar == 'custom':
        ProfilePhoto.query.filter_by(user_id=user.id).delete(synchronize_session=False)
        user.avatar = VALID_AVATARS[0]
    user.custom_avatar_filename = None
    user.custom_avatar_mime = None
    user.custom_avatar_data = None
    user.custom_avatar_updated_at = None
    try:
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        raise AppError('Unable to remove your custom picture. Please try again.', 500)

    return {
        'message': 'Custom profile picture removed. Reverted to your assigned avatar.',
        'user': profile_to_dict(user),
    }


def get_custom_profile_picture(requester_user_id: int, target_user_id: int) -> tuple[bytes, str]:
    if requester_user_id != target_user_id:
        low, high = min(requester_user_id, target_user_id), max(requester_user_id, target_user_id)
        connected = Connection.query.filter_by(user_low_id=low, user_high_id=high).first()
        if not connected:
            raise AppError('Profile picture not found.', 404)
    user = db.session.get(User, target_user_id)
    if user and user.avatar == 'custom':
        photo = db.session.get(ProfilePhoto, target_user_id)
        if photo:
            return photo.data, 'image/png'
    if not user or not user.custom_avatar_data:
        raise AppError('Custom profile picture not found.', 404)
    return user.custom_avatar_data, (user.custom_avatar_mime or 'application/octet-stream')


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


def save_profile_photo(user_id: int, raw: bytes) -> dict:
    data = normalize_photo(raw)
    user = db.session.get(User, user_id)
    if user is None:
        raise AppError('User not found.', 404)
    try:
        photo = db.session.get(ProfilePhoto, user_id)
        if photo is None:
            db.session.add(ProfilePhoto(user_id=user_id, data=data))
        else:
            photo.data = data
        user.avatar = 'custom'
        user.custom_avatar_filename = None
        user.custom_avatar_mime = None
        user.custom_avatar_data = None
        user.custom_avatar_updated_at = None
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        raise AppError('Unable to save your profile picture. Please try again.', 500)
    return {'message': 'Profile picture updated successfully!', 'user': profile_to_dict(user)}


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
            if new_avatar != user.avatar or user.custom_avatar_data is not None:
                if user.avatar == 'custom':
                    ProfilePhoto.query.filter_by(user_id=user.id).delete(synchronize_session=False)
                user.avatar = new_avatar
                user.custom_avatar_filename = None
                user.custom_avatar_mime = None
                user.custom_avatar_data = None
                user.custom_avatar_updated_at = None
                changed_fields.append('avatar')

        if 'theme' in data:
            new_theme = sanitize_text(data.get('theme'), max_length=20, allow_newlines=False).lower()
            if new_theme not in ('light', 'dark'):
                raise AppError('Theme must be either light or dark.', 400)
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
        ConnectionRequest.query.filter(
            (ConnectionRequest.sender_id == user.id) | (ConnectionRequest.recipient_id == user.id)
        ).delete(synchronize_session=False)
        Connection.query.filter(
            (Connection.user_low_id == user.id) | (Connection.user_high_id == user.id)
        ).delete(synchronize_session=False)
        BirthdayReminder.query.filter_by(user_id=user.id).delete(synchronize_session=False)
        RoutineOccurrence.query.filter_by(user_id=user.id).delete(synchronize_session=False)
        Routine.query.filter_by(user_id=user.id).delete(synchronize_session=False)
        Task.query.filter_by(user_id=user.id).delete(synchronize_session=False)
        Goal.query.filter_by(user_id=user.id).delete(synchronize_session=False)
        Notification.query.filter_by(user_id=user.id).delete(synchronize_session=False)
        FocusSession.query.filter_by(user_id=user.id).delete(synchronize_session=False)
        Note.query.filter_by(user_id=user.id).delete(synchronize_session=False)
        ProfilePhoto.query.filter_by(user_id=user.id).delete(synchronize_session=False)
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
