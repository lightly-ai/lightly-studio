"""Delete an annotation by its ID."""

from __future__ import annotations

from uuid import UUID

from sqlmodel import Session

from lightly_studio.resolvers import annotation_resolver, caption_resolver
from lightly_studio.write_recorder import recorder
from lightly_studio.write_recorder.action_type import ActionType
from lightly_studio.write_recorder.entity_type import EntityType


def delete_annotation(session: Session, annotation_id: UUID) -> None:
    """Delete an annotation by its ID.

    The delete also deletes the captions of the annotation. It is one write block, and the
    function commits it.

    Args:
        session: Database session for executing the operation.
        annotation_id: ID of the annotation to delete.

    Raises:
        ValueError: If the annotation with the given ID is not found.
    """
    with recorder.record_writes(
        session=session, action_type=ActionType.ANNOTATION_DELETE
    ) as writes:
        writes.will_delete(entity_type=EntityType.ANNOTATION, entity_ids=[annotation_id])
        writes.will_delete(
            entity_type=EntityType.CAPTION,
            entity_ids=lambda: caption_resolver.get_ids_by_parent_sample_ids(
                session=session, parent_sample_ids=[annotation_id]
            ),
        )
        annotation_resolver.delete_annotation(session=session, annotation_id=annotation_id)
