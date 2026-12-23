"""Update the segmentation mask field."""

from __future__ import annotations

from uuid import UUID

from sqlmodel import Session

from lightly_studio.models.annotation.annotation_base import AnnotationBaseTable
from lightly_studio.resolvers import annotation_resolver, evaluation_run_resolver
from lightly_studio.write_recorder import recorder
from lightly_studio.write_recorder.action_type import ActionType
from lightly_studio.write_recorder.entity_type import EntityType


def update_segmentation_mask(
    session: Session, annotation_id: UUID, segmentation_mask: list[int]
) -> AnnotationBaseTable:
    """This function retrieves an annotation by its ID, updates the segmentation_mask field.

    The update runs as one write block, see `recorder.record_writes`.

    Args:
        session: Database session.
        annotation_id: The annotation ID to update.
        segmentation_mask: The new segmentation mask values as a list of integers.

    Returns:
        The updated AnnotationBaseTable instance.

    """
    with recorder.record_writes(
        session=session, action_type=ActionType.ANNOTATION_UPDATE_GEOMETRY
    ) as writes:
        writes.will_change(entity_type=EntityType.ANNOTATION, entity_ids=[annotation_id])
        result = annotation_resolver.update_segmentation_mask(
            session=session,
            annotation_id=annotation_id,
            segmentation_mask=segmentation_mask,
        )
        evaluation_run_resolver.mark_stale_by_collection_id(
            session=session,
            collection_id=result.annotation_collection_id,
        )
        return result
