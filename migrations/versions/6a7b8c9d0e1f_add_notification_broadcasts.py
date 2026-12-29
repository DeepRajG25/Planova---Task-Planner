"""Add notification_broadcasts table for Admin Notification Center.

Revision ID: 6a7b8c9d0e1f
Revises: 5f60718293a4
Create Date: 2026-12-29 11:25:00.000000

"""
from alembic import op
import sqlalchemy as sa

revision = '6a7b8c9d0e1f'
down_revision = '5f60718293a4'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'notification_broadcasts',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('title', sa.String(length=140), nullable=False),
        sa.Column('message', sa.Text(), nullable=False),
        sa.Column('notification_type', sa.String(length=40), server_default='Announcement', nullable=False),
        sa.Column('priority', sa.String(length=20), server_default='Normal', nullable=False),
        sa.Column('audience_type', sa.String(length=40), server_default='all', nullable=False),
        sa.Column('target_user_ids_json', sa.Text(), server_default='[]', nullable=False),
        sa.Column('action_url', sa.String(length=255), nullable=True),
        sa.Column('scheduled_at', sa.DateTime(), nullable=True),
        sa.Column('sent_at', sa.DateTime(), nullable=True),
        sa.Column('status', sa.String(length=20), server_default='Sent', nullable=False),
        sa.Column('recipient_count', sa.Integer(), server_default='0', nullable=False),
        sa.Column('created_by_id', sa.Integer(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['created_by_id'], ['users.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_notif_broadcast_status_sched', 'notification_broadcasts', ['status', 'scheduled_at'], unique=False)


def downgrade():
    op.drop_table('notification_broadcasts')
