"""Delete a caption."""

from __future__ import annotations

from uuid import UUID

from sqlmodel import Session

from lightly_studio.errors import NotFoundError
from lightly_studio.resolvers import caption_resolver
from lightly_studio.write_recorder import recorder
from lightly_studio.write_recorder.action_type import ActionType
from lightly_studio.write_recorder.entity_type import EntityType


def delete_caption(session: Session, caption_id: UUID) -> None:
    """Delete a caption.

    The delete runs as one write block, see `recorder.record_writes`.

    Args:
        session: Database session for executing the operation.
        caption_id: The ID of the caption to delete.

    Raises:
        NotFoundError: If the caption does not exist.
    """
    if not caption_resolver.get_existing_ids(session=session, sample_ids=[caption_id]):
        raise NotFoundError(f"Caption {caption_id} not found.")
    with recorder.record_writes(session=session, action_type=ActionType.CAPTION_DELETE) as writes:
        writes.will_delete(entity_type=EntityType.CAPTION, entity_ids=[caption_id])
        caption_resolver.delete_many(session=session, sample_ids=[caption_id])
