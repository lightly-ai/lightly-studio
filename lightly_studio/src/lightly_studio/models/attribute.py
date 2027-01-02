"""This module defines the attributes that annotations of a dataset can have."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from uuid import UUID, uuid4

from pydantic import BaseModel
from sqlalchemy import ForeignKeyConstraint, UniqueConstraint
from sqlmodel import Field, SQLModel

MAX_ATTRIBUTES_PER_REQUEST = 1000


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
    # The code that adds or renames attributes must check that the name is unique. Only PostgreSQL
    # also has the constraint, for an exact match: DuckDB cannot update a column with an index
    # while a foreign key references the row, so a rename would fail.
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
    __table_args__ = (
        # Only PostgreSQL has this constraint, see `AttributeTable`.
        UniqueConstraint("attribute_id", "name").ddl_if(dialect="postgresql"),
        # The foreign key of `AttributeValueTable` needs a unique constraint on its target.
        UniqueConstraint("attribute_id", "attribute_option_id"),
    )

    attribute_option_id: UUID = Field(default_factory=uuid4, primary_key=True)
    attribute_id: UUID = Field(foreign_key="attribute.attribute_id", index=True)
    name: str
    position: int


class AttributeValueTable(SQLModel, table=True):
    """The option that is set for an attribute on an annotation.

    A row exists only where a value was set. Later frames of the same object track inherit the
    value and have no row, so a filter or an export must not read only this table. The database
    checks that the option belongs to the attribute. It does not check that the sample and the
    attribute are in the same dataset, so the code that writes values must check that.

    Attributes:
        sample_id: The sample of the annotation.
        attribute_id: The attribute of the value.
        attribute_option_id: The chosen option of the attribute.
        created_at: The time when the row was created, in UTC. A change of the option keeps it.
    """

    __tablename__ = "attribute_value"
    __table_args__ = (
        ForeignKeyConstraint(
            ["attribute_id", "attribute_option_id"],
            ["attribute_option.attribute_id", "attribute_option.attribute_option_id"],
        ),
    )

    # References the sample and not the annotation, because an annotation update deletes and
    # reinserts the annotation row. The values must survive that.
    sample_id: UUID = Field(foreign_key="sample.sample_id", primary_key=True)
    attribute_id: UUID = Field(foreign_key="attribute.attribute_id", primary_key=True, index=True)
    attribute_option_id: UUID = Field(index=True)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class AttributeDefinition(BaseModel):
    """An attribute that a dataset must have, defined by names without IDs.

    Attributes:
        name: The name of the attribute.
        option_names: The names of the options, in display order.
    """

    name: str
    option_names: list[str]


class AttributeAddRequest(BaseModel):
    """Request body to add attributes to a dataset.

    Attributes:
        definitions: The attributes that the dataset must have.
    """

    definitions: list[AttributeDefinition] = Field(max_length=MAX_ATTRIBUTES_PER_REQUEST)


class AddedAttributes(BaseModel):
    """What a call that adds attributes changed in a dataset.

    Attributes:
        created: The definitions of the attributes that were created.
        updated_count: The number of existing attributes that got new options.
    """

    created: list[AttributeDefinition]
    updated_count: int


class AttributeValueCreate(BaseModel):
    """The option to set for an attribute on an annotation.

    Attributes:
        attribute_id: The attribute of the value.
        attribute_option_id: The chosen option of the attribute.
    """

    attribute_id: UUID
    attribute_option_id: UUID


class AttributeOptionView(BaseModel):
    """An option of an attribute in API responses.

    Attributes:
        attribute_option_id: The ID of the option.
        name: The name of the option.
    """

    attribute_option_id: UUID
    name: str


class AttributeView(BaseModel):
    """An attribute in API responses.

    Attributes:
        attribute_id: The ID of the attribute.
        name: The name of the attribute.
    """

    attribute_id: UUID
    name: str


class AttributeWithOptions(AttributeView):
    """An attribute with its options.

    Attributes:
        options: The options of the attribute, in display order.
    """

    options: list[AttributeOptionView]


class AttributeListResponse(BaseModel):
    """Response body with the attributes of a dataset.

    Attributes:
        attributes: The attributes with their options, in the order of their creation.
    """

    attributes: list[AttributeWithOptions]


class AttributeValueSource(str, Enum):
    """Where the value of an attribute on an annotation comes from."""

    SET = "set"
    """The value is stored on the annotation."""
    INHERITED = "inherited"
    """The value is stored on an earlier frame of the same object track."""


class AttributeValueView(BaseModel):
    """The effective value of an attribute on an annotation in API responses.

    Attributes:
        attribute: The attribute of the value.
        option: The chosen option of the attribute.
        source: Where the value comes from.
    """

    attribute: AttributeView
    option: AttributeOptionView
    source: AttributeValueSource
