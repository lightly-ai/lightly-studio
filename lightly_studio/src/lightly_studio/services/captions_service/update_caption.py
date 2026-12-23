"""Update the text and the temporal span of a caption."""

from __future__ import annotations

from uuid import UUID

from sqlmodel import Session

from lightly_studio.models.caption import CaptionTable
from lightly_studio.resolvers import caption_resolver
from lightly_studio.write_recorder import recorder
from lightly_studio.write_recorder.action_type import ActionType
from lightly_studio.write_recorder.entity_type import EntityType


def update_caption(
    session: Session,
    caption_id: UUID,
    text: str | None,
    start_time_s: float | None,
    end_time_s: float | None,
) -> CaptionTable:
    """Update the text, the temporal span or both.

    The update runs as one write block, see `recorder.record_writes`.

    Args:
        session: Database session for executing the operation.
        caption_id: The ID of the caption to update.
        text: The new text. None keeps the text.
        start_time_s: The new start time in seconds. Must be given with `end_time_s`.
        end_time_s: The new end time in seconds. Must be given with `start_time_s`.

    Returns:
        The updated caption.

    Raises:
        ValueError: If the caption does not exist, or the new values are not valid.
    """
    with recorder.record_writes(session=session, action_type=ActionType.CAPTION_UPDATE) as writes:
        writes.will_change(entity_type=EntityType.CAPTION, entity_ids=[caption_id])
        return caption_resolver.update(
            session=session,
            sample_id=caption_id,
            text=text,
            start_time_s=start_time_s,
            end_time_s=end_time_s,
        )
