"""Delete an annotation by its ID."""

from __future__ import annotations

from uuid import UUID

from sqlmodel import Session

from lightly_studio.resolvers import annotation_resolver
from lightly_studio.write_recorder import recorder
from lightly_studio.write_recorder.action_type import ActionType
from lightly_studio.write_recorder.entity_type import EntityType


def delete_annotation(session: Session, annotation_id: UUID) -> None:
    """Delete an annotation by its ID.

    The delete is one recorded action, and the function commits it.

    Args:
        session: Database session for executing the operation.
        annotation_id: ID of the annotation to delete.

    Raises:
        ValueError: If the annotation with the given ID is not found.
    """
    with recorder.record_writes(
        session=session, action_type=ActionType.ANNOTATION_DELETE
    ) as writes:
        writes.will_change(entity_type=EntityType.ANNOTATION, entity_ids=[annotation_id])
        annotation_resolver.delete_annotation(session=session, annotation_id=annotation_id)
