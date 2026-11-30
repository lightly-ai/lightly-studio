"""Export transport that calls the exporters in the same process."""

from __future__ import annotations

from uuid import UUID

from lightly_studio.database import db_manager
from lightly_studio.models.export_task import ExportTask
from lightly_studio.models.sample_query import SampleQueryRequest
from lightly_studio.services import image_export_service


class LocalExportTransport:
    """Implements `ExportTransport` with the persistent database session."""

    def export(
        self, collection_id: UUID, request: SampleQueryRequest, limit: int | None, task: ExportTask
    ) -> None:
        """Export the image samples of a collection to a file or folder.

        Raises:
            NotFoundError: If the collection does not exist.
            ValueError: If the collection is not an image collection or the format is not
                supported for images.
            QueryExprError: If the query uses a field that is not valid for images.
        """
        image_export_service.export_images(
            session=db_manager.persistent_session(),
            collection_id=collection_id,
            request=request,
            limit=limit,
            task=task,
        )
