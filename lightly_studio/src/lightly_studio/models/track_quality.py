"""API views for the quality of object tracks in an MCAP sequence."""

from enum import Enum
from uuid import UUID

from pydantic import BaseModel


class TrackQualityTickView(BaseModel):
    """Values that compare a cuboid with the previous cuboid of its track."""

    seq_number: int
    annotation_id: UUID
    speed_mps: float | None
    size_change_percent: float
    heading_change_degrees: float


class TrackQualityWarningRule(str, Enum):
    """Rule that raised a track quality warning."""

    SPEED_SPIKE = "speed_spike"
    SIZE_CHANGE = "size_change"
    HEADING_FLIP = "heading_flip"
    HEADING_SPIKE = "heading_spike"
    GAP = "gap"


class TrackQualityWarningView(BaseModel):
    """A track quality warning that covers the ticks from seq_number to end_seq_number."""

    rule: TrackQualityWarningRule
    seq_number: int
    end_seq_number: int
    value: float


class TrackQualityView(BaseModel):
    """Per-tick values and warnings of a track from one annotation source."""

    object_track_id: UUID
    annotation_source_id: UUID
    in_world_frame: bool
    values: list[TrackQualityTickView]
    warnings: list[TrackQualityWarningView]


class TrackQualityListView(BaseModel):
    """Track quality of the tracks in one MCAP sequence."""

    tracks: list[TrackQualityView]
