"""add_show_annotation_card_setting.

Revision ID: b5d2f8e41c37
Revises: 9e3a6c1f4b20
Create Date: 2026-12-18 09:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b5d2f8e41c37"
down_revision: str | Sequence[str] | None = "9e3a6c1f4b20"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "setting",
        sa.Column(
            "show_annotation_card",
            sa.Boolean(),
            server_default=sa.true(),
            nullable=False,
        ),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("setting", "show_annotation_card")
