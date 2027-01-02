"""API routes for exporting collection annotations."""

from __future__ import annotations

import logging
import re
import shutil
import tempfile
from collections.abc import Generator
from datetime import datetime, timezone
from pathlib import Path as PathlibPath
from typing import Annotated, cast
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Path
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, StringConstraints
from sqlmodel import Field, Session

from lightly_studio.api.dependencies import authorization
from lightly_studio.api.dependencies.authorization import Action
from lightly_studio.api.dependencies.export import SceneUpdateFrameMarkerDep
from lightly_studio.api.routes.api import collection as collection_api
from lightly_studio.core.image.image_sample import ImageSample
from lightly_studio.core.mcap import annotation_mcap
from lightly_studio.core.video.video_sample import VideoSample
from lightly_studio.database.db_manager import SessionDep
from lightly_studio.errors import ExportError, NotFoundError
from lightly_studio.export import (
    image_dataset_export,
    mcap_scene_update_export,
    video_dataset_export,
)
from lightly_studio.models.collection import CollectionTable, SampleType
from lightly_studio.models.export_format import ExportFormat
from lightly_studio.models.sample_query import VideoSampleRecord
from lightly_studio.resolvers import (
    attribute_resolver,
    collection_resolver,
    export_job_resolver,
    mcap_group_sequence_resolver,
)
from lightly_studio.resolvers.image_filter import ImageFilter
from lightly_studio.resolvers.mcap_group_sequence_resolver.mcap_sequence_filter import (
    McapSequenceFilter,
)
from lightly_studio.resolvers.video_resolver.video_filter import VideoFilter
from lightly_studio.services.sample_services import dataset_query_service, sample_records
from lightly_studio.services.sample_services.dataset_query_service import SqlSampleQuery

export_router = APIRouter(prefix="/collections/{collection_id}", tags=["export"])
_STREAM_CHUNK_SIZE_BYTES = 64 * 1024
_SCENE_UPDATE_DIR_NAME = "scene_update_mcaps"
# An `s3://` URI with a bucket, e.g. `s3://bucket` or `s3://bucket/prefix`.
_S3_URI_PATTERN = re.compile(r"^s3://[^/]+")
# The SceneUpdate files keep the recording's file name, unless the user adds a suffix.
_SCENE_UPDATE_DEFAULT_SUFFIX = "_labeled"
logger = logging.getLogger(__name__)


class ExportBody(BaseModel):
    """Body parameters for exporting samples."""

    collection_filter: ImageFilter | None = Field(
        None, description="Active view filter for selecting samples to export."
    )


class ExportKeyResponse(BaseModel):
    """Response body for all prepare endpoints."""

    export_key: UUID


class ExportYoutubeVisPrepareBody(BaseModel):
    """Request body for the YouTube-VIS prepare endpoint."""

    video_filter: VideoFilter | None = None


class ExportAnnotationsPrepareBody(BaseModel):
    """Request body for the annotations prepare endpoint."""

    export_format: ExportFormat = ExportFormat.OBJECT_DETECTION_COCO
    annotation_collection_id: UUID | None = None
    image_filter: ImageFilter | None = None
    video_filter: VideoFilter | None = None


class ExportCaptionsPrepareBody(BaseModel):
    """Request body for the captions prepare endpoint."""

    image_filter: ImageFilter | None = None


class ExportSceneUpdateScopeBody(BaseModel):
    """Selects the MCAP sequences of a SceneUpdate export.

    `sequence_id` wins over `mcap_sequence_filter`. With neither, all sequences are used.
    """

    mcap_sequence_filter: McapSequenceFilter | None = None
    sequence_id: UUID | None = None


class ExportSceneUpdatePrepareBody(ExportSceneUpdateScopeBody):
    """Request body for the SceneUpdate prepare endpoint."""

    annotation_collection_id: UUID
    target_frame_id: str
    topic: Annotated[str, StringConstraints(min_length=1)] = (
        annotation_mcap.DEFAULT_SCENE_UPDATE_TOPIC
    )
    """The topic to write the SceneUpdate messages on."""
    # Only file name characters, so the suffix cannot add a folder to the file name. An empty
    # suffix keeps the recording's file name.
    suffix: Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_.-]*$")] = (
        _SCENE_UPDATE_DEFAULT_SUFFIX
    )
    """Inserted before the `.mcap` extension of each recording's file name."""


