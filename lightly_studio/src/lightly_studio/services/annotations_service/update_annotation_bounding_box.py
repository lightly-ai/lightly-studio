"""Update the bounding box of an annotation."""

from __future__ import annotations

from uuid import UUID

from sqlmodel import Session

from lightly_studio.models.annotation.annotation_base import (
    AnnotationBaseTable,
)
from lightly_studio.resolvers import (
    annotation_resolver,
    evaluation_run_resolver,
)
from lightly_studio.resolvers.annotation_resolver.update_bounding_box import BoundingBoxCoordinates
from lightly_studio.write_recorder import recorder
from lightly_studio.write_recorder.action_type import ActionType
from lightly_studio.write_recorder.entity_type import EntityType


def update_annotation_bounding_box(
    session: Session, annotation_id: UUID, bounding_box: BoundingBoxCoordinates
) -> AnnotationBaseTable:
    """Update the bounding box of an annotation.

    The update runs as one write block, see `recorder.record_writes`.

    Args:
        session: Database session for executing the operation.
        annotation_id: UUID of the annotation to update.
        bounding_box: New bounding box coordinates to assign to the annotation.

    Returns:
        The updated annotation with the new bounding box assigned.

    """
    with recorder.record_writes(
        session=session, action_type=ActionType.ANNOTATION_UPDATE_GEOMETRY
    ) as writes:
        writes.will_change(entity_type=EntityType.ANNOTATION, entity_ids=[annotation_id])
        result = annotation_resolver.update_bounding_box(
            session=session,
            annotation_id=annotation_id,
            coordinates=bounding_box,
        )
        evaluation_run_resolver.mark_stale_by_collection_id(
            session=session,
            collection_id=result.annotation_collection_id,
        )
        return result
