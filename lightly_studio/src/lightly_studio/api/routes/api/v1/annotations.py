"""v1 routes for annotations and annotation sources."""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

from fastapi import APIRouter, Depends
from sqlmodel import Session

from lightly_studio.api.dependencies import annotation_listener, authorization
from lightly_studio.api.dependencies.annotation_listener import AnnotationListenerDep
from lightly_studio.api.dependencies.authorization import Action
from lightly_studio.api.dependencies.sample_write_check import SampleWriteGuardDep
from lightly_studio.api.routes.api.status import HTTP_STATUS_CREATED, HTTP_STATUS_NO_CONTENT
from lightly_studio.api.routes.api.v1 import collections
from lightly_studio.database.db_manager import SessionDep
from lightly_studio.models.annotation.annotation_base import (
    AnnotationBaseTable,
    AnnotationCreate,
    AnnotationView,
)
from lightly_studio.models.annotation.annotation_requests import (
    AnnotationBatchGetRequest,
    AnnotationBatchGetResponse,
    AnnotationBoundingBoxUpdateRequest,
    AnnotationCreateRequest,
    AnnotationCreateResponse,
    AnnotationDeleteRequest,
    AnnotationPolygonsUpdateRequest,
    AnnotationSegmentationMaskUpdateRequest,
    AnnotationSourceDeleteResponse,
)
from lightly_studio.models.validation_report import ValidateAnnotationsBody, ValidationReport
from lightly_studio.resolvers import (
    annotation_collection_coverage_resolver,
    annotation_label_resolver,
    annotation_resolver,
    object_track_resolver,
)
from lightly_studio.resolvers.annotation_resolver import parent_track_lookup
from lightly_studio.resolvers.annotation_resolver.update_bounding_box import BoundingBoxCoordinates
from lightly_studio.services import (
    annotation_source_service,
    annotations_service,
    attribute_service,
    validation_service,
)

annotations_router = APIRouter()


@annotations_router.post("/annotations:batchGet", response_model=AnnotationBatchGetResponse)
def v1_batch_get_annotations(
    session: SessionDep, request: AnnotationBatchGetRequest
) -> AnnotationBatchGetResponse:
    """Get the annotations of samples, optionally of one annotation source only."""
    annotations = _get_annotations(session=session, request=request)
    parent_track_class_names = parent_track_lookup.fetch_parent_track_class_names(
        session=session, annotations=annotations
    )
    return AnnotationBatchGetResponse(
        annotations=[
            AnnotationView.from_annotation_table(
                annotation=annotation, parent_track_class_names=parent_track_class_names
            )
            for annotation in annotations
        ]
    )


@annotations_router.post(
    "/collections/{collection_id}/annotations:create",
    status_code=HTTP_STATUS_CREATED,
    response_model=AnnotationCreateResponse,
    dependencies=[Depends(authorization.require(action=Action.ANNOTATION_WRITE))],
)
def v1_create_annotations(
    session: SessionDep,
    collection_id: UUID,
    request: AnnotationCreateRequest,
    listener: AnnotationListenerDep,
    write_guard: SampleWriteGuardDep,
) -> AnnotationCreateResponse:
    """Add annotations with their attribute values. Mark the evaluation runs of the source stale."""
    collection = collections.get_collection(session=session, collection_id=collection_id)
    parent_sample_ids = [annotation.parent_sample_id for annotation in request.annotations]
    changed_sample_ids = parent_sample_ids + request.covered_sample_ids
    collections.validate_samples_in_collection(
        session=session,
        collection_id=collection_id,
        sample_ids=changed_sample_ids,
    )
    write_guard.check_samples(action=Action.ANNOTATION_WRITE, sample_ids=changed_sample_ids)
    _validate_labels_in_dataset(
        session=session, dataset_id=collection.dataset_id, annotations=request.annotations
    )
    _validate_object_tracks_in_dataset(
        session=session, dataset_id=collection.dataset_id, annotations=request.annotations
    )
    attribute_service.validate_values_of_annotations(
        session=session,
        dataset_id=collection.dataset_id,
        values_by_annotation=[annotation.attribute_values for annotation in request.annotations],
    )
    annotation_ids = annotations_service.create_annotations(
        session=session,
        parent_collection_id=collection_id,
        annotations=request.annotations,
        collection_name=request.collection_name,
        covered_sample_ids=request.covered_sample_ids,
    )
    annotation_listener.notify(listener=listener, session=session, sample_ids=parent_sample_ids)
    return AnnotationCreateResponse(annotation_ids=annotation_ids)


