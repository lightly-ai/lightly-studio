"""Delete captions in bulk."""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

from sqlmodel import Session

from lightly_studio.resolvers import caption_resolver
from lightly_studio.write_recorder import recorder
from lightly_studio.write_recorder.action_type import ActionType
from lightly_studio.write_recorder.entity_type import EntityType


def delete_captions(session: Session, caption_ids: Sequence[UUID]) -> None:
    """Delete captions. Delete none if one does not exist.

    The delete is one write block, and the function commits it.

    Args:
        session: Database session for executing the operation.
        caption_ids: The IDs of the captions to delete.

    Raises:
        ValueError: If a caption does not exist.
    """
    captions = caption_resolver.get_by_ids(session=session, sample_ids=caption_ids)
    missing_ids = set(caption_ids) - {caption.sample_id for caption in captions}
    if missing_ids:
        raise ValueError(f"Captions not found: {sorted(str(id_) for id_ in missing_ids)}")
    with recorder.record_writes(session=session, action_type=ActionType.CAPTION_DELETE) as writes:
        writes.will_delete(entity_type=EntityType.CAPTION, entity_ids=caption_ids)
        caption_resolver.delete_many(session=session, sample_ids=caption_ids)
