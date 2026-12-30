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
    is_suspended = db.Column(db.Boolean, default=False, nullable=False, server_default=db.false())
    suspended_at = db.Column(db.DateTime, nullable=True)
    suspended_reason = db.Column(db.String(300), nullable=True)
    suspended_by_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    last_login_at = db.Column(db.DateTime, nullable=True)
    last_active_at = db.Column(db.DateTime, nullable=True)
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
    routines = db.relationship('Routine', backref='owner', lazy='dynamic')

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


# ---------------------------------------------------------------------------
# Scheduler models – reusable weekly/monthly routines & meal schedules
# ---------------------------------------------------------------------------
class Routine(db.Model):
    __tablename__ = 'routines'
    __table_args__ = (
        db.Index('ix_routines_user_active', 'user_id', 'is_active'),
        db.Index('ix_routines_user_type', 'user_id', 'entry_type'),
    )

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, nullable=True)
    category = db.Column(db.String(60), nullable=False, default='Personal', server_default='Personal')
    # 'routine' or 'meal'
    entry_type = db.Column(db.String(20), nullable=False, default='routine', server_default='routine')
    # Used when entry_type == 'meal': Breakfast, Lunch, Evening Snacks, Dinner, Custom Meal
    meal_type = db.Column(db.String(40), nullable=True)
    # 'weekly' or 'monthly'
    recurrence_type = db.Column(db.String(20), nullable=False, default='weekly', server_default='weekly')
    # JSON config describing weekdays / monthly day / nth weekday / interval / specific week override
    recurrence_config = db.Column(db.Text, nullable=False, default='{}', server_default='{}')
    # 24h local time strings "HH:MM"
    start_time = db.Column(db.String(5), nullable=True)
    end_time = db.Column(db.String(5), nullable=True)
    start_date = db.Column(db.Date, nullable=False)
    end_date = db.Column(db.Date, nullable=True)
    reminder_enabled = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false())
    reminder_minutes = db.Column(db.Integer, nullable=False, default=15, server_default='15')
    is_active = db.Column(db.Boolean, nullable=False, default=True, server_default=db.true())
    created_at = db.Column(db.DateTime, default=utcnow_naive, nullable=False)
    updated_at = db.Column(db.DateTime, default=utcnow_naive, onupdate=utcnow_naive, nullable=False)

    occurrences = db.relationship(
        'RoutineOccurrence',
        backref='routine',
        lazy='dynamic',
        cascade='all, delete-orphan',
        passive_deletes=True,
    )

    def __repr__(self):
        return f'<Routine {self.title} ({self.recurrence_type})>'


class RoutineOccurrence(db.Model):
    __tablename__ = 'routine_occurrences'
    __table_args__ = (
        db.UniqueConstraint('routine_id', 'scheduled_date', name='uq_routine_occurrence_date'),
        db.Index('ix_routine_occ_user_date', 'user_id', 'scheduled_date'),
        db.Index('ix_routine_occ_routine_date', 'routine_id', 'scheduled_date'),
    )

    id = db.Column(db.Integer, primary_key=True)
    routine_id = db.Column(
        db.Integer,
        db.ForeignKey('routines.id', ondelete='CASCADE'),
        nullable=False,
    )
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    scheduled_date = db.Column(db.Date, nullable=False)
    start_time = db.Column(db.String(5), nullable=True)
    end_time = db.Column(db.String(5), nullable=True)
    title_override = db.Column(db.String(200), nullable=True)
    notes = db.Column(db.Text, nullable=True)
    # Pending, Completed, Skipped
    status = db.Column(db.String(20), nullable=False, default='Pending', server_default='Pending')
    completed_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=utcnow_naive, nullable=False)

    def __repr__(self):
        return f'<RoutineOccurrence routine={self.routine_id} date={self.scheduled_date} ({self.status})>'


