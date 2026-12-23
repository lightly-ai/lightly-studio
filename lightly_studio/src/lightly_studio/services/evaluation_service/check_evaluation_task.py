"""Check of an evaluation task before the evaluation run is created."""

from __future__ import annotations

from uuid import UUID

from sqlmodel import Session

from lightly_studio.evaluation import validators
from lightly_studio.models.evaluation_task import EvaluationTask
from lightly_studio.resolvers import collection_resolver
from lightly_studio.services.sample_services import sample_query_service


def check_evaluation_task(session: Session, collection_id: UUID, task: EvaluationTask) -> None:
    """Make sure that the collection and the annotation sources are valid for the task.

    The evaluation does the same checks. This function does them without the evaluation, so
    that a caller can reject the task before a background job starts.

    Raises:
        ValueError: If the collection is not an image collection, both annotation sources have
            the same name, or an annotation source does not exist or is not valid for the task.
    """
    validators.validate_different_annotation_sources(
        gt_annotation_source=task.gt_annotation_source,
        pred_annotation_source=task.pred_annotation_source,
    )
    sample_query_service.check_image_collection(session=session, collection_id=collection_id)
    root = collection_resolver.get_root_collection(session=session, collection_id=collection_id)
    for annotation_source in (task.gt_annotation_source, task.pred_annotation_source):
        validators.resolve_and_validate_collection(
            session=session,
            collection_id=root.collection_id,
            collection_name=annotation_source,
            task_type=task.task_type,
        )
