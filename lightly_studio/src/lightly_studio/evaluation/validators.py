"""Validation helpers shared across evaluation tasks."""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

from sqlmodel import Session

from lightly_studio.models.annotation.annotation_base import AnnotationType
from lightly_studio.models.collection import SampleType
from lightly_studio.models.evaluation_run import EvaluationTaskType
from lightly_studio.resolvers import collection_resolver

_POLYGON_UNSUPPORTED_TASK_LABELS: dict[EvaluationTaskType, str] = {
    EvaluationTaskType.INSTANCE_SEGMENTATION: "instance segmentation",
    EvaluationTaskType.SEMANTIC_SEGMENTATION: "semantic segmentation",
}

TASK_TO_ANNOTATION_TYPE: dict[EvaluationTaskType, AnnotationType] = {
    EvaluationTaskType.OBJECT_DETECTION: AnnotationType.OBJECT_DETECTION,
    EvaluationTaskType.CLASSIFICATION: AnnotationType.CLASSIFICATION,
    EvaluationTaskType.INSTANCE_SEGMENTATION: AnnotationType.SEGMENTATION_MASK,
    EvaluationTaskType.SEMANTIC_SEGMENTATION: AnnotationType.SEGMENTATION_MASK,
}


def get_annotation_type_for_task(task_type: EvaluationTaskType) -> AnnotationType:
    """Return the annotation type expected for an evaluation task.

    Raises:
        ValueError: If task_type is not supported.
    """
    if task_type not in TASK_TO_ANNOTATION_TYPE:
        raise ValueError(f"Unsupported evaluation task type: {task_type!r}.")
    return TASK_TO_ANNOTATION_TYPE[task_type]


def validate_different_annotation_sources(
    gt_annotation_source: str, pred_annotation_source: str
) -> None:
    """Make sure that ground truth and predictions come from different annotation sources.

    Raises:
        ValueError: If both annotation sources have the same name.
    """
    if gt_annotation_source == pred_annotation_source:
        raise ValueError(
            "Ground truth and prediction annotation sources must be different, "
            f"got {gt_annotation_source!r} for both."
        )


def resolve_and_validate_collection(
    session: Session,
    collection_id: UUID,
    collection_name: str,
    task_type: EvaluationTaskType,
) -> UUID:
    """Resolve a collection name to its ID and validate its annotation type.

    Args:
        session: Database session used by resolver calls.
        collection_id: ID of the parent collection.
        collection_name: Name of the annotation collection to resolve.
        task_type: Evaluation task type; determines the expected annotation type.

    Returns:
        The resolved collection ID.

    Raises:
        ValueError: If task_type is not supported, if the collection does not
            exist, if it contains polygons for a segmentation task, or if it
            contains annotations of a type other than the type expected for
            task_type.
    """
    annotation_type = get_annotation_type_for_task(task_type)
    resolved_id = collection_resolver.get_by_name(
        session=session,
        parent_collection_id=collection_id,
        name=collection_name,
    )
    if resolved_id is None:
        raise ValueError(f"Annotation source {collection_name!r} not found.")
    _validate_annotation_collection(session=session, collection_id=resolved_id)
    annotation_types = collection_resolver.get_annotation_types_by_collection_ids(
        session=session, collection_ids=[resolved_id]
    ).get(resolved_id, [])
    _validate_no_polygons(annotation_types=annotation_types, task_type=task_type)
    _validate_annotation_types(
        annotation_types=annotation_types,
        collection_id=resolved_id,
        expected_type=annotation_type,
    )
    return resolved_id


def _validate_no_polygons(
    annotation_types: Sequence[str],
    task_type: EvaluationTaskType,
) -> None:
    """Raise ValueError if a segmentation task collection contains polygons.

    Args:
        annotation_types: Distinct annotation type values in the collection.
        task_type: Evaluation task type. Tasks without polygon support are checked.

    Raises:
        ValueError: If the collection contains polygons and task_type is a segmentation task.
    """
    task_label = _POLYGON_UNSUPPORTED_TASK_LABELS.get(task_type)
    if task_label is None:
        return
    if AnnotationType.POLYGON.value in annotation_types:
        raise ValueError(f"Polygon annotations are not yet supported for {task_label} evaluation.")


def _validate_annotation_types(
    annotation_types: Sequence[str],
    collection_id: UUID,
    expected_type: AnnotationType,
) -> None:
    """Raise ValueError if the collection contains a type other than expected_type.

    Args:
        annotation_types: Distinct annotation type values in the collection.
        collection_id: ID of the annotation collection, used in the error message.
        expected_type: The annotation type every annotation must have.

    Raises:
        ValueError: If annotation_types contains a type other than expected_type.
    """
    if any(annotation_type != expected_type.value for annotation_type in annotation_types):
        raise ValueError(
            f"Collection {collection_id} contains annotations of types other than "
            f"{expected_type.value!r}."
        )


def _validate_annotation_collection(session: Session, collection_id: UUID) -> None:
    collection = collection_resolver.get_by_id(session=session, collection_id=collection_id)
    if collection is None:
        raise ValueError(f"Collection with id {collection_id} not found.")
    details = collection_resolver.get_collection_details(session=session, collection=collection)
    if details.sample_type != SampleType.ANNOTATION:
        raise ValueError(
            f"Collection with id {collection_id} has "
            f"sample type '{details.sample_type.value}', "
            f"expected '{SampleType.ANNOTATION.value}'."
        )