class ExportSceneUpdateWriteBody(ExportSceneUpdatePrepareBody):
    """Request body for the SceneUpdate write endpoint."""

    output_uri: str | None = None
    """The `s3://` prefix to write all files into.

    With no prefix, each file mirrors its recording's path in the `labels` folder of the
    same bucket: `s3://bucket/recordings/run_1/foo.mcap` gives `s3://bucket/labels/run_1/`.
    """
    add_dataset_folder: bool = False
    """Adds a folder with the dataset name after `labels/`. Used only without `output_uri`.

    For example, `s3://bucket/labels/run_1/` becomes `s3://bucket/labels/{dataset_name}/run_1/`.
    """


class AnnotationCollectionOption(BaseModel):
    """An annotation set that can be chosen for the SceneUpdate export."""

    collection_id: UUID
    name: str
    frame_ids: list[str]
    """The frames the cuboids of this set can be exported in, the default first."""


class ExportSceneUpdateOptionsView(BaseModel):
    """Choices for the SceneUpdate export form."""

    sequence_count: int
    annotation_collections: list[AnnotationCollectionOption]
    topic: str
    """The default topic the SceneUpdate messages are written on."""
    suffix: str
    """The default suffix inserted before the `.mcap` extension of each file name."""
    attribute_count: int
    """The number of attributes in the dataset."""


class ExportSceneUpdateWriteResponse(BaseModel):
    """Response body for the SceneUpdate write endpoint."""

    uris: list[str]


@export_router.post(
    "/export/stats",
)
def export_collection_stats(
    session: SessionDep,
    collection: Annotated[
        CollectionTable,
        Path(title="collection Id"),
        Depends(collection_api.get_and_validate_collection_id),
    ],
    body: ExportBody,
) -> int:
    """Get statistics about the export query."""
    return collection_resolver.get_filtered_samples_count(
        session=session,
        collection_id=collection.collection_id,
        collection_filter=body.collection_filter,
    )


@export_router.post(
    "/export/prepare",
    dependencies=[Depends(authorization.require(action=Action.EXPORT_CREATE))],
)
def export_collection_prepare(
    collection: Annotated[
        CollectionTable,
        Path(title="collection Id"),
        Depends(collection_api.get_and_validate_collection_id),
    ],
    session: SessionDep,
    body: ExportBody,
) -> ExportKeyResponse:
    """Generate the filename export and persist its path."""
    exported = collection_resolver.export(
        session=session,
        collection_id=collection.collection_id,
        collection_filter=body.collection_filter,
    )

    temp_dir = PathlibPath(tempfile.mkdtemp())
    filename = (
        f"{collection.name}_exported_{datetime.now(timezone.utc).strftime('%Y-%m-%dT%H-%M-%S')}.txt"
    )
    output_path = temp_dir / filename
    try:
        output_path.write_text("\n".join(exported))
        export = export_job_resolver.create(
            session=session, collection_id=collection.collection_id, export_path=str(output_path)
        )
    except Exception:
        shutil.rmtree(temp_dir, ignore_errors=True)
        raise
    return ExportKeyResponse(export_key=export.export_key)


@export_router.post(
    "/export/youtube-vis/prepare",
    dependencies=[Depends(authorization.require(action=Action.EXPORT_CREATE))],
)
def export_collection_youtube_vis_prepare(
    collection: Annotated[
        CollectionTable,
        Path(title="collection Id"),
        Depends(collection_api.get_and_validate_collection_id),
    ],
    session: SessionDep,
    body: ExportYoutubeVisPrepareBody,
) -> ExportKeyResponse:
    """Generate the YouTube-VIS export and persist its path."""
    if collection.sample_type != SampleType.VIDEO:
        raise ValueError("YouTube-VIS export is only supported for video collections.")

    samples = _video_samples(
        session=session, collection_id=collection.collection_id, filters=body.video_filter
    )

    temp_dir = PathlibPath(tempfile.mkdtemp())
    output_path = temp_dir / "youtube_vis_segmentation_mask_export.json"
    try:
        video_dataset_export.to_youtube_vis_segmentation_mask(
            session=session,
            samples=samples,
            output_json=output_path,
        )
        export = export_job_resolver.create(
            session=session, collection_id=collection.collection_id, export_path=str(output_path)
        )
    except Exception:
        shutil.rmtree(temp_dir, ignore_errors=True)
        raise

    return ExportKeyResponse(export_key=export.export_key)


