"""Export transport that calls the exporters in the same process."""

from __future__ import annotations

import tempfile
from pathlib import Path
from uuid import UUID

from lightly_studio.database import db_manager
from lightly_studio.export import mcap_dataset_annotation_export, mcap_scene_update_export
from lightly_studio.models.export_task import ExportMcapAnnotationsBody, ExportTask
from lightly_studio.models.sample_query import SampleQueryRequest
from lightly_studio.services import export_service


class LocalExportTransport:
    """Implements `ExportTransport` with the persistent database session."""

    def export(
        self, collection_id: UUID, request: SampleQueryRequest, limit: int | None, task: ExportTask
    ) -> None:
        """Export the samples of a collection to a file or folder.

        Raises:
            NotFoundError: If the collection does not exist.
            ValueError: If the sample type of the collection or the format is not supported.
            QueryExprError: If the query uses a field that is not valid for the sample type.
        """
        export_service.export_samples(
            session=db_manager.persistent_session(),
            collection_id=collection_id,
            request=request,
            limit=limit,
            task=task,
        )

    def export_mcap_annotations(
        self, collection_id: UUID, body: ExportMcapAnnotationsBody
    ) -> list[str]:
        """Write the annotation MCAPs to a temporary folder, then upload them to `output_dir`.

        Raises:
            ValueError: If `output_dir` is None, or the annotation source does not exist.
            ExportError: If the files cannot be written or uploaded, or no frame is shared.
        """
        if body.output_dir is None:
            raise ValueError("output_dir must not be None.")
        with tempfile.TemporaryDirectory() as local_dir:
            local_paths = mcap_dataset_annotation_export.write_dataset_annotation_files(
                session=db_manager.persistent_session(),
                group_collection_id=collection_id,
                body=body,
                local_dir=Path(local_dir),
            )
            return mcap_scene_update_export.upload(
                local_paths=local_paths, output_dir=body.output_dir
            )
