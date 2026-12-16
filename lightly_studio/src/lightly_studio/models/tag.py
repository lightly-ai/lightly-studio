"""This module contains the Tag model and related enumerations."""

from datetime import datetime, timezone
from uuid import UUID, uuid4

from sqlalchemy import UniqueConstraint
from sqlalchemy.orm import Mapped
from sqlmodel import Field, Relationship, SQLModel

from lightly_studio.models.sample import SampleTable, SampleTagLinkTable

MAX_SAMPLE_IDS_PER_REQUEST = 1000


class TagBase(SQLModel):
    """Base class for the Tag model."""

    name: str


class TagCreate(TagBase):
    """Create a tag with an optional initial selection.

    Attributes:
        sample_ids: IDs of samples in the tag's collection. An empty list creates an empty tag.
    """

    sample_ids: list[UUID] = Field(default_factory=list)

    collection_id: UUID


class TagCreateBody(TagBase):
    """Create a tag with an optional initial selection.

    Attributes:
        sample_ids: IDs of samples in the tag's collection. An empty list creates an empty tag.
    """

    sample_ids: list[UUID] = Field(default_factory=list)


class TagCreateWithSamplesBody(TagBase):
    """Create a tag with its initial selection.

    Attributes:
        sample_ids: A nonempty list of IDs from the tag's collection.
    """

    sample_ids: list[UUID] = Field(min_length=1)


class TagRenameBody(SQLModel):
    """Request body for renaming a tag."""

    name: str


class TagSamplesBody(SQLModel):
    """Request body to add a tag to samples or to remove it from samples."""

    tag_name: str
    sample_ids: list[UUID] = Field(max_length=MAX_SAMPLE_IDS_PER_REQUEST)


class DirectoryTagsAddRequest(SQLModel):
    """Request body to tag images with the names of their folders.

    Attributes:
        path: The absolute root path that the images were added from.
        sample_ids: The IDs of the images, at most `MAX_SAMPLE_IDS_PER_REQUEST`.
        tag_depth: The number of folder levels below `path` to tag the images by.
    """

    path: str
    sample_ids: list[UUID] = Field(max_length=MAX_SAMPLE_IDS_PER_REQUEST)
    tag_depth: int


class TagNamesBatchGetRequest(SQLModel):
    """Request body to get the tag names of samples.

    Attributes:
        sample_ids: The IDs of the samples, at most `MAX_SAMPLE_IDS_PER_REQUEST`.
    """

    sample_ids: list[UUID] = Field(max_length=MAX_SAMPLE_IDS_PER_REQUEST)


class TagNamesBatchGetResponse(SQLModel):
    """Response body with the tag names of samples.

    Attributes:
        tag_names: The sorted tag names of each sample. A sample without tags is not in it.
    """

    tag_names: dict[UUID, list[str]]


class TagSplitRequest(SQLModel):
    """Request body to split samples into new tags.

    Attributes:
        sample_ids: The IDs of the samples to split. The split needs all samples, so the number
            of sample IDs has no limit.
        tag_sizes: The names of the new tags and their positive relative sizes, in order. A
            relative size is a weight, not a number of samples.
        seed: The seed of the random split. The same seed gives the same split.
    """

    sample_ids: list[UUID]
    tag_sizes: dict[str, int]
    seed: int | None = None


class TagSplitResponse(SQLModel):
    """Response body of a split of samples into new tags.

    Attributes:
        tag_counts: The number of samples in each new tag, in the order of the request.
    """

    tag_counts: dict[str, int]


class TagView(TagBase):
    """Tag model when retrieving."""

    tag_id: UUID
    created_at: datetime
    updated_at: datetime


class TagTable(TagBase, table=True):
    """This class defines the Tag model."""

    __tablename__ = "tag"
    # A tag name identifies a tag within a collection.
    __table_args__ = (UniqueConstraint("collection_id", "name", name="unique_name_constraint"),)
    tag_id: UUID = Field(default_factory=uuid4, primary_key=True)
    collection_id: UUID
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc), index=True)
    updated_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
    )

    """The sample ids associated with the tag."""
    samples: Mapped[list["SampleTable"]] = Relationship(
        back_populates="tags",
        link_model=SampleTagLinkTable,
    )
