"""Store shared files durably and restrict direct database API access."""
from alembic import op
import sqlalchemy as sa

revision = '7b8c9d0e1f20'
down_revision = '6a7b8c9d0e1f'
branch_labels = None
depends_on = None

# Only Planova tables: never modify Supabase's own auth/storage tables.
TABLES = (
    'alembic_version', 'users', 'profile_photos', 'tasks', 'goals',
    'calendar_events', 'notifications', 'feedback', 'focus_sessions',
    'birthday_reminders', 'notes', 'connection_requests', 'connections',
    'routines', 'routine_occurrences', 'collab_spaces',
    'collab_space_memberships', 'collab_space_join_requests',
    'collab_space_posts', 'collab_post_acknowledgements', 'collab_post_comments',
    'collab_space_files', 'collab_space_polls', 'collab_poll_options',
    'collab_poll_votes', 'collab_projects', 'collab_shared_tasks',
    'collab_personal_task_links', 'collab_space_reports',
    'collab_space_activities', 'admin_audit_logs', 'analytics_events',
    'notification_broadcasts',
)


def upgrade():
    op.add_column('collab_space_files', sa.Column('file_data', sa.LargeBinary(), nullable=True))
    if op.get_context().dialect.name != 'postgresql':
        return
    for table in TABLES:
        # Flask uses the database owner; no browser-side Supabase access is needed.
        op.execute(f'ALTER TABLE "{table}" ENABLE ROW LEVEL SECURITY')
        op.execute(f'REVOKE ALL PRIVILEGES ON TABLE "{table}" FROM PUBLIC')
        for role in ('anon', 'authenticated'):
            # Plain PostgreSQL development databases need not have Supabase roles.
            op.execute(f'''DO $$ BEGIN
                IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{role}') THEN
                    EXECUTE 'REVOKE ALL PRIVILEGES ON TABLE "{table}" FROM {role}';
                END IF;
            END; $$''')


def downgrade():
    # Do not reopen direct public access when reverting the storage schema.
    op.drop_column('collab_space_files', 'file_data')
