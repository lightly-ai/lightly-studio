"""3D line annotation models.

A line annotation is a set of 3D segments in a named coordinate frame, e.g. the bones of a
skeleton. It is parented to a tick group, not to a single sensor.
"""

import math
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

import pydantic
from sqlalchemy import JSON, Column
from sqlalchemy.orm import Mapped
from sqlmodel import Field, Relationship, SQLModel

if TYPE_CHECKING:
    from lightly_studio.models.annotation.annotation_base import (
        AnnotationBaseTable,
    )
else:
    AnnotationBaseTable = object

Point3D = tuple[float, float, float]
Segment3D = tuple[Point3D, Point3D]
# The JSON column returns lists, so the storage type uses lists too.
StoredSegments = list[list[list[float]]]


class Lines3DCreate(SQLModel):
    """The segments of a line annotation, used when creating an annotation."""

    frame_id: str
    segments: list[Segment3D]

    @pydantic.model_validator(mode="after")
    def _validate(self) -> "Lines3DCreate":  # noqa: N804
        if not self.segments:
            raise ValueError("A line annotation needs at least one segment.")
        coordinates = (value for segment in self.segments for point in segment for value in point)
        if not all(math.isfinite(value) for value in coordinates):
            raise ValueError("All line coordinates must be finite.")
        return self


class Lines3DAnnotationTable(SQLModel, table=True):
    """Database table model for 3D line annotations."""

    __tablename__ = "lines_3d_annotation"

    sample_id: UUID = Field(
        default_factory=uuid4,
        primary_key=True,
        foreign_key="annotation_base.sample_id",
    )

    frame_id: str
    segments: StoredSegments = Field(sa_column=Column(JSON, nullable=False))

    annotation_base: Mapped["AnnotationBaseTable"] = Relationship(back_populates="lines_3d_details")


class Lines3DAnnotationView(SQLModel):
    """API response model for 3D line annotations."""

    frame_id: str
    segments: list[Segment3D]
