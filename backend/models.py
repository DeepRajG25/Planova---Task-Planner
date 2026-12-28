from datetime import datetime, timezone
from . import db


def utcnow_naive() -> datetime:
    """Return current UTC timestamp as naive datetime for SQLite/Postgres compatibility."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def localnow_naive() -> datetime:
    """Return current local timestamp as naive datetime for user-facing task date checks."""
    return datetime.now()


# ---------------------------------------------------------------------------
# User model – authentication, role authorization, and per-user data ownership
# ---------------------------------------------------------------------------
class User(db.Model):
    __tablename__ = 'users'
    id = db.Column(db.Integer, primary_key=True)
    full_name = db.Column(db.String(120), nullable=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    date_of_birth = db.Column(db.Date, nullable=True)
    avatar = db.Column(db.String(32), nullable=False, default='avatar-01', server_default='avatar-01')
    custom_avatar_filename = db.Column(db.String(120), nullable=True)
    custom_avatar_mime = db.Column(db.String(50), nullable=True)
    custom_avatar_data = db.Column(db.LargeBinary, nullable=True)
    custom_avatar_updated_at = db.Column(db.DateTime, nullable=True)
    password_hash = db.Column(db.String(255), nullable=False)
    is_admin = db.Column(db.Boolean, default=False, nullable=False, server_default=db.false())
    # optional profile fields
    theme = db.Column(db.String(20), default='light')  # Planova uses the original light palette
    timezone = db.Column(db.String(50), default='UTC')
    notification_prefs = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=utcnow_naive)

    # Relationships
    tasks = db.relationship('Task', backref='owner', lazy='dynamic')
    goals = db.relationship('Goal', backref='owner', lazy='dynamic')
    events = db.relationship('CalendarEvent', backref='owner', lazy='dynamic')
    notes = db.relationship('Note', backref='owner', lazy='dynamic')
    notifications = db.relationship('Notification', backref='owner', lazy='dynamic')
    focus_sessions = db.relationship('FocusSession', backref='owner', lazy='dynamic')
    feedback_entries = db.relationship('Feedback', backref='owner', lazy='dynamic')
    birthdays = db.relationship('BirthdayReminder', backref='owner', lazy='dynamic')

    @property
    def avatar_url(self) -> str:
        """Return active custom avatar endpoint when set, otherwise static assigned SVG avatar URL."""
        if self.custom_avatar_data:
            ver = int(self.custom_avatar_updated_at.timestamp()) if self.custom_avatar_updated_at else 1
            return f'/api/profile/avatar/{self.id}?v={ver}'
        if self.avatar == 'custom':
            return '/api/profile/photo'
        avatar_id = self.avatar or 'avatar-01'
        return f'/static/img/avatars/{avatar_id}.svg'

    def __repr__(self):
        return f'<User {self.username}>'


class ProfilePhoto(db.Model):
    __tablename__ = 'profile_photos'
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), primary_key=True)
    data = db.Column(db.LargeBinary, nullable=False)


# ---------------------------------------------------------------------------
# Task model – core to the platform
# ---------------------------------------------------------------------------
class Task(db.Model):
    __tablename__ = 'tasks'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=localnow_naive)
    # optional start / deadline
    start_date = db.Column(db.DateTime, nullable=True)
    deadline = db.Column(db.DateTime, nullable=True)
    # status, priority & category (store as strings for SQLite compatibility)
    status = db.Column(db.String(20), default='Pending')  # Pending, In Progress, Completed, Overdue
    priority = db.Column(db.String(20), default='Medium')  # Critical, High, Medium, Low
    category = db.Column(db.String(60), nullable=True, default='Other')
    updated_at = db.Column(db.DateTime, default=localnow_naive, onupdate=localnow_naive)
    completed_at = db.Column(db.DateTime, nullable=True)
    # urgency / importance for Eisenhower matrix (bool or small int)
    urgency = db.Column(db.Boolean, default=False)
    importance = db.Column(db.Boolean, default=False)
    # recurrence rule – normalized ("daily", "weekly", "monthly") or None
    recurrence_rule = db.Column(db.String(100), nullable=True)
    recurrence_series_id = db.Column(db.String(36), nullable=True, index=True)
    recurrence_anchor_date = db.Column(db.Date, nullable=True)
    recurrence_spawned = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false())
    # link to a goal (optional)
    goal_id = db.Column(db.Integer, db.ForeignKey('goals.id'), nullable=True)
    # link to a calendar event (optional, created automatically)
    calendar_event_id = db.Column(
        db.Integer,
        db.ForeignKey('calendar_events.id', use_alter=True, name='fk_tasks_calendar_event_id'),
        nullable=True,
    )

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
    created_at = db.Column(db.DateTime, default=utcnow_naive)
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
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, nullable=True)
    start = db.Column(db.DateTime, nullable=False)
    end = db.Column(db.DateTime, nullable=False)
    category = db.Column(db.String(50), nullable=True)
    color = db.Column(db.String(20), nullable=True)  # optional CSS colour code
    created_at = db.Column(db.DateTime, default=utcnow_naive)
    # optional link back to a task that this event represents
    task_id = db.Column(db.Integer, db.ForeignKey('tasks.id'), nullable=True)

    def __repr__(self):
        return f'<Event {self.title} {self.start.isoformat()}>'


# ---------------------------------------------------------------------------
# Notification model – stored for the notification centre
# ---------------------------------------------------------------------------
class Notification(db.Model):
    __tablename__ = 'notifications'
    __table_args__ = (
        db.Index('ix_notifications_user_read_created', 'user_id', 'read', 'created_at'),
        db.UniqueConstraint('user_id', 'dedupe_key', name='uq_notifications_user_dedupe'),
    )

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    title = db.Column(db.String(140), nullable=True)
    description = db.Column(db.Text, nullable=True)
    message = db.Column(db.String(255), nullable=False)
    category = db.Column(db.String(40), nullable=False, default='system', server_default='system')
    link = db.Column(db.String(255), nullable=True)
    dedupe_key = db.Column(db.String(120), nullable=True)
    created_at = db.Column(db.DateTime, default=utcnow_naive)
    read = db.Column(db.Boolean, default=False, nullable=False)
    read_at = db.Column(db.DateTime, nullable=True)

    def __repr__(self):
        return f'<Notification {self.title or self.message[:20]}>'


# ---------------------------------------------------------------------------
# Feedback model – user ratings, selections, suggestions & anonymity
# ---------------------------------------------------------------------------
class Feedback(db.Model):
    __tablename__ = 'feedback'
    __table_args__ = (
        db.Index('ix_feedback_created_at', 'created_at'),
        db.Index('ix_feedback_overall_rating', 'overall_rating'),
        db.Index('ix_feedback_fingerprint_created', 'dedupe_fingerprint', 'created_at'),
    )

    id = db.Column(db.Integer, primary_key=True)
    # NULL when is_anonymous is True so anonymous records cannot be linked to users in admin queries
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True, index=True)
    # HMAC-SHA256 fingerprint for duplicate/cooldown enforcement without storing identity on anonymous rows
    dedupe_fingerprint = db.Column(db.String(64), nullable=True)
    idempotency_key = db.Column(db.String(64), unique=True, nullable=True)
    is_anonymous = db.Column(db.Boolean, default=False, nullable=False)

    # Overall Experience + EXACTLY THREE individual rating criteria (1-5)
    overall_rating = db.Column(db.Integer, nullable=False)
    ease_of_use_rating = db.Column(db.Integer, nullable=False)
    features_rating = db.Column(db.Integer, nullable=False)
    performance_rating = db.Column(db.Integer, nullable=False)

    # Multi-selection fields stored as JSON arrays
    liked_features = db.Column(db.Text, nullable=False, default='[]')
    liked_other = db.Column(db.String(200), nullable=True)
    improvement_areas = db.Column(db.Text, nullable=False, default='[]')
    improvement_other = db.Column(db.String(200), nullable=True)

    suggestions = db.Column(db.Text, nullable=True)
    recommendation = db.Column(db.String(10), nullable=False)  # Yes, Maybe, No
    created_at = db.Column(db.DateTime, default=utcnow_naive, nullable=False)

    def __repr__(self):
        return f'<Feedback #{self.id} overall={self.overall_rating} anon={self.is_anonymous}>'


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
    created_at = db.Column(db.DateTime, default=utcnow_naive)

    def __repr__(self):
        return f'<FocusSession {self.duration_seconds}s>'


# ---------------------------------------------------------------------------
# BirthdayReminder model – yearly recurring birthday reminders
# ---------------------------------------------------------------------------
class BirthdayReminder(db.Model):
    __tablename__ = 'birthday_reminders'
    __table_args__ = (
        db.Index('ix_birthday_reminders_user_id', 'user_id'),
    )

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    person_name = db.Column(db.String(120), nullable=False)
    date_of_birth = db.Column(db.Date, nullable=False)
    notes = db.Column(db.Text, nullable=True)
    # JSON array of integer day offsets from {0, 1, 3, 7}
    reminder_days = db.Column(db.Text, nullable=False, default='[0]')
    created_at = db.Column(db.DateTime, default=utcnow_naive, nullable=False)
    updated_at = db.Column(db.DateTime, default=utcnow_naive, onupdate=utcnow_naive, nullable=False)

    def __repr__(self):
        return f'<BirthdayReminder {self.person_name} {self.date_of_birth}>'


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
    created_at = db.Column(db.DateTime, default=utcnow_naive)
    updated_at = db.Column(db.DateTime, onupdate=utcnow_naive)

    def __repr__(self):
        return f'<Note {self.title}>'


# ---------------------------------------------------------------------------
# Social Connection models – lightweight friend/connection requests & links
# ---------------------------------------------------------------------------
class ConnectionRequest(db.Model):
    __tablename__ = 'connection_requests'
    __table_args__ = (
        db.Index('ix_conn_req_recipient_status', 'recipient_id', 'status'),
        db.Index('ix_conn_req_sender_status', 'sender_id', 'status'),
    )

    id = db.Column(db.Integer, primary_key=True)
    sender_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    recipient_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    # Pending, Accepted, Declined, Cancelled
    status = db.Column(db.String(20), nullable=False, default='Pending')
    created_at = db.Column(db.DateTime, default=utcnow_naive, nullable=False)
    updated_at = db.Column(db.DateTime, default=utcnow_naive, onupdate=utcnow_naive, nullable=False)
    responded_at = db.Column(db.DateTime, nullable=True)

    sender = db.relationship('User', foreign_keys=[sender_id], lazy='joined')
    recipient = db.relationship('User', foreign_keys=[recipient_id], lazy='joined')

    def __repr__(self):
        return f'<ConnectionRequest {self.sender_id}->{self.recipient_id} ({self.status})>'


class Connection(db.Model):
    __tablename__ = 'connections'
    __table_args__ = (
        db.UniqueConstraint('user_low_id', 'user_high_id', name='uq_connections_user_pair'),
        db.CheckConstraint('user_low_id < user_high_id', name='ck_connections_ordered_pair'),
        db.Index('ix_connections_user_low', 'user_low_id'),
        db.Index('ix_connections_user_high', 'user_high_id'),
    )

    id = db.Column(db.Integer, primary_key=True)
    user_low_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    user_high_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    initiated_by_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    connected_at = db.Column(db.DateTime, default=utcnow_naive, nullable=False)

    user_low = db.relationship('User', foreign_keys=[user_low_id], lazy='joined')
    user_high = db.relationship('User', foreign_keys=[user_high_id], lazy='joined')

    def __repr__(self):
        return f'<Connection {self.user_low_id}<->{self.user_high_id}>'
