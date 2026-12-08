"""Selection of the samples that an auto-labeling request labels."""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from sqlmodel import Session

from lightly_studio.errors import NotFoundError
from lightly_studio.models.auto_label import AutoLabelEstimate
from lightly_studio.models.auto_label_request import AutoLabelRequest
from lightly_studio.models.collection import CollectionTable, SampleType
from lightly_studio.plugins.operator_context import AnyFilter
from lightly_studio.resolvers import (
    annotation_collection_coverage_resolver,
    collection_resolver,
    image_resolver,
    video_frame_resolver,
)
from lightly_studio.resolvers.image_filter import ImageFilter
from lightly_studio.resolvers.sample_resolver.sample_filter import SampleFilter
from lightly_studio.resolvers.video_frame_resolver.video_frame_filter import VideoFrameFilter


@dataclass(frozen=True)
class SampleSelection:
    """The samples of an auto-labeling request.

    Attributes:
        dataset_id: The dataset of the collection.
        matched_sample_ids: The samples that match the filter.
        covered_sample_ids: The matching samples that the annotation source covers.
        sample_ids_to_label: The matching samples to label, sorted. Without `relabel`, the
            covered samples are not in the list.
    """

    dataset_id: UUID
    matched_sample_ids: set[UUID]
    covered_sample_ids: set[UUID]
    sample_ids_to_label: list[UUID]


def select_samples(session: Session, request: AutoLabelRequest) -> SampleSelection:
    """Return the samples that match the request and the samples to label.

    Raises:
        NotFoundError: If the collection does not exist.
        ValueError: If the collection has no images or video frames, or if the filter
            does not fit the collection.
    """
    collection = collection_resolver.get_by_id(session=session, collection_id=request.collection_id)
    if collection is None:
        raise NotFoundError(f"Collection {request.collection_id} not found.")
    matched_sample_ids = _get_matched_sample_ids(
        session=session, collection=collection, context_filter=request.context_filter
    )
    covered_sample_ids = matched_sample_ids & _get_covered_sample_ids(
        session=session,
        collection_id=request.collection_id,
        annotation_source=request.annotation_source,
    )
    sample_ids_to_label = (
        matched_sample_ids if request.relabel else matched_sample_ids - covered_sample_ids
    )
    return SampleSelection(
        dataset_id=collection.dataset_id,
        matched_sample_ids=matched_sample_ids,
        covered_sample_ids=covered_sample_ids,
        sample_ids_to_label=sorted(sample_ids_to_label),
    )


def estimate_auto_label(session: Session, request: AutoLabelRequest) -> AutoLabelEstimate:
    """Return the number of matching, covered and to-be-labeled samples of the request.

    Raises:
        NotFoundError: If the collection does not exist.
        ValueError: If the collection has no images or video frames, or if the filter
            does not fit the collection.
    """
    selection = select_samples(session=session, request=request)
    return AutoLabelEstimate(
        matched_samples=len(selection.matched_sample_ids),
        covered_samples=len(selection.covered_sample_ids),
        samples_to_label=len(selection.sample_ids_to_label),
    )


def _get_matched_sample_ids(
    session: Session, collection: CollectionTable, context_filter: AnyFilter | None
) -> set[UUID]:
    if collection.sample_type == SampleType.IMAGE:
        return image_resolver.get_sample_ids(
            session=session,
            collection_id=collection.collection_id,
            filters=_to_image_filter(context_filter=context_filter),
        )
    if collection.sample_type == SampleType.VIDEO_FRAME:
        return video_frame_resolver.get_sample_ids(
            session=session,
            collection_id=collection.collection_id,
            filters=_to_video_frame_filter(context_filter=context_filter),
        )
    raise ValueError(
        f"Auto-labeling supports images and video frames, not {collection.sample_type.value}."
    )


def _to_image_filter(context_filter: AnyFilter | None) -> ImageFilter | None:
    if context_filter is None or isinstance(context_filter, ImageFilter):
        return context_filter
    if isinstance(context_filter, SampleFilter):
        return ImageFilter(sample_filter=context_filter)
    raise ValueError(f"A filter of type {context_filter.filter_type!r} cannot select images.")


def _to_video_frame_filter(context_filter: AnyFilter | None) -> VideoFrameFilter | None:
    if context_filter is None or isinstance(context_filter, VideoFrameFilter):
        return context_filter
    if isinstance(context_filter, SampleFilter):
        return VideoFrameFilter(sample_filter=context_filter)
    raise ValueError(f"A filter of type {context_filter.filter_type!r} cannot select video frames.")


def _get_covered_sample_ids(
    session: Session, collection_id: UUID, annotation_source: str
) -> set[UUID]:
    source = collection_resolver.get_annotation_source_by_name(
        session=session, dataset_collection_id=collection_id, name=annotation_source
    )
    if source is None:
        return set()
    return set(
        annotation_collection_coverage_resolver.list_by_collection_id(
            session=session, annotation_collection_id=source.collection_id
        )
    )