@export_router.post(
    "/export/annotations/prepare",
    dependencies=[Depends(authorization.require(action=Action.EXPORT_CREATE))],
)
def export_collection_annotations_prepare(
    collection: Annotated[
        CollectionTable,
        Path(title="collection Id"),
        Depends(collection_api.get_and_validate_collection_id),
    ],
    session: SessionDep,
    body: ExportAnnotationsPrepareBody,
) -> ExportKeyResponse:
    """Generate the annotations export and persist its path."""
    if body.export_format in (ExportFormat.YOUTUBE_VIS_SEGMENTATION, ExportFormat.CAPTION_COCO):
        raise HTTPException(
            status_code=400,
            detail=(
                f"Export format '{body.export_format.value}' is not supported for this endpoint."
            ),
        )

    exporter = _annotations_exporter(
        collection=collection,
        session=session,
        image_filter=body.image_filter,
        video_filter=body.video_filter,
    )

    temp_dir = PathlibPath(tempfile.mkdtemp())
    try:
        export_path = _generate_annotations_export(
            exporter=exporter,
            export_format=body.export_format,
            annotation_collection_id=body.annotation_collection_id,
            temp_dir=temp_dir,
        )
        export = export_job_resolver.create(
            session=session, collection_id=collection.collection_id, export_path=str(export_path)
        )
    except Exception:
        shutil.rmtree(temp_dir, ignore_errors=True)
        raise

    return ExportKeyResponse(export_key=export.export_key)


@export_router.post("/export/scene-update/options")
def export_collection_scene_update_options(
    collection: Annotated[
        CollectionTable,
        Path(title="collection Id"),
        Depends(collection_api.get_and_validate_collection_id),
    ],
    session: SessionDep,
    body: ExportSceneUpdateScopeBody,
) -> ExportSceneUpdateOptionsView:
    """Return the choices for exporting MCAP cuboids as SceneUpdate annotation files."""
    sequence_ids = _scope_sequence_ids(session=session, collection=collection, body=body)
    return ExportSceneUpdateOptionsView(
        sequence_count=len(sequence_ids),
        annotation_collections=[
            AnnotationCollectionOption(
                collection_id=annotation.collection_id,
                name=annotation.name,
                frame_ids=mcap_scene_update_export.export_frame_ids(
                    session=session,
                    sequence_ids=sequence_ids,
                    annotation_collection_id=annotation.collection_id,
                ),
            )
            for annotation in _dataset_annotation_collections(
                session=session, sequence_collection=collection
            )
        ],
        topic=annotation_mcap.DEFAULT_SCENE_UPDATE_TOPIC,
        suffix=_SCENE_UPDATE_DEFAULT_SUFFIX,
        attribute_count=len(
            attribute_resolver.get_all_by_dataset_id(
                session=session, dataset_id=collection.dataset_id
            )
        ),
    )


@export_router.post(
    "/export/scene-update/prepare",
    dependencies=[Depends(authorization.require(action=Action.EXPORT_CREATE))],
)
def export_collection_scene_update_prepare(
    collection: Annotated[
        CollectionTable,
        Path(title="collection Id"),
        Depends(collection_api.get_and_validate_collection_id),
    ],
    session: SessionDep,
    body: ExportSceneUpdatePrepareBody,
    frame_marker: SceneUpdateFrameMarkerDep,
) -> ExportKeyResponse:
    """Write the SceneUpdate annotation files for download and persist their path."""
    sequence_ids = _scope_sequence_ids(session=session, collection=collection, body=body)
    _validate_annotation_collection_id(
        session=session,
        collection=collection,
        annotation_collection_id=body.annotation_collection_id,
    )
    temp_dir = PathlibPath(tempfile.mkdtemp())
    try:
        annotation_dir = temp_dir / _SCENE_UPDATE_DIR_NAME
        annotation_dir.mkdir()
        paths = mcap_scene_update_export.write_annotation_files(
            session=session,
            sequence_ids=sequence_ids,
            annotation_collection_id=body.annotation_collection_id,
            target_frame_id=body.target_frame_id,
            local_dir=annotation_dir,
            topic=body.topic,
            suffix=body.suffix,
            frame_marker=frame_marker,
        )
        # A single file downloads as is, several files download as a zip of the directory.
        export_path = paths[0] if len(paths) == 1 else annotation_dir
        export = export_job_resolver.create(
            session=session, collection_id=collection.collection_id, export_path=str(export_path)
        )
    except Exception:
        shutil.rmtree(temp_dir, ignore_errors=True)
        raise

    return ExportKeyResponse(export_key=export.export_key)


