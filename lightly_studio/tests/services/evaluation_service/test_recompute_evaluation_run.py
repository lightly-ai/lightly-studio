"""Tests for the recompute_evaluation_run service."""

from __future__ import annotations

import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
from pytest_mock import MockerFixture
from sqlmodel import Session

from lightly_studio.database.db_manager import DatabaseEngine
from lightly_studio.evaluation import object_detection_metric
from lightly_studio.evaluation.image_dataset_evaluate import (
    ClassificationEvaluationConfig,
    InstanceSegmentationEvaluationConfig,
    ObjectDetectionEvaluationConfig,
)
from lightly_studio.models.annotation.annotation_base import AnnotationType
from lightly_studio.models.collection import SampleType
from lightly_studio.models.evaluation_class_metric import EvaluationClassMetricCreate
from lightly_studio.models.evaluation_run import EvaluationTaskType
from lightly_studio.models.evaluation_task import SemanticSegmentationEvaluationConfig
from lightly_studio.resolvers import (
    annotation_collection_coverage_resolver,
    annotation_label_resolver,
    collection_resolver,
    evaluation_annotation_metric_resolver,
    evaluation_class_metric_resolver,
    evaluation_run_resolver,
    evaluation_sample_metric_resolver,
)
from lightly_studio.services import annotations_service, evaluation_service
from tests.api.routes.api.evaluation import helpers
from tests.helpers_resolvers import (
    create_annotation,
    create_annotation_label,
    create_collection,
    create_image,
)


@pytest.mark.parametrize("outdated_caller", [False, True])
def test_recompute_evaluation_run__clears_staleness_and_preserves_run(
    db_session: Session,
    mocker: MockerFixture,
    outdated_caller: bool,
) -> None:
    root = helpers.create_dataset_with_annotations(db_session)

    result = evaluation_service.run_evaluation(
        session=db_session,
        collection=root,
        task_type=EvaluationTaskType.OBJECT_DETECTION,
        gt_annotation_source="gt",
        pred_annotation_source="pred",
        config=ObjectDetectionEvaluationConfig(iou_threshold=0.5, classwise=True),
        name="run-1",
    )
    run_id = result.evaluation_run_id
    initial_run = evaluation_run_resolver.get_by_id(session=db_session, evaluation_id=run_id)
    assert initial_run is not None
    original_created_at = initial_run.created_at

    run = evaluation_run_resolver.get_by_id(session=db_session, evaluation_id=run_id)
    assert run is not None
    run.stale_since = datetime(2026, 1, 1, tzinfo=timezone.utc)
    db_session.add(run)
    db_session.commit()
    db_session.refresh(run)

    caller_run = type(run).model_validate(run.model_dump())
    if outdated_caller:
        run.stale_since = datetime(2026, 1, 2, tzinfo=timezone.utc)
        db_session.commit()
        db_session.refresh(run)
    current_stale_since = run.stale_since
    clear_stale = mocker.spy(evaluation_run_resolver, "clear_stale_since")
    recomputed = evaluation_service.recompute_evaluation_run(session=db_session, run=caller_run)
    assert clear_stale.call_args.kwargs["expected_stale_since"] == current_stale_since

    assert recomputed.evaluation_run_id == run_id
    assert recomputed.sample_count == result.sample_count
    assert recomputed.gt_annotation_count == result.gt_annotation_count
    assert recomputed.pred_annotation_count == result.pred_annotation_count

    run_after = evaluation_run_resolver.get_by_id(session=db_session, evaluation_id=run_id)
    assert run_after is not None
    assert run_after.stale_since is None
    assert run_after.created_at == original_created_at
    assert run_after.id == run_id


def test_recompute_evaluation_run__missing_run(db_session: Session) -> None:
    run = helpers.make_evaluation_run(
        run_id=uuid4(),
        name="missing",
        config_json={},
        created_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
    )
    with pytest.raises(ValueError, match="Evaluation run no longer exists"):
        evaluation_service.recompute_evaluation_run(session=db_session, run=run)


