"""Get the attribute values that annotations inherit from earlier frames of their track."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any, NamedTuple
from uuid import UUID

from sqlalchemy.orm import aliased
from sqlalchemy.sql.elements import ColumnElement
from sqlmodel import Session, and_, col, func, select

from lightly_studio.database import db_array
from lightly_studio.models.annotation.annotation_base import AnnotationBaseTable
from lightly_studio.models.attribute import AttributeValueTable
from lightly_studio.models.sequence import SampleSequenceLinkTable
from lightly_studio.models.video import VideoFrameTable


class InheritedAttributeValue(NamedTuple):
    """The value that an annotation inherits for an attribute."""

    annotation_id: UUID
    attribute_id: UUID
    attribute_option_id: UUID


class _FramePair(NamedTuple):
    """A frame and the earlier frames of the same video or sequence.

    Attributes:
        frame: The alias of the table with the frames.
        earlier_frame: The alias of the same table for the earlier frames.
        is_earlier: The condition that `earlier_frame` is before `frame` in the same video or
            sequence.
        earlier_position: The column of `earlier_frame` with the position.
    """

    frame: Any
    earlier_frame: Any
    is_earlier: ColumnElement[bool]
    earlier_position: Any


def get_inherited_by_annotation_ids(
    session: Session, annotation_ids: Sequence[UUID]
) -> list[InheritedAttributeValue]:
    """Get the nearest earlier value of each attribute on the object tracks of annotations.

    An earlier value is on an annotation of the same object track, on a lower frame number of
    the same video or a lower sequence number of the same sequence. An annotation without an
    object track or without a frame position inherits nothing. If a video frame is also in a
    sequence, the value from the sequence wins.

    Args:
        session: The database session.
        annotation_ids: The IDs of the annotations.

    Returns:
        At most one value for each annotation and attribute.
    """
    if not annotation_ids:
        return []
    # One query for each table. A single query needs outer joins, which are slow on PostgreSQL.
    video_values = _get_nearest_values(
        session=session, annotation_ids=annotation_ids, frames=_get_video_frames()
    )
    sequence_values = _get_nearest_values(
        session=session, annotation_ids=annotation_ids, frames=_get_sequence_frames()
    )
    # The sequence values are last, so they replace the video values with the same key.
    values_by_key = {
        (value.annotation_id, value.attribute_id): value
        for value in [*video_values, *sequence_values]
    }
    return list(values_by_key.values())


def _get_video_frames() -> _FramePair:
    frame = aliased(VideoFrameTable)
    earlier_frame = aliased(VideoFrameTable)
    return _FramePair(
        frame=frame,
        earlier_frame=earlier_frame,
        is_earlier=and_(
            col(earlier_frame.parent_sample_id) == col(frame.parent_sample_id),
            col(earlier_frame.frame_number) < col(frame.frame_number),
        ),
        earlier_position=col(earlier_frame.frame_number),
    )


def _get_sequence_frames() -> _FramePair:
    link = aliased(SampleSequenceLinkTable)
    earlier_link = aliased(SampleSequenceLinkTable)
    return _FramePair(
        frame=link,
        earlier_frame=earlier_link,
        is_earlier=and_(
            col(earlier_link.sequence_sample_id) == col(link.sequence_sample_id),
            col(earlier_link.seq_number) < col(link.seq_number),
        ),
        earlier_position=col(earlier_link.seq_number),
    )


def _get_nearest_values(
    session: Session, annotation_ids: Sequence[UUID], frames: _FramePair
) -> list[InheritedAttributeValue]:
    """Get the values with the highest earlier position on the tracks of the annotations."""
    earlier_annotation = aliased(AnnotationBaseTable)
    # The annotation ID makes the result stable if a frame has a track more than once.
    nearest_rank = func.row_number().over(
        partition_by=(col(AnnotationBaseTable.sample_id), col(AttributeValueTable.attribute_id)),
        order_by=(frames.earlier_position.desc(), col(earlier_annotation.sample_id)),
    )
    ranked_values = (
        select(
            col(AnnotationBaseTable.sample_id).label("annotation_id"),
            col(AttributeValueTable.attribute_id).label("attribute_id"),
            col(AttributeValueTable.attribute_option_id).label("attribute_option_id"),
            nearest_rank.label("nearest_rank"),
        )
        .join(frames.frame, frames.frame.sample_id == col(AnnotationBaseTable.parent_sample_id))
        .join(
            earlier_annotation,
            col(earlier_annotation.object_track_id) == col(AnnotationBaseTable.object_track_id),
        )
        .join(
            frames.earlier_frame,
            and_(
                frames.earlier_frame.sample_id == col(earlier_annotation.parent_sample_id),
                frames.is_earlier,
            ),
        )
        .join(
            AttributeValueTable,
            col(AttributeValueTable.sample_id) == col(earlier_annotation.sample_id),
        )
        .where(db_array.in_array(column=col(AnnotationBaseTable.sample_id), values=annotation_ids))
        .subquery()
    )
    rows = session.exec(
        select(
            ranked_values.c.annotation_id,
            ranked_values.c.attribute_id,
            ranked_values.c.attribute_option_id,
        ).where(ranked_values.c.nearest_rank == 1)
    ).all()
    return [InheritedAttributeValue(*row) for row in rows]
