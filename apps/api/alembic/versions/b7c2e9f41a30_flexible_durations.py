"""flexible durations (hour-level plans)

Revision ID: b7c2e9f41a30
Revises: 961c5a111bf4
Create Date: 2026-12-09 20:10:00.000000
"""
from alembic import op
import sqlalchemy as sa


revision = 'b7c2e9f41a30'
down_revision = '961c5a111bf4'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Keep the server default: SQLite cannot ALTER COLUMN ... DROP DEFAULT,
    # and a default of 0 is correct for every pre-existing package.
    op.add_column(
        'packages',
        sa.Column('duration_hours', sa.Integer(), nullable=False, server_default='0'),
    )


def downgrade() -> None:
    op.drop_column('packages', 'duration_hours')
