from datetime import datetime
from . import db

# ---------------------------------------------------------------------------
# User model – authentication and per‑user data ownership
# ---------------------------------------------------------------------------
class User(db.Model):
    __tablename__ = 'users'
    id = db.Column(db.Integer, primary_key=True)
    full_name = db.Column(db.String(120), nullable=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    # optional profile fields
    theme = db.Column(db.String(20), default='light')  # light / dark
    timezone = db.Column(db.String(50), default='UTC')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    # Relationships
    tasks = db.relationship('Task', backref='owner', lazy='dynamic')
    goals = db.relationship('Goal', backref='owner', lazy='dynamic')
    events = db.relationship('CalendarEvent', backref='owner', lazy='dynamic')
    notes = db.relationship('Note', backref='owner', lazy='dynamic')
    notifications = db.relationship('Notification', backref='owner', lazy='dynamic')
    focus_sessions = db.relationship('FocusSession', backref='owner', lazy='dynamic')

    def __repr__(self):
        return f'<User {self.username}>'

# ---------------------------------------------------------------------------
# Task model – core to the platform
# ---------------------------------------------------------------------------
class Task(db.Model):
    __tablename__ = 'tasks'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    # optional start / deadline
    start_date = db.Column(db.DateTime, nullable=True)
    deadline = db.Column(db.DateTime, nullable=True)
    # status, priority & category (store as strings for SQLite compatibility)
    status = db.Column(db.String(20), default='Pending')  # Pending, In Progress, Completed, Overdue
    priority = db.Column(db.String(20), default='Medium')  # Critical, High, Medium, Low
    category = db.Column(db.String(60), nullable=True, default='Other')
    updated_at = db.Column(db.DateTime, default=datetime.now, onupdate=datetime.now)
    completed_at = db.Column(db.DateTime, nullable=True)
    # urgency / importance for Eisenhower matrix (bool or small int)
    urgency = db.Column(db.Boolean, default=False)
    importance = db.Column(db.Boolean, default=False)
    # recurrence rule – simple text (e.g., "daily", "weekly", "monthly" or RRULE)
    recurrence_rule = db.Column(db.String(100), nullable=True)
    # link to a goal (optional)
    goal_id = db.Column(db.Integer, db.ForeignKey('goals.id'), nullable=True)
    # link to a calendar event (optional, created automatically)
    calendar_event_id = db.Column(db.Integer, db.ForeignKey('calendar_events.id'), nullable=True)

    def __repr__(self):
        return f'<Task {self.title} ({self.status})>'

# ---------------------------------------------------------------------------
# Goal model – collection of tasks with a target date
# ---------------------------------------------------------------------------
class Goal(db.Model):
    __tablename__ = 'goals'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, nullable=True)
    target_date = db.Column(db.DateTime, nullable=True)
    progress = db.Column(db.Float, default=0.0)  # 0.0 – 100.0 percent
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    # relationship to tasks linked to this goal
    tasks = db.relationship('Task', backref='goal', lazy='dynamic')

    def __repr__(self):
        return f'<Goal {self.title} ({self.progress:.0f}%)>'

# ---------------------------------------------------------------------------
# CalendarEvent model – separate from tasks but can reference a task
# ---------------------------------------------------------------------------
class CalendarEvent(db.Model):
    __tablename__ = 'calendar_events'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, nullable=True)
    start = db.Column(db.DateTime, nullable=False)
    end = db.Column(db.DateTime, nullable=False)
    category = db.Column(db.String(50), nullable=True)
    color = db.Column(db.String(20), nullable=True)  # optional CSS colour code
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    # optional link back to a task that this event represents
    task_id = db.Column(db.Integer, db.ForeignKey('tasks.id'), nullable=True)

    def __repr__(self):
        return f'<Event {self.title} {self.start.isoformat()}>'

# ---------------------------------------------------------------------------
# Notification model – stored for the notification centre
# ---------------------------------------------------------------------------
class Notification(db.Model):
    __tablename__ = 'notifications'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    message = db.Column(db.String(255), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    read = db.Column(db.Boolean, default=False)

    def __repr__(self):
        return f'<Notification {self.message[:20]}...>'

# ---------------------------------------------------------------------------
# FocusSession model – Pomodoro history
# ---------------------------------------------------------------------------
class FocusSession(db.Model):
    __tablename__ = 'focus_sessions'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    start = db.Column(db.DateTime, nullable=False)
    end = db.Column(db.DateTime, nullable=False)
    duration_seconds = db.Column(db.Integer, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def __repr__(self):
        return f'<FocusSession {self.duration_seconds}s>'

# ---------------------------------------------------------------------------
# Note model – quick memos
# ---------------------------------------------------------------------------
class Note(db.Model):
    __tablename__ = 'notes'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    title = db.Column(db.String(200), nullable=False)
    content = db.Column(db.Text, nullable=True)
    category = db.Column(db.String(50), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, onupdate=datetime.utcnow)

    def __repr__(self):
        return f'<Note {self.title}>'

