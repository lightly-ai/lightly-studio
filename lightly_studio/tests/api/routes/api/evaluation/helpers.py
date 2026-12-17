"""Shared helpers for the evaluation route tests."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from sqlmodel import Session

from lightly_studio.models.annotation.annotation_base import AnnotationType
from lightly_studio.models.collection import CollectionTable, SampleType
from lightly_studio.models.evaluation_run import EvaluationRunTable, EvaluationTaskType
from lightly_studio.models.evaluation_task import EvaluationTask, ObjectDetectionEvaluationConfig
from lightly_studio.models.sample_query import SampleQueryRequest
from lightly_studio.services import evaluation_service
from tests.helpers_resolvers import (
    create_annotation,
    create_annotation_label,
    create_collection,
    create_image,
)


def create_dataset_with_annotations(
    db_session: Session,
    annotation_type: AnnotationType = AnnotationType.OBJECT_DETECTION,
    image_widths: tuple[int, ...] = (1920,),
    annotation_data: dict[str, Any] | None = None,
    label_name: str = "cat",
) -> CollectionTable:
    """Create a root image collection with 'gt'/'pred' annotation sources."""
    root = create_collection(session=db_session)
    label = create_annotation_label(
        session=db_session, root_collection_id=root.collection_id, label_name=label_name
    )
    for source_name in ("gt", "pred"):
        create_collection(
            session=db_session,
            collection_name=source_name,
            parent_collection_id=root.collection_id,
            sample_type=SampleType.ANNOTATION,
        )
    for index, width in enumerate(image_widths):
        image = create_image(
            session=db_session,
            collection_id=root.collection_id,
            file_path_abs=f"/path/to/sample_{index}.png",
            width=width,
        )
        for source_name in ("gt", "pred"):
            create_annotation(
                session=db_session,
                collection_id=root.collection_id,
                sample_id=image.sample_id,
                annotation_label_id=label.annotation_label_id,
                annotation_type=annotation_type,
                annotation_data=annotation_data,
                annotation_collection_name=source_name,
            )
    return root


def create_object_detection_run(
    db_session: Session, image_widths: tuple[int, ...], run_name: str, label_name: str
) -> tuple[UUID, UUID]:
    """Create an object detection run on a new dataset with annotations of one class.

    The GT and the prediction of each image have the same box.

    Returns:
        The ID of the root collection and the ID of the run.
    """
    collection = create_dataset_with_annotations(
        db_session=db_session, image_widths=image_widths, label_name=label_name
    )
    result = evaluation_service.evaluate_matching_images(
        session=db_session,
        collection_id=collection.collection_id,
        request=SampleQueryRequest(),
        limit=None,
        task=EvaluationTask(
            task_type=EvaluationTaskType.OBJECT_DETECTION,
            name=run_name,
            gt_annotation_source="gt",
            pred_annotation_source="pred",
            config=ObjectDetectionEvaluationConfig(),
        ),
    )
    return collection.collection_id, result.evaluation_run_id


def make_evaluation_run(  # noqa: PLR0913
    *,
    run_id: UUID,
    name: str,
    config_json: dict[str, Any],
    created_at: datetime,
    gt_annotation_collection_id: UUID | None = None,
    pred_annotation_collection_id: UUID | None = None,
    task_type: EvaluationTaskType = EvaluationTaskType.OBJECT_DETECTION,
) -> EvaluationRunTable:
    return EvaluationRunTable(
        id=run_id,
        name=name,
        gt_annotation_collection_id=gt_annotation_collection_id or uuid4(),
        pred_annotation_collection_id=pred_annotation_collection_id or uuid4(),
        task_type=task_type,
        config_json=config_json,
        created_at=created_at,
    )