# ---------------------------------------------------------------------------
# CollabSpace models – unified community & team collaboration inside Planova
# ---------------------------------------------------------------------------
class CollabSpace(db.Model):
    __tablename__ = 'collab_spaces'
    __table_args__ = (
        db.Index('ix_collab_spaces_category', 'category'),
        db.Index('ix_collab_spaces_owner', 'owner_id'),
    )

    id = db.Column(db.Integer, primary_key=True)
    slug = db.Column(db.String(100), unique=True, nullable=False)
    name = db.Column(db.String(140), nullable=False)
    description = db.Column(db.Text, nullable=True)
    category = db.Column(db.String(60), nullable=False, default='General Community', server_default='General Community')
    tags = db.Column(db.String(255), nullable=True)
    guidelines = db.Column(db.Text, nullable=True)
    icon_color = db.Column(db.String(20), nullable=False, default='#7b2cbf', server_default='#7b2cbf')
    owner_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    is_archived = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false())
    allow_member_tasks = db.Column(db.Boolean, nullable=False, default=True, server_default=db.true())
    allow_member_polls = db.Column(db.Boolean, nullable=False, default=True, server_default=db.true())
    created_at = db.Column(db.DateTime, default=utcnow_naive, nullable=False)
    updated_at = db.Column(db.DateTime, default=utcnow_naive, onupdate=utcnow_naive, nullable=False)


class CollabSpaceMembership(db.Model):
    __tablename__ = 'collab_space_memberships'
    __table_args__ = (
        db.UniqueConstraint('space_id', 'user_id', name='uq_collab_membership_space_user'),
        db.Index('ix_collab_membership_user', 'user_id'),
    )

    id = db.Column(db.Integer, primary_key=True)
    space_id = db.Column(db.Integer, db.ForeignKey('collab_spaces.id', ondelete='CASCADE'), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    # owner, admin, moderator, member
    role = db.Column(db.String(20), nullable=False, default='member', server_default='member')
    joined_at = db.Column(db.DateTime, default=utcnow_naive, nullable=False)

    user = db.relationship('User', lazy='joined')


class CollabSpaceJoinRequest(db.Model):
    __tablename__ = 'collab_space_join_requests'
    __table_args__ = (
        db.Index('ix_collab_join_req_space_status', 'space_id', 'status'),
        db.Index('ix_collab_join_req_user_status', 'user_id', 'status'),
    )

    id = db.Column(db.Integer, primary_key=True)
    space_id = db.Column(db.Integer, db.ForeignKey('collab_spaces.id', ondelete='CASCADE'), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    message = db.Column(db.String(300), nullable=True)
    # Pending, Approved, Rejected, Cancelled
    status = db.Column(db.String(20), nullable=False, default='Pending', server_default='Pending')
    reviewed_by_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    created_at = db.Column(db.DateTime, default=utcnow_naive, nullable=False)
    responded_at = db.Column(db.DateTime, nullable=True)

    user = db.relationship('User', foreign_keys=[user_id], lazy='joined')


class CollabSpacePost(db.Model):
    __tablename__ = 'collab_space_posts'
    __table_args__ = (
        db.Index('ix_collab_posts_space_created', 'space_id', 'created_at'),
        db.Index('ix_collab_posts_space_category', 'space_id', 'category'),
    )

    id = db.Column(db.Integer, primary_key=True)
    space_id = db.Column(db.Integer, db.ForeignKey('collab_spaces.id', ondelete='CASCADE'), nullable=False)
    author_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    # Assignment, Exam, Announcement, Event, Resource, Discussion
    category = db.Column(db.String(40), nullable=False, default='Announcement', server_default='Announcement')
    title = db.Column(db.String(200), nullable=False)
    content = db.Column(db.Text, nullable=True)
    metadata_json = db.Column(db.Text, nullable=False, default='{}', server_default='{}')
    is_pinned = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false())
    is_hidden = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false())
    edited_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=utcnow_naive, nullable=False)
    updated_at = db.Column(db.DateTime, default=utcnow_naive, onupdate=utcnow_naive, nullable=False)

    author = db.relationship('User', lazy='joined')


