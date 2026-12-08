from __future__ import annotations

import pytest
from sqlmodel import Session

from lightly_studio.models.collection import SampleType
from lightly_studio.models.evaluation_run import EvaluationTaskType
from lightly_studio.models.evaluation_task import EvaluationTask, ObjectDetectionEvaluationConfig
from lightly_studio.services import evaluation_service
from tests.api.routes.api.evaluation import helpers as evaluation_helpers
from tests.helpers_resolvers import create_collection


def test_check_evaluation_task(db_session: Session) -> None:
    collection = evaluation_helpers.create_dataset_with_annotations(db_session=db_session)

    evaluation_service.check_evaluation_task(
        session=db_session,
        collection_id=collection.collection_id,
        task=_object_detection_task(pred_annotation_source="pred"),
    )


def test_check_evaluation_task__unknown_annotation_source(db_session: Session) -> None:
    collection = evaluation_helpers.create_dataset_with_annotations(db_session=db_session)

    with pytest.raises(ValueError, match=r"^Annotation source 'unknown' not found\.$"):
        evaluation_service.check_evaluation_task(
            session=db_session,
            collection_id=collection.collection_id,
            task=_object_detection_task(pred_annotation_source="unknown"),
        )


def test_check_evaluation_task__same_annotation_source(db_session: Session) -> None:
    collection = evaluation_helpers.create_dataset_with_annotations(db_session=db_session)

    with pytest.raises(ValueError, match=r"must be different, got 'gt' for both\.$"):
        evaluation_service.check_evaluation_task(
            session=db_session,
            collection_id=collection.collection_id,
            task=_object_detection_task(pred_annotation_source="gt"),
        )


def test_check_evaluation_task__video_collection(db_session: Session) -> None:
    collection_id = create_collection(
        session=db_session, sample_type=SampleType.VIDEO
    ).collection_id

    with pytest.raises(ValueError, match=r"is not an image collection\.$"):
        evaluation_service.check_evaluation_task(
            session=db_session,
            collection_id=collection_id,
            task=_object_detection_task(pred_annotation_source="pred"),
        )


def _object_detection_task(pred_annotation_source: str) -> EvaluationTask:
    return EvaluationTask(
        task_type=EvaluationTaskType.OBJECT_DETECTION,
        name="run",
        gt_annotation_source="gt",
        pred_annotation_source=pred_annotation_source,
        config=ObjectDetectionEvaluationConfig(),
    )
