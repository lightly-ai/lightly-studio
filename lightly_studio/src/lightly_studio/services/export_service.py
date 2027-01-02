"""Export of the samples of a collection that match a sample query."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import cast
from uuid import UUID

from sqlmodel import Session

# Import the module, not the class: `core` imports this module while `image_sample` loads.
from lightly_studio.core.image import image_sample
from lightly_studio.core.video.video_frame_sample import VideoFrameSample
from lightly_studio.core.video.video_sample import VideoSample
from lightly_studio.errors import NotFoundError
from lightly_studio.export.image_dataset_export import ImageDatasetExport
from lightly_studio.export.video_dataset_export import VideoDatasetExport
from lightly_studio.export.video_frame_dataset_export import VideoFrameDatasetExport
from lightly_studio.models.collection import CollectionTable, SampleType
from lightly_studio.models.export_format import ExportFormat
from lightly_studio.models.export_task import ExportTask
from lightly_studio.models.sample_query import (
    SampleQueryRequest,
    VideoFrameSampleRecord,
    VideoSampleRecord,
)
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

_VIDEO_EXPORTS: dict[ExportFormat, Callable[[VideoDatasetExport, Path, UUID | None], None]] = {
    # The YouTube-VIS export has no filter for the annotation source.
    ExportFormat.YOUTUBE_VIS_SEGMENTATION: lambda exporter, output_json, _: (
        exporter.to_youtube_vis_segmentation_mask(output_json=output_json)
    ),
    ExportFormat.CLASSIFICATION_CSV: VideoDatasetExport.to_csv_classifications,
}

_VIDEO_FRAME_EXPORTS: dict[
    ExportFormat, Callable[[VideoFrameDatasetExport, Path, UUID | None], None]
] = {
    # Captions are not annotations, so the annotation collection does not apply.
    ExportFormat.CAPTION_COCO: lambda exporter, output_json, _: exporter.to_coco_captions(
        output_json=output_json
    ),
    ExportFormat.OBJECT_DETECTION_COCO: VideoFrameDatasetExport.to_coco_object_detections,
    ExportFormat.OBJECT_DETECTION_YOLO: VideoFrameDatasetExport.to_yolo_object_detections,
    ExportFormat.SEGMENTATION_MASK_COCO: VideoFrameDatasetExport.to_coco_instance_segmentation,
    ExportFormat.INSTANCE_SEGMENTATION_YOLO: VideoFrameDatasetExport.to_yolo_instance_segmentation,
    ExportFormat.PASCAL_VOC: VideoFrameDatasetExport.to_pascalvoc_segmentation_mask,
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
    ExportFormat.YOUTUBE_VIS_SEGMENTATION: "youtube_vis_segmentation_mask_export.json",
    ExportFormat.VIDEO_FRAME_IMAGES: "video_frame_images",
}


def export_samples(
    session: Session,
    collection_id: UUID,
    request: SampleQueryRequest,
    limit: int | None,
    task: ExportTask,
) -> None:
    """Export the samples of a collection to a file or folder.

    Args:
        session: The database session.
        collection_id: The ID of the collection.
        request: The filter, the sort and the offset of the samples to export. The `cursor`
            and the `limit` of the request are not used.
        limit: The maximum number of samples to export. None exports all.
        task: The export to write.

    Raises:
        NotFoundError: If the collection does not exist.
        ValueError: If the sample type of the collection or the format is not supported.
        QueryExprError: If the query uses a field that is not valid for the sample type.
    """
    collection = collection_resolver.get_by_id(session=session, collection_id=collection_id)
    if collection is None:
        raise NotFoundError(f"Collection {collection_id} does not exist.")
    export_of_sample_type = _SAMPLE_TYPE_EXPORTS.get(collection.sample_type)
    if export_of_sample_type is None:
        raise ValueError(f"Export of {collection.sample_type.value} collections is not supported.")
    export_of_sample_type(
        session=session, collection=collection, request=request, limit=limit, task=task
    )


def export_name(export_format: ExportFormat) -> str:
    """Get the name of the export file or folder of a format."""
    return _EXPORT_NAMES[export_format]


def _export_images(
    session: Session,
    collection: CollectionTable,
    request: SampleQueryRequest,
    limit: int | None,
    task: ExportTask,
) -> None:
    write_export = _IMAGE_EXPORTS.get(task.export_format)
    if write_export is None:
        raise ValueError(f"Export format '{task.export_format.value}' is not supported for images.")
    images = sample_query_service.get_images(
        session=session, collection_id=collection.collection_id, request=request, limit=limit
    )
    records = sample_records.to_image_records(session=session, rows=images, include=[])
    exporter = ImageDatasetExport(
        session=session,
        dataset_id=collection.dataset_id,
        samples=[image_sample.ImageSample(record=record) for record in records],
    )
    write_export(exporter, task.output_path, task.annotation_collection_id)


def _export_videos(
    session: Session,
    collection: CollectionTable,
    request: SampleQueryRequest,
    limit: int | None,
    task: ExportTask,
) -> None:
    write_export = _VIDEO_EXPORTS.get(task.export_format)
    if write_export is None:
        raise ValueError(f"Export format '{task.export_format.value}' is not supported for videos.")
    sample_ids = sample_query_service.get_sample_ids(
        session=session,
        collection_id=collection.collection_id,
        sample_type=SampleType.VIDEO,
        request=request,
        limit=limit,
    )
    records = sample_records.get_records(
        session=session, sample_type=SampleType.VIDEO, sample_ids=sample_ids, include=[]
    )
    exporter = VideoDatasetExport(
        session=session,
        samples=[VideoSample(record=cast(VideoSampleRecord, record)) for record in records],
    )
    write_export(exporter, task.output_path, task.annotation_collection_id)


def _export_video_frames(
    session: Session,
    collection: CollectionTable,
    request: SampleQueryRequest,
    limit: int | None,
    task: ExportTask,
) -> None:
    is_frame_images = task.export_format == ExportFormat.VIDEO_FRAME_IMAGES
    write_export = _VIDEO_FRAME_EXPORTS.get(task.export_format)
    if write_export is None and not is_frame_images:
        raise ValueError(
            f"Export format '{task.export_format.value}' is not supported for video frames."
        )
    sample_ids = sample_query_service.get_sample_ids(
        session=session,
        collection_id=collection.collection_id,
        sample_type=SampleType.VIDEO_FRAME,
        request=request,
        limit=limit,
    )
    records = sample_records.get_records(
        session=session, sample_type=SampleType.VIDEO_FRAME, sample_ids=sample_ids, include=[]
    )
    exporter = VideoFrameDatasetExport(
        session=session,
        dataset_id=collection.dataset_id,
        samples=[
            VideoFrameSample(record=cast(VideoFrameSampleRecord, record)) for record in records
        ],
    )
    if is_frame_images:
        exporter.to_image_files(output_dir=task.output_path, extension=task.image_extension)
    elif write_export is not None:
        write_export(exporter, task.output_path, task.annotation_collection_id)


_SAMPLE_TYPE_EXPORTS = {
    SampleType.IMAGE: _export_images,
    SampleType.VIDEO: _export_videos,
    SampleType.VIDEO_FRAME: _export_video_frames,
}
