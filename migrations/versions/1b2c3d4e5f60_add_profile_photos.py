"""Store uploaded profile pictures in the database.

Revision ID: 1b2c3d4e5f60
Revises: ce742e08e028
"""
from alembic import op
import sqlalchemy as sa

revision = '1b2c3d4e5f60'
down_revision = 'ce742e08e028'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('profile_photos',
                    sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='CASCADE'), primary_key=True),
                    sa.Column('data', sa.LargeBinary(), nullable=False))


def downgrade():
    op.execute("UPDATE users SET avatar = 'avatar-01' WHERE avatar = 'custom'")
    op.drop_table('profile_photos')
