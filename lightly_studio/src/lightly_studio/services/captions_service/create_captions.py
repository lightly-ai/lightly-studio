"""Create captions in bulk."""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

from sqlmodel import Session

from lightly_studio.models.caption import CaptionCreate
from lightly_studio.resolvers import caption_resolver
from lightly_studio.write_recorder import recorder
from lightly_studio.write_recorder.action_type import ActionType
from lightly_studio.write_recorder.entity_type import EntityType


def create_captions(
    session: Session, parent_collection_id: UUID, captions: Sequence[CaptionCreate]
) -> list[UUID]:
    """Create captions for samples of one collection.

    The function does not check that the samples are in the collection. The create runs as one
    write block, see `recorder.record_writes`.

    Args:
        session: Database session for executing the operation.
        parent_collection_id: The ID of the collection of the captioned samples.
        captions: The captions to create.

    Returns:
        The IDs of the new captions, in the order of `captions`.
    """
    if not captions:
        return []
    with recorder.record_writes(session=session, action_type=ActionType.CAPTION_CREATE) as writes:
        caption_ids = caption_resolver.create_many(
            session=session, parent_collection_id=parent_collection_id, captions=captions
        )
        writes.did_create(entity_type=EntityType.CAPTION, entity_ids=caption_ids)
    return caption_ids
