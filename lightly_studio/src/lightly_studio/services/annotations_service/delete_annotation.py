"""Delete an annotation by its ID."""

from __future__ import annotations

from uuid import UUID

from sqlmodel import Session

from lightly_studio.change_log import changes
from lightly_studio.change_log.action_type import ActionType
from lightly_studio.change_log.entity_type import EntityType
from lightly_studio.resolvers import annotation_resolver


def delete_annotation(session: Session, annotation_id: UUID) -> None:
    """Delete an annotation by its ID.

    The delete is one action of the change log, and the function commits it.

    Args:
        session: Database session for executing the operation.
        annotation_id: ID of the annotation to delete.

    Raises:
        ValueError: If the annotation with the given ID is not found.
        RuntimeError: If no entry point set the action context of the change log.
    """
    with changes.record_action(session=session, action_type=ActionType.ANNOTATION_DELETE) as action:
        action.will_change(entity_type=EntityType.ANNOTATION, entity_ids=[annotation_id])
        annotation_resolver.delete_annotation(session=session, annotation_id=annotation_id)
