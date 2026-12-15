"""Annotation transport that calls the v1 REST API."""

from __future__ import annotations

import dataclasses
import itertools
from collections.abc import Sequence
from uuid import UUID

import httpx

from lightly_studio.errors import AnnotationSourceInUseError
from lightly_studio.models.annotation.annotation_base import AnnotationCreate, AnnotationView
from lightly_studio.models.annotation.annotation_requests import (
    MAX_ANNOTATIONS_PER_REQUEST,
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
from lightly_studio.models.annotation.object_track import ObjectTrackCreate
from lightly_studio.models.annotation.polygon import Polygons
from lightly_studio.models.annotation_label import (
    MAX_LABEL_NAMES_PER_REQUEST,
    AnnotationLabelGetOrCreateRequest,
    AnnotationLabelGetOrCreateResponse,
    AnnotationLabelView,
)
from lightly_studio.models.tag import MAX_SAMPLE_IDS_PER_REQUEST
from lightly_studio.resolvers.annotation_resolver.update_bounding_box import BoundingBoxCoordinates
from lightly_studio.transport.remote import http_requests
from lightly_studio.utils import batching


class HttpAnnotationTransport:
    """Implements `AnnotationTransport` over HTTP. Writes send one request per batch."""

    def __init__(self, client: httpx.Client) -> None:
        """Create the transport with an HTTP client for the Studio backend."""
        self._client = client

    def get_or_create_labels(
        self, dataset_id: UUID, label_names: Sequence[str]
    ) -> list[AnnotationLabelView]:
        """Get annotation classes by name. Create the classes that do not exist.

        Returns one class for each distinct name, in the order of `label_names`.
        """
        labels: list[AnnotationLabelView] = []
        unique_names = list(dict.fromkeys(label_names))
        for batch in batching.batched(items=unique_names, batch_size=MAX_LABEL_NAMES_PER_REQUEST):
            body = http_requests.post(
                client=self._client,
                path=f"/datasets/{dataset_id}/annotation_labels:getOrCreate",
                body=AnnotationLabelGetOrCreateRequest(label_names=batch).model_dump(mode="json"),
            )
            labels.extend(AnnotationLabelGetOrCreateResponse.model_validate(body).labels)
        return labels

    def get_by_sample_ids(self, sample_ids: Sequence[UUID]) -> list[AnnotationView]:
        """Get the annotations of samples."""
        return self._batch_get(sample_ids=sample_ids, annotation_source_id=None)

    def get_by_sample_ids_and_collection(
        self, sample_ids: Sequence[UUID], annotation_collection_id: UUID
    ) -> list[AnnotationView]:
        """Get the annotations of samples that are in one annotation collection."""
        annotations = self._batch_get(
            sample_ids=sample_ids, annotation_source_id=annotation_collection_id
        )
        # An older server ignores the filter and returns all annotation sources.
        return [
            annotation
            for annotation in annotations
            if annotation.annotation_collection_id == annotation_collection_id
        ]

    def get_covered_sequence_ids(self, annotation_collection_id: UUID) -> list[UUID]:
        """Get the IDs of the sequences that have groups covered by the annotation collection.

        The order is not defined.
        """
        body = http_requests.get(
            client=self._client,
            path=f"/annotation_sources/{annotation_collection_id}/covered_sequence_ids",
        )
        return [UUID(sequence_id) for sequence_id in body]

    def create(
        self,
        parent_collection_id: UUID,
        annotations: Sequence[AnnotationCreate],
        collection_name: str | None,
        covered_sample_ids: Sequence[UUID],
    ) -> list[UUID]:
        """Add annotations to samples. Mark the evaluation runs of their source stale.

        A failed batch keeps the annotations of the earlier batches.
        """
        annotation_batches = batching.batched(
            items=annotations, batch_size=MAX_ANNOTATIONS_PER_REQUEST
        )
        covered_batches = batching.batched(
            items=covered_sample_ids, batch_size=MAX_SAMPLE_IDS_PER_REQUEST
        )
        batch_pairs: list[tuple[list[AnnotationCreate], list[UUID]]] = list(
            itertools.zip_longest(annotation_batches, covered_batches, fillvalue=[])
        )
        annotation_ids: list[UUID] = []
        # One request without annotations still creates the annotation collection.
        for annotation_batch, covered_batch in batch_pairs or [([], [])]:
            request = AnnotationCreateRequest(
                annotations=annotation_batch,
                collection_name=collection_name,
                covered_sample_ids=covered_batch,
            )
            body = http_requests.post(
                client=self._client,
                path=f"/collections/{parent_collection_id}/annotations:create",
                body=request.model_dump(mode="json"),
            )
            annotation_ids.extend(AnnotationCreateResponse.model_validate(body).annotation_ids)
        return annotation_ids

    def update_bounding_box(
        self, annotation_id: UUID, bounding_box: BoundingBoxCoordinates
    ) -> None:
        """Replace the bounding box of an annotation. Mark the evaluation runs stale."""
        request = AnnotationBoundingBoxUpdateRequest(**dataclasses.asdict(bounding_box))
        http_requests.post(
            client=self._client,
            path=f"/annotations/{annotation_id}:updateBoundingBox",
            body=request.model_dump(mode="json"),
        )

    def update_segmentation_mask(
        self, annotation_id: UUID, segmentation_mask: Sequence[int]
    ) -> None:
        """Replace the segmentation mask of an annotation. Mark the evaluation runs stale."""
        request = AnnotationSegmentationMaskUpdateRequest(segmentation_mask=list(segmentation_mask))
        http_requests.post(
            client=self._client,
            path=f"/annotations/{annotation_id}:updateSegmentationMask",
            body=request.model_dump(mode="json"),
        )

    def update_polygons(self, annotation_id: UUID, polygons: Polygons) -> None:
        """Replace the polygons of an annotation. Mark the evaluation runs stale."""
        http_requests.post(
            client=self._client,
            path=f"/annotations/{annotation_id}:updatePolygons",
            body=AnnotationPolygonsUpdateRequest(polygons=polygons).model_dump(mode="json"),
        )

    def delete(self, annotation_ids: Sequence[UUID]) -> None:
        """Delete annotations by ID. A batch with a missing annotation deletes nothing.

        Raises:
            httpx.HTTPStatusError: If an annotation does not exist.
        """
        unique_ids = list(dict.fromkeys(annotation_ids))
        for batch in batching.batched(items=unique_ids, batch_size=MAX_ANNOTATIONS_PER_REQUEST):
            http_requests.post(
                client=self._client,
                path="/annotations:delete",
                body=AnnotationDeleteRequest(annotation_ids=batch).model_dump(mode="json"),
            )

    def delete_annotation_source(
        self, dataset_collection_id: UUID, annotation_source_id: UUID
    ) -> int:
        """Delete an annotation source, all its annotations and their captions.

        Raises:
            httpx.HTTPStatusError: If the annotation source does not exist.
            AnnotationSourceInUseError: If evaluation runs, export jobs or child collections
                use the annotation source.
        """
        try:
            body = http_requests.post(
                client=self._client,
                path=(
                    f"/collections/{dataset_collection_id}"
                    f"/annotation_sources/{annotation_source_id}:delete"
                ),
                body=None,
            )
        except httpx.HTTPStatusError as error:
            if error.response.status_code != httpx.codes.CONFLICT:
                raise
            raise AnnotationSourceInUseError(error.response.json()["error"]) from error
        return AnnotationSourceDeleteResponse.model_validate(body).deleted_annotation_count

    def delete_empty_object_tracks(self, object_track_ids: Sequence[UUID]) -> int:
        """Delete empty object tracks. Not supported over HTTP yet."""
        raise NotImplementedError("Object tracks over HTTP are not supported yet.")

    def get_free_object_track_numbers(self, dataset_id: UUID, count: int) -> list[int]:
        """Get free object track numbers. Not supported over HTTP yet."""
        raise NotImplementedError("Object tracks over HTTP are not supported yet.")

    def create_object_tracks(self, tracks: Sequence[ObjectTrackCreate]) -> list[UUID]:
        """Add object tracks. Not supported over HTTP yet."""
        raise NotImplementedError("Object tracks over HTTP are not supported yet.")

    def _batch_get(
        self, sample_ids: Sequence[UUID], annotation_source_id: UUID | None
    ) -> list[AnnotationView]:
        """Get the annotations of samples. None gets the annotations of all sources."""
        annotations: list[AnnotationView] = []
        unique_ids = list(dict.fromkeys(sample_ids))
        for batch in batching.batched(items=unique_ids, batch_size=MAX_SAMPLE_IDS_PER_REQUEST):
            request = AnnotationBatchGetRequest(
                parent_sample_ids=batch, annotation_source_id=annotation_source_id
            )
            body = http_requests.post(
                client=self._client,
                path="/annotations:batchGet",
                body=request.model_dump(mode="json"),
            )
            annotations.extend(AnnotationBatchGetResponse.model_validate(body).annotations)
        return annotations