@annotations_router.post(
    "/annotations:delete",
    status_code=HTTP_STATUS_NO_CONTENT,
    dependencies=[Depends(authorization.require(action=Action.ANNOTATION_WRITE))],
)
def v1_delete_annotations(
    session: SessionDep,
    request: AnnotationDeleteRequest,
    listener: AnnotationListenerDep,
    write_guard: SampleWriteGuardDep,
) -> None:
    """Delete annotations by ID. Delete nothing and give status 404 if an annotation is missing."""
    write_guard.check_annotations(annotation_ids=request.annotation_ids)
    with annotation_listener.notify_on_success(
        listener=listener, session=session, annotation_ids=request.annotation_ids
    ):
        annotations_service.delete_annotations(
            session=session, annotation_ids=request.annotation_ids
        )


@annotations_router.post(
    "/annotations/{annotation_id}:updateBoundingBox",
    status_code=HTTP_STATUS_NO_CONTENT,
    dependencies=[Depends(authorization.require(action=Action.ANNOTATION_WRITE))],
)
def v1_update_bounding_box(
    session: SessionDep,
    annotation_id: UUID,
    request: AnnotationBoundingBoxUpdateRequest,
    listener: AnnotationListenerDep,
    write_guard: SampleWriteGuardDep,
) -> None:
    """Replace the bounding box of an annotation. Mark the evaluation runs stale."""
    write_guard.check_annotations(annotation_ids=[annotation_id])
    with annotation_listener.notify_on_success(
        listener=listener, session=session, annotation_ids=[annotation_id]
    ):
        annotations_service.update_annotation_bounding_box(
            session=session,
            annotation_id=annotation_id,
            bounding_box=BoundingBoxCoordinates(**request.model_dump()),
        )


@annotations_router.post(
    "/annotations/{annotation_id}:updateSegmentationMask",
    status_code=HTTP_STATUS_NO_CONTENT,
    dependencies=[Depends(authorization.require(action=Action.ANNOTATION_WRITE))],
)
def v1_update_segmentation_mask(
    session: SessionDep,
    annotation_id: UUID,
    request: AnnotationSegmentationMaskUpdateRequest,
    listener: AnnotationListenerDep,
    write_guard: SampleWriteGuardDep,
) -> None:
    """Replace the segmentation mask of an annotation. Mark the evaluation runs stale."""
    write_guard.check_annotations(annotation_ids=[annotation_id])
    with annotation_listener.notify_on_success(
        listener=listener, session=session, annotation_ids=[annotation_id]
    ):
        annotations_service.update_segmentation_mask(
            session=session,
            annotation_id=annotation_id,
            segmentation_mask=request.segmentation_mask,
        )


@annotations_router.post(
    "/annotations/{annotation_id}:updatePolygons",
    status_code=HTTP_STATUS_NO_CONTENT,
    dependencies=[Depends(authorization.require(action=Action.ANNOTATION_WRITE))],
)
def v1_update_polygons(
    session: SessionDep,
    annotation_id: UUID,
    request: AnnotationPolygonsUpdateRequest,
    listener: AnnotationListenerDep,
    write_guard: SampleWriteGuardDep,
) -> None:
    """Replace the polygons of an annotation. Mark the evaluation runs stale."""
    write_guard.check_annotations(annotation_ids=[annotation_id])
    with annotation_listener.notify_on_success(
        listener=listener, session=session, annotation_ids=[annotation_id]
    ):
        annotations_service.update_annotation_polygons(
            session=session, annotation_id=annotation_id, polygons=request.polygons
        )