@export_router.post(
    "/export/scene-update/write",
    dependencies=[Depends(authorization.require(action=Action.EXPORT_WRITE))],
)
def export_collection_scene_update_write(
    collection: Annotated[
        CollectionTable,
        Path(title="collection Id"),
        Depends(collection_api.get_and_validate_collection_id),
    ],
    session: SessionDep,
    body: ExportSceneUpdateWriteBody,
    frame_marker: SceneUpdateFrameMarkerDep,
) -> ExportSceneUpdateWriteResponse:
    """Write the SceneUpdate annotation files to an `s3://` prefix or to the recordings' paths."""
    if body.output_uri is not None and _S3_URI_PATTERN.match(body.output_uri) is None:
        raise ExportError(
            "The output location must be an S3 URI with a bucket, e.g. 's3://bucket'."
        )
    sequence_ids = _scope_sequence_ids(session=session, collection=collection, body=body)
    _validate_annotation_collection_id(
        session=session,
        collection=collection,
        annotation_collection_id=body.annotation_collection_id,
    )
    dataset_name = (
        collection_resolver.get_root_collection(
            session=session, collection_id=collection.collection_id
        ).name
        if body.add_dataset_folder
        else None
    )
    # Found before the files are written, so a recording outside a `recordings` folder
    # fails fast.
    label_uris = (
        mcap_scene_update_export.label_uris(
            session=session,
            sequence_ids=sequence_ids,
            suffix=body.suffix,
            dataset_name=dataset_name,
        )
        if body.output_uri is None
        else []
    )
    temp_dir = PathlibPath(tempfile.mkdtemp())
    try:
        paths = mcap_scene_update_export.write_annotation_files(
            session=session,
            sequence_ids=sequence_ids,
            annotation_collection_id=body.annotation_collection_id,
            target_frame_id=body.target_frame_id,
            local_dir=temp_dir,
            topic=body.topic,
            suffix=body.suffix,
            frame_marker=frame_marker,
        )
        if body.output_uri is None:
            mcap_scene_update_export.upload_to_destinations(
                local_paths=paths, destinations=label_uris
            )
            uris = label_uris
        else:
            uris = mcap_scene_update_export.upload(local_paths=paths, output_dir=body.output_uri)
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)
    return ExportSceneUpdateWriteResponse(uris=uris)


@export_router.post(
    "/export/captions/prepare",
    dependencies=[Depends(authorization.require(action=Action.EXPORT_CREATE))],
)
def export_collection_captions_prepare(
    collection: Annotated[
        CollectionTable,
        Path(title="collection Id"),
        Depends(collection_api.get_and_validate_collection_id),
    ],
    session: SessionDep,
    body: ExportCaptionsPrepareBody,
) -> ExportKeyResponse:
    """Generate the captions export and persist its path."""
    samples = _image_samples(
        session=session, collection_id=collection.collection_id, filters=body.image_filter
    )

    temp_dir = PathlibPath(tempfile.mkdtemp())
    output_path = temp_dir / "coco_captions_export.json"
    try:
        image_dataset_export.ImageDatasetExport(
            session=session,
            dataset_id=collection.dataset_id,
            samples=samples,
        ).to_coco_captions(output_json=output_path)
        export = export_job_resolver.create(
            session=session, collection_id=collection.collection_id, export_path=str(output_path)
        )
    except Exception:
        shutil.rmtree(temp_dir, ignore_errors=True)
        raise

    return ExportKeyResponse(export_key=export.export_key)


