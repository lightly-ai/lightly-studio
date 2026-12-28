"""Recording model.

A recording is the physical file (e.g. an ``.mcap``) that a dataset was indexed from. It stores
where the bytes are (``uri``) and what format they are.
"""

from enum import Enum
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict
from sqlalchemy import JSON, Column
from sqlmodel import Field, SQLModel

from lightly_studio.models.request_model import RequestModel


class RecordingFormat(str, Enum):
    """Supported recording file formats."""

    MCAP = "mcap"


class RecordingBase(SQLModel):
    """Shared fields for the Recording model."""

    format: RecordingFormat
    uri: str


class RecordingCreate(RecordingBase):
    """Input model for creating a recording."""

    dataset_id: UUID


class RecordingTable(RecordingBase, table=True):
    """Database table model for recordings."""

    __tablename__ = "recording"

    recording_id: UUID = Field(default_factory=uuid4, primary_key=True)

    # The dataset the recording belongs to.
    dataset_id: UUID = Field(foreign_key="dataset.dataset_id", index=True)
    # Frames the scene can be shown in, in menu order. Empty until indexed.
    reference_frame_ids: list[str] = Field(
        default_factory=list,
        sa_column=Column(JSON, nullable=False),
    )


class RecordingCreateRequest(RecordingBase):
    """Request body to add a recording to a dataset."""

    model_config = {"extra": "forbid"}


class RecordingView(BaseModel):
    """API view of a recording.

    Attributes:
        recording_id: The ID of the recording.
        dataset_id: The ID of the dataset the recording belongs to.
        format: The format of the recording file.
        uri: The full path or URI of the recording file.
        reference_frame_ids: The frames the scene can be shown in, in menu order.
    """

    model_config = ConfigDict(from_attributes=True)

    recording_id: UUID
    dataset_id: UUID
    format: RecordingFormat
    uri: str
    reference_frame_ids: list[str]


class ReferenceFramesSetRequest(RequestModel):
    """Request body to set the reference frames of a recording."""

    reference_frame_ids: list[str]
    """The coordinate frame ids, in menu order. The first is the default."""


class RecordingDetails(BaseModel):
    """API view of an MCAP sequence: where its bytes are, and what format they are in."""

    recording_id: UUID
    dataset_id: UUID
    format: RecordingFormat
    uri: str

    @classmethod
    def from_recording_table(cls, recording: RecordingTable) -> "RecordingDetails":
        """Builds the API view from its `RecordingTable` row."""
        return cls(
            recording_id=recording.recording_id,
            dataset_id=recording.dataset_id,
            format=recording.format,
            uri=recording.uri,
        )
