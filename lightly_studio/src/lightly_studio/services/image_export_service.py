"""Export of the image samples of a collection that match a sample query."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from uuid import UUID

from sqlmodel import Session

# Import the module, not the class: `core` imports this module while `image_sample` loads.
from lightly_studio.core.image import image_sample
from lightly_studio.errors import NotFoundError
from lightly_studio.export.image_dataset_export import ImageDatasetExport
from lightly_studio.models.collection import SampleType
from lightly_studio.models.export_format import ExportFormat
from lightly_studio.models.export_task import ExportTask
from lightly_studio.models.sample_query import SampleQueryRequest
from lightly_studio.resolvers import collection_resolver
from lightly_studio.services.sample_services import sample_query_service, sample_records

_IMAGE_EXPORTS: dict[ExportFormat, Callable[[ImageDatasetExport, Path, UUID | None], None]] = {
    # Captions are not annotations, so the annotation collection does not apply.
    ExportFormat.CAPTION_COCO: lambda exporter, output_json, _: exporter.to_coco_captions(
        output_json=output_json
    ),
    ExportFormat.CLASSIFICATION_CSV: ImageDatasetExport.to_csv_classifications,
    ExportFormat.OBJECT_DETECTION_COCO: ImageDatasetExport.to_coco_object_detections,
    ExportFormat.OBJECT_DETECTION_YOLO: ImageDatasetExport.to_yolo_object_detections,
    ExportFormat.SEGMENTATION_MASK_COCO: ImageDatasetExport.to_coco_instance_segmentation,
    ExportFormat.INSTANCE_SEGMENTATION_YOLO: ImageDatasetExport.to_yolo_instance_segmentation,
    ExportFormat.PASCAL_VOC: ImageDatasetExport.to_pascalvoc_segmentation_mask,
}

# The names are the same as in the export of the GUI.
_EXPORT_NAMES: dict[ExportFormat, str] = {
    ExportFormat.CAPTION_COCO: "coco_captions_export.json",
    ExportFormat.CLASSIFICATION_CSV: "classification_export.csv",
    ExportFormat.OBJECT_DETECTION_COCO: "coco_export.json",
    ExportFormat.OBJECT_DETECTION_YOLO: "yolo",
    ExportFormat.SEGMENTATION_MASK_COCO: "coco_instance_segmentation_export.json",
    ExportFormat.INSTANCE_SEGMENTATION_YOLO: "yolo_instance_segmentation",
    ExportFormat.PASCAL_VOC: "pascalvoc",
}


def export_images(
    session: Session,
    collection_id: UUID,
    request: SampleQueryRequest,
    limit: int | None,
    task: ExportTask,
) -> None:
    """Export the image samples of a collection to a file or folder.

    Args:
        session: The database session.
        collection_id: The ID of the collection.
        request: The filter, the sort and the offset of the samples to export. The `cursor`
            and the `limit` of the request are not used.
        limit: The maximum number of samples to export. None exports all.
        task: The export to write.

    Raises:
        NotFoundError: If the collection does not exist.
        ValueError: If the collection is not an image collection or the format is not
            supported for images.
        QueryExprError: If the query uses a field that is not valid for images.
    """
    export_samples = _IMAGE_EXPORTS.get(task.export_format)
    if export_samples is None:
        raise _unsupported_format_error(export_format=task.export_format)
    collection = collection_resolver.get_by_id(session=session, collection_id=collection_id)
    if collection is None:
        raise NotFoundError(f"Collection {collection_id} does not exist.")
    if collection.sample_type != SampleType.IMAGE:
        raise ValueError(f"Collection {collection_id} is not an image collection.")
    images = sample_query_service.get_images(
        session=session, collection_id=collection_id, request=request, limit=limit
    )
    exporter = ImageDatasetExport(
        session=session,
        dataset_id=collection.dataset_id,
        samples=[
            image_sample.ImageSample(record=record)
            for record in sample_records.to_image_records(session=session, rows=images, include=[])
        ],
    )
    export_samples(exporter, task.output_path, task.annotation_collection_id)


def export_name(export_format: ExportFormat) -> str:
    """Get the name of the export file or folder of a format.

    Raises:
        ValueError: If the format is not supported for images.
    """
    name = _EXPORT_NAMES.get(export_format)
    if name is None:
        raise _unsupported_format_error(export_format=export_format)
    return name


def _unsupported_format_error(export_format: ExportFormat) -> ValueError:
    return ValueError(f"Export format '{export_format.value}' is not supported for images.")