def test_recompute_evaluation_run__produces_fresh_metrics(db_session: Session) -> None:
    root = helpers.create_dataset_with_annotations(db_session)

    result = evaluation_service.run_evaluation(
        session=db_session,
        collection=root,
        task_type=EvaluationTaskType.OBJECT_DETECTION,
        gt_annotation_source="gt",
        pred_annotation_source="pred",
        config=ObjectDetectionEvaluationConfig(),
        name="run-1",
    )
    run_id = result.evaluation_run_id

    old_sample_metrics = evaluation_sample_metric_resolver.get_all_by_evaluation_run_id(
        session=db_session, evaluation_run_id=run_id
    )
    old_annotation_metrics = evaluation_annotation_metric_resolver.get_all_by_evaluation_run_id(
        session=db_session, evaluation_run_id=run_id
    )
    assert len(old_sample_metrics) > 0
    assert len(old_annotation_metrics) > 0

    run = evaluation_run_resolver.get_by_id(session=db_session, evaluation_id=run_id)
    assert run is not None
    evaluation_service.recompute_evaluation_run(session=db_session, run=run)

    new_sample_metrics = evaluation_sample_metric_resolver.get_all_by_evaluation_run_id(
        session=db_session, evaluation_run_id=run_id
    )
    new_annotation_metrics = evaluation_annotation_metric_resolver.get_all_by_evaluation_run_id(
        session=db_session, evaluation_run_id=run_id
    )
    assert len(new_sample_metrics) == len(old_sample_metrics)
    assert len(new_annotation_metrics) == len(old_annotation_metrics)


def test_recompute_evaluation_run__refreshes_average_precision(db_session: Session) -> None:
    root = helpers.create_dataset_with_annotations(db_session)
    result = evaluation_service.run_evaluation(
        session=db_session,
        collection=root,
        task_type=EvaluationTaskType.OBJECT_DETECTION,
        gt_annotation_source="gt",
        pred_annotation_source="pred",
        config=ObjectDetectionEvaluationConfig(compute_average_precision=True),
        name="run-1",
    )
    run_id = result.evaluation_run_id
    fresh_rows = _class_metric_rows(session=db_session, evaluation_run_id=run_id)
    assert len(fresh_rows) > 0
    _add_stale_class_metric(
        session=db_session, evaluation_run_id=run_id, dataset_id=root.dataset_id
    )

    run = evaluation_run_resolver.get_by_id(session=db_session, evaluation_id=run_id)
    assert run is not None
    evaluation_service.recompute_evaluation_run(session=db_session, run=run)

    # The stale row is gone and the average precision is written again.
    assert _class_metric_rows(session=db_session, evaluation_run_id=run_id) == fresh_rows


def test_recompute_evaluation_run__no_average_precision_when_disabled(
    db_session: Session,
) -> None:
    root = helpers.create_dataset_with_annotations(db_session)
    result = evaluation_service.run_evaluation(
        session=db_session,
        collection=root,
        task_type=EvaluationTaskType.OBJECT_DETECTION,
        gt_annotation_source="gt",
        pred_annotation_source="pred",
        config=ObjectDetectionEvaluationConfig(),
        name="run-1",
    )
    run_id = result.evaluation_run_id
    _add_stale_class_metric(
        session=db_session, evaluation_run_id=run_id, dataset_id=root.dataset_id
    )

    run = evaluation_run_resolver.get_by_id(session=db_session, evaluation_id=run_id)
    assert run is not None
    evaluation_service.recompute_evaluation_run(session=db_session, run=run)

    assert _class_metric_rows(session=db_session, evaluation_run_id=run_id) == []


def test_recompute_evaluation_run__new_config_rewrites_average_precision(
    db_session: Session,
) -> None:
    root = helpers.create_dataset_with_annotations(db_session)
    result = evaluation_service.run_evaluation(
        session=db_session,
        collection=root,
        task_type=EvaluationTaskType.OBJECT_DETECTION,
        gt_annotation_source="gt",
        pred_annotation_source="pred",
        config=ObjectDetectionEvaluationConfig(compute_average_precision=True),
        name="run-1",
    )
    run = evaluation_run_resolver.get_by_id(
        session=db_session, evaluation_id=result.evaluation_run_id
    )
    assert run is not None

    evaluation_service.recompute_evaluation_run(
        session=db_session,
        run=run,
        config_json={"iou_threshold": 0.75, "classwise": True, "compute_average_precision": True},
    )

    # The overrides are relative to the new config, so the 0.75 rows have none.
    overrides = {
        json.dumps(metric.config_override, sort_keys=True)
        for metric in evaluation_class_metric_resolver.get_all_by_evaluation_run_id(
            session=db_session, evaluation_run_id=run.id
        )
    }
    assert "{}" in overrides
    assert '{"iou_threshold": 0.5}' in overrides
    assert '{"iou_threshold": 0.75}' not in overrides


