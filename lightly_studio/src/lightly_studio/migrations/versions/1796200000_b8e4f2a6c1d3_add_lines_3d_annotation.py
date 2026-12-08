"""add lines_3d_annotation.

Revision ID: b8e4f2a6c1d3
Revises: c7d1e5a9b302
Create Date: 2026-12-08 12:00:00.000000

"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from alembic_postgresql_enum import TableReference

# revision identifiers, used by Alembic.
revision: str = "b8e4f2a6c1d3"
down_revision: str | Sequence[str] | None = "c7d1e5a9b302"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_ANNOTATION_TYPES = [
    "CLASSIFICATION",
    "SEGMENTATION_MASK",
    "OBJECT_DETECTION",
    "CUBOID_3D",
    "POLYGON",
]
_ANNOTATION_TYPE_COLUMN = TableReference(
    table_schema="public",
    table_name="annotation_base",
    column_name="annotation_type",
)


def upgrade() -> None:
    """Upgrade schema."""
    op.sync_enum_values(  # type: ignore[attr-defined]
        enum_schema="public",
        enum_name="annotationtype",
        new_values=[*_ANNOTATION_TYPES, "LINES_3D"],
        affected_columns=[_ANNOTATION_TYPE_COLUMN],
        enum_values_to_rename=[],
    )
    op.create_table(
        "lines_3d_annotation",
        sa.Column("sample_id", sa.Uuid(), nullable=False),
        sa.Column("frame_id", sa.String(), nullable=False),
        sa.Column("segments", sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(["sample_id"], ["annotation_base.sample_id"]),
        sa.PrimaryKeyConstraint("sample_id"),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.execute("DELETE FROM lines_3d_annotation")
    op.execute("DELETE FROM annotation_base WHERE annotation_type = 'LINES_3D'")
    op.drop_table("lines_3d_annotation")
    op.sync_enum_values(  # type: ignore[attr-defined]
        enum_schema="public",
        enum_name="annotationtype",
        new_values=_ANNOTATION_TYPES,
        affected_columns=[_ANNOTATION_TYPE_COLUMN],
        enum_values_to_rename=[],
    )
