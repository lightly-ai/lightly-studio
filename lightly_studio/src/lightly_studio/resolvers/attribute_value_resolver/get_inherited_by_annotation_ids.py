"""Get the attribute values that annotations inherit from earlier frames of their track."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Iterator, Sequence
from typing import Any, NamedTuple
from uuid import UUID

from sqlalchemy import and_, func, select
from sqlalchemy.orm import aliased
from sqlmodel import Session, col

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


class _FrameColumns(NamedTuple):
    """The columns that give the position of a frame.

    Attributes:
        table: The alias of the table with the frames.
        sample_id: The ID of the frame.
        parent_id: The ID of the video or sequence of the frame.
        position: The position of the frame in the video or sequence.
    """

    table: Any
    sample_id: Any
    parent_id: Any
    position: Any


class _TrackKey(NamedTuple):
    """An object track in one video or sequence."""

    object_track_id: UUID
    parent_id: UUID


class _AnnotationPosition(NamedTuple):
    """The position of the frame of an annotation."""

    position: int
    annotation_id: UUID


class _StoredValue(NamedTuple):
    """A stored value and the position of its frame."""

    position: int
    attribute_id: UUID
    attribute_option_id: UUID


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
    # One lookup for each table. A single query needs outer joins, which are slow on PostgreSQL.
    video_values = _get_nearest_values(
        session=session, annotation_ids=annotation_ids, get_frame_columns=_get_video_frame_columns
    )
    sequence_values = _get_nearest_values(
        session=session,
        annotation_ids=annotation_ids,
        get_frame_columns=_get_sequence_frame_columns,
    )
    if not video_values:
        return sequence_values
    # The sequence values are last, so they replace the video values with the same key.
    values_by_key = {
        (value.annotation_id, value.attribute_id): value
        for value in [*video_values, *sequence_values]
    }
    return list(values_by_key.values())


def _get_video_frame_columns() -> _FrameColumns:
    frame = aliased(VideoFrameTable)
    return _FrameColumns(
        table=frame,
        sample_id=col(frame.sample_id),
        parent_id=col(frame.parent_sample_id),
        position=col(frame.frame_number),
    )


def _get_sequence_frame_columns() -> _FrameColumns:
    link = aliased(SampleSequenceLinkTable)
    return _FrameColumns(
        table=link,
        sample_id=col(link.sample_id),
        parent_id=col(link.sequence_sample_id),
        position=col(link.seq_number),
    )


def _get_nearest_values(
    session: Session,
    annotation_ids: Sequence[UUID],
    get_frame_columns: Callable[[], _FrameColumns],
) -> list[InheritedAttributeValue]:
    """Get the values with the highest earlier position on the tracks of the annotations."""
    annotations_by_track = _get_annotation_positions(
        session=session, annotation_ids=annotation_ids, frame=get_frame_columns()
    )
    if not annotations_by_track:
        return []
    has_one_position_per_track = all(
        annotations[0].position == annotations[-1].position
        for annotations in annotations_by_track.values()
    )
    if has_one_position_per_track:
        return _rank_earlier_values(
            session=session,
            annotation_ids=annotation_ids,
            frame=get_frame_columns(),
            earlier_frame=get_frame_columns(),
        )
    # The ranking query pairs each annotation with all earlier values of its track. For many frames
    # of a long track this is too slow, so load each value once and carry it forward.
    values_by_track = _get_stored_values(
        session=session,
        object_track_ids=list({track.object_track_id for track in annotations_by_track}),
        frame=get_frame_columns(),
    )
    return [
        inherited_value
        for track, annotations in annotations_by_track.items()
        for inherited_value in _carry_forward(
            annotations=annotations, stored_values=values_by_track.get(track, [])
        )
    ]


def _get_annotation_positions(
    session: Session, annotation_ids: Sequence[UUID], frame: _FrameColumns
) -> dict[_TrackKey, list[_AnnotationPosition]]:
    """Get the positions of the annotations on each track, in ascending order."""
    rows = session.execute(
        select(
            col(AnnotationBaseTable.object_track_id),
            frame.parent_id,
            frame.position,
            col(AnnotationBaseTable.sample_id),
        )
        .join(frame.table, frame.sample_id == col(AnnotationBaseTable.parent_sample_id))
        .where(
            db_array.in_array(column=col(AnnotationBaseTable.sample_id), values=annotation_ids),
            col(AnnotationBaseTable.object_track_id).is_not(None),
        )
        .order_by(frame.position)
    ).all()
    annotations_by_track: defaultdict[_TrackKey, list[_AnnotationPosition]] = defaultdict(list)
    for object_track_id, parent_id, position, annotation_id in rows:
        track = _TrackKey(object_track_id=object_track_id, parent_id=parent_id)
        annotations_by_track[track].append(
            _AnnotationPosition(position=position, annotation_id=annotation_id)
        )
    return annotations_by_track


def _rank_earlier_values(
    session: Session,
    annotation_ids: Sequence[UUID],
    frame: _FrameColumns,
    earlier_frame: _FrameColumns,
) -> list[InheritedAttributeValue]:
    """Get the nearest earlier values with a query that ranks all earlier values."""
    earlier_annotation = aliased(AnnotationBaseTable)
    # The annotation ID makes the result stable if a frame has a track more than once.
    nearest_rank = func.row_number().over(
        partition_by=(col(AnnotationBaseTable.sample_id), col(AttributeValueTable.attribute_id)),
        order_by=(earlier_frame.position.desc(), col(earlier_annotation.sample_id)),
    )
    ranked_values = (
        select(
            col(AnnotationBaseTable.sample_id).label("annotation_id"),
            col(AttributeValueTable.attribute_id).label("attribute_id"),
            col(AttributeValueTable.attribute_option_id).label("attribute_option_id"),
            nearest_rank.label("nearest_rank"),
        )
        .join(frame.table, frame.sample_id == col(AnnotationBaseTable.parent_sample_id))
        .join(
            earlier_annotation,
            col(earlier_annotation.object_track_id) == col(AnnotationBaseTable.object_track_id),
        )
        .join(
            earlier_frame.table,
            and_(
                earlier_frame.sample_id == col(earlier_annotation.parent_sample_id),
                earlier_frame.parent_id == frame.parent_id,
                earlier_frame.position < frame.position,
            ),
        )
        .join(
            AttributeValueTable,
            col(AttributeValueTable.sample_id) == col(earlier_annotation.sample_id),
        )
        .where(db_array.in_array(column=col(AnnotationBaseTable.sample_id), values=annotation_ids))
        .subquery()
    )
    rows = session.execute(
        select(
            ranked_values.c.annotation_id,
            ranked_values.c.attribute_id,
            ranked_values.c.attribute_option_id,
        ).where(ranked_values.c.nearest_rank == 1)
    ).all()
    return [InheritedAttributeValue(*row) for row in rows]


def _get_stored_values(
    session: Session, object_track_ids: Sequence[UUID], frame: _FrameColumns
) -> dict[_TrackKey, list[_StoredValue]]:
    """Get the values that are stored on each track, in ascending order of the position.

    If a frame has a track more than once, the value of the lowest annotation ID is last.
    """
    rows = session.execute(
        select(
            col(AnnotationBaseTable.object_track_id),
            frame.parent_id,
            frame.position,
            col(AttributeValueTable.attribute_id),
            col(AttributeValueTable.attribute_option_id),
        )
        .join(frame.table, frame.sample_id == col(AnnotationBaseTable.parent_sample_id))
        .join(
            AttributeValueTable,
            col(AttributeValueTable.sample_id) == col(AnnotationBaseTable.sample_id),
        )
        .where(
            db_array.in_array(
                column=col(AnnotationBaseTable.object_track_id), values=object_track_ids
            )
        )
        .order_by(frame.position, col(AnnotationBaseTable.sample_id).desc())
    ).all()
    values_by_track: defaultdict[_TrackKey, list[_StoredValue]] = defaultdict(list)
    for object_track_id, parent_id, position, attribute_id, attribute_option_id in rows:
        track = _TrackKey(object_track_id=object_track_id, parent_id=parent_id)
        values_by_track[track].append(
            _StoredValue(
                position=position,
                attribute_id=attribute_id,
                attribute_option_id=attribute_option_id,
            )
        )
    return values_by_track


def _carry_forward(
    annotations: Sequence[_AnnotationPosition], stored_values: Sequence[_StoredValue]
) -> Iterator[InheritedAttributeValue]:
    """Give each annotation the last values that are stored before its position.

    Both inputs are from one track and in ascending order of the position.
    """
    option_id_by_attribute_id: dict[UUID, UUID] = {}
    next_value_index = 0
    for annotation in annotations:
        while (
            next_value_index < len(stored_values)
            and stored_values[next_value_index].position < annotation.position
        ):
            stored_value = stored_values[next_value_index]
            option_id_by_attribute_id[stored_value.attribute_id] = stored_value.attribute_option_id
            next_value_index += 1
        for attribute_id, attribute_option_id in option_id_by_attribute_id.items():
            yield InheritedAttributeValue(
                annotation_id=annotation.annotation_id,
                attribute_id=attribute_id,
                attribute_option_id=attribute_option_id,
            )