def test_recompute_evaluation_run__idempotent_on_non_stale_run(db_session: Session) -> None:
    root = helpers.create_dataset_with_annotations(db_session)

    result = evaluation_service.run_evaluation(
        session=db_session,
        collection=root,
        task_type=EvaluationTaskType.OBJECT_DETECTION,
        gt_annotation_source="gt",
        pred_annotation_source="pred",
        config=ObjectDetectionEvaluationConfig(),
        name="run-1",
    )
    run_id = result.evaluation_run_id

    run = evaluation_run_resolver.get_by_id(session=db_session, evaluation_id=run_id)
    assert run is not None
    assert run.stale_since is None

    recomputed = evaluation_service.recompute_evaluation_run(session=db_session, run=run)

    assert recomputed.evaluation_run_id == run_id
    assert recomputed.sample_count == result.sample_count
    run_after = evaluation_run_resolver.get_by_id(session=db_session, evaluation_id=run_id)
    assert run_after is not None
    assert run_after.stale_since is None


def test_recompute_evaluation_run__classification(db_session: Session) -> None:
    root = helpers.create_dataset_with_annotations(
        db_session, annotation_type=AnnotationType.CLASSIFICATION
    )

    result = evaluation_service.run_evaluation(
        session=db_session,
        collection=root,
        task_type=EvaluationTaskType.CLASSIFICATION,
        gt_annotation_source="gt",
        pred_annotation_source="pred",
        config=ClassificationEvaluationConfig(),
        name="run-1",
    )
    run_id = result.evaluation_run_id

    run = evaluation_run_resolver.get_by_id(session=db_session, evaluation_id=run_id)
    assert run is not None
    recomputed = evaluation_service.recompute_evaluation_run(session=db_session, run=run)

    assert recomputed.evaluation_run_id == run_id
    assert recomputed.sample_count == result.sample_count
    run_after = evaluation_run_resolver.get_by_id(session=db_session, evaluation_id=run_id)
    assert run_after is not None
    assert run_after.stale_since is None


def test_recompute_evaluation_run__unknown_field_in_stored_config(db_session: Session) -> None:
    root = helpers.create_dataset_with_annotations(db_session=db_session)
    result = evaluation_service.run_evaluation(
        session=db_session,
        collection=root,
        task_type=EvaluationTaskType.OBJECT_DETECTION,
        gt_annotation_source="gt",
        pred_annotation_source="pred",
        config=ObjectDetectionEvaluationConfig(),
        name="run-1",
    )
    run = evaluation_run_resolver.get_by_id(
        session=db_session, evaluation_id=result.evaluation_run_id
    )
    assert run is not None
    run.config_json = {**run.config_json, "unknown": 1}
    db_session.commit()

    recomputed = evaluation_service.recompute_evaluation_run(session=db_session, run=run)

    assert recomputed.sample_count == result.sample_count


def test_recompute_evaluation_run__instance_segmentation(db_session: Session) -> None:
    # The GT and prediction masks cover the whole 1920x1080 image, so they match as one TP.
    root = helpers.create_dataset_with_annotations(
        db_session,
        annotation_type=AnnotationType.SEGMENTATION_MASK,
        annotation_data={
            "x": 0,
            "y": 0,
            "width": 1920,
            "height": 1080,
            "segmentation_mask": [0, 1920 * 1080],
        },
    )

    result = evaluation_service.run_evaluation(
        session=db_session,
        collection=root,
        task_type=EvaluationTaskType.INSTANCE_SEGMENTATION,
        gt_annotation_source="gt",
        pred_annotation_source="pred",
        config=InstanceSegmentationEvaluationConfig(),
        name="run-1",
    )
    run_id = result.evaluation_run_id

    run = evaluation_run_resolver.get_by_id(session=db_session, evaluation_id=run_id)
    assert run is not None
    recomputed = evaluation_service.recompute_evaluation_run(session=db_session, run=run)

    assert recomputed.evaluation_run_id == run_id
    assert recomputed.sample_count == result.sample_count
    run_after = evaluation_run_resolver.get_by_id(session=db_session, evaluation_id=run_id)
    assert run_after is not None
    assert run_after.stale_since is None
    sample_metrics = evaluation_sample_metric_resolver.get_all_by_evaluation_run_id(
        session=db_session, evaluation_run_id=run_id
    )
    assert {metric.metric_name: metric.value for metric in sample_metrics} == {
        "tp": 1.0,
        "fp": 0.0,
        "fn": 0.0,
    }


