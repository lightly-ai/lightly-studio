"""This module defines the attributes that annotations of a dataset can have."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from uuid import UUID, uuid4

from pydantic import BaseModel
from sqlalchemy import UniqueConstraint
from sqlmodel import Field, SQLModel


class AttributeTable(SQLModel, table=True):
    """An attribute that the annotations of a dataset can have.

    Every attribute is a single choice from its options.

    Attributes:
        attribute_id: The primary key of the row.
        dataset_id: The dataset of the attribute.
        name: The name of the attribute. It is unique in a dataset.
        created_at: The time when the attribute was created, in UTC.
    """

    __tablename__ = "attribute"
    # Only PostgreSQL has the constraint: DuckDB cannot update an indexed column of a row that a
    # foreign key references.
    __table_args__ = (UniqueConstraint("dataset_id", "name").ddl_if(dialect="postgresql"),)

    attribute_id: UUID = Field(default_factory=uuid4, primary_key=True)
    dataset_id: UUID = Field(foreign_key="dataset.dataset_id", index=True)
    name: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class AttributeOptionTable(SQLModel, table=True):
    """An option that a user can choose for an attribute.

    Attributes:
        attribute_option_id: The primary key of the row.
        attribute_id: The attribute of the option.
        name: The name of the option. It is unique in an attribute.
        position: The zero-based position of the option in the display order.
    """

    __tablename__ = "attribute_option"
    # Only PostgreSQL has the constraint, see `AttributeTable`.
    __table_args__ = (UniqueConstraint("attribute_id", "name").ddl_if(dialect="postgresql"),)

    attribute_option_id: UUID = Field(default_factory=uuid4, primary_key=True)
    attribute_id: UUID = Field(foreign_key="attribute.attribute_id", index=True)
    name: str
    position: int


class AttributeValueTable(SQLModel, table=True):
    """The option that is set for an attribute on an annotation.

    A row exists only where a value was set. The database does not check that the option belongs
    to the attribute.

    Attributes:
        sample_id: The sample of the annotation.
        attribute_id: The attribute of the value.
        attribute_option_id: The chosen option of the attribute.
        created_at: The time when the value was set, in UTC.
    """

    __tablename__ = "attribute_value"

    sample_id: UUID = Field(foreign_key="sample.sample_id", primary_key=True)
    attribute_id: UUID = Field(foreign_key="attribute.attribute_id", primary_key=True, index=True)
    attribute_option_id: UUID = Field(
        foreign_key="attribute_option.attribute_option_id", index=True
    )
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class AttributeValueCreate(BaseModel):
    """The option to set for an attribute on an annotation.

    Attributes:
        attribute_id: The attribute of the value.
        attribute_option_id: The chosen option of the attribute.
    """

    attribute_id: UUID
    attribute_option_id: UUID


class AttributeOptionView(BaseModel):
    """An option of an attribute in API responses."""

    attribute_option_id: UUID
    name: str


class AttributeView(BaseModel):
    """An attribute in API responses."""

    attribute_id: UUID
    name: str


class AttributeWithOptions(AttributeView):
    """An attribute with its options in display order."""

    options: list[AttributeOptionView]


class AttributeValueSource(str, Enum):
    """Where the value of an attribute on an annotation comes from."""

    SET = "set"
    """The value is stored on the annotation."""
    INHERITED = "inherited"
    """The value is stored on an earlier frame of the same object track."""


class AttributeValueView(BaseModel):
    """The effective value of an attribute on an annotation in API responses."""

    attribute: AttributeView
    option: AttributeOptionView
    source: AttributeValueSource
