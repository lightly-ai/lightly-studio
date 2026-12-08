"""Get one object track with its annotation class name."""

from __future__ import annotations

from uuid import UUID

from sqlmodel import Session, col, func, select

from lightly_studio.models.annotation.annotation_base import AnnotationBaseTable
from lightly_studio.models.annotation.object_track import TrackWithClassNameView
from lightly_studio.models.annotation_label import AnnotationLabelTable
from lightly_studio.resolvers import object_track_resolver


def get_with_class_name_by_id(
    session: Session,
    object_track_id: UUID,
) -> TrackWithClassNameView | None:
    """Retrieve one object track, enriched with its class name.

    The class name is the lowest annotation label name of the annotations of the track,
    as in ``get_all_with_class_name_by_dataset_id``.

    Args:
        session: Database session for executing the operation.
        object_track_id: UUID of the track to retrieve.

    Returns:
        The track with its class name, or None if the track does not exist. A track
        without annotations has a ``None`` class name.
    """
    track = object_track_resolver.get_by_id(session=session, object_track_id=object_track_id)
    if track is None:
        return None

    class_name = session.exec(
        select(func.min(col(AnnotationLabelTable.annotation_label_name)))
        .select_from(AnnotationBaseTable)
        .join(
            AnnotationLabelTable,
            col(AnnotationBaseTable.annotation_label_id)
            == col(AnnotationLabelTable.annotation_label_id),
        )
        .where(col(AnnotationBaseTable.object_track_id) == object_track_id)
    ).one()

    return TrackWithClassNameView(
        object_track_id=track.object_track_id,
        object_track_number=track.object_track_number,
        annotation_class_name=class_name,
        parent_object_track_id=track.parent_object_track_id,
    )
