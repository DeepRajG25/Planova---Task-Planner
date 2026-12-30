import os
from dotenv import load_dotenv
from sqlalchemy.engine import make_url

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
        or bool(os.getenv('VERCEL'))
        or os.getenv('VERCEL_ENV', '').lower() in ('production', 'preview')
    )


class Config:
    """Application configuration loaded from environment variables."""

    _default_db_path = os.path.abspath(os.path.join(basedir, '..', 'instance', 'planova.db'))
    _raw_secret = os.getenv('SECRET_KEY', '').strip()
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


def configure_deployment(app):
    """Require safe hosted configuration and limit database connections per function."""
    if app.config.get('TESTING') or not _is_production_env():
        return
    url = make_url(app.config['SQLALCHEMY_DATABASE_URI'])
    if url.get_backend_name() != 'postgresql':
        raise RuntimeError('DATABASE_URL must point to PostgreSQL in hosted environments.')
    secret = app.config.get('SECRET_KEY') or ''
    if len(secret) < 32 or secret in ('change-this-to-a-random-secret-key', 'dev-insecure-secret-key-change-in-env'):
        raise RuntimeError('Set a strong random SECRET_KEY (at least 32 characters) for deployment.')
    sslmode = url.query.get('sslmode', 'require')
    if sslmode not in ('require', 'verify-ca', 'verify-full'):
        raise RuntimeError('Hosted PostgreSQL connections must require TLS.')
    app.config['SQLALCHEMY_DATABASE_URI'] = url.update_query_dict({'sslmode': sslmode}).render_as_string(hide_password=False)
    app.config['SQLALCHEMY_ENGINE_OPTIONS'] = {
        'pool_pre_ping': True,
        'pool_size': 1,
        'max_overflow': 0,
        'pool_timeout': 15,
        'pool_recycle': 300,
        'connect_args': {'connect_timeout': 10},
    }
    app.config['SESSION_COOKIE_SECURE'] = True
    if os.getenv('VERCEL'):
        # Leave room for multipart framing under Vercel's payload limit.
        app.config['MAX_CONTENT_LENGTH'] = min(app.config['MAX_CONTENT_LENGTH'], 4_400_000)
