"""Delete annotations by their IDs, and ignore the IDs that do not exist."""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

from sqlmodel import Session

from lightly_studio.resolvers import annotation_resolver, caption_resolver
from lightly_studio.write_recorder import recorder
from lightly_studio.write_recorder.action_type import ActionType
from lightly_studio.write_recorder.entity_type import EntityType


def delete_existing_annotations(session: Session, annotation_ids: Sequence[UUID]) -> int:
    """Delete annotations and their captions. Ignore the IDs that do not exist.

    The delete is one write block, or joins the outer write block of the same session. In both
    cases the resolver commits the delete before this function returns, so an error later in an
    outer block does not undo it.

    Args:
        session: Database session for executing the operation.
        annotation_ids: The IDs of the annotations to delete.

    Returns:
        The number of deleted annotations.
    """
    with recorder.record_writes(
        session=session, action_type=ActionType.ANNOTATION_DELETE
    ) as writes:
        writes.will_delete(entity_type=EntityType.ANNOTATION, entity_ids=annotation_ids)
        writes.will_delete(
            entity_type=EntityType.CAPTION,
            entity_ids=lambda: caption_resolver.get_ids_by_parent_sample_ids(
                session=session,
                parent_sample_ids=annotation_resolver.get_existing_ids(
                    session=session, annotation_ids=annotation_ids
                ),
            ),
        )
        return annotation_resolver.delete_annotations_by_ids(
            session=session, annotation_ids=annotation_ids
        )
