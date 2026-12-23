"""Evaluation of the image samples that match a sample query."""

from __future__ import annotations

from collections.abc import Callable
from uuid import UUID

from sqlmodel import Session

from lightly_studio.evaluation.image_dataset_evaluate import ImageDatasetEvaluate
from lightly_studio.models.collection import SampleType
from lightly_studio.models.evaluation_task import EvaluationResult, EvaluationTask
from lightly_studio.models.sample_query import SampleQueryRequest
from lightly_studio.resolvers import collection_resolver
from lightly_studio.services.sample_services import sample_query_service


def evaluate_matching_images(
    session: Session,
    collection_id: UUID,
    request: SampleQueryRequest,
    limit: int | None,
    task: EvaluationTask,
) -> EvaluationResult:
    """Create an evaluation run on the matching image samples and store its metrics.

    Args:
        session: The database session.
        collection_id: The ID of the collection.
        request: The filter, the sort and the offset of the samples to evaluate. The
            `cursor` and the `limit` of the request are not used.
        limit: The maximum number of samples to evaluate. None uses all.
        task: The evaluation run to create.

    Returns:
        The number of samples and annotations that the run uses.

    Raises:
        ValueError: If the collection is not an image collection, or an annotation source
            is not valid for the task.
        QueryExprError: If the filter or the sort uses an unknown field.
    """
    sample_query_service.check_image_collection(session=session, collection_id=collection_id)
    root = collection_resolver.get_root_collection(session=session, collection_id=collection_id)
    evaluation = ImageDatasetEvaluate(
        session=session,
        collection_id=root.collection_id,
        sample_ids=sample_query_service.get_sample_ids(
            session=session,
            collection_id=collection_id,
            sample_type=SampleType.IMAGE,
            request=request,
            limit=limit,
        ),
    )
    # Each task method has the name of its task type.
    evaluate_task: Callable[..., EvaluationResult] = getattr(evaluation, task.task_type.value)
    return evaluate_task(
        name=task.name,
        gt_annotation_source=task.gt_annotation_source,
        pred_annotation_source=task.pred_annotation_source,
        config=task.config,
    )
