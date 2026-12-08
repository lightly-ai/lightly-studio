"""Auto-labeling: label many samples with a labeling model or SAM3 and save the annotations."""

from __future__ import annotations

import logging
from collections.abc import Sequence
from concurrent.futures import Executor, ThreadPoolExecutor
from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from sqlmodel import Session

from lightly_studio.assisted_labeling import (
    fal_sam3_provider,
    labeling_model_lookup,
    remote_runner_cache,
)
from lightly_studio.assisted_labeling.provider import ProviderImage
from lightly_studio.assisted_labeling.remote_runner_cache import RemoteLabelingModelConfig
from lightly_studio.database import db_manager
from lightly_studio.errors import NotFoundError
from lightly_studio.jobs.job_function import ProgressCallback
from lightly_studio.models.annotation.annotation_base import AnnotationCreate, AnnotationType
from lightly_studio.models.auto_label import AutoLabelResult, ModelLabeler, Sam3Labeler
from lightly_studio.models.auto_label_request import AutoLabelRequest
from lightly_studio.resolvers import (
    annotation_label_resolver,
    annotation_resolver,
    collection_resolver,
    labeling_model_resolver,
)
from lightly_studio.services import annotations_service, assisted_labeling_service
from lightly_studio.services.auto_label_service import select_samples
from lightly_studio.services.auto_label_service.chunk_labelers import (
    AutoLabelAnnotation,
    ImageAnnotations,
    ModelChunkLabeler,
    Sam3ChunkLabeler,
)
from lightly_studio.utils import batching

logger = logging.getLogger(__name__)

# Each chunk is one database commit, so a failed job keeps the finished chunks
CHUNK_SIZE = 16
SAM3_MAX_WORKERS = 8


class ChunkLabeler(Protocol):
    """Predicts the annotations of a chunk of images."""

    def label(self, images: Sequence[ProviderImage]) -> list[ImageAnnotations]:
        """Return the annotations of each image, in the order of `images`."""


@dataclass(frozen=True)
class _ChunkCounts:
    labeled_samples: int
    failed_samples: int
    created_annotations: int


def run_auto_label(request: AutoLabelRequest, report_progress: ProgressCallback) -> AutoLabelResult:
    """Label the matching samples that the annotation source does not cover yet.

    With `request.relabel`, also label the covered samples again and replace their annotations
    in the annotation source. Each chunk of samples is saved before the next chunk starts. A
    sample that the model cannot label keeps its state: uncovered, or its old annotations.

    Args:
        request: The auto-labeling request.
        report_progress: Gets the number of processed samples after each chunk.

    Raises:
        NotFoundError: If the collection or the labeling model does not exist.
        ValueError: If the collection has no images or video frames, or if the filter
            does not fit the collection.
        ProviderUnavailableError: If the model or SAM3 cannot run now.
    """
    with db_manager.session() as session:
        selection = select_samples.select_samples(session=session, request=request)
        saved_models = _load_saved_models(session=session, dataset_id=selection.dataset_id)
    total = len(selection.sample_ids_to_label)
    report_progress(current=0, total=total)
    chunk_counts: list[_ChunkCounts] = []
    with ThreadPoolExecutor(
        max_workers=SAM3_MAX_WORKERS, thread_name_prefix="auto_label"
    ) as executor:
        labeler = _create_labeler(request=request, saved_models=saved_models, executor=executor)
        for sample_ids in batching.batched(selection.sample_ids_to_label, batch_size=CHUNK_SIZE):
            chunk_counts.append(
                _label_chunk(
                    request=request,
                    dataset_id=selection.dataset_id,
                    labeler=labeler,
                    sample_ids=sample_ids,
                )
            )
            processed = sum(c.labeled_samples + c.failed_samples for c in chunk_counts)
            report_progress(current=processed, total=total)
    return AutoLabelResult(
        labeled_samples=sum(c.labeled_samples for c in chunk_counts),
        failed_samples=sum(c.failed_samples for c in chunk_counts),
        skipped_samples=len(selection.matched_sample_ids) - total,
        created_annotations=sum(c.created_annotations for c in chunk_counts),
    )


def _create_labeler(
    request: AutoLabelRequest,
    saved_models: Sequence[RemoteLabelingModelConfig],
    executor: Executor,
) -> ChunkLabeler:
    labeler = request.labeler
    if isinstance(labeler, ModelLabeler):
        return ModelChunkLabeler(
            runner=labeling_model_lookup.get_runner(
                model_id=labeler.model_id, saved_models=saved_models
            ),
            threshold=labeler.threshold,
            class_names=labeler.class_names,
        )
    return _create_sam3_labeler(
        labeler=labeler, collection_id=request.collection_id, executor=executor
    )


