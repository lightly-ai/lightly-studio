"""Export of a dataset query through the active transport."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable
from pathlib import Path
from typing import Any, Generic, TypeVar
from uuid import UUID

from typing_extensions import override  # typing.override needs Python 3.12.

from lightly_studio.analytics import tracking
from lightly_studio.core.dataset_query.dataset_query import DatasetQuery
from lightly_studio.database import db_manager
from lightly_studio.export import dataset_export, image_dataset_export
from lightly_studio.export.dataset_export import DatasetExport
from lightly_studio.export.image_dataset_export import ImageDatasetExport
from lightly_studio.export.video_frame_dataset_export import VideoFrameDatasetExport
from lightly_studio.models.export_format import ExportFormat
from lightly_studio.models.export_task import ExportTask
from lightly_studio.transport import active_transport
from lightly_studio.type_definitions import PathLike

ExportT = TypeVar("ExportT", bound=DatasetExport)


class TransportDatasetExport(DatasetExport, ABC, Generic[ExportT]):
    """Exports the samples of a query through the active transport.

    A query that the transport cannot send is exported with the database session. Remote mode
    has no database session, so the class gets the session only for such a query and does not
    call the parent constructor.
    """

    def __init__(self, dataset_id: UUID, query: DatasetQuery[Any]) -> None:
        """Create the export for the samples of a query."""
        self.samples = query
        self._dataset_id = dataset_id
        self._query = query

    @override
    def to_coco_object_detections(
        self, output_json: PathLike | None = None, annotation_collection_id: UUID | None = None
    ) -> None:
        if output_json is None:
            output_json = dataset_export.DEFAULT_EXPORT_FILENAME
        self._export(
            export_format=ExportFormat.OBJECT_DETECTION_COCO,
            output_path=output_json,
            annotation_collection_id=annotation_collection_id,
            export_locally=DatasetExport.to_coco_object_detections,
        )

    @override
    def to_yolo_object_detections(
        self, output_folder: PathLike, annotation_collection_id: UUID | None = None
    ) -> None:
        self._export(
            export_format=ExportFormat.OBJECT_DETECTION_YOLO,
            output_path=output_folder,
            annotation_collection_id=annotation_collection_id,
            export_locally=DatasetExport.to_yolo_object_detections,
        )

    @override
    def to_coco_captions(self, output_json: PathLike | None = None) -> None:
        if output_json is None:
            output_json = dataset_export.DEFAULT_EXPORT_FILENAME
        self._export(
            export_format=ExportFormat.CAPTION_COCO,
            output_path=output_json,
            annotation_collection_id=None,
            export_locally=lambda exporter, output_path, _: exporter.to_coco_captions(
                output_json=output_path
            ),
        )

    @override
    def to_coco_instance_segmentation(
        self, output_json: PathLike | None = None, annotation_collection_id: UUID | None = None
    ) -> None:
        if output_json is None:
            output_json = dataset_export.DEFAULT_EXPORT_FILENAME
        self._export(
            export_format=ExportFormat.SEGMENTATION_MASK_COCO,
            output_path=output_json,
            annotation_collection_id=annotation_collection_id,
            export_locally=DatasetExport.to_coco_instance_segmentation,
        )

    @override
    def to_yolo_instance_segmentation(
        self, output_folder: PathLike, annotation_collection_id: UUID | None = None
    ) -> None:
        self._export(
            export_format=ExportFormat.INSTANCE_SEGMENTATION_YOLO,
            output_path=output_folder,
            annotation_collection_id=annotation_collection_id,
            export_locally=DatasetExport.to_yolo_instance_segmentation,
        )

    @override
    def to_pascalvoc_segmentation_mask(
        self, output_folder: PathLike, annotation_collection_id: UUID | None = None
    ) -> None:
        self._export(
            export_format=ExportFormat.PASCAL_VOC,
            output_path=output_folder,
            annotation_collection_id=annotation_collection_id,
            export_locally=DatasetExport.to_pascalvoc_segmentation_mask,
        )

    @abstractmethod
    def _create_sql_export(self) -> ExportT:
        """Create the export that reads the query with the database session."""

    def _export(
        self,
        export_format: ExportFormat,
        output_path: PathLike,
        annotation_collection_id: UUID | None,
        export_locally: Callable[[ExportT, PathLike, UUID | None], None],
    ) -> None:
        """Export through the active transport, or with SQL if the transport cannot send the query.

        Track the export after it succeeds.

        Raises:
            UnsupportedQueryError: If the transport is remote and cannot send the query.
        """
        request = self._query.build_export_request()
        if request is None:
            export_locally(self._create_sql_export(), output_path, annotation_collection_id)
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


class TransportImageDatasetExport(TransportDatasetExport[ImageDatasetExport], ImageDatasetExport):
    """Exports the samples of an image query through the active transport."""

    @override
    def _create_sql_export(self) -> ImageDatasetExport:
        return ImageDatasetExport(
            session=db_manager.persistent_session(),
            dataset_id=self._dataset_id,
            samples=self._query,
        )

    @override
    def to_csv_classifications(
        self, output_csv: PathLike | None = None, annotation_collection_id: UUID | None = None
    ) -> None:
        if output_csv is None:
            output_csv = image_dataset_export.DEFAULT_CLASSIFICATION_EXPORT_FILENAME
        self._export(
            export_format=ExportFormat.CLASSIFICATION_CSV,
            output_path=output_csv,
            annotation_collection_id=annotation_collection_id,
            export_locally=ImageDatasetExport.to_csv_classifications,
        )


class TransportVideoFrameDatasetExport(
    TransportDatasetExport[VideoFrameDatasetExport], VideoFrameDatasetExport
):
    """Exports a video frame query through the active transport, except for `to_image_files`."""

    @override
    def _create_sql_export(self) -> VideoFrameDatasetExport:
        return VideoFrameDatasetExport(
            session=db_manager.persistent_session(),
            dataset_id=self._dataset_id,
            samples=self._query,
        )
