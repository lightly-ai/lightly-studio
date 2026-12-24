"""MCAP specialisation of a sequence: links to the recording holding the bag path.

A sequence with this 1:1 row references a ``recording`` (whose ``uri`` is the bag path). A
sequence without it stays valid (classic / non-MCAP sequences). Identity is the parent
sequence's ``sample_id``.
"""

from __future__ import annotations

from uuid import UUID

import pydantic
from pydantic import BaseModel, ConfigDict
from sqlmodel import Field, SQLModel

from lightly_studio.models.mcap_group_component_definition import (
    McapGroupComponentDefinitionView,
)
from lightly_studio.models.recording import RecordingDetails, RecordingTable
from lightly_studio.models.request_model import RequestModel


class McapGroupSequenceTable(SQLModel, table=True):
    """1:1 link from a sequence to its MCAP recording."""

    __tablename__ = "mcap_group_sequence"
    sample_id: UUID = Field(foreign_key="sequence.sample_id", primary_key=True)
    recording_id: UUID = Field(foreign_key="recording.recording_id", index=True)
    """FK to the recording holding the bag path. Required. Not unique."""


class McapGroupSequenceInfoView(BaseModel):
    """The bag and component schema of one MCAP sequence.

    The "open this bag" payload: `recording` for a range-request open of the file, and
    `components`, sorted by slot index, for the numeric `channel_id` of each slot.
    Carries no per-tick data (no locators, calibration, transforms, or links) — see
    the group resolver for those.
    """

    sample_id: UUID
    recording: RecordingDetails
    components: list[McapGroupComponentDefinitionView]
    reference_frame_ids: list[str]

    @classmethod
    def from_parts(
        cls,
        sample_id: UUID,
        recording: RecordingTable,
        components: list[McapGroupComponentDefinitionView],
    ) -> McapGroupSequenceInfoView:
        """Builds the view from the sequence's recording row and its sorted slots."""
        return cls(
            sample_id=sample_id,
            recording=RecordingDetails.from_recording_table(recording),
            components=components,
            reference_frame_ids=list(recording.reference_frame_ids),
        )


class McapSequenceFrame(BaseModel):
    """Locator for the first camera frame of an MCAP sequence thumbnail.

    The timestamp is stored as a string to preserve nanosecond precision.

    Attributes:
        dataset_id: The recording's dataset ID.
        recording_id: The MCAP recording ID.
        channel_id: The camera channel ID.
        keyframe_log_time_ns: The keyframe timestamp in nanoseconds.
    """

    dataset_id: UUID
    recording_id: UUID
    channel_id: int
    keyframe_log_time_ns: str


class McapSequenceKeyframe(BaseModel):
    """Locator of one independently decodable camera keyframe of an MCAP sequence.

    Attributes:
        channel_id: The camera channel ID.
        log_time_ns: The log time of the keyframe message, in nanoseconds.
    """

    channel_id: int
    log_time_ns: int


class McapSequenceView(BaseModel):
    """View model for a single MCAP sequence in a list response."""

    sample_id: UUID
    recording_id: UUID
    file_name: str
    sample_count: int
    sequence_frame: McapSequenceFrame | None = None
    similarity_score: float | None = None


class McapSequenceRecordingView(BaseModel):
    """One MCAP sequence and the recording that it was indexed from.

    Attributes:
        sample_id: The ID of the sequence sample.
        recording_id: The ID of the recording.
        uri: The full path or URI of the recording file.
    """

    model_config = ConfigDict(from_attributes=True)

    sample_id: UUID
    recording_id: UUID
    uri: str


class McapSequenceCreateRequest(RequestModel):
    """Request body to add an MCAP sequence for a recording."""

    recording_id: UUID
    """The ID of the recording the groups of the sequence are indexed from."""


class McapSequenceCreateResponse(BaseModel):
    """Response with the ID of the added MCAP sequence."""

    sample_id: UUID
    """The ID of the sequence sample."""


class McapSequenceViewsWithCount(BaseModel):
    """Result of listing MCAP sequences for a collection."""

    model_config = ConfigDict(populate_by_name=True)

    samples: list[McapSequenceView] = pydantic.Field(default=..., alias="data")
    total_count: int
    next_cursor: int | None = pydantic.Field(default=None, alias="nextCursor")
