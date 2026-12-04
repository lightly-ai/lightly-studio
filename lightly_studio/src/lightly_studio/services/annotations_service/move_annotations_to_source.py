"""Move annotations to a different annotation source."""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

from sqlmodel import Session

from lightly_studio.errors import NotFoundError
from lightly_studio.models.annotation.annotation_base import (
    AnnotationBaseTable,
    AnnotationCreate,
    AnnotationType,
)
from lightly_studio.models.collection import CollectionTable, SampleType
from lightly_studio.resolvers import annotation_resolver, collection_resolver
from lightly_studio.services import annotations_service


def move_annotations_to_source(
    session: Session,
    collection_id: UUID,
    annotation_ids: Sequence[UUID],
    target_annotation_collection_id: UUID,
) -> list[UUID]:
    """Move annotations of a collection to a different annotation source of that collection.

    The move creates a copy of each annotation in the target source and then deletes the
    original. The copy has the class, the parent sample and the shape of the original. It has
    no confidence, because a moved annotation is a confirmed annotation and not a prediction.
    It has no object track. The move is not atomic: if the delete fails, the copies stay.

    Args:
        session: Database session for executing the operation.
        collection_id: The ID of the collection of the annotated samples.
        annotation_ids: The annotations to move.
        target_annotation_collection_id: The annotation source to move the annotations to.

    Returns:
        The IDs of the new annotations, in the order of `annotation_ids`.

    Raises:
        NotFoundError: If an annotation does not exist.
        ValueError: If the target is not an annotation source of the collection, or if an
            annotation is not an annotation of the collection, is in the target already, or
            is a 3D cuboid.
    """
    target = _get_target_source(
        session=session,
        collection_id=collection_id,
        target_annotation_collection_id=target_annotation_collection_id,
    )
    annotations = annotation_resolver.get_by_ids(session=session, annotation_ids=annotation_ids)
    if len(annotations) != len(set(annotation_ids)):
        raise NotFoundError("One or more annotations do not exist.")
    for annotation in annotations:
        _check_can_move(
            annotation=annotation,
            collection_id=collection_id,
            target_annotation_collection_id=target_annotation_collection_id,
        )
    # Read the shapes before the delete removes the detail rows.
    annotation_creates = [_to_annotation_create(annotation=a) for a in annotations]
    new_annotation_ids = annotations_service.create_annotations(
        session=session,
        parent_collection_id=collection_id,
        annotations=annotation_creates,
        collection_name=target.name,
        covered_sample_ids=[],
    )
    annotation_resolver.delete_annotations_by_ids(session=session, annotation_ids=annotation_ids)
    return new_annotation_ids


def _get_target_source(
    session: Session, collection_id: UUID, target_annotation_collection_id: UUID
) -> CollectionTable:
    target = collection_resolver.get_by_id(
        session=session, collection_id=target_annotation_collection_id
    )
    if (
        target is None
        or target.sample_type != SampleType.ANNOTATION
        or target.parent_collection_id != collection_id
    ):
        raise ValueError("The target is not an annotation source of this collection.")
    return target


def _check_can_move(
    annotation: AnnotationBaseTable, collection_id: UUID, target_annotation_collection_id: UUID
) -> None:
    if annotation.parent_sample is None or annotation.parent_sample.collection_id != collection_id:
        raise ValueError(f"Annotation {annotation.sample_id} is not in this collection.")
    if annotation.annotation_collection_id == target_annotation_collection_id:
        raise ValueError(
            f"Annotation {annotation.sample_id} is in the target annotation source already."
        )
    # A cuboid belongs to an object track, and a copy cannot be in the same track.
    if annotation.annotation_type == AnnotationType.CUBOID_3D:
        raise ValueError("Moving 3D cuboids to a different annotation source is not supported.")


def _to_annotation_create(annotation: AnnotationBaseTable) -> AnnotationCreate:
    rectangle = annotation.object_detection_details or annotation.segmentation_details
    segmentation = annotation.segmentation_details
    polygon = annotation.polygon_details
    temporal_span = annotation.temporal_span_details
    return AnnotationCreate(
        annotation_label_id=annotation.annotation_label_id,
        annotation_type=annotation.annotation_type,
        parent_sample_id=annotation.parent_sample_id,
        x=None if rectangle is None else rectangle.x,
        y=None if rectangle is None else rectangle.y,
        width=None if rectangle is None else rectangle.width,
        height=None if rectangle is None else rectangle.height,
        segmentation_mask=None if segmentation is None else segmentation.segmentation_mask,
        polygons=(
            None if polygon is None else [[(x, y) for x, y in part] for part in polygon.polygons]
        ),
        start_time_s=None if temporal_span is None else temporal_span.start_time_s,
        end_time_s=None if temporal_span is None else temporal_span.end_time_s,
    )
