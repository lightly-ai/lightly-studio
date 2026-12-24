"""Object track model."""

from __future__ import annotations

from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict
from pydantic import Field as PydanticField
from sqlalchemy.orm import Mapped, relationship
from sqlmodel import Field, Relationship, SQLModel

MAX_OBJECT_TRACKS_PER_REQUEST = 1000
# The free numbers come from one query, so a client cannot split a larger count.
MAX_FREE_OBJECT_TRACK_NUMBERS = 100_000


class ObjectTrackTable(SQLModel, table=True):
    """Database table model for object tracks.

    Each row represents one tracked object. The track groups all
    per-frame annotations (stored in AnnotationBaseTable) that belong to the
    same physical object.
    """

    __tablename__ = "object_track"

    object_track_id: UUID = Field(default_factory=uuid4, primary_key=True)

    # Numeric identifier for the object track.
    object_track_number: int

    # The dataset the object track belongs to.
    dataset_id: UUID = Field(foreign_key="dataset.dataset_id", index=True)

    # Vendor track id from the source annotations, unique per sequence not per dataset.
    source_track_id: int | None = None

    # Parent track for nested boxes, e.g. a truck cabin or bed.
    parent_object_track_id: UUID | None = Field(
        default=None, foreign_key="object_track.object_track_id", index=True
    )

    parent_object_track: Mapped[ObjectTrackTable | None] = Relationship(
        sa_relationship=relationship(
            "ObjectTrackTable",
            primaryjoin=(
                "ObjectTrackTable.parent_object_track_id == ObjectTrackTable.object_track_id"
            ),
            foreign_keys="[ObjectTrackTable.parent_object_track_id]",
            remote_side="[ObjectTrackTable.object_track_id]",
            lazy="select",
            uselist=False,
        )
    )


class ObjectTrackView(BaseModel):
    """API response model for an object track."""

    model_config = ConfigDict(from_attributes=True)

    object_track_id: UUID
    object_track_number: int
    dataset_id: UUID
    source_track_id: int | None = None
    parent_object_track_id: UUID | None = None


class ObjectTrackCreate(SQLModel):
    """Input model for creating an object track."""

    model_config = {"extra": "forbid"}

    object_track_number: int
    dataset_id: UUID
    source_track_id: int | None = None
    parent_object_track_id: UUID | None = None


class ObjectTrackWithCountView(BaseModel):
    """Response model for a list of object tracks with count."""

    model_config = ConfigDict(populate_by_name=True)

    tracks: list[ObjectTrackView]
    total_count: int


class ObjectTrackUpdate(BaseModel):
    """Input model for updating an object track's parent relationship."""

    parent_object_track_id: UUID | None = None


class TrackWithClassNameView(BaseModel):
    """Track response enriched with the annotation class name."""

    object_track_id: UUID
    object_track_number: int
    annotation_class_name: str | None = None
    parent_object_track_id: UUID | None = None


class ObjectTrackCreateRequest(BaseModel):
    """Request body to add object tracks."""

    model_config = ConfigDict(extra="forbid")

    tracks: list[ObjectTrackCreate] = PydanticField(max_length=MAX_OBJECT_TRACKS_PER_REQUEST)


class ObjectTrackCreateResponse(BaseModel):
    """Response body with the IDs of the new object tracks, in the order of the request."""

    object_track_ids: list[UUID]


class ObjectTrackDeleteEmptyRequest(BaseModel):
    """Request body to delete the object tracks that have no annotations and no child tracks."""

    model_config = ConfigDict(extra="forbid")

    object_track_ids: list[UUID] = PydanticField(max_length=MAX_OBJECT_TRACKS_PER_REQUEST)


class ObjectTrackDeleteEmptyResponse(BaseModel):
    """Response body with the number of deleted object tracks."""

    deleted_count: int


class FreeObjectTrackNumbersResponse(BaseModel):
    """Response body with the lowest object track numbers that a dataset does not use."""

    object_track_numbers: list[int]
    """The lowest positive numbers that the dataset does not use, in ascending order."""
