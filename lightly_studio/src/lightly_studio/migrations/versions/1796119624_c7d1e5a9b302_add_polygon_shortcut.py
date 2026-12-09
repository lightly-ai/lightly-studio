"""Add polygon tool shortcut.

Revision ID: c7d1e5a9b302
Revises: 4a26bbcf161f
"""

import sqlalchemy as sa
from alembic import op

revision = "c7d1e5a9b302"
down_revision = "4a26bbcf161f"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Add the shortcut with a default for existing settings."""
    op.add_column(
        "setting", sa.Column("key_toolbar_polygon", sa.String(), nullable=False, server_default="p")
    )


def downgrade() -> None:
    """Remove the shortcut."""
    op.drop_column("setting", "key_toolbar_polygon")
