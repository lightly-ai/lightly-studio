"""API views for object track annotations in an MCAP sequence."""

from uuid import UUID

from pydantic import BaseModel

from lightly_studio.models.annotation.cuboid_3d import Cuboid3DCreate


class TrackAnnotationView(BaseModel):
    """A tracked cuboid annotation at one sequence tick."""

    seq_number: int
    annotation_id: UUID
    annotation_source_id: UUID
    frame_id: str
    interpolated: bool


class SequenceTrackView(BaseModel):
    """A track's cuboid annotations from one annotation source."""

    object_track_id: UUID
    object_track_number: int
    annotation_source_id: UUID
    annotation_source_name: str
    annotation_label_name: str
    annotations: list[TrackAnnotationView]


class SequenceTrackListView(BaseModel):
    """Track annotations in one MCAP sequence."""

    tracks: list[SequenceTrackView]


class TrackCuboidSnapshot(BaseModel):
    """Geometry and interpolated flag of one cuboid of a track."""

    annotation_id: UUID
    seq_number: int
    cuboid: Cuboid3DCreate


class TrackDimensionsView(BaseModel):
    """All cuboids of a track before and after its dimensions were applied, sorted by tick."""

    changed_count: int
    before: list[TrackCuboidSnapshot]
    after: list[TrackCuboidSnapshot]
