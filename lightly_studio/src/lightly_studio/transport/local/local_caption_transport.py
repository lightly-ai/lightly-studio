"""Caption transport that calls the services and resolvers in the same process."""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

from lightly_studio.database import db_manager
from lightly_studio.models.caption import CaptionCreate, CaptionView
from lightly_studio.resolvers import caption_resolver
from lightly_studio.services import captions_service


class LocalCaptionTransport:
    """Implements `CaptionTransport` with the persistent database session."""

    def get(self, parent_sample_ids: Sequence[UUID]) -> list[CaptionView]:
        """Get the captions of samples."""
        captions = caption_resolver.get_by_parent_sample_ids(
            session=db_manager.persistent_session(), parent_sample_ids=parent_sample_ids
        )
        return [CaptionView.model_validate(caption) for caption in captions]

    def add(self, parent_collection_id: UUID, captions: Sequence[CaptionCreate]) -> list[UUID]:
        """Add captions to samples. Return the IDs of the new captions."""
        return captions_service.create_captions(
            session=db_manager.persistent_session(),
            parent_collection_id=parent_collection_id,
            captions=captions,
        )

    def delete(self, caption_ids: Sequence[UUID]) -> None:
        """Delete captions by ID. Delete none if one does not exist.

        Raises:
            ValueError: If a caption does not exist.
        """
        captions_service.delete_captions(
            session=db_manager.persistent_session(), caption_ids=caption_ids
        )
