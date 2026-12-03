"""Add the change log.

Adds ``change_action`` and ``change_record``. An action is one thing a user does. A record is the
change of one annotation or caption in that action, with the full entity before and after.

Revision ID: 6c1e4a9b2d70
Revises: 2bf3ded763b0
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlmodel.sql.sqltypes import AutoString

revision: str = "6c1e4a9b2d70"
down_revision: str | Sequence[str] | None = "2bf3ded763b0"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add the change_action and change_record tables."""
    op.create_table(
        "change_action",
        sa.Column("action_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("dataset_id", sa.Uuid(), nullable=True),
        sa.Column("collection_id", sa.Uuid(), nullable=True),
        sa.Column("actor_user_id", sa.Uuid(), nullable=True),
        sa.Column("actor_email", AutoString(), nullable=True),
        sa.Column("actor_role", AutoString(), nullable=True),
        sa.Column("source", AutoString(), nullable=False),
        sa.Column("action_type", AutoString(), nullable=False),
        sa.Column("group_id", sa.Uuid(), nullable=True),
        sa.Column("summary", sa.JSON(), nullable=True),
        sa.Column("reverts_action_id", sa.Uuid(), nullable=True),
        sa.PrimaryKeyConstraint("action_id"),
    )
    op.create_index(
        op.f("ix_change_action_dataset_id"), "change_action", ["dataset_id"], unique=False
    )
    op.create_table(
        "change_record",
        sa.Column("record_id", sa.Uuid(), nullable=False),
        sa.Column("action_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("owner_sample_id", sa.Uuid(), nullable=False),
        sa.Column("entity_type", AutoString(), nullable=False),
        sa.Column("entity_id", sa.Uuid(), nullable=False),
        sa.Column("op", AutoString(), nullable=False),
        sa.Column("frame_index", sa.Integer(), nullable=True),
        sa.Column("before", sa.JSON(), nullable=True),
        sa.Column("after", sa.JSON(), nullable=True),
        sa.PrimaryKeyConstraint("record_id"),
    )
    op.create_index(
        op.f("ix_change_record_action_id"), "change_record", ["action_id"], unique=False
    )
    op.create_index(
        op.f("ix_change_record_entity_id"), "change_record", ["entity_id"], unique=False
    )
    op.create_index(
        "ix_change_record_owner_sample_id_created_at",
        "change_record",
        ["owner_sample_id", "created_at"],
        unique=False,
    )


def downgrade() -> None:
    """Remove the change_action and change_record tables."""
    op.drop_index("ix_change_record_owner_sample_id_created_at", table_name="change_record")
    op.drop_index(op.f("ix_change_record_entity_id"), table_name="change_record")
    op.drop_index(op.f("ix_change_record_action_id"), table_name="change_record")
    op.drop_table("change_record")
    op.drop_index(op.f("ix_change_action_dataset_id"), table_name="change_action")
    op.drop_table("change_action")