class PostAcknowledgement(db.Model):
    __tablename__ = 'collab_post_acknowledgements'
    __table_args__ = (
        db.UniqueConstraint('post_id', 'user_id', name='uq_collab_ack_post_user'),
    )

    id = db.Column(db.Integer, primary_key=True)
    post_id = db.Column(db.Integer, db.ForeignKey('collab_space_posts.id', ondelete='CASCADE'), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow_naive, nullable=False)

    user = db.relationship('User', lazy='joined')


class PostComment(db.Model):
    __tablename__ = 'collab_post_comments'
    __table_args__ = (
        db.Index('ix_collab_comments_post', 'post_id', 'created_at'),
    )

    id = db.Column(db.Integer, primary_key=True)
    post_id = db.Column(db.Integer, db.ForeignKey('collab_space_posts.id', ondelete='CASCADE'), nullable=False)
    parent_comment_id = db.Column(db.Integer, db.ForeignKey('collab_post_comments.id', ondelete='CASCADE'), nullable=True)
    author_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    content = db.Column(db.Text, nullable=False)
    is_deleted = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false())
    edited_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=utcnow_naive, nullable=False)

    author = db.relationship('User', lazy='joined')


class CollabSpaceFile(db.Model):
    __tablename__ = 'collab_space_files'
    __table_args__ = (
        db.Index('ix_collab_files_space', 'space_id', 'created_at'),
    )

    id = db.Column(db.Integer, primary_key=True)
    space_id = db.Column(db.Integer, db.ForeignKey('collab_spaces.id', ondelete='CASCADE'), nullable=False)
    post_id = db.Column(db.Integer, db.ForeignKey('collab_space_posts.id', ondelete='SET NULL'), nullable=True)
    uploaded_by_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    original_filename = db.Column(db.String(255), nullable=False)
    stored_filename = db.Column(db.String(120), unique=True, nullable=False)
    mime_type = db.Column(db.String(120), nullable=False)
    size_bytes = db.Column(db.Integer, nullable=False)
    file_data = db.deferred(db.Column(db.LargeBinary, nullable=True))
    is_hidden = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false())
    created_at = db.Column(db.DateTime, default=utcnow_naive, nullable=False)

    uploader = db.relationship('User', lazy='joined')


class CollabSpacePoll(db.Model):
    __tablename__ = 'collab_space_polls'
    __table_args__ = (
        db.Index('ix_collab_polls_space', 'space_id', 'created_at'),
    )

    id = db.Column(db.Integer, primary_key=True)
    space_id = db.Column(db.Integer, db.ForeignKey('collab_spaces.id', ondelete='CASCADE'), nullable=False)
    created_by_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    question = db.Column(db.String(300), nullable=False)
    expires_at = db.Column(db.DateTime, nullable=True)
    is_closed = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false())
    created_at = db.Column(db.DateTime, default=utcnow_naive, nullable=False)

    creator = db.relationship('User', lazy='joined')


class PollOption(db.Model):
    __tablename__ = 'collab_poll_options'

    id = db.Column(db.Integer, primary_key=True)
    poll_id = db.Column(db.Integer, db.ForeignKey('collab_space_polls.id', ondelete='CASCADE'), nullable=False, index=True)
    text = db.Column(db.String(200), nullable=False)
    position = db.Column(db.Integer, nullable=False, default=0)


class PollVote(db.Model):
    __tablename__ = 'collab_poll_votes'
    __table_args__ = (
        db.UniqueConstraint('poll_id', 'user_id', name='uq_collab_poll_vote_user'),
    )

    id = db.Column(db.Integer, primary_key=True)
    poll_id = db.Column(db.Integer, db.ForeignKey('collab_space_polls.id', ondelete='CASCADE'), nullable=False)
    option_id = db.Column(db.Integer, db.ForeignKey('collab_poll_options.id', ondelete='CASCADE'), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow_naive, nullable=False)


