from __future__ import annotations

from uuid import uuid4

import pytest
from sqlmodel import Session

from lightly_studio.models.collection import SampleType
from lightly_studio.models.evaluation_run import EvaluationTaskType
from lightly_studio.models.evaluation_task import EvaluationTask, ObjectDetectionEvaluationConfig
from lightly_studio.models.query_expr import (
    FieldRef,
    IntegerExpr,
    OrdinalComparisonOperator,
    QueryExpr,
)
from lightly_studio.models.sample_query import SampleQueryRequest
from lightly_studio.resolvers import evaluation_run_resolver
from lightly_studio.services import evaluation_service
from tests.api.routes.api.evaluation import helpers as evaluation_helpers
from tests.helpers_resolvers import create_collection

OBJECT_DETECTION_TASK = EvaluationTask(
    task_type=EvaluationTaskType.OBJECT_DETECTION,
    name="run",
    gt_annotation_source="gt",
    pred_annotation_source="pred",
    config=ObjectDetectionEvaluationConfig(),
)


@pytest.mark.parametrize(
    ("sample_query", "limit", "sample_count"),
    [
        (SampleQueryRequest(), None, 2),
        (
            SampleQueryRequest(
                query_expr=QueryExpr(
                    match_expr=IntegerExpr(
                        field=FieldRef(table="image", name="width"),
                        operator=OrdinalComparisonOperator.LT,
                        value=15,
                    )
                )
            ),
            None,
            1,
        ),
        (SampleQueryRequest(offset=1), None, 1),
        (SampleQueryRequest(), 0, 0),
    ],
)
def test_evaluate_matching_images(
    db_session: Session, sample_query: SampleQueryRequest, limit: int | None, sample_count: int
) -> None:
    collection = evaluation_helpers.create_dataset_with_annotations(
        db_session=db_session, image_widths=(10, 20)
    )

    result = evaluation_service.evaluate_matching_images(
        session=db_session,
        collection_id=collection.collection_id,
        request=sample_query,
        limit=limit,
        task=OBJECT_DETECTION_TASK,
    )

    assert result.sample_count == sample_count
    assert result.gt_annotation_count == sample_count


def test_evaluate_matching_images__empty_name(db_session: Session) -> None:
    collection = evaluation_helpers.create_dataset_with_annotations(db_session=db_session)

    result = evaluation_service.evaluate_matching_images(
        session=db_session,
        collection_id=collection.collection_id,
        request=SampleQueryRequest(),
        limit=None,
        task=OBJECT_DETECTION_TASK.model_copy(update={"name": ""}),
    )

    run = evaluation_run_resolver.get_by_id(
        session=db_session, evaluation_id=result.evaluation_run_id
    )
    assert run is not None
    assert run.name == ""


def test_evaluate_matching_images__unknown_collection(db_session: Session) -> None:
    with pytest.raises(ValueError, match=r"is not an image collection"):
        evaluation_service.evaluate_matching_images(
            session=db_session,
            collection_id=uuid4(),
            request=SampleQueryRequest(),
            limit=None,
            task=OBJECT_DETECTION_TASK,
        )


def test_evaluate_matching_images__video_collection(db_session: Session) -> None:
    collection_id = create_collection(
        session=db_session, sample_type=SampleType.VIDEO
    ).collection_id

    with pytest.raises(ValueError, match=r"is not an image collection"):
        evaluation_service.evaluate_matching_images(
            session=db_session,
            collection_id=collection_id,
            request=SampleQueryRequest(),
            limit=None,
            task=OBJECT_DETECTION_TASK,
        )
