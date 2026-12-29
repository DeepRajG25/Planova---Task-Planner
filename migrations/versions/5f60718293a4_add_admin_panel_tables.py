"""Add admin suspension/activity columns, admin_audit_logs, and analytics_events tables.

Revision ID: 5f60718293a4
Revises: 4e5f60718293
Create Date: 2026-12-29 11:10:00.000000

"""
from alembic import op
import sqlalchemy as sa

revision = '5f60718293a4'
down_revision = '4e5f60718293'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('users') as batch_op:
        batch_op.add_column(sa.Column('is_suspended', sa.Boolean(), server_default=sa.false(), nullable=False))
        batch_op.add_column(sa.Column('suspended_at', sa.DateTime(), nullable=True))
        batch_op.add_column(sa.Column('suspended_reason', sa.String(length=300), nullable=True))
        batch_op.add_column(sa.Column('suspended_by_id', sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column('last_login_at', sa.DateTime(), nullable=True))
        batch_op.add_column(sa.Column('last_active_at', sa.DateTime(), nullable=True))

    op.create_table(
        'admin_audit_logs',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('actor_id', sa.Integer(), nullable=True),
        sa.Column('action', sa.String(length=80), nullable=False),
        sa.Column('target_type', sa.String(length=40), nullable=True),
        sa.Column('target_id', sa.Integer(), nullable=True),
        sa.Column('reason', sa.String(length=400), nullable=True),
        sa.Column('metadata_json', sa.Text(), server_default='{}', nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['actor_id'], ['users.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_admin_audit_created', 'admin_audit_logs', ['created_at'], unique=False)
    op.create_index('ix_admin_audit_action', 'admin_audit_logs', ['action'], unique=False)
    op.create_index('ix_admin_audit_actor', 'admin_audit_logs', ['actor_id'], unique=False)

    op.create_table(
        'analytics_events',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('event_type', sa.String(length=60), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=True),
        sa.Column('entity_type', sa.String(length=40), nullable=True),
        sa.Column('entity_id', sa.Integer(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_analytics_event_type_created', 'analytics_events', ['event_type', 'created_at'], unique=False)
    op.create_index('ix_analytics_event_user_created', 'analytics_events', ['user_id', 'created_at'], unique=False)


def downgrade():
    op.drop_table('analytics_events')
    op.drop_table('admin_audit_logs')
    with op.batch_alter_table('users') as batch_op:
        batch_op.drop_column('last_active_at')
        batch_op.drop_column('last_login_at')
        batch_op.drop_column('suspended_by_id')
        batch_op.drop_column('suspended_reason')
        batch_op.drop_column('suspended_at')
        batch_op.drop_column('is_suspended')
