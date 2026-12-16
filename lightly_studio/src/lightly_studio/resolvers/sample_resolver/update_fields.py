"""Implementation of the update_fields resolver function."""

from __future__ import annotations

import functools
from collections.abc import Mapping, Sequence
from typing import Any
from uuid import UUID

from pydantic import ConfigDict, TypeAdapter
from sqlalchemy import update
from sqlmodel import Session, col

from lightly_studio.errors import SampleFieldError
from lightly_studio.models.collection import SampleType
from lightly_studio.models.image import ImageTable
from lightly_studio.models.mcap import McapTable
from lightly_studio.models.video import VideoFrameTable, VideoTable

_TABLES_BY_SAMPLE_TYPE: dict[
    SampleType, type[ImageTable] | type[VideoTable] | type[VideoFrameTable] | type[McapTable]
] = {
    SampleType.IMAGE: ImageTable,
    SampleType.VIDEO: VideoTable,
    SampleType.VIDEO_FRAME: VideoFrameTable,
    SampleType.MCAP: McapTable,
}

_SETTABLE_FIELD_NAMES: dict[SampleType, tuple[str, ...]] = {
    SampleType.IMAGE: ("file_name", "file_path_abs", "width", "height", "created_at", "updated_at"),
    SampleType.VIDEO: ("file_name", "file_path_abs", "width", "height", "duration_s", "fps"),
    SampleType.VIDEO_FRAME: (
        "frame_number",
        "frame_timestamp_s",
        "frame_timestamp_pts",
        "rotation_deg",
    ),
    SampleType.MCAP: (
        "channel_id",
        "log_time_ns",
        "capture_timestamp_ns",
        "keyframe_log_time_ns",
        "created_at",
        "updated_at",
    ),
}


def update_fields(
    session: Session,
    sample_type: SampleType,
    sample_fields: Sequence[tuple[UUID, Mapping[str, Any]]],
) -> None:
    """Set fields of samples of one sample type, for example the width of images.

    Args:
        session: The database session.
        sample_type: The type of the samples.
        sample_fields: Pairs of a sample ID and the new field values, for example
            `{"width": 640}`. The keys are the names of fields that the sample type can set.

    Raises:
        ValueError: If samples of the type have no fields to set, a field cannot be set, or a
            value does not have the type of its field.
    """
    table = _TABLES_BY_SAMPLE_TYPE.get(sample_type)
    if table is None:
        raise ValueError(f"Samples of type '{sample_type.value}' have no fields to set.")
    validated_sample_fields = [
        (sample_id, _validated_fields(sample_type=sample_type, fields=fields))
        for sample_id, fields in sample_fields
    ]
    for sample_id, fields in validated_sample_fields:
        session.execute(
            update(table)
            .where(col(table.sample_id) == sample_id)
            .values(**fields)
            # A session sync scans all loaded rows for each sample. The caller sets the rows.
            .execution_options(synchronize_session=False)
        )
    session.commit()


def _validated_fields(sample_type: SampleType, fields: Mapping[str, Any]) -> dict[str, Any]:
    unknown_names = sorted(set(fields) - set(_SETTABLE_FIELD_NAMES[sample_type]))
    if unknown_names:
        raise SampleFieldError(f"Samples of type '{sample_type.value}' cannot set {unknown_names}.")
    return {
        name: _field_adapter(sample_type=sample_type, name=name).validate_python(value)
        for name, value in fields.items()
    }


@functools.cache
def _field_adapter(sample_type: SampleType, name: str) -> TypeAdapter[Any]:
    # A value from JSON, for example a time as a string, gets the type of the table field.
    annotation = _TABLES_BY_SAMPLE_TYPE[sample_type].model_fields[name].annotation
    if annotation is None:
        raise TypeError(f"The field '{name}' has no type.")
    return TypeAdapter(annotation, config=ConfigDict(title=name))