@export_router.get("/export/download/{export_key}")
def export_download(
    collection: Annotated[
        CollectionTable,
        Path(title="collection Id"),
        Depends(collection_api.get_and_validate_collection_id),
    ],
    session: SessionDep,
    export_key: UUID,
) -> StreamingResponse:
    """Stream the export identified by *export_key*."""
    job = export_job_resolver.get(session=session, export_key=export_key)
    if job is None or job.collection_id != collection.collection_id:
        raise NotFoundError("Export key not found.")

    export_path = PathlibPath(job.export_path)
    if not export_path.exists():
        raise NotFoundError("Export file not found.")
    if export_path.is_dir():
        return StreamingResponse(
            content=_stream_dir_and_cleanup(export_path, session=session, export_key=export_key),
            media_type="application/zip",
            headers={
                "Access-Control-Expose-Headers": "Content-Disposition",
                "Content-Disposition": f"attachment; filename={export_path.name}.zip",
            },
        )
    return StreamingResponse(
        content=_stream_file_and_cleanup(export_path, session=session, export_key=export_key),
        media_type=_media_type_for_path(export_path),
        headers={
            "Access-Control-Expose-Headers": "Content-Disposition",
            "Content-Disposition": f"attachment; filename={export_path.name}",
        },
    )


def _scope_sequence_ids(
    session: Session,
    collection: CollectionTable,
    body: ExportSceneUpdateScopeBody,
) -> list[UUID]:
    """Return the ids of the sequences a SceneUpdate export covers."""
    if collection.sample_type != SampleType.SEQUENCE:
        raise ExportError("SceneUpdate export is only supported for MCAP sequence collections.")
    if body.sequence_id is not None:
        all_ids = mcap_group_sequence_resolver.get_sample_ids(
            session=session, collection_id=collection.collection_id
        )
        if body.sequence_id not in all_ids:
            raise NotFoundError("Sequence not found.")
        return [body.sequence_id]
    return sorted(
        mcap_group_sequence_resolver.get_sample_ids(
            session=session,
            collection_id=collection.collection_id,
            filters=body.mcap_sequence_filter,
        )
    )


def _validate_annotation_collection_id(
    session: Session, collection: CollectionTable, annotation_collection_id: UUID
) -> None:
    """Raise `NotFoundError` if the annotation set does not belong to the collection."""
    annotation_collections = _dataset_annotation_collections(
        session=session, sequence_collection=collection
    )
    if all(
        annotation.collection_id != annotation_collection_id
        for annotation in annotation_collections
    ):
        raise NotFoundError("Annotation source not found.")


def _dataset_annotation_collections(
    session: Session, sequence_collection: CollectionTable
) -> list[CollectionTable]:
    """Return the annotation sets under the GROUP collection of a SEQUENCE collection."""
    for child in sequence_collection.children:
        if child.sample_type == SampleType.GROUP:
            return collection_resolver.get_annotation_collections(
                session=session, parent_collection_id=child.collection_id
            )
    return []


def _generate_annotations_export(
    exporter: image_dataset_export.ImageDatasetExport | video_dataset_export.VideoDatasetExport,
    export_format: ExportFormat,
    annotation_collection_id: UUID | None,
    temp_dir: PathlibPath,
) -> PathlibPath:
    """Run the annotations export and return the output path."""
    if export_format == ExportFormat.CLASSIFICATION_CSV:
        output_path = temp_dir / "classification_export.csv"
        exporter.to_csv_classifications(
            output_csv=output_path,
            annotation_collection_id=annotation_collection_id,
        )
        return output_path
    if not isinstance(exporter, image_dataset_export.ImageDatasetExport):
        raise ValueError(f"Export format '{export_format.value}' is only supported for images.")
    if export_format == ExportFormat.OBJECT_DETECTION_COCO:
        output_path = temp_dir / "coco_export.json"
        exporter.to_coco_object_detections(
            output_json=output_path,
            annotation_collection_id=annotation_collection_id,
        )
        return output_path
    if export_format == ExportFormat.OBJECT_DETECTION_YOLO:
        output_path = temp_dir / "yolo"
        exporter.to_yolo_object_detections(
            output_folder=output_path,
            annotation_collection_id=annotation_collection_id,
        )
        return output_path
    if export_format == ExportFormat.SEGMENTATION_MASK_COCO:
        output_path = temp_dir / "coco_instance_segmentation_export.json"
        exporter.to_coco_instance_segmentation(
            output_json=output_path,
            annotation_collection_id=annotation_collection_id,
        )
        return output_path
    if export_format == ExportFormat.INSTANCE_SEGMENTATION_YOLO:
        output_path = temp_dir / "yolo_instance_segmentation"
        exporter.to_yolo_instance_segmentation(
            output_folder=output_path,
            annotation_collection_id=annotation_collection_id,
        )
        return output_path
    if export_format == ExportFormat.PASCAL_VOC:
        output_path = temp_dir / "pascalvoc"
        exporter.to_pascalvoc_segmentation_mask(
            output_folder=output_path,
            annotation_collection_id=annotation_collection_id,
        )
        return output_path
    raise ValueError(f"Export format '{export_format.value}' is not supported for this endpoint.")


