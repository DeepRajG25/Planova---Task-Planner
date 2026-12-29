import os
import warnings
from dotenv import load_dotenv

basedir = os.path.abspath(os.path.dirname(__file__))
load_dotenv(os.path.join(basedir, '..', '.env'))


def normalize_database_url(raw_url: str | None, default_sqlite_path: str) -> str:
    """Normalize DATABASE_URL for SQLAlchemy 2.x (e.g. postgres:// -> postgresql://)."""
    url = (raw_url or '').strip()
    if not url:
        return f'sqlite:///{default_sqlite_path}'
    if url.startswith('postgres://'):
        return 'postgresql://' + url[len('postgres://'):]
    return url


def _is_production_env() -> bool:
    return (
        os.getenv('FLASK_ENV', '').lower() == 'production'
        or os.getenv('VERCEL_ENV', '').lower() == 'production'
    )


class Config:
    """Application configuration loaded from environment variables."""

    _default_db_path = os.path.abspath(os.path.join(basedir, '..', 'instance', 'planova.db'))
    _raw_secret = os.getenv('SECRET_KEY', '').strip()
    if _is_production_env() and (not _raw_secret or _raw_secret == 'change-this-to-a-random-secret-key'):
        warnings.warn(
            'SECRET_KEY is missing or uses the example placeholder in a production environment.',
            RuntimeWarning,
            stacklevel=2,
        )

    SECRET_KEY = _raw_secret or 'dev-insecure-secret-key-change-in-env'
    SQLALCHEMY_DATABASE_URI = normalize_database_url(os.getenv('DATABASE_URL'), _default_db_path)
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {
        'pool_pre_ping': True,
    }

    # Session & Cookie security
    # Cookies are scoped to a host, not a TCP port. A distinct name prevents
    # another local Flask application from overwriting Planova's session.
    SESSION_COOKIE_NAME = 'planova_session'
    SESSION_COOKIE_PATH = '/'
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = os.getenv('SESSION_COOKIE_SAMESITE', 'Lax')
    SESSION_COOKIE_SECURE = (
        os.getenv('SESSION_COOKIE_SECURE', '').lower() in ('1', 'true', 'yes')
        or _is_production_env()
    )

    # Optional explicit CORS allowlist (comma-separated origins)
    CORS_ALLOWED_ORIGINS = [
        origin.strip()
        for origin in os.getenv('CORS_ORIGINS', '').split(',')
        if origin.strip()
    ]

    # Request payload safety cap (10 MB to allow validated 5 MB CollabSpace uploads and 2 MB avatars)
    MAX_CONTENT_LENGTH = int(os.getenv('MAX_CONTENT_LENGTH', 10 * 1024 * 1024))
