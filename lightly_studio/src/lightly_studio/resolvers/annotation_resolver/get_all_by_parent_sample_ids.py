"""Get all annotations for the provided parent sample IDs."""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

from sqlalchemy.orm import joinedload, selectinload
from sqlalchemy.orm.interfaces import LoaderOption
from sqlmodel import Session, col, select

from lightly_studio.database import db_array
from lightly_studio.models.annotation.annotation_base import (
    AnnotationBaseTable,
    AnnotationType,
)
from lightly_studio.models.annotation.object_track import ObjectTrackTable
from lightly_studio.models.image import ImageTable
from lightly_studio.models.sample import SampleTable
from lightly_studio.models.video import VideoFrameTable, VideoTable
from lightly_studio.resolvers.annotations import annotation_ordering


def get_all_by_parent_sample_ids(
    session: Session,
    parent_sample_ids: Sequence[UUID],
    annotation_types: Sequence[AnnotationType] | None = None,
    load_view_relationships: bool = False,
) -> Sequence[AnnotationBaseTable]:
    """Get all annotations belonging to the provided parent sample IDs.

    Args:
        session: Database session.
        parent_sample_ids: Parent sample IDs to fetch annotations for.
        annotation_types: Optional annotation types to filter by. ``None`` means
            no filtering. An empty sequence returns no results.
        load_view_relationships: If True, load the relationships that
            ``AnnotationView.from_annotation_table`` reads in bulk, not one query per
            annotation.

    Returns:
        Annotations belonging to the given parent samples.
    """
    if not parent_sample_ids:
        return []
    if annotation_types is not None and not annotation_types:
        return []
    annotations_statement = (
        select(AnnotationBaseTable)
        .outerjoin(
            ImageTable,
            col(ImageTable.sample_id) == col(AnnotationBaseTable.parent_sample_id),
        )
        .outerjoin(
            VideoFrameTable,
            col(VideoFrameTable.sample_id) == col(AnnotationBaseTable.parent_sample_id),
        )
        .outerjoin(VideoTable, col(VideoTable.sample_id) == col(VideoFrameTable.parent_sample_id))
        .where(
            db_array.in_array(
                column=col(AnnotationBaseTable.parent_sample_id), values=parent_sample_ids
            )
        )
        .order_by(
            *annotation_ordering.build_order_by(
                file_path_abs=annotation_ordering.coalesced_file_path_abs_expression(),
                created_at=col(AnnotationBaseTable.created_at),
                annotation_sample_id=col(AnnotationBaseTable.sample_id),
            )
        )
        .options(joinedload(AnnotationBaseTable.sample).load_only(SampleTable.collection_id))  # type: ignore[arg-type]
        .options(
            joinedload(AnnotationBaseTable.object_track).joinedload(
                ObjectTrackTable.parent_object_track
            )
        )
    )
    if annotation_types is not None:
        annotations_statement = annotations_statement.where(
            col(AnnotationBaseTable.annotation_type).in_(annotation_types)
        )
    if load_view_relationships:
        annotations_statement = annotations_statement.options(*_view_relationship_options())
    return session.exec(annotations_statement).all()


def _view_relationship_options() -> list[LoaderOption]:
    """Returns the options that load the relationships of an annotation view in bulk."""
    return [
        joinedload(AnnotationBaseTable.sample).selectinload(SampleTable.tags),
        selectinload(AnnotationBaseTable.annotation_label),
        selectinload(AnnotationBaseTable.object_detection_details),
        selectinload(AnnotationBaseTable.cuboid_3d_details),
        selectinload(AnnotationBaseTable.lines_3d_details),
        selectinload(AnnotationBaseTable.segmentation_details),
        selectinload(AnnotationBaseTable.polygon_details),
    ]
