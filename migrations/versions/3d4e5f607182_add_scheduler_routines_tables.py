"""Add routines and routine_occurrences tables for Scheduler module.

Revision ID: 3d4e5f607182
Revises: 2c3d4e5f6071
Create Date: 2026-12-28 20:25:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '3d4e5f607182'
down_revision = '2c3d4e5f6071'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'routines',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('title', sa.String(length=200), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('category', sa.String(length=60), server_default='Personal', nullable=False),
        sa.Column('entry_type', sa.String(length=20), server_default='routine', nullable=False),
        sa.Column('meal_type', sa.String(length=40), nullable=True),
        sa.Column('recurrence_type', sa.String(length=20), server_default='weekly', nullable=False),
        sa.Column('recurrence_config', sa.Text(), server_default='{}', nullable=False),
        sa.Column('start_time', sa.String(length=5), nullable=True),
        sa.Column('end_time', sa.String(length=5), nullable=True),
        sa.Column('start_date', sa.Date(), nullable=False),
        sa.Column('end_date', sa.Date(), nullable=True),
        sa.Column('reminder_enabled', sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column('reminder_minutes', sa.Integer(), server_default='15', nullable=False),
        sa.Column('is_active', sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_routines_user_id', 'routines', ['user_id'], unique=False)
    op.create_index('ix_routines_user_active', 'routines', ['user_id', 'is_active'], unique=False)
    op.create_index('ix_routines_user_type', 'routines', ['user_id', 'entry_type'], unique=False)

    op.create_table(
        'routine_occurrences',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('routine_id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('scheduled_date', sa.Date(), nullable=False),
        sa.Column('start_time', sa.String(length=5), nullable=True),
        sa.Column('end_time', sa.String(length=5), nullable=True),
        sa.Column('title_override', sa.String(length=200), nullable=True),
        sa.Column('notes', sa.Text(), nullable=True),
        sa.Column('status', sa.String(length=20), server_default='Pending', nullable=False),
        sa.Column('completed_at', sa.DateTime(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['routine_id'], ['routines.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('routine_id', 'scheduled_date', name='uq_routine_occurrence_date'),
    )
    op.create_index('ix_routine_occ_user_date', 'routine_occurrences', ['user_id', 'scheduled_date'], unique=False)
    op.create_index('ix_routine_occ_routine_date', 'routine_occurrences', ['routine_id', 'scheduled_date'], unique=False)


def downgrade():
    op.drop_index('ix_routine_occ_routine_date', table_name='routine_occurrences')
    op.drop_index('ix_routine_occ_user_date', table_name='routine_occurrences')
    op.drop_table('routine_occurrences')
    op.drop_index('ix_routines_user_type', table_name='routines')
    op.drop_index('ix_routines_user_active', table_name='routines')
    op.drop_index('ix_routines_user_id', table_name='routines')
    op.drop_table('routines')
