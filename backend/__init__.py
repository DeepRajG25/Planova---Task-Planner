import os
import click
from flask import Flask, request
from flask_migrate import Migrate
from flask_sqlalchemy import SQLAlchemy
from werkzeug.middleware.proxy_fix import ProxyFix
from .config import Config
from .errors import register_error_handlers

db = SQLAlchemy()
migrate = Migrate()


def create_app(test_config: dict | None = None):
    """Flask application factory for Planova."""
    app = Flask(
        __name__,
        template_folder='../frontend/templates',
        static_folder='../frontend/static',
        instance_path=os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'instance')),
    )
    app.config.from_object(Config)
    if test_config:
        app.config.update(test_config)

    # Prevent silent reliance on ephemeral/read-only SQLite in Vercel production
    db_uri = app.config.get('SQLALCHEMY_DATABASE_URI', '')
    if os.getenv('VERCEL') and not test_config and db_uri.startswith('sqlite:///'):
        raise RuntimeError(
            'DATABASE_URL must be configured to a persistent PostgreSQL database when running on Vercel.'
        )

    # Ensure local SQLite instance directory exists (skipped when non-local or read-only)
    if db_uri.startswith('sqlite:///') and not os.getenv('VERCEL'):
        os.makedirs(app.instance_path, exist_ok=True)

    # Support reverse proxies (e.g. Vercel edge) for scheme/host resolution
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

    # Initialise extensions
    db.init_app(app)
    migrate.init_app(app, db)

    # Ensure models are imported so SQLAlchemy/Alembic register them
    from . import models  # noqa: F401

    # Register blueprints
    from .routes import admin, auth, calendar, dashboard, feedback, notifications, profile, tasks
    app.register_blueprint(dashboard.bp)
    app.register_blueprint(tasks.bp, url_prefix='/api/tasks')
    app.register_blueprint(auth.bp, url_prefix='/api/auth')
    app.register_blueprint(calendar.bp)
    app.register_blueprint(notifications.bp, url_prefix='/api/notifications')
    app.register_blueprint(feedback.bp)
    app.register_blueprint(profile.bp)
    app.register_blueprint(admin.bp)

    # Centralized JSON & HTML error handlers
    register_error_handlers(app)

    # Security & optional CORS headers
    @app.after_request
    def apply_security_and_cors_headers(response):
        response.headers.setdefault('X-Content-Type-Options', 'nosniff')
        response.headers.setdefault('X-Frame-Options', 'SAMEORIGIN')
        response.headers.setdefault('Referrer-Policy', 'strict-origin-when-cross-origin')

        allowed_origins = app.config.get('CORS_ALLOWED_ORIGINS') or []
        origin = request.headers.get('Origin')
        if origin and origin in allowed_origins:
            response.headers['Access-Control-Allow-Origin'] = origin
            response.headers['Access-Control-Allow-Credentials'] = 'true'
            response.headers['Access-Control-Allow-Headers'] = 'Content-Type, Authorization'
            response.headers['Access-Control-Allow-Methods'] = 'GET, POST, PATCH, DELETE, OPTIONS'
            response.headers.add('Vary', 'Origin')
        return response

    @app.route('/api/health', methods=['GET'])
    def health_check():
        return {'status': 'ok'}, 200

    # CLI helpers for admin provisioning (no hardcoded credentials)
    @app.cli.command('promote-admin')
    @click.argument('username')
    def promote_admin_cmd(username):
        """Grant administrator privileges to an existing user."""
        user = models.User.query.filter_by(username=username).first()
        if not user:
            raise click.ClickException(f'User "{username}" not found.')
        user.is_admin = True
        db.session.commit()
        click.echo(f'User "{username}" promoted to admin.')

    return app