@annotations_router.post(
    "/collections/{collection_id}/annotation_sources/{annotation_source_id}:delete",
    response_model=AnnotationSourceDeleteResponse,
    dependencies=[Depends(authorization.require(action=Action.COLLECTION_DELETE))],
)
def v1_delete_annotation_source(
    session: SessionDep, collection_id: UUID, annotation_source_id: UUID
) -> AnnotationSourceDeleteResponse:
    """Delete an annotation source, all its annotations and their captions.

    An unknown annotation source gives status 404. An annotation source that evaluation runs,
    export jobs or child collections use gives status 409.
    """
    deleted_count = annotation_source_service.delete_annotation_source(
        session=session,
        dataset_collection_id=collection_id,
        annotation_source_id=annotation_source_id,
    )
    return AnnotationSourceDeleteResponse(deleted_annotation_count=deleted_count)


@annotations_router.get(
    "/annotation_sources/{annotation_source_id}/covered_sequence_ids", response_model=list[UUID]
)
def v1_get_covered_sequence_ids(session: SessionDep, annotation_source_id: UUID) -> list[UUID]:
    """Get the IDs of the sequences that have groups covered by the annotation source.

    The order is not defined. An unknown annotation source gives an empty list.
    """
    return list(
        annotation_collection_coverage_resolver.sequence_sample_ids(
            session=session, annotation_collection_id=annotation_source_id
        )
    )


@annotations_router.post(
    "/collections/{collection_id}/annotations:validate", response_model=ValidationReport
)
def v1_validate_annotations(
    session: SessionDep, collection_id: UUID, body: ValidateAnnotationsBody
) -> ValidationReport:
    """Check the object-detection annotations of the matching image samples.

    A collection that does not exist gives status 404. A collection that is not an image
    collection, or an annotation source that does not exist or has annotations other than
    object-detection boxes, gives status 400.
    """
    collections.get_collection(session=session, collection_id=collection_id)
    return validation_service.validate_matching_images(
        session=session,
        collection_id=collection_id,
        request=body.request,
        limit=body.limit,
        annotation_source=body.annotation_source,
    )


def _get_annotations(
    session: Session, request: AnnotationBatchGetRequest
) -> Sequence[AnnotationBaseTable]:
    """Get the annotations of the requested samples and annotation source."""
    if request.annotation_source_id is None:
        return annotation_resolver.get_all_by_parent_sample_ids(
            session=session,
            parent_sample_ids=request.parent_sample_ids,
            load_view_relationships=True,
        )
    return annotation_resolver.get_all_by_parent_sample_ids_and_annotation_collection_id(
        session=session,
        parent_sample_ids=request.parent_sample_ids,
        annotation_collection_id=request.annotation_source_id,
        load_view_relationships=True,
    )


def _validate_labels_in_dataset(
    session: Session, dataset_id: UUID, annotations: Sequence[AnnotationCreate]
) -> None:
    """Make sure that all annotation classes exist and are in the dataset.

    Raises:
        ValueError: If an annotation class does not exist or is in a different dataset.
    """
    label_ids = list(dict.fromkeys(annotation.annotation_label_id for annotation in annotations))
    labels = annotation_label_resolver.get_by_ids(session=session, ids=label_ids)
    has_all_labels = len(labels) == len(label_ids)
    if not has_all_labels or any(label.dataset_id != dataset_id for label in labels):
        raise ValueError("An annotation class does not exist or is not in the dataset.")


def _validate_object_tracks_in_dataset(
    session: Session, dataset_id: UUID, annotations: Sequence[AnnotationCreate]
) -> None:
    """Make sure that all object tracks exist and are in the dataset.

    Raises:
        ValueError: If an object track does not exist or is in a different dataset.
    """
    track_ids = list(
        dict.fromkeys(
            annotation.object_track_id
            for annotation in annotations
            if annotation.object_track_id is not None
        )
    )
    tracks = object_track_resolver.get_by_ids(session=session, object_track_ids=track_ids)
    has_all_tracks = len(tracks) == len(track_ids)
    if not has_all_tracks or any(track.dataset_id != dataset_id for track in tracks):
        raise ValueError("An object track does not exist or is not in the dataset.")