class CollabProject(db.Model):
    __tablename__ = 'collab_projects'
    __table_args__ = (
        db.Index('ix_collab_projects_space', 'space_id', 'status'),
    )

    id = db.Column(db.Integer, primary_key=True)
    space_id = db.Column(db.Integer, db.ForeignKey('collab_spaces.id', ondelete='CASCADE'), nullable=False)
    lead_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    created_by_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    name = db.Column(db.String(160), nullable=False)
    description = db.Column(db.Text, nullable=True)
    # Planning, Active, On Hold, Completed, Archived
    status = db.Column(db.String(20), nullable=False, default='Active', server_default='Active')
    priority = db.Column(db.String(20), nullable=False, default='Medium', server_default='Medium')
    start_date = db.Column(db.Date, nullable=True)
    due_date = db.Column(db.Date, nullable=True)
    member_ids_json = db.Column(db.Text, nullable=False, default='[]', server_default='[]')
    created_at = db.Column(db.DateTime, default=utcnow_naive, nullable=False)
    updated_at = db.Column(db.DateTime, default=utcnow_naive, onupdate=utcnow_naive, nullable=False)

    lead = db.relationship('User', foreign_keys=[lead_id], lazy='joined')


class SharedTask(db.Model):
    __tablename__ = 'collab_shared_tasks'
    __table_args__ = (
        db.Index('ix_collab_tasks_space_status', 'space_id', 'status'),
        db.Index('ix_collab_tasks_assignee', 'assignee_id'),
        db.Index('ix_collab_tasks_project', 'project_id'),
    )

    id = db.Column(db.Integer, primary_key=True)
    space_id = db.Column(db.Integer, db.ForeignKey('collab_spaces.id', ondelete='CASCADE'), nullable=False)
    project_id = db.Column(db.Integer, db.ForeignKey('collab_projects.id', ondelete='SET NULL'), nullable=True)
    created_by_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    assignee_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, nullable=True)
    priority = db.Column(db.String(20), nullable=False, default='Medium', server_default='Medium')
    # To Do, In Progress, Completed, Cancelled
    status = db.Column(db.String(20), nullable=False, default='To Do', server_default='To Do')
    start_date = db.Column(db.Date, nullable=True)
    due_date = db.Column(db.Date, nullable=True)
    completed_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=utcnow_naive, nullable=False)
    updated_at = db.Column(db.DateTime, default=utcnow_naive, onupdate=utcnow_naive, nullable=False)

    assignee = db.relationship('User', foreign_keys=[assignee_id], lazy='joined')
    creator = db.relationship('User', foreign_keys=[created_by_id], lazy='joined')