def _create_sam3_labeler(
    labeler: Sam3Labeler, collection_id: UUID, executor: Executor
) -> Sam3ChunkLabeler:
    return Sam3ChunkLabeler(
        provider=fal_sam3_provider.get_provider(),
        executor=executor,
        collection_id=collection_id,
        prompts=labeler.prompts,
        threshold=labeler.threshold,
        max_instances=labeler.max_instances,
        boxes_only=labeler.boxes_only,
    )


def _label_chunk(
    request: AutoLabelRequest,
    dataset_id: UUID,
    labeler: ChunkLabeler,
    sample_ids: Sequence[UUID],
) -> _ChunkCounts:
    images = _load_images(collection_id=request.collection_id, sample_ids=sample_ids)
    labeled_images = [
        (image, annotations)
        for image, annotations in zip(images, labeler.label(images=images))
        if annotations is not None
    ]
    created_annotations = 0
    if labeled_images:
        with db_manager.session() as session:
            if request.relabel:
                _delete_source_annotations(
                    session=session,
                    request=request,
                    sample_ids=[image.sample_id for image, _ in labeled_images],
                )
            created_annotations = _save(
                session=session,
                request=request,
                dataset_id=dataset_id,
                labeled_images=labeled_images,
            )
    return _ChunkCounts(
        labeled_samples=len(labeled_images),
        failed_samples=len(sample_ids) - len(labeled_images),
        created_annotations=created_annotations,
    )


def _load_images(collection_id: UUID, sample_ids: Sequence[UUID]) -> list[ProviderImage]:
    """Return the images that can be loaded. The image bytes load later, on first read."""
    images = []
    with db_manager.session() as session:
        for sample_id in sample_ids:
            try:
                images.append(
                    assisted_labeling_service.load_provider_image(
                        session=session, collection_id=collection_id, sample_id=sample_id
                    )
                )
            except NotFoundError:
                logger.exception("Sample %s cannot be loaded for auto-labeling.", sample_id)
    return images


def _save(
    session: Session,
    request: AutoLabelRequest,
    dataset_id: UUID,
    labeled_images: Sequence[tuple[ProviderImage, list[AutoLabelAnnotation]]],
) -> int:
    """Save the annotations and cover the labeled samples. Return the number of annotations."""
    class_names = sorted(
        {annotation.class_name for _, annotations in labeled_images for annotation in annotations}
    )
    labels = annotation_label_resolver.get_or_create_by_names(
        session=session, dataset_id=dataset_id, label_names=class_names
    )
    label_ids = {label.annotation_label_name: label.annotation_label_id for label in labels}
    annotation_creates = [
        _to_annotation_create(
            annotation=annotation,
            annotation_label_id=label_ids[annotation.class_name],
            parent_sample_id=image.sample_id,
        )
        for image, annotations in labeled_images
        for annotation in annotations
    ]
    annotation_ids = annotations_service.create_annotations(
        session=session,
        parent_collection_id=request.collection_id,
        annotations=annotation_creates,
        collection_name=request.annotation_source,
        covered_sample_ids=[image.sample_id for image, _ in labeled_images],
    )
    return len(annotation_ids)


def _delete_source_annotations(
    session: Session, request: AutoLabelRequest, sample_ids: Sequence[UUID]
) -> None:
    """Delete the annotations of the annotation source on the samples."""
    source = collection_resolver.get_annotation_source_by_name(
        session=session,
        dataset_collection_id=request.collection_id,
        name=request.annotation_source,
    )
    if source is None:
        return
    annotations = annotation_resolver.get_all_by_parent_sample_ids_and_annotation_collection_id(
        session=session,
        parent_sample_ids=sample_ids,
        annotation_collection_id=source.collection_id,
    )
    if annotations:
        annotations_service.delete_annotations(
            session=session, annotation_ids=[annotation.sample_id for annotation in annotations]
        )


def _to_annotation_create(
    annotation: AutoLabelAnnotation, annotation_label_id: UUID, parent_sample_id: UUID
) -> AnnotationCreate:
    annotation_type = (
        AnnotationType.OBJECT_DETECTION
        if annotation.segmentation_mask is None
        else AnnotationType.SEGMENTATION_MASK
    )
    return AnnotationCreate(
        annotation_label_id=annotation_label_id,
        annotation_type=annotation_type,
        confidence=annotation.score,
        parent_sample_id=parent_sample_id,
        x=annotation.bbox.x,
        y=annotation.bbox.y,
        width=annotation.bbox.width,
        height=annotation.bbox.height,
        segmentation_mask=annotation.segmentation_mask,
    )


def _load_saved_models(session: Session, dataset_id: UUID) -> list[RemoteLabelingModelConfig]:
    return [
        remote_runner_cache.from_labeling_model(labeling_model=labeling_model)
        for labeling_model in labeling_model_resolver.get_all_by_dataset_id(
            session=session, dataset_id=dataset_id
        )
    ]