def test_recompute_evaluation_run__semantic_segmentation_polygons(db_session: Session) -> None:
    # The GT polygon covers columns 0-1 and the predicted one columns 1-2, so the first run
    # scores an IoU of 1/3. The prediction then moves onto the GT, so the recompute scores 1.0.
    root = create_collection(session=db_session)
    label = create_annotation_label(session=db_session, root_collection_id=root.collection_id)
    image = create_image(session=db_session, collection_id=root.collection_id, width=4, height=2)
    gt_polygons = [[(0.0, 0.0), (2.0, 0.0), (2.0, 2.0), (0.0, 2.0)]]
    create_annotation(
        session=db_session,
        collection_id=root.collection_id,
        sample_id=image.sample_id,
        annotation_label_id=label.annotation_label_id,
        annotation_type=AnnotationType.POLYGON,
        polygons=gt_polygons,
        annotation_collection_name="gt",
    )
    pred_annotation = create_annotation(
        session=db_session,
        collection_id=root.collection_id,
        sample_id=image.sample_id,
        annotation_label_id=label.annotation_label_id,
        annotation_type=AnnotationType.POLYGON,
        polygons=[[(1.0, 0.0), (3.0, 0.0), (3.0, 2.0), (1.0, 2.0)]],
        annotation_collection_name="pred",
    )
    result = evaluation_service.run_evaluation(
        session=db_session,
        collection=root,
        task_type=EvaluationTaskType.SEMANTIC_SEGMENTATION,
        gt_annotation_source="gt",
        pred_annotation_source="pred",
        config=SemanticSegmentationEvaluationConfig(),
        name="run-1",
    )
    run_id = result.evaluation_run_id
    initial_metrics = evaluation_sample_metric_resolver.get_all_by_evaluation_run_id(
        session=db_session, evaluation_run_id=run_id
    )
    assert [metric.value for metric in initial_metrics] == [pytest.approx(1 / 3)]
    annotations_service.update_annotation_polygons(
        session=db_session,
        annotation_id=pred_annotation.sample_id,
        polygons=gt_polygons,
    )
    run = evaluation_run_resolver.get_by_id(session=db_session, evaluation_id=run_id)
    assert run is not None

    evaluation_service.recompute_evaluation_run(session=db_session, run=run)

    sample_metrics = evaluation_sample_metric_resolver.get_all_by_evaluation_run_id(
        session=db_session, evaluation_run_id=run_id
    )
    assert [metric.metric_name for metric in sample_metrics] == ["miou"]
    assert sample_metrics[0].value == pytest.approx(1.0)


