"""Validation helpers shared across evaluation tasks."""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

from sqlmodel import Session

from lightly_studio.models.annotation.annotation_base import AnnotationType
from lightly_studio.models.collection import SampleType
from lightly_studio.models.evaluation_run import EvaluationTaskType
from lightly_studio.resolvers import collection_resolver

TASK_TO_ANNOTATION_TYPES: dict[EvaluationTaskType, frozenset[AnnotationType]] = {
    EvaluationTaskType.OBJECT_DETECTION: frozenset({AnnotationType.OBJECT_DETECTION}),
    EvaluationTaskType.CLASSIFICATION: frozenset({AnnotationType.CLASSIFICATION}),
    EvaluationTaskType.INSTANCE_SEGMENTATION: frozenset(
        {AnnotationType.SEGMENTATION_MASK, AnnotationType.POLYGON}
    ),
    EvaluationTaskType.SEMANTIC_SEGMENTATION: frozenset(
        {AnnotationType.SEGMENTATION_MASK, AnnotationType.POLYGON}
    ),
}


def get_annotation_types_for_task(task_type: EvaluationTaskType) -> frozenset[AnnotationType]:
    """Return the annotation types expected for an evaluation task.

    Raises:
        ValueError: If task_type is not supported.
    """
    if task_type not in TASK_TO_ANNOTATION_TYPES:
        raise ValueError(f"Unsupported evaluation task type: {task_type!r}.")
    return TASK_TO_ANNOTATION_TYPES[task_type]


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
        task_type: Evaluation task type; determines the expected annotation types.

    Returns:
        The resolved collection ID.

    Raises:
        ValueError: If task_type is not supported, if the collection does not
            exist, or if it contains annotations of a type other than the
            types expected for task_type.
    """
    expected_types = get_annotation_types_for_task(task_type)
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
    _validate_annotation_types(
        annotation_types=annotation_types,
        collection_name=collection_name,
        expected_types=expected_types,
    )
    return resolved_id


def _validate_annotation_types(
    annotation_types: Sequence[str],
    collection_name: str,
    expected_types: frozenset[AnnotationType],
) -> None:
    """Raise ValueError if the annotation source contains a type outside expected_types.

    Args:
        annotation_types: Distinct annotation type values in the collection.
        collection_name: Name of the annotation source, used in the error message.
        expected_types: The annotation types that every annotation may have.

    Raises:
        ValueError: If annotation_types contains a type outside expected_types.
    """
    expected_values = {expected_type.value for expected_type in expected_types}
    if any(annotation_type not in expected_values for annotation_type in annotation_types):
        expected = ", ".join(repr(value) for value in sorted(expected_values))
        raise ValueError(
            f"Annotation source {collection_name!r} contains annotations of types other than "
            f"{expected}."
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
