"""Delete a caption."""

from __future__ import annotations

from uuid import UUID

from sqlmodel import Session

from lightly_studio.errors import NotFoundError
from lightly_studio.resolvers import caption_resolver
from lightly_studio.services import captions_service


def delete_caption(session: Session, caption_id: UUID) -> None:
    """Delete a caption.

    The delete is one write block, and the function commits it.

    Args:
        session: Database session for executing the operation.
        caption_id: The ID of the caption to delete.

    Raises:
        NotFoundError: If the caption does not exist.
    """
    if not caption_resolver.get_existing_ids(session=session, sample_ids=[caption_id]):
        raise NotFoundError(f"Caption {caption_id} not found.")
    captions_service.delete_captions(session=session, caption_ids=[caption_id])
