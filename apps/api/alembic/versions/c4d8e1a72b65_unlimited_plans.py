"""unlimited plans

Revision ID: c4d8e1a72b65
Revises: b7c2e9f41a30
Create Date: 2026-12-09

Adds an unlimited-data flag to packages and subscriptions. Unlimited means no
GB cap is applied by the product; it does not claim a live node or a speed.
"""

from alembic import op
import sqlalchemy as sa


revision = 'c4d8e1a72b65'
down_revision = 'b7c2e9f41a30'
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table('packages') as batch:
        batch.add_column(sa.Column('unlimited', sa.Boolean(), nullable=False, server_default=sa.false()))
    with op.batch_alter_table('subscriptions') as batch:
        batch.add_column(sa.Column('unlimited', sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade() -> None:
    with op.batch_alter_table('subscriptions') as batch:
        batch.drop_column('unlimited')
    with op.batch_alter_table('packages') as batch:
        batch.drop_column('unlimited')
