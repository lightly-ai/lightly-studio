"""Add nanosecond temporal spans.

Adds nanosecond start and end columns to ``temporal_span`` and makes the seconds columns
nullable. An MCAP sequence span uses nanoseconds, a video span uses seconds.

Revision ID: e5a8c3d7f1b4
Revises: c7d1e5a9b302
"""

import sqlalchemy as sa
from alembic import op

revision = "e5a8c3d7f1b4"
down_revision = "c7d1e5a9b302"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Add the nanosecond columns and relax the seconds columns."""
    op.add_column("temporal_span", sa.Column("start_time_ns", sa.BigInteger(), nullable=True))
    op.add_column("temporal_span", sa.Column("end_time_ns", sa.BigInteger(), nullable=True))
    op.alter_column("temporal_span", "start_time_s", existing_type=sa.Float(), nullable=True)
    op.alter_column("temporal_span", "end_time_s", existing_type=sa.Float(), nullable=True)


def downgrade() -> None:
    """Remove nanosecond spans and restore the not-null seconds columns."""
    op.execute("DELETE FROM temporal_span WHERE start_time_s IS NULL OR end_time_s IS NULL")
    op.alter_column("temporal_span", "end_time_s", existing_type=sa.Float(), nullable=False)
    op.alter_column("temporal_span", "start_time_s", existing_type=sa.Float(), nullable=False)
    op.drop_column("temporal_span", "end_time_ns")
    op.drop_column("temporal_span", "start_time_ns")