def test_recompute_evaluation_run__semantic_segmentation_skips_empty_samples(
    db_session: Session,
    caplog: pytest.LogCaptureFixture,
) -> None:
    # Image A has a mask covering the whole image in GT and prediction. Image B is covered
    # by both sources but has no annotations.
    root = create_collection(session=db_session)
    label = create_annotation_label(session=db_session, root_collection_id=root.collection_id)
    image = create_image(
        session=db_session,
        collection_id=root.collection_id,
        file_path_abs="/path/to/image.png",
        width=4,
        height=2,
    )
    for source_name in ("gt", "pred"):
        create_annotation(
            session=db_session,
            collection_id=root.collection_id,
            sample_id=image.sample_id,
            annotation_label_id=label.annotation_label_id,
            annotation_type=AnnotationType.SEGMENTATION_MASK,
            annotation_data={"x": 0, "y": 0, "width": 4, "height": 2, "segmentation_mask": [0, 8]},
            annotation_collection_name=source_name,
        )
    empty_image = create_image(
        session=db_session,
        collection_id=root.collection_id,
        file_path_abs="/path/to/empty.png",
        width=4,
        height=2,
    )
    for source_name in ("gt", "pred"):
        annotation_collection_id = collection_resolver.get_or_create_child_collection(
            session=db_session,
            collection_id=root.collection_id,
            sample_type=SampleType.ANNOTATION,
            name=source_name,
        )
        annotation_collection_coverage_resolver.add_many(
            session=db_session,
            annotation_collection_id=annotation_collection_id,
            parent_sample_ids=[empty_image.sample_id],
        )
    result = evaluation_service.run_evaluation(
        session=db_session,
        collection=root,
        task_type=EvaluationTaskType.SEMANTIC_SEGMENTATION,
        gt_annotation_source="gt",
        pred_annotation_source="pred",
        config=SemanticSegmentationEvaluationConfig(),
        name="run-1",
    )
    run_id = result.evaluation_run_id
    run = evaluation_run_resolver.get_by_id(session=db_session, evaluation_id=run_id)
    assert run is not None

    caplog.clear()
    with caplog.at_level("WARNING"):
        evaluation_service.recompute_evaluation_run(session=db_session, run=run)

    sample_metrics = evaluation_sample_metric_resolver.get_all_by_evaluation_run_id(
        session=db_session, evaluation_run_id=run_id
    )
    assert [metric.metric_name for metric in sample_metrics] == ["miou"]
    assert sample_metrics[0].value == pytest.approx(1.0)
    warnings = [record for record in caplog.records if record.levelname == "WARNING"]
    assert len(warnings) == 1
    assert warnings[0].getMessage() == (
        "Semantic segmentation evaluation skipped 1 samples with nothing to score."
    )


@pytest.mark.parametrize("rollback_fails", [False, True])
@pytest.mark.parametrize("after_persist", [False, True])
def test_recompute_evaluation_run__failure_restores_results(
    db_session: Session,
    mocker: MockerFixture,
    rollback_fails: bool,
    after_persist: bool,
    caplog: pytest.LogCaptureFixture,
) -> None:
    root = helpers.create_dataset_with_annotations(db_session)
    result = evaluation_service.run_evaluation(
        session=db_session,
        collection=root,
        task_type=EvaluationTaskType.OBJECT_DETECTION,
        gt_annotation_source="gt",
        pred_annotation_source="pred",
        config=ObjectDetectionEvaluationConfig(compute_average_precision=True),
        name="original",
    )
    run = evaluation_run_resolver.get_by_id(
        session=db_session, evaluation_id=result.evaluation_run_id
    )
    assert run is not None
    run.stale_since = datetime(2026, 1, 1, tzinfo=timezone.utc)
    db_session.add(run)
    db_session.commit()
    db_session.refresh(run)
    before = run.model_dump()
    resolvers = (
        evaluation_sample_metric_resolver,
        evaluation_annotation_metric_resolver,
        evaluation_class_metric_resolver,
    )
    old_metrics = [
        [
            row.model_dump()
            for row in resolver.get_all_by_evaluation_run_id(
                session=db_session, evaluation_run_id=run.id
            )
        ]
        for resolver in resolvers
    ]
    persist = object_detection_metric.create_and_persist_object_detection_metrics_per_sample

    def fail(*args: Any, **kwargs: Any) -> None:
        if after_persist:
            persist(*args, **kwargs)
        raise ValueError("Evaluation failed")

    mocker.patch.object(
        object_detection_metric,
        "create_and_persist_object_detection_metrics_per_sample",
        side_effect=fail,
    )
    if rollback_fails:
        rollback = db_session.rollback

        def fail_rollback() -> None:
            rollback()
            raise RuntimeError("Rollback failed")

        mocker.patch.object(db_session, "rollback", side_effect=fail_rollback)
    with pytest.raises(ValueError, match="Evaluation failed"):
        evaluation_service.recompute_evaluation_run(
            session=db_session,
            run=run,
            config_json={"iou_threshold": 0.75, "classwise": False},
        )
    if rollback_fails:
        assert "Rollback failed after evaluation rerun error" in caplog.text
    db_session.refresh(run)
    assert run.model_dump() == before
    for resolver, expected in zip(resolvers, old_metrics):
        assert [
            row.model_dump()
            for row in resolver.get_all_by_evaluation_run_id(
                session=db_session, evaluation_run_id=run.id
            )
        ] == expected