def _annotations_exporter(
    collection: CollectionTable,
    session: Session,
    image_filter: ImageFilter | None = None,
    video_filter: VideoFilter | None = None,
) -> image_dataset_export.ImageDatasetExport | video_dataset_export.VideoDatasetExport:
    """Create the annotations exporter and apply the collection's active filter."""
    if collection.sample_type == SampleType.VIDEO:
        return video_dataset_export.VideoDatasetExport(
            session=session,
            samples=_video_samples(
                session=session, collection_id=collection.collection_id, filters=video_filter
            ),
        )
    return image_dataset_export.ImageDatasetExport(
        session=session,
        dataset_id=collection.dataset_id,
        samples=_image_samples(
            session=session, collection_id=collection.collection_id, filters=image_filter
        ),
    )


def _image_samples(
    session: Session, collection_id: UUID, filters: ImageFilter | None
) -> list[ImageSample]:
    sample_ids = (
        None if filters is None else filters.build_sample_ids_query(collection_id=collection_id)
    )
    images = dataset_query_service.get_images(
        session=session, collection_id=collection_id, query=SqlSampleQuery(sample_ids=sample_ids)
    )
    records = sample_records.to_image_records(session=session, rows=images, include=[])
    return [ImageSample(record=record) for record in records]


def _video_samples(
    session: Session, collection_id: UUID, filters: VideoFilter | None
) -> list[VideoSample]:
    sample_ids = (
        None if filters is None else filters.build_sample_ids_query(collection_id=collection_id)
    )
    videos = dataset_query_service.get_videos(
        session=session, collection_id=collection_id, query=SqlSampleQuery(sample_ids=sample_ids)
    )
    records = sample_records.to_records(session=session, rows=videos, include=[])
    return [VideoSample(record=cast(VideoSampleRecord, record)) for record in records]


def _stream_file_and_cleanup(
    export_path: PathlibPath,
    session: Session,
    export_key: UUID,
) -> Generator[bytes, None, None]:
    """Stream a file, remove it, and delete the DB row afterwards."""
    try:
        with export_path.open("rb") as file:
            while chunk := file.read(_STREAM_CHUNK_SIZE_BYTES):
                yield chunk
    finally:
        export_path.unlink(missing_ok=True)
        try:
            export_job_resolver.delete(session=session, export_key=export_key)
        except Exception as exc:
            logger.error(
                "Failed to delete export job %s from database: %s", export_key, exc, exc_info=True
            )


def _stream_dir_and_cleanup(
    dir_path: PathlibPath,
    session: Session,
    export_key: UUID,
) -> Generator[bytes, None, None]:
    """Zip the export directory, stream the archive, remove both, and delete the DB row."""
    try:
        archive_path = PathlibPath(
            shutil.make_archive(
                base_name=str(dir_path),
                format="zip",
                root_dir=dir_path.parent,
                base_dir=dir_path.name,
            )
        )
    except Exception:
        shutil.rmtree(dir_path, ignore_errors=True)
        try:
            export_job_resolver.delete(session=session, export_key=export_key)
        except Exception as exc:
            logger.error(
                "Failed to delete export job %s from database: %s", export_key, exc, exc_info=True
            )
        raise
    shutil.rmtree(dir_path, ignore_errors=True)
    yield from _stream_file_and_cleanup(
        export_path=archive_path, session=session, export_key=export_key
    )


def _media_type_for_path(path: PathlibPath) -> str:
    if path.suffix == ".csv":
        return "text/csv"
    if path.suffix == ".json":
        return "application/json"
    if path.suffix == ".txt":
        return "text/plain"
    return "application/octet-stream"
