"""Labeling model transport that calls the services in the same process."""

from __future__ import annotations

from uuid import UUID

from lightly_studio.database import db_manager
from lightly_studio.services import assisted_labeling_service


class LocalLabelingModelTransport:
    """Implements `LabelingModelTransport` with the persistent database session."""

    def register_remote(self, dataset_id: UUID, url: str, api_key: str | None) -> None:
        """Connect to a labeling server and save it in the dataset under the ID of its model."""
        assisted_labeling_service.register_remote_labeling_model(
            session=db_manager.persistent_session(),
            dataset_id=dataset_id,
            url=url,
            api_key=api_key,
        )
