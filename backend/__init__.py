import os
import threading
import time
import click
from flask import Flask, request
from flask_migrate import Migrate
from flask_sqlalchemy import SQLAlchemy
from werkzeug.middleware.proxy_fix import ProxyFix
from werkzeug.security import generate_password_hash
from .config import Config, configure_deployment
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

    configure_deployment(app)
    db_uri = str(app.config.get('SQLALCHEMY_DATABASE_URI', ''))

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
    from .routes import admin, auth, calendar, collabspace, connections, dashboard, feedback, notifications, profile, scheduler, tasks
    app.register_blueprint(dashboard.bp)
    app.register_blueprint(tasks.bp, url_prefix='/api/tasks')
    app.register_blueprint(auth.bp, url_prefix='/api/auth')
    app.register_blueprint(calendar.bp)
    app.register_blueprint(connections.bp)
    app.register_blueprint(collabspace.bp)
    app.register_blueprint(notifications.bp, url_prefix='/api/notifications')
    app.register_blueprint(feedback.bp)
    app.register_blueprint(profile.bp)
    app.register_blueprint(scheduler.bp)
    app.register_blueprint(admin.bp)

    # Centralized JSON & HTML error handlers
    register_error_handlers(app)

    # Security & optional CORS headers
    @app.after_request
    def apply_security_and_cors_headers(response):
        response.headers.setdefault('X-Content-Type-Options', 'nosniff')
        response.headers.setdefault('X-Frame-Options', 'SAMEORIGIN')
        response.headers.setdefault('Referrer-Policy', 'strict-origin-when-cross-origin')
        # Dynamic pages and API responses can contain account-specific data or
        # sign-in redirects. Do not let browser/proxy caches reuse them.
        if request.endpoint != 'static':
            response.headers['Cache-Control'] = 'no-store, private'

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

    @app.route('/api/ready', methods=['GET'])
    def readiness_check():
        from sqlalchemy import text
        from sqlalchemy.exc import SQLAlchemyError
        try:
            # Verify connectivity and that the expected deployment migration ran.
            revisions = db.session.execute(text('SELECT version_num FROM alembic_version')).scalars().all()
            if revisions != ['7b8c9d0e1f20']:
                return {'status': 'migration_required'}, 503
        except SQLAlchemyError:
            db.session.rollback()
            return {'status': 'database_unavailable'}, 503
        return {'status': 'ready'}, 200

    # CLI helpers for manual Super Admin provisioning (no hardcoded credentials)
    @app.cli.command('promote-admin')
    @click.argument('username')
    def promote_admin_cmd(username):
        """Grant Super Admin privileges to an existing user."""
        user = models.User.query.filter_by(username=username).first()
        if not user:
            raise click.ClickException(f'User "{username}" not found.')
        user.is_admin = True
        db.session.add(models.AdminAuditLog(
            actor_id=None,
            action='super_admin_assigned',
            target_type='user',
            target_id=user.id,
            reason='Manual CLI promote-admin command',
        ))
        db.session.commit()
        click.echo(f'User "{username}" promoted to Super Admin.')

    @app.cli.command('revoke-admin')
    @click.argument('username')
    def revoke_admin_cmd(username):
        """Revoke Super Admin privileges from an existing user (prevents removing the last admin)."""
        user = models.User.query.filter_by(username=username).first()
        if not user:
            raise click.ClickException(f'User "{username}" not found.')
        if not user.is_admin:
            click.echo(f'User "{username}" is not a Super Admin.')
            return
        admin_count = models.User.query.filter_by(is_admin=True).count()
        if admin_count <= 1:
            raise click.ClickException('Cannot revoke the last remaining Super Admin.')
        user.is_admin = False
        db.session.add(models.AdminAuditLog(
            actor_id=None,
            action='super_admin_revoked',
            target_type='user',
            target_id=user.id,
            reason='Manual CLI revoke-admin command',
        ))
        db.session.commit()
        click.echo(f'Super Admin privileges revoked from "{username}".')

    @app.cli.command('sync-notifications')
    def sync_notifications_cmd():
        """Run deadline and birthday notification synchronization across all users."""
        from .services.notification_service import run_scheduled_notification_sync
        summary = run_scheduled_notification_sync()
        click.echo(
            f"Synced {summary['users_synced']} users; created {summary['created_notifications']} notifications."
        )

    _maybe_start_notification_scheduler(app)

    @app.cli.command('reset-password')
    @click.argument('username')
    def reset_password_cmd(username):
        """Reset an existing user's password with a private terminal prompt."""
        user = models.User.query.filter_by(username=username).first()
        if user is None:
            raise click.ClickException(f'User "{username}" not found.')
        password = click.prompt('New password', hide_input=True, confirmation_prompt=True)
        if not password:
            raise click.ClickException('Password cannot be empty.')
        user.password_hash = generate_password_hash(password)
        db.session.commit()
        click.echo(f'Password updated for "{username}".')

    return app


_SCHEDULER_STARTED = False
_SCHEDULER_LOCK = threading.Lock()


def _maybe_start_notification_scheduler(app: Flask) -> None:
    """Start a lightweight background daemon worker for periodic deadline notification sync."""
    global _SCHEDULER_STARTED
    if app.config.get('TESTING') or os.getenv('VERCEL'):
        return
    if os.getenv('PLANOVA_DISABLE_SCHEDULER', '').lower() in ('1', 'true', 'yes'):
        return
    # Avoid starting duplicate workers inside Werkzeug reloader parent process
    if app.debug and os.getenv('WERKZEUG_RUN_MAIN') != 'true':
        return

    with _SCHEDULER_LOCK:
        if _SCHEDULER_STARTED:
            return
        _SCHEDULER_STARTED = True

    interval = max(30, int(os.getenv('NOTIFICATION_SYNC_INTERVAL_SECONDS', 300)))

    def _worker():
        from .services.notification_service import run_scheduled_notification_sync
        # Initial brief delay so server startup completes cleanly before first pass
        time.sleep(5)
        while True:
            try:
                with app.app_context():
                    run_scheduled_notification_sync()
            except Exception as exc:  # noqa: BLE001
                app.logger.warning('Background notification sync error: %s', exc)
            time.sleep(interval)

    thread = threading.Thread(target=_worker, name='planova-notif-scheduler', daemon=True)
    thread.start()