class CollabPersonalTaskLink(db.Model):
    __tablename__ = 'collab_personal_task_links'
    __table_args__ = (
        db.UniqueConstraint('shared_task_id', 'user_id', name='uq_collab_task_link_user'),
    )

    id = db.Column(db.Integer, primary_key=True)
    shared_task_id = db.Column(db.Integer, db.ForeignKey('collab_shared_tasks.id', ondelete='CASCADE'), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    personal_task_id = db.Column(db.Integer, db.ForeignKey('tasks.id', ondelete='CASCADE'), nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow_naive, nullable=False)


class CollabSpaceReport(db.Model):
    __tablename__ = 'collab_space_reports'
    __table_args__ = (
        db.Index('ix_collab_reports_space_status', 'space_id', 'status'),
    )

    id = db.Column(db.Integer, primary_key=True)
    space_id = db.Column(db.Integer, db.ForeignKey('collab_spaces.id', ondelete='CASCADE'), nullable=False)
    reporter_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    # post, comment, file
    target_type = db.Column(db.String(20), nullable=False)
    target_id = db.Column(db.Integer, nullable=False)
    reason = db.Column(db.String(400), nullable=False)
    # Open, Dismissed, Actioned
    status = db.Column(db.String(20), nullable=False, default='Open', server_default='Open')
    resolved_by_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    resolution_note = db.Column(db.String(300), nullable=True)
    created_at = db.Column(db.DateTime, default=utcnow_naive, nullable=False)
    resolved_at = db.Column(db.DateTime, nullable=True)

    reporter = db.relationship('User', foreign_keys=[reporter_id], lazy='joined')


class CollabSpaceActivity(db.Model):
    __tablename__ = 'collab_space_activities'
    __table_args__ = (
        db.Index('ix_collab_activity_space_created', 'space_id', 'created_at'),
    )

    id = db.Column(db.Integer, primary_key=True)
    space_id = db.Column(db.Integer, db.ForeignKey('collab_spaces.id', ondelete='CASCADE'), nullable=False)
    actor_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    action = db.Column(db.String(60), nullable=False)
    summary = db.Column(db.String(300), nullable=False)
    target_type = db.Column(db.String(30), nullable=True)
    target_id = db.Column(db.Integer, nullable=True)
    created_at = db.Column(db.DateTime, default=utcnow_naive, nullable=False)

    actor = db.relationship('User', lazy='joined')


# ---------------------------------------------------------------------------
# Admin Panel models – immutable audit logs & privacy-safe analytics events
# ---------------------------------------------------------------------------
class AdminAuditLog(db.Model):
    __tablename__ = 'admin_audit_logs'
    __table_args__ = (
        db.Index('ix_admin_audit_created', 'created_at'),
        db.Index('ix_admin_audit_action', 'action'),
        db.Index('ix_admin_audit_actor', 'actor_id'),
    )

    id = db.Column(db.Integer, primary_key=True)
    actor_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    action = db.Column(db.String(80), nullable=False)
    target_type = db.Column(db.String(40), nullable=True)
    target_id = db.Column(db.Integer, nullable=True)
    reason = db.Column(db.String(400), nullable=True)
    metadata_json = db.Column(db.Text, nullable=False, default='{}', server_default='{}')
    created_at = db.Column(db.DateTime, default=utcnow_naive, nullable=False)

    actor = db.relationship('User', foreign_keys=[actor_id], lazy='joined')


class AnalyticsEvent(db.Model):
    __tablename__ = 'analytics_events'
    __table_args__ = (
        db.Index('ix_analytics_event_type_created', 'event_type', 'created_at'),
        db.Index('ix_analytics_event_user_created', 'user_id', 'created_at'),
    )

    id = db.Column(db.Integer, primary_key=True)
    event_type = db.Column(db.String(60), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='SET NULL'), nullable=True)
    entity_type = db.Column(db.String(40), nullable=True)
    entity_id = db.Column(db.Integer, nullable=True)
    created_at = db.Column(db.DateTime, default=utcnow_naive, nullable=False)


class NotificationBroadcast(db.Model):
    __tablename__ = 'notification_broadcasts'
    __table_args__ = (
        db.Index('ix_notif_broadcast_status_sched', 'status', 'scheduled_at'),
    )

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(140), nullable=False)
    message = db.Column(db.Text, nullable=False)
    # Announcement, Maintenance, Feature Update, Important Alert, General Information
    notification_type = db.Column(db.String(40), nullable=False, default='Announcement', server_default='Announcement')
    # Normal, High, Urgent
    priority = db.Column(db.String(20), nullable=False, default='Normal', server_default='Normal')
    # all, active, inactive, admins, selected
    audience_type = db.Column(db.String(40), nullable=False, default='all', server_default='all')
    target_user_ids_json = db.Column(db.Text, nullable=False, default='[]', server_default='[]')
    action_url = db.Column(db.String(255), nullable=True)
    scheduled_at = db.Column(db.DateTime, nullable=True)
    sent_at = db.Column(db.DateTime, nullable=True)
    # Scheduled, Sent, Cancelled, Empty
    status = db.Column(db.String(20), nullable=False, default='Sent', server_default='Sent')
    recipient_count = db.Column(db.Integer, nullable=False, default=0, server_default='0')
    created_by_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    created_at = db.Column(db.DateTime, default=utcnow_naive, nullable=False)

    created_by = db.relationship('User', foreign_keys=[created_by_id], lazy='joined')
