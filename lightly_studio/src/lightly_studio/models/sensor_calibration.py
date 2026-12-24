"""Per-recording camera intrinsics."""

from uuid import UUID, uuid4

from sqlalchemy import ARRAY, Float, UniqueConstraint
from sqlmodel import Column, Field, SQLModel

from lightly_studio.models.tag import MAX_SAMPLE_IDS_PER_REQUEST

_K_LENGTH = 9


class SensorCalibrationBase(SQLModel):
    """Shared fields for a single camera's calibration on a recording."""

    width: int = Field(gt=0)
    """Image width in pixels."""
    height: int = Field(gt=0)
    """Image height in pixels."""


class SensorCalibrationCreate(SensorCalibrationBase):
    """Input model for inserting a sensor calibration row."""

    model_config = {"extra": "forbid"}

    recording_id: UUID
    collection_id: UUID
    """Must be an MCAP group component definition with ``mcap_data_type=video_frame``."""
    k: list[float] = Field(min_length=_K_LENGTH, max_length=_K_LENGTH)
    """Row-major ``camera_info.k`` (3x3 intrinsics matrix), length 9."""


class SensorCalibrationAddRequest(SQLModel):
    """Request body to add sensor calibrations to MCAP recordings."""

    model_config = {"extra": "forbid"}

    sensor_calibrations: list[SensorCalibrationCreate] = Field(
        max_length=MAX_SAMPLE_IDS_PER_REQUEST
    )
    """The sensor calibrations to add."""


class SensorCalibrationAddResponse(SQLModel):
    """Response body with the IDs of the new sensor calibrations, in the order of the request."""

    sensor_calibration_ids: list[UUID]
    """The IDs of the new sensor calibrations."""


class SensorCalibrationTable(SensorCalibrationBase, table=True):
    """One row per camera calibration slot on a recording."""

    __tablename__ = "sensor_calibration"
    __table_args__ = (
        UniqueConstraint(
            "recording_id",
            "collection_id",
            name="unique_sensor_calibration_slot_per_recording",
        ),
    )

    sensor_calibration_id: UUID = Field(default_factory=uuid4, primary_key=True)
    recording_id: UUID = Field(foreign_key="recording.recording_id", index=True)
    collection_id: UUID = Field(foreign_key="mcap_group_component_definition.collection_id")
    k: list[float] = Field(sa_column=Column(ARRAY(Float), nullable=False))
