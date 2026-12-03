import os
from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from flask_migrate import Migrate
from .config import Config

# extensions

db = SQLAlchemy()
migrate = Migrate()

def create_app():
    app = Flask(__name__, template_folder='../templates', static_folder='../static')
    app.config.from_object(Config)

    # initialise extensions
    db.init_app(app)
    migrate.init_app(app, db)

    # ensure models are imported so SQLAlchemy registers them
    from . import models

    # register blueprints
    from .routes import dashboard, tasks, auth, calendar
    app.register_blueprint(dashboard.bp)
    app.register_blueprint(tasks.bp, url_prefix='/api/tasks')
    app.register_blueprint(auth.bp, url_prefix='/api/auth')
    app.register_blueprint(calendar.bp)

    return app
