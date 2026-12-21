"""Export of a video dataset query through the active transport."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from uuid import UUID

from typing_extensions import override  # typing.override needs Python 3.12.

from lightly_studio.analytics import tracking
from lightly_studio.core.dataset_query.dataset_query import DatasetQuery
from lightly_studio.core.video.video_sample import VideoSample
from lightly_studio.database import db_manager
from lightly_studio.export import video_dataset_export
from lightly_studio.export.video_dataset_export import VideoDatasetExport
from lightly_studio.models.export_format import ExportFormat
from lightly_studio.models.export_task import ExportTask
from lightly_studio.transport import active_transport
from lightly_studio.type_definitions import PathLike


class TransportVideoDatasetExport(VideoDatasetExport):
    """Exports the samples of a query through the active transport, or with SQL as a fallback.

    Remote mode has no database session, so the class does not call the parent constructor.
    """

    def __init__(self, query: DatasetQuery[VideoSample]) -> None:
        """Create the export for the samples of a query."""
        self.samples = query
        self._query = query

    @override
    def to_youtube_vis_segmentation_mask(
        self, output_json: PathLike = video_dataset_export.DEFAULT_EXPORT_FILENAME
    ) -> None:
        self._export(
            export_format=ExportFormat.YOUTUBE_VIS_SEGMENTATION,
            output_path=output_json,
            annotation_collection_id=None,
            export_locally=lambda exporter, output_path, _: (
                exporter.to_youtube_vis_segmentation_mask(output_json=output_path)
            ),
        )

    @override
    def to_csv_classifications(
        self, output_csv: PathLike | None = None, annotation_collection_id: UUID | None = None
    ) -> None:
        if output_csv is None:
            output_csv = video_dataset_export.DEFAULT_CLASSIFICATION_EXPORT_FILENAME
        self._export(
            export_format=ExportFormat.CLASSIFICATION_CSV,
            output_path=output_csv,
            annotation_collection_id=annotation_collection_id,
            export_locally=VideoDatasetExport.to_csv_classifications,
        )

    def _export(
        self,
        export_format: ExportFormat,
        output_path: PathLike,
        annotation_collection_id: UUID | None,
        export_locally: Callable[[VideoDatasetExport, PathLike, UUID | None], None],
    ) -> None:
        """Export through the transport, or with SQL if the transport cannot send the query.

        Raises:
            UnsupportedQueryError: If the transport is remote and cannot send the query.
        """
        request = self._query.build_export_request()
        if request is None:
            sql_export = VideoDatasetExport(
                session=db_manager.persistent_session(), samples=self._query
            )
            export_locally(sql_export, output_path, annotation_collection_id)
        else:
            task = ExportTask(
                export_format=export_format,
                output_path=Path(output_path),
                annotation_collection_id=annotation_collection_id,
            )
            active_transport.get_transport().export.export(
                collection_id=self._query.dataset.collection_id,
                request=request,
                limit=self._query.slice_limit,
                task=task,
            )
        tracking.track(
            event=tracking.EXPORT_TRIGGERED,
            properties={
                "source": "sdk",
                "export_format": export_format.value,
                "remote": active_transport.is_remote(),
            },
        )
