"""Create annotations in bulk."""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

from sqlmodel import Session

from lightly_studio.models.annotation.annotation_base import AnnotationCreate
from lightly_studio.models.collection import SampleType
from lightly_studio.resolvers import (
    annotation_collection_coverage_resolver,
    annotation_resolver,
    collection_resolver,
    evaluation_run_resolver,
)
from lightly_studio.write_recorder import recorder
from lightly_studio.write_recorder.action_type import ActionType
from lightly_studio.write_recorder.entity_type import EntityType


def create_annotations(
    session: Session,
    parent_collection_id: UUID,
    annotations: Sequence[AnnotationCreate],
    collection_name: str | None = None,
    covered_sample_ids: Sequence[UUID] = (),
) -> list[UUID]:
    """Create annotations, record covered samples, and mark evaluation runs stale.

    The evaluation runs of the annotation collection become stale if the function creates
    annotations or covers new samples. A covered sample without annotations also changes the
    evaluation result.

    The create runs as one write block, see `recorder.record_writes`.

    This function does not validate attribute values: callers must first call
    `attribute_service.validate_values`.

    Args:
        session: Database session for executing the operation.
        parent_collection_id: The ID of the collection of the annotated samples.
        annotations: The annotations to create.
        collection_name: The name of the annotation collection. None uses the default.
        covered_sample_ids: Parent samples to mark as covered, including samples without
            annotations. By default, the function covers no samples.

    Returns:
        The IDs of the new annotations, in the order of `annotations`.
    """
    with recorder.record_writes(
        session=session, action_type=ActionType.ANNOTATION_CREATE
    ) as writes:
        annotation_ids = _create_annotations(
            session=session,
            parent_collection_id=parent_collection_id,
            annotations=annotations,
            collection_name=collection_name,
            covered_sample_ids=covered_sample_ids,
        )
        writes.did_create(entity_type=EntityType.ANNOTATION, entity_ids=annotation_ids)
    return annotation_ids


def _create_annotations(
    session: Session,
    parent_collection_id: UUID,
    annotations: Sequence[AnnotationCreate],
    collection_name: str | None,
    covered_sample_ids: Sequence[UUID],
) -> list[UUID]:
    try:
        annotation_collection_id = collection_resolver.get_or_create_child_collection(
            session=session,
            collection_id=parent_collection_id,
            sample_type=SampleType.ANNOTATION,
            name=collection_name,
        )
        new_covered_count = annotation_collection_coverage_resolver.add_many(
            session=session,
            annotation_collection_id=annotation_collection_id,
            parent_sample_ids=covered_sample_ids,
        )
        # create_many commits the coverage rows together with the annotations.
        annotation_ids = annotation_resolver.create_many(
            session=session,
            parent_collection_id=parent_collection_id,
            annotations=list(annotations),
            collection_name=collection_name,
        )
    except BaseException:
        # add_many and create_many flush rows before create_many validates them. A Ctrl+C
        # must not leave them for the next commit on the persistent session.
        session.rollback()
        raise
    if annotation_ids or new_covered_count:
        evaluation_run_resolver.mark_stale_by_collection_id(
            session=session, collection_id=annotation_collection_id
        )
    return annotation_ids
