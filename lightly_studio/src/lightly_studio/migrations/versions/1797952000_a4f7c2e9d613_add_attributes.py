"""Add attributes, their options and their values.

Revision ID: a4f7c2e9d613
Revises: e5a8c3d7f1b4
"""

import sqlalchemy as sa
from alembic import op
from sqlmodel.sql.sqltypes import AutoString

revision = "a4f7c2e9d613"
down_revision = "e5a8c3d7f1b4"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Create the attribute, attribute_option and attribute_value tables."""
    op.create_table(
        "attribute",
        sa.Column("attribute_id", sa.Uuid(), nullable=False),
        sa.Column("dataset_id", sa.Uuid(), nullable=False),
        sa.Column("name", AutoString(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["dataset_id"], ["dataset.dataset_id"]),
        sa.PrimaryKeyConstraint("attribute_id"),
        sa.UniqueConstraint("dataset_id", "name"),
    )
    op.create_index(op.f("ix_attribute_dataset_id"), "attribute", ["dataset_id"], unique=False)

    op.create_table(
        "attribute_option",
        sa.Column("attribute_option_id", sa.Uuid(), nullable=False),
        sa.Column("attribute_id", sa.Uuid(), nullable=False),
        sa.Column("name", AutoString(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["attribute_id"], ["attribute.attribute_id"]),
        sa.PrimaryKeyConstraint("attribute_option_id"),
        sa.UniqueConstraint("attribute_id", "name"),
        sa.UniqueConstraint("attribute_id", "attribute_option_id"),
    )
    op.create_index(
        op.f("ix_attribute_option_attribute_id"),
        "attribute_option",
        ["attribute_id"],
        unique=False,
    )

    op.create_table(
        "attribute_value",
        sa.Column("sample_id", sa.Uuid(), nullable=False),
        sa.Column("attribute_id", sa.Uuid(), nullable=False),
        sa.Column("attribute_option_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["attribute_id"], ["attribute.attribute_id"]),
        sa.ForeignKeyConstraint(
            ["attribute_id", "attribute_option_id"],
            ["attribute_option.attribute_id", "attribute_option.attribute_option_id"],
        ),
        sa.ForeignKeyConstraint(["sample_id"], ["sample.sample_id"]),
        sa.PrimaryKeyConstraint("sample_id", "attribute_id"),
    )
    op.create_index(
        op.f("ix_attribute_value_attribute_id"), "attribute_value", ["attribute_id"], unique=False
    )
    op.create_index(
        op.f("ix_attribute_value_attribute_option_id"),
        "attribute_value",
        ["attribute_option_id"],
        unique=False,
    )


def downgrade() -> None:
    """Drop the attribute tables."""
    op.drop_index(op.f("ix_attribute_value_attribute_option_id"), table_name="attribute_value")
    op.drop_index(op.f("ix_attribute_value_attribute_id"), table_name="attribute_value")
    op.drop_table("attribute_value")
    op.drop_index(op.f("ix_attribute_option_attribute_id"), table_name="attribute_option")
    op.drop_table("attribute_option")
    op.drop_index(op.f("ix_attribute_dataset_id"), table_name="attribute")
    op.drop_table("attribute")
