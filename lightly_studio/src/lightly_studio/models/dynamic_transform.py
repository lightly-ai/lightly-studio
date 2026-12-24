"""Per-recording ``/tf`` edges.

One row per dynamic transform edge (child -> parent, ROS ``TransformStamped``) at one
capture time. The same parent and child repeat as the pose changes.
"""

from typing import NamedTuple
from uuid import UUID, uuid4

from sqlalchemy import BigInteger, Index
from sqlmodel import Field, SQLModel

from lightly_studio.models.tag import MAX_SAMPLE_IDS_PER_REQUEST


class DynamicTransformEdge(NamedTuple):
    """The edge fields of one dynamic transform row.

    A sequence can have tens of thousands of edges. A tuple is much faster to build
    than a model object, so the resolvers return the rows as this type.
    """

    parent: str
    child: str
    timestamp_ns: int
    qx: float
    qy: float
    qz: float
    qw: float
    tx: float
    ty: float
    tz: float


class DynamicTransformCoverage(SQLModel):
    """The capture times of one dynamic edge (parent, child) in a time range."""

    parent: str
    """Parent frame name."""
    child: str
    """Child frame name."""
    first_timestamp_ns: int
    """The first capture time of the edge in the range."""
    last_timestamp_ns: int
    """The last capture time of the edge in the range."""
    gap_starts_ns: list[int]
    """The capture times that the next capture time follows after a gap, sorted."""
    gap_ends_ns: list[int]
    """The capture times that end the gaps, in the order of ``gap_starts_ns``."""


class DynamicTransformBase(SQLModel):
    """Shared fields for one dynamic transform edge at one capture time."""

    parent: str
    """Parent frame name."""
    child: str
    """Child frame name."""
    timestamp_ns: int
    """Capture time of the edge, from ``header.stamp`` or ``timestamp``."""
    qx: float
    qy: float
    qz: float
    qw: float
    tx: float
    ty: float
    tz: float


class DynamicTransformCreate(DynamicTransformBase):
    """Input model for inserting a dynamic transform row."""

    model_config = {"extra": "forbid"}

    recording_id: UUID


class DynamicTransformAddRequest(SQLModel):
    """Request body to add dynamic transforms to MCAP recordings."""

    model_config = {"extra": "forbid"}

    dynamic_transforms: list[DynamicTransformCreate] = Field(max_length=MAX_SAMPLE_IDS_PER_REQUEST)
    """The dynamic transforms to add."""


class DynamicTransformAddResponse(SQLModel):
    """Response body with the IDs of the new dynamic transforms, in the order of the request."""

    dynamic_transform_ids: list[UUID]
    """The IDs of the new dynamic transforms."""


class DynamicTransformTable(DynamicTransformBase, table=True):
    """One ``/tf`` edge of a recording at one capture time."""

    __tablename__ = "dynamic_transform"
    __table_args__ = (
        Index(
            "ix_dynamic_transform_recording_id_timestamp_ns",
            "recording_id",
            "timestamp_ns",
        ),
    )

    dynamic_transform_id: UUID = Field(default_factory=uuid4, primary_key=True)
    # BigInteger: epoch nanoseconds overflow a 32-bit INTEGER on PostgreSQL.
    timestamp_ns: int = Field(sa_type=BigInteger)
    recording_id: UUID = Field(foreign_key="recording.recording_id")
