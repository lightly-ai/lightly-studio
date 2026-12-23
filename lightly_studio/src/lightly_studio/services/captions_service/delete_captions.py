"""Delete captions in bulk."""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

from sqlmodel import Session

from lightly_studio.resolvers import caption_resolver
from lightly_studio.write_recorder import recorder
from lightly_studio.write_recorder.action_type import ActionType
from lightly_studio.write_recorder.entity_type import EntityType

_MAX_LISTED_IDS = 10


def delete_captions(session: Session, caption_ids: Sequence[UUID]) -> None:
    """Delete captions. Delete none if one does not exist.

    The delete runs as one write block, see `recorder.record_writes`.

    Args:
        session: Database session for executing the operation.
        caption_ids: The IDs of the captions to delete.

    Raises:
        ValueError: If a caption does not exist. The API clients rely on its status 400, so
            this is not a `NotFoundError`.
    """
    if not caption_ids:
        return
    missing_ids = set(caption_ids) - caption_resolver.get_existing_ids(
        session=session, sample_ids=caption_ids
    )
    if missing_ids:
        listed_ids = sorted(str(id_) for id_ in missing_ids)[:_MAX_LISTED_IDS]
        raise ValueError(f"Captions not found: {listed_ids} ({len(missing_ids)} missing in total).")
    with recorder.record_writes(session=session, action_type=ActionType.CAPTION_DELETE) as writes:
        writes.will_delete(entity_type=EntityType.CAPTION, entity_ids=caption_ids)
        caption_resolver.delete_many(session=session, sample_ids=caption_ids)
