import re
from datetime import datetime, time
from .errors import AppError

EMAIL_RE = re.compile(r'^[^@\s]+@[^@\s]+\.[^@\s]+$')
HEX_COLOR_RE = re.compile(r'^#[0-9a-fA-F]{6}$')
CONTROL_CHARS_RE = re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]')


def sanitize_text(val, max_length: int | None = None, allow_newlines: bool = True) -> str:
    """Trim whitespace and strip unsafe ASCII control characters."""
    if val is None:
        return ''
    text = str(val)
    text = CONTROL_CHARS_RE.sub('', text)
    if not allow_newlines:
        text = text.replace('\r', ' ').replace('\n', ' ')
    text = text.strip()
    if max_length is not None and len(text) > max_length:
        raise AppError(f'Text exceeds maximum allowed length of {max_length} characters', 400)
    return text


def validate_hex_color(val: str | None, default: str = '#1e3a8a') -> str:
    """Validate a 6-digit hex color string to prevent malformed CSS values."""
    cleaned = (val or '').strip()
    if not cleaned:
        return default
    if not HEX_COLOR_RE.match(cleaned):
        raise AppError('color must be a valid 6-digit hex color (e.g. #1e3a8a)', 400)
    return cleaned.lower()


def parse_iso_datetime(val, end_of_day_if_date_only: bool = False) -> datetime | None:
    """Parse ISO date or datetime string safely; return None if empty."""
    if val is None:
        return None
    text = str(val).strip()
    if not text:
        return None
    if len(text) == 10:
        parsed_date = datetime.strptime(text, '%Y-%m-%d').date()
        return datetime.combine(parsed_date, time(23, 59, 59) if end_of_day_if_date_only else time.min)
    return datetime.fromisoformat(text)


def parse_rating(val, field_label: str) -> int:
    """Validate an integer star rating between 1 and 5."""
    if val is None or isinstance(val, bool):
        raise AppError(f'{field_label} rating is required and must be an integer between 1 and 5', 400)
    try:
        num = int(val)
    except (TypeError, ValueError):
        raise AppError(f'{field_label} rating must be an integer between 1 and 5', 400)
    if isinstance(val, float) and not val.is_integer():
        raise AppError(f'{field_label} rating must be a whole number between 1 and 5', 400)
    if num < 1 or num > 5:
        raise AppError(f'{field_label} rating must be between 1 and 5', 400)
    return num


def validate_email(email: str) -> str:
    cleaned = sanitize_text(email, max_length=120, allow_newlines=False).lower()
    if not cleaned or not EMAIL_RE.match(cleaned):
        raise AppError('Please provide a valid email address', 400)
    return cleaned
