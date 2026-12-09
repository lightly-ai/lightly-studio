"""Add point cloud spray cuboid shortcut setting.

Revision ID: 9e3a6c1f4b20
Revises: c7d1e5a9b302
"""

import sqlalchemy as sa
from alembic import op

revision = "9e3a6c1f4b20"
down_revision = "c7d1e5a9b302"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Add spray cuboid tool shortcut with default for existing settings."""
    op.add_column(
        "setting",
        sa.Column("key_point_cloud_spray_cuboid", sa.String(), nullable=False, server_default="b"),
    )


def downgrade() -> None:
    """Remove spray cuboid tool shortcut."""
    op.drop_column("setting", "key_point_cloud_spray_cuboid")