def test_recompute_evaluation_run__process_exit_preserves_results(tmp_path: Path) -> None:
    engine_url = f"duckdb:///{tmp_path / 'evaluation.duckdb'}"
    engine = DatabaseEngine(engine_url=engine_url, single_threaded=True)
    resolvers = (evaluation_sample_metric_resolver, evaluation_annotation_metric_resolver)
    with engine.session() as session:
        root = helpers.create_dataset_with_annotations(session)
        result = evaluation_service.run_evaluation(
            session=session,
            collection=root,
            task_type=EvaluationTaskType.OBJECT_DETECTION,
            gt_annotation_source="gt",
            pred_annotation_source="pred",
            config=ObjectDetectionEvaluationConfig(),
            name="original",
        )
        run = evaluation_run_resolver.get_by_id(
            session=session, evaluation_id=result.evaluation_run_id
        )
        assert run is not None
        before = run.model_dump()
        old_metrics = [
            [
                row.model_dump()
                for row in resolver.get_all_by_evaluation_run_id(
                    session=session, evaluation_run_id=run.id
                )
            ]
            for resolver in resolvers
        ]
    engine.close()
    # Exit after batch writers commit, bypassing all Python cleanup and error recovery.
    crashed = subprocess.run(
        [
            sys.executable,
            "-c",
            """
import os
import sys
from uuid import UUID
from lightly_studio.database.db_manager import DatabaseEngine
from lightly_studio.evaluation import object_detection_metric
from lightly_studio.resolvers import evaluation_run_resolver
from lightly_studio.services import evaluation_service
persist = object_detection_metric.create_and_persist_object_detection_metrics_per_sample

def crash(**kwargs):
    persist(**kwargs)
    os._exit(23)

object_detection_metric.create_and_persist_object_detection_metrics_per_sample = crash
engine = DatabaseEngine(engine_url=sys.argv[1], single_threaded=True)
with engine.session() as session:
    run = evaluation_run_resolver.get_by_id(session=session, evaluation_id=UUID(sys.argv[2]))
    evaluation_service.recompute_evaluation_run(
        session=session, run=run, config_json={"iou_threshold": 0.75, "classwise": False}
    )
""",
            engine_url,
            str(result.evaluation_run_id),
        ],
        check=False,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert crashed.returncode == 23, crashed.stderr
    engine = DatabaseEngine(engine_url=engine_url, single_threaded=True)
    try:
        with engine.session() as session:
            run = evaluation_run_resolver.get_by_id(
                session=session, evaluation_id=result.evaluation_run_id
            )
            assert run is not None
            assert run.model_dump() == before
            for resolver, expected in zip(resolvers, old_metrics):
                assert [
                    row.model_dump()
                    for row in resolver.get_all_by_evaluation_run_id(
                        session=session, evaluation_run_id=run.id
                    )
                ] == expected
    finally:
        engine.close()


def _class_metric_rows(
    session: Session, evaluation_run_id: UUID
) -> list[tuple[str, str, str, float]]:
    return sorted(
        (
            str(metric.annotation_label_id),
            metric.metric_name,
            json.dumps(metric.config_override, sort_keys=True),
            metric.value,
        )
        for metric in evaluation_class_metric_resolver.get_all_by_evaluation_run_id(
            session=session, evaluation_run_id=evaluation_run_id
        )
    )


def _add_stale_class_metric(session: Session, evaluation_run_id: UUID, dataset_id: UUID) -> None:
    label = annotation_label_resolver.get_all(session=session, dataset_id=dataset_id)[0]
    evaluation_class_metric_resolver.create_many(
        session=session,
        records=[
            EvaluationClassMetricCreate(
                evaluation_run_id=evaluation_run_id,
                annotation_label_id=label.annotation_label_id,
                metric_name="stale",
                value=0.123,
            )
        ],
    )
