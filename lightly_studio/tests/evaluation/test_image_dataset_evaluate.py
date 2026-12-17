from __future__ import annotations

import functools
from typing import Any
from uuid import UUID, uuid4

import pytest
from pytest_mock import MockerFixture
from sqlmodel import Session, select

from lightly_studio.core.image.image_dataset import ImageDataset
from lightly_studio.database import db_manager
from lightly_studio.evaluation import average_precision
from lightly_studio.evaluation.image_dataset_evaluate import (
    ClassificationEvaluationConfig,
    InstanceSegmentationEvaluationConfig,
    ObjectDetectionEvaluationConfig,
)
from lightly_studio.models.annotation.annotation_base import AnnotationType
from lightly_studio.models.annotation.polygon import Polygons
from lightly_studio.models.annotation_label import AnnotationLabelCreate
from lightly_studio.models.collection import SampleType
from lightly_studio.models.evaluation_class_metric import EvaluationClassMetricCreate
from lightly_studio.models.evaluation_confusion_matrix import (
    NO_GROUND_TRUTH_ROW_LABEL,
    NO_PREDICTION_COL_LABEL,
)
from lightly_studio.models.evaluation_run import EvaluationRunCreate, EvaluationTaskType
from lightly_studio.models.evaluation_sample_metric import EvaluationSampleMetricView
from lightly_studio.models.sample import SampleTable
from lightly_studio.resolvers import (
    annotation_collection_coverage_resolver,
    annotation_label_resolver,
    collection_resolver,
    evaluation_annotation_metric_resolver,
    evaluation_class_metric_resolver,
    evaluation_run_resolver,
    evaluation_sample_metric_resolver,
)
from lightly_studio.utils import batching
from tests.helpers_resolvers import (
    create_annotation,
    create_annotation_label,
    create_collection,
    create_image,
)

# Polygons and masks on an image of width 4 and height 2.
LEFT_SQUARE = [[(0.0, 0.0), (2.0, 0.0), (2.0, 2.0), (0.0, 2.0)]]
MIDDLE_SQUARE = [[(1.0, 0.0), (3.0, 0.0), (3.0, 2.0), (1.0, 2.0)]]
TOP_ROW_POLYGON = [[(0.0, 0.0), (4.0, 0.0), (4.0, 1.0), (0.0, 1.0)]]
TRIANGLE = [[(0.0, 0.0), (4.0, 0.0), (0.0, 2.0)]]
OFF_IMAGE_POLYGON = [[(10.0, 10.0), (12.0, 10.0), (12.0, 12.0), (10.0, 12.0)]]
FULL_MASK = {"x": 0, "y": 0, "width": 4, "height": 2, "segmentation_mask": [0, 8]}
TOP_ROW_MASK = {"x": 0, "y": 0, "width": 4, "height": 1, "segmentation_mask": [0, 4, 4]}

# The cat prediction is 3 px to the right of its ground truth, so their IoU is 17/23 (about 0.74).
# It matches at the IoU thresholds 0.50 to 0.70 and not at 0.75 to 0.95.
CAT_GT_BOX = {"x": 50, "y": 50, "width": 20, "height": 20}
CAT_PRED_BOX = {"x": 53, "y": 50, "width": 20, "height": 20}


def test_object_detection_evaluation(
    patch_collection: None,  # noqa: ARG001
) -> None:
    """Creates an evaluation run for object detection and persists sample metrics."""
    dataset = ImageDataset.create(name="test_dataset")
    label = create_annotation_label(
        session=db_manager.persistent_session(),
        root_collection_id=dataset.collection_id,
    )
    image = create_image(
        session=db_manager.persistent_session(), collection_id=dataset.collection_id
    )
    _create_gt_and_pred_collections(
        session=db_manager.persistent_session(), collection_id=dataset.collection_id
    )
    # This GT box overlaps the first prediction and should count as one TP.
    gt_tp = create_annotation(
        session=db_manager.persistent_session(),
        collection_id=dataset.collection_id,
        sample_id=image.sample_id,
        annotation_label_id=label.annotation_label_id,
        annotation_collection_name="gt",
    )
    # This GT box has no matching prediction and should count as one FN.
    gt_fn = create_annotation(
        session=db_manager.persistent_session(),
        collection_id=dataset.collection_id,
        sample_id=image.sample_id,
        annotation_label_id=label.annotation_label_id,
        annotation_data={"x": 100, "y": 100, "width": 20, "height": 20},
        annotation_collection_name="gt",
    )
    # This prediction overlaps the first GT box and should count as one TP.
    pred_tp = create_annotation(
        session=db_manager.persistent_session(),
        collection_id=dataset.collection_id,
        sample_id=image.sample_id,
        annotation_label_id=label.annotation_label_id,
        annotation_collection_name="pred",
    )
    # This prediction has no matching GT box and should count as one FP.
    pred_fp = create_annotation(
        session=db_manager.persistent_session(),
        collection_id=dataset.collection_id,
        sample_id=image.sample_id,
        annotation_label_id=label.annotation_label_id,
        annotation_data={"x": 200, "y": 200, "width": 20, "height": 20},
        annotation_collection_name="pred",
    )

    result = dataset.evaluate().object_detection(
        name="run-1",
        gt_annotation_source="gt",
        pred_annotation_source="pred",
        config=ObjectDetectionEvaluationConfig(iou_threshold=0.5),
    )
    assert result.sample_count == 1
    assert result.gt_annotation_count == 2
    assert result.pred_annotation_count == 2

    evaluation_runs = evaluation_run_resolver.get_all_by_dataset_id(
        session=db_manager.persistent_session(),
        dataset_id=dataset.dataset_id,
    )
    assert len(evaluation_runs) == 1
    assert evaluation_runs[0].name == "run-1"
    assert evaluation_runs[0].task_type == EvaluationTaskType.OBJECT_DETECTION
    assert evaluation_runs[0].config_json == {
        "iou_threshold": 0.5,
        "classwise": True,
        "compute_average_precision": False,
    }

    sample_metrics = evaluation_sample_metric_resolver.get_all_by_evaluation_run_id(
        session=db_manager.persistent_session(),
        evaluation_run_id=evaluation_runs[0].id,
    )
    assert {(metric.sample_id, metric.metric_name): metric.value for metric in sample_metrics} == {
        (image.sample_id, "tp"): 1.0,
        (image.sample_id, "fp"): 1.0,
        (image.sample_id, "fn"): 1.0,
    }

    annotation_metrics = evaluation_annotation_metric_resolver.get_all_by_evaluation_run_id(
        session=db_manager.persistent_session(),
        evaluation_run_id=evaluation_runs[0].id,
    )
    assert len(annotation_metrics) == 3
    annotation_metrics_by_type = {
        (m.pred_annotation_id, m.gt_annotation_id): m for m in annotation_metrics
    }
    # The TP metric has IoU value
    tp_metric = annotation_metrics_by_type[(pred_tp.sample_id, gt_tp.sample_id)]
    assert tp_metric.metric_name == "iou"
    assert tp_metric.value == pytest.approx(1.0)
    # The FP and FN metrics have no metric name or value
    fp_metric = annotation_metrics_by_type[(pred_fp.sample_id, None)]
    assert fp_metric.metric_name is None
    assert fp_metric.value is None
    fn_metric = annotation_metrics_by_type[(None, gt_fn.sample_id)]
    assert fn_metric.metric_name is None
    assert fn_metric.value is None


def test_object_detection_evaluation__raises_on_wrong_annotation_type(
    patch_collection: None,  # noqa: ARG001
) -> None:
    """Raises ValueError when a collection contains non-object-detection annotations."""
    dataset = ImageDataset.create(name="test_dataset")
    label = create_annotation_label(
        session=db_manager.persistent_session(), root_collection_id=dataset.collection_id
    )
    image = create_image(
        session=db_manager.persistent_session(), collection_id=dataset.collection_id
    )
    _create_gt_and_pred_collections(
        session=db_manager.persistent_session(), collection_id=dataset.collection_id
    )
    create_annotation(
        session=db_manager.persistent_session(),
        collection_id=dataset.collection_id,
        sample_id=image.sample_id,
        annotation_label_id=label.annotation_label_id,
        annotation_type=AnnotationType.CLASSIFICATION,
        annotation_collection_name="gt",
    )

    with pytest.raises(ValueError, match="object_detection"):
        dataset.evaluate().object_detection(
            name="run-1",
            gt_annotation_source="gt",
            pred_annotation_source="pred",
        )


def test_object_detection_evaluation__filters_to_samples_covered_by_both_collections(
    patch_collection: None,  # noqa: ARG001
) -> None:
    """Creates metrics only for samples covered by both GT and prediction collections."""
    dataset = ImageDataset.create(name="test_dataset")
    label = create_annotation_label(
        session=db_manager.persistent_session(),
        root_collection_id=dataset.collection_id,
    )
    image_covered_by_both = create_image(
        session=db_manager.persistent_session(),
        collection_id=dataset.collection_id,
        file_path_abs="/path/to/covered_by_both.png",
    )
    create_image(
        session=db_manager.persistent_session(),
        collection_id=dataset.collection_id,
        file_path_abs="/path/to/covered_only_by_gt.png",
    )
    create_image(
        session=db_manager.persistent_session(),
        collection_id=dataset.collection_id,
        file_path_abs="/path/to/uncovered.png",
    )
    _create_gt_and_pred_collections(
        session=db_manager.persistent_session(), collection_id=dataset.collection_id
    )
    create_annotation(
        session=db_manager.persistent_session(),
        collection_id=dataset.collection_id,
        sample_id=image_covered_by_both.sample_id,
        annotation_label_id=label.annotation_label_id,
        annotation_collection_name="gt",
    )
    create_annotation(
        session=db_manager.persistent_session(),
        collection_id=dataset.collection_id,
        sample_id=image_covered_by_both.sample_id,
        annotation_label_id=label.annotation_label_id,
        annotation_collection_name="pred",
    )

    result = dataset.evaluate().object_detection(
        name="run-1",
        gt_annotation_source="gt",
        pred_annotation_source="pred",
    )
    assert result.sample_count == 1
    assert result.gt_annotation_count == 1
    assert result.pred_annotation_count == 1

    evaluation_runs = evaluation_run_resolver.get_all_by_dataset_id(
        session=db_manager.persistent_session(),
        dataset_id=dataset.dataset_id,
    )
    assert len(evaluation_runs) == 1
    sample_metrics = evaluation_sample_metric_resolver.get_all_by_evaluation_run_id(
        session=db_manager.persistent_session(),
        evaluation_run_id=evaluation_runs[0].id,
    )
    assert len(sample_metrics) == 3
    assert {metric.sample_id for metric in sample_metrics} == {image_covered_by_both.sample_id}


def test_object_detection_evaluation__stores_average_precision_when_enabled(
    patch_collection: None,  # noqa: ARG001
) -> None:
    """Stores one average precision row per class and COCO IoU threshold."""
    dataset = ImageDataset.create(name="test_dataset")
    cat = create_annotation_label(
        session=db_manager.persistent_session(),
        root_collection_id=dataset.collection_id,
        label_name="cat",
    )
    dog = create_annotation_label(
        session=db_manager.persistent_session(),
        root_collection_id=dataset.collection_id,
        label_name="dog",
    )
    image = create_image(
        session=db_manager.persistent_session(), collection_id=dataset.collection_id
    )
    _create_gt_and_pred_collections(
        session=db_manager.persistent_session(), collection_id=dataset.collection_id
    )
    # The cat prediction matches its ground truth exactly, so its AP is 1.0 at every threshold.
    for source_name in ("gt", "pred"):
        create_annotation(
            session=db_manager.persistent_session(),
            collection_id=dataset.collection_id,
            sample_id=image.sample_id,
            annotation_label_id=cat.annotation_label_id,
            annotation_collection_name=source_name,
        )
    # The dog ground truth has no prediction, so its AP is 0.0 at every threshold.
    create_annotation(
        session=db_manager.persistent_session(),
        collection_id=dataset.collection_id,
        sample_id=image.sample_id,
        annotation_label_id=dog.annotation_label_id,
        annotation_data={"x": 200, "y": 200, "width": 20, "height": 20},
        annotation_collection_name="gt",
    )

    dataset.evaluate().object_detection(
        name="run-1",
        gt_annotation_source="gt",
        pred_annotation_source="pred",
        config=ObjectDetectionEvaluationConfig(compute_average_precision=True),
    )

    run_id = dataset.evaluate().list_runs()[0].id
    class_metrics = evaluation_class_metric_resolver.get_all_by_evaluation_run_id(
        session=db_manager.persistent_session(), evaluation_run_id=run_id
    )
    # The run's IoU threshold is 0.5, so only the other thresholds have an override.
    assert {
        (m.annotation_label_id, m.metric_name, m.config_override.get("iou_threshold", 0.5)): m.value
        for m in class_metrics
    } == {
        (label.annotation_label_id, "average_precision", threshold): pytest.approx(value)
        for label, value in ((cat, 1.0), (dog, 0.0))
        for threshold in average_precision.COCO_IOU_THRESHOLDS
    }
    assert [
        m.config_override for m in class_metrics if m.config_override.get("iou_threshold") is None
    ] == [{}, {}]


def test_object_detection_evaluation__average_precision_of_run_without_class_matching(
    patch_collection: None,  # noqa: ARG001
) -> None:
    """Records the class matching of average precision when the run matches across classes."""
    dataset = ImageDataset.create(name="test_dataset")
    label = create_annotation_label(
        session=db_manager.persistent_session(), root_collection_id=dataset.collection_id
    )
    image = create_image(
        session=db_manager.persistent_session(), collection_id=dataset.collection_id
    )
    _create_gt_and_pred_collections(
        session=db_manager.persistent_session(), collection_id=dataset.collection_id
    )
    for source_name in ("gt", "pred"):
        create_annotation(
            session=db_manager.persistent_session(),
            collection_id=dataset.collection_id,
            sample_id=image.sample_id,
            annotation_label_id=label.annotation_label_id,
            annotation_collection_name=source_name,
        )

    dataset.evaluate().object_detection(
        name="run-1",
        gt_annotation_source="gt",
        pred_annotation_source="pred",
        config=ObjectDetectionEvaluationConfig(classwise=False, compute_average_precision=True),
    )

    run_id = dataset.evaluate().list_runs()[0].id
    class_metrics = evaluation_class_metric_resolver.get_all_by_evaluation_run_id(
        session=db_manager.persistent_session(), evaluation_run_id=run_id
    )
    assert len(class_metrics) == len(average_precision.COCO_IOU_THRESHOLDS)
    assert all(m.config_override["classwise"] is True for m in class_metrics)


def test_object_detection_evaluation__no_average_precision_by_default(
    patch_collection: None,  # noqa: ARG001
) -> None:
    """Stores no average precision unless it is enabled in the config."""
    dataset = ImageDataset.create(name="test_dataset")
    label = create_annotation_label(
        session=db_manager.persistent_session(), root_collection_id=dataset.collection_id
    )
    image = create_image(
        session=db_manager.persistent_session(), collection_id=dataset.collection_id
    )
    _create_gt_and_pred_collections(
        session=db_manager.persistent_session(), collection_id=dataset.collection_id
    )
    for source_name in ("gt", "pred"):
        create_annotation(
            session=db_manager.persistent_session(),
            collection_id=dataset.collection_id,
            sample_id=image.sample_id,
            annotation_label_id=label.annotation_label_id,
            annotation_collection_name=source_name,
        )

    dataset.evaluate().object_detection(
        name="run-1", gt_annotation_source="gt", pred_annotation_source="pred"
    )

    run_id = dataset.evaluate().list_runs()[0].id
    assert (
        evaluation_class_metric_resolver.get_all_by_evaluation_run_id(
            session=db_manager.persistent_session(), evaluation_run_id=run_id
        )
        == []
    )


@pytest.mark.parametrize(
    ("gt_label_name", "pred_label_name", "pred_confidence", "expected_disagreement"),
    [
        # Confidence values must be exactly representable in float32
        # (DB column is float32-precision).
        # agree, c=0.5 -> 1 - c = 0.5
        ("A", "A", 0.5, 0.5),
        # disagree, c=0.25 -> c = 0.25
        ("A", "B", 0.25, 0.25),
        # agree, c defaults to 1.0 -> 1 - c = 0.0
        ("A", "A", None, 0.0),
        # disagree, c defaults to 1.0 -> c = 1.0
        ("A", "B", None, 1.0),
    ],
)
def test_classification_evaluation(
    patch_collection: None,  # noqa: ARG001
    gt_label_name: str,
    pred_label_name: str,
    pred_confidence: float | None,
    expected_disagreement: float,
) -> None:
    """Persists per-sample disagreement metric for matching and mismatching labels."""
    dataset = ImageDataset.create(name="test_dataset")
    gt_label = create_annotation_label(
        session=db_manager.persistent_session(),
        root_collection_id=dataset.collection_id,
        label_name=gt_label_name,
    )
    pred_label = (
        gt_label
        if pred_label_name == gt_label_name
        else create_annotation_label(
            session=db_manager.persistent_session(),
            root_collection_id=dataset.collection_id,
            label_name=pred_label_name,
        )
    )
    image = create_image(
        session=db_manager.persistent_session(), collection_id=dataset.collection_id
    )
    _create_gt_and_pred_collections(
        session=db_manager.persistent_session(), collection_id=dataset.collection_id
    )
    gt_annotation = create_annotation(
        session=db_manager.persistent_session(),
        collection_id=dataset.collection_id,
        sample_id=image.sample_id,
        annotation_label_id=gt_label.annotation_label_id,
        annotation_type=AnnotationType.CLASSIFICATION,
        annotation_collection_name="gt",
    )
    pred_annotation = create_annotation(
        session=db_manager.persistent_session(),
        collection_id=dataset.collection_id,
        sample_id=image.sample_id,
        annotation_label_id=pred_label.annotation_label_id,
        annotation_type=AnnotationType.CLASSIFICATION,
        annotation_data=({"confidence": pred_confidence} if pred_confidence is not None else None),
        annotation_collection_name="pred",
    )

    result = dataset.evaluate().classification(
        name="run-1",
        gt_annotation_source="gt",
        pred_annotation_source="pred",
        config=ClassificationEvaluationConfig(),
    )
    assert result.sample_count == 1
    assert result.gt_annotation_count == 1
    assert result.pred_annotation_count == 1

    evaluation_runs = evaluation_run_resolver.get_all_by_dataset_id(
        session=db_manager.persistent_session(),
        dataset_id=dataset.dataset_id,
    )
    assert len(evaluation_runs) == 1
    assert evaluation_runs[0].name == "run-1"
    assert evaluation_runs[0].task_type == EvaluationTaskType.CLASSIFICATION
    assert evaluation_runs[0].config_json == {}

    sample_metrics = evaluation_sample_metric_resolver.get_all_by_evaluation_run_id(
        session=db_manager.persistent_session(),
        evaluation_run_id=evaluation_runs[0].id,
    )
    assert {(metric.sample_id, metric.metric_name): metric.value for metric in sample_metrics} == {
        (image.sample_id, "disagreement"): expected_disagreement,
    }

    annotation_metrics = evaluation_annotation_metric_resolver.get_all_by_evaluation_run_id(
        session=db_manager.persistent_session(),
        evaluation_run_id=evaluation_runs[0].id,
    )
    assert len(annotation_metrics) == 1
    assert annotation_metrics[0].sample_id == image.sample_id
    assert annotation_metrics[0].gt_annotation_id == gt_annotation.sample_id
    assert annotation_metrics[0].pred_annotation_id == pred_annotation.sample_id
    assert annotation_metrics[0].metric_name == "disagreement"
    assert annotation_metrics[0].value == expected_disagreement


def test_classification_evaluation__persists_confusion_matrix_pairings(
    patch_collection: None,  # noqa: ARG001
) -> None:
    """Persists one GT/pred pairing per sample for confusion matrix aggregation."""
    dataset = ImageDataset.create(name="test_dataset")
    gt_label = create_annotation_label(
        session=db_manager.persistent_session(),
        root_collection_id=dataset.collection_id,
        label_name="cat",
    )
    pred_label = create_annotation_label(
        session=db_manager.persistent_session(),
        root_collection_id=dataset.collection_id,
        label_name="dog",
    )
    image = create_image(
        session=db_manager.persistent_session(), collection_id=dataset.collection_id
    )
    _create_gt_and_pred_collections(
        session=db_manager.persistent_session(), collection_id=dataset.collection_id
    )
    gt_annotation = create_annotation(
        session=db_manager.persistent_session(),
        collection_id=dataset.collection_id,
        sample_id=image.sample_id,
        annotation_label_id=gt_label.annotation_label_id,
        annotation_type=AnnotationType.CLASSIFICATION,
        annotation_collection_name="gt",
    )
    pred_annotation = create_annotation(
        session=db_manager.persistent_session(),
        collection_id=dataset.collection_id,
        sample_id=image.sample_id,
        annotation_label_id=pred_label.annotation_label_id,
        annotation_type=AnnotationType.CLASSIFICATION,
        annotation_data={"confidence": 0.75},
        annotation_collection_name="pred",
    )

    dataset.evaluate().classification(
        name="run-1",
        gt_annotation_source="gt",
        pred_annotation_source="pred",
    )

    evaluation_runs = evaluation_run_resolver.get_all_by_dataset_id(
        session=db_manager.persistent_session(),
        dataset_id=dataset.dataset_id,
    )
    annotation_metrics = evaluation_annotation_metric_resolver.get_all_by_evaluation_run_id(
        session=db_manager.persistent_session(),
        evaluation_run_id=evaluation_runs[0].id,
    )

    assert len(annotation_metrics) == 1
    assert annotation_metrics[0].gt_annotation_id == gt_annotation.sample_id
    assert annotation_metrics[0].pred_annotation_id == pred_annotation.sample_id
    assert annotation_metrics[0].metric_name == "disagreement"
    assert annotation_metrics[0].value == 0.75


@pytest.mark.parametrize(
    ("collection_name", "kind"),
    [("gt", "ground truth"), ("pred", "prediction")],
)
def test_classification_evaluation__raises_on_multiple_annotations(
    patch_collection: None,  # noqa: ARG001
    collection_name: str,
    kind: str,
) -> None:
    """Raises ValueError when a sample has more than one annotation in one collection."""
    dataset = ImageDataset.create(name="test_dataset")
    label = create_annotation_label(
        session=db_manager.persistent_session(), root_collection_id=dataset.collection_id
    )
    image = create_image(
        session=db_manager.persistent_session(), collection_id=dataset.collection_id
    )
    _create_gt_and_pred_collections(
        session=db_manager.persistent_session(), collection_id=dataset.collection_id
    )
    # The other collection has exactly one annotation. Confidence only matters
    # for predictions, so only set it on the pred side.
    other_collection_name = "pred" if collection_name == "gt" else "gt"
    create_annotation(
        session=db_manager.persistent_session(),
        collection_id=dataset.collection_id,
        sample_id=image.sample_id,
        annotation_label_id=label.annotation_label_id,
        annotation_type=AnnotationType.CLASSIFICATION,
        annotation_data={"confidence": 0.5} if other_collection_name == "pred" else None,
        annotation_collection_name=other_collection_name,
    )
    # The target collection has two annotations on the same sample.
    for _ in range(2):
        create_annotation(
            session=db_manager.persistent_session(),
            collection_id=dataset.collection_id,
            sample_id=image.sample_id,
            annotation_label_id=label.annotation_label_id,
            annotation_type=AnnotationType.CLASSIFICATION,
            annotation_data={"confidence": 0.5} if collection_name == "pred" else None,
            annotation_collection_name=collection_name,
        )

    with pytest.raises(ValueError, match=f"exactly 1 {kind} annotation"):
        dataset.evaluate().classification(
            name="run-1",
            gt_annotation_source="gt",
            pred_annotation_source="pred",
        )


def test_classification_evaluation__raises_on_wrong_annotation_type(
    patch_collection: None,  # noqa: ARG001
) -> None:
    """Raises ValueError when a collection contains non-classification annotations."""
    dataset = ImageDataset.create(name="test_dataset")
    label = create_annotation_label(
        session=db_manager.persistent_session(), root_collection_id=dataset.collection_id
    )
    image = create_image(
        session=db_manager.persistent_session(), collection_id=dataset.collection_id
    )
    _create_gt_and_pred_collections(
        session=db_manager.persistent_session(), collection_id=dataset.collection_id
    )
    create_annotation(
        session=db_manager.persistent_session(),
        collection_id=dataset.collection_id,
        sample_id=image.sample_id,
        annotation_label_id=label.annotation_label_id,
        annotation_type=AnnotationType.OBJECT_DETECTION,
        annotation_collection_name="gt",
    )

    with pytest.raises(ValueError, match="classification"):
        dataset.evaluate().classification(
            name="run-1",
            gt_annotation_source="gt",
            pred_annotation_source="pred",
        )


def test_segmentation_evaluation(
    patch_collection: None,  # noqa: ARG001
) -> None:
    """Creates an evaluation run for semantic segmentation and persists per-image metrics."""
    dataset = ImageDataset.create(name="test_dataset")
    dog_label = create_annotation_label(
        session=db_manager.persistent_session(),
        root_collection_id=dataset.collection_id,
        label_name="dog",
    )
    image = create_image(
        session=db_manager.persistent_session(),
        collection_id=dataset.collection_id,
        width=4,
        height=3,
    )
    _create_gt_and_pred_collections(
        session=db_manager.persistent_session(), collection_id=dataset.collection_id
    )
    mask_data = {
        "x": 0,
        "y": 0,
        "width": 4,
        "height": 3,
        "segmentation_mask": [0, 4, 4, 4],
    }
    for collection_name in ("gt", "pred"):
        create_annotation(
            session=db_manager.persistent_session(),
            collection_id=dataset.collection_id,
            sample_id=image.sample_id,
            annotation_label_id=dog_label.annotation_label_id,
            annotation_type=AnnotationType.SEGMENTATION_MASK,
            annotation_data=mask_data,
            annotation_collection_name=collection_name,
        )

    result = dataset.evaluate().semantic_segmentation(
        name="seg-run-1",
        gt_annotation_source="gt",
        pred_annotation_source="pred",
    )
    assert result.sample_count == 1
    assert result.gt_annotation_count == 1
    assert result.pred_annotation_count == 1

    evaluation_runs = evaluation_run_resolver.get_all_by_dataset_id(
        session=db_manager.persistent_session(),
        dataset_id=dataset.dataset_id,
    )
    assert len(evaluation_runs) == 1
    assert evaluation_runs[0].name == "seg-run-1"
    assert evaluation_runs[0].task_type == EvaluationTaskType.SEMANTIC_SEGMENTATION

    sample_metrics = evaluation_sample_metric_resolver.get_all_by_evaluation_run_id(
        session=db_manager.persistent_session(),
        evaluation_run_id=evaluation_runs[0].id,
    )
    assert len(sample_metrics) == 1
    metric = sample_metrics[0]
    assert metric.sample_id == image.sample_id
    assert metric.metric_name == "miou"
    assert metric.value == pytest.approx(1.0)


@pytest.mark.usefixtures("patch_collection")
def test_segmentation_evaluation__skips_samples_with_nothing_to_score(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Scores only the sample with masks and warns once about the covered empty samples."""
    # One sample per batch catches a warning that is logged inside the batch loop.
    monkeypatch.setattr(batching, "batched", functools.partial(batching.batched, batch_size=1))
    dataset = ImageDataset.create(name="test_dataset")
    session = db_manager.persistent_session()
    dog_label = create_annotation_label(
        session=session, root_collection_id=dataset.collection_id, label_name="dog"
    )
    image_a = create_image(session=session, collection_id=dataset.collection_id, width=4, height=3)
    empty_images = [
        create_image(
            session=session,
            collection_id=dataset.collection_id,
            file_path_abs=f"/path/to/empty_{index}.png",
            width=4,
            height=3,
        )
        for index in range(2)
    ]
    _create_gt_and_pred_collections(session=session, collection_id=dataset.collection_id)
    mask_data = {
        "x": 0,
        "y": 0,
        "width": 4,
        "height": 3,
        "segmentation_mask": [0, 4, 4, 4],
    }
    for collection_name in ("gt", "pred"):
        create_annotation(
            session=session,
            collection_id=dataset.collection_id,
            sample_id=image_a.sample_id,
            annotation_label_id=dog_label.annotation_label_id,
            annotation_type=AnnotationType.SEGMENTATION_MASK,
            annotation_data=mask_data,
            annotation_collection_name=collection_name,
        )
        annotation_collection_id = collection_resolver.get_or_create_child_collection(
            session=session,
            collection_id=dataset.collection_id,
            sample_type=SampleType.ANNOTATION,
            name=collection_name,
        )
        annotation_collection_coverage_resolver.add_many(
            session=session,
            annotation_collection_id=annotation_collection_id,
            parent_sample_ids=[image.sample_id for image in empty_images],
        )

    with caplog.at_level("WARNING"):
        result = dataset.evaluate().semantic_segmentation(
            name="seg-run-1",
            gt_annotation_source="gt",
            pred_annotation_source="pred",
        )

    assert result.sample_count == 3
    evaluation_runs = evaluation_run_resolver.get_all_by_dataset_id(
        session=session, dataset_id=dataset.dataset_id
    )
    sample_metrics = evaluation_sample_metric_resolver.get_all_by_evaluation_run_id(
        session=session, evaluation_run_id=evaluation_runs[0].id
    )
    assert [(metric.sample_id, metric.metric_name) for metric in sample_metrics] == [
        (image_a.sample_id, "miou")
    ]
    warnings = [record for record in caplog.records if record.levelname == "WARNING"]
    assert len(warnings) == 1
    assert warnings[0].getMessage() == (
        "Semantic segmentation evaluation skipped 2 samples with nothing to score."
    )


def test_segmentation_evaluation__raises_on_wrong_annotation_type(
    patch_collection: None,  # noqa: ARG001
) -> None:
    """Raises ValueError when a collection contains non-segmentation annotations."""
    dataset = ImageDataset.create(name="test_dataset")
    label = create_annotation_label(
        session=db_manager.persistent_session(), root_collection_id=dataset.collection_id
    )
    image = create_image(
        session=db_manager.persistent_session(), collection_id=dataset.collection_id
    )
    _create_gt_and_pred_collections(
        session=db_manager.persistent_session(), collection_id=dataset.collection_id
    )
    create_annotation(
        session=db_manager.persistent_session(),
        collection_id=dataset.collection_id,
        sample_id=image.sample_id,
        annotation_label_id=label.annotation_label_id,
        annotation_type=AnnotationType.OBJECT_DETECTION,
        annotation_collection_name="gt",
    )

    with pytest.raises(ValueError, match="segmentation_mask"):
        dataset.evaluate().semantic_segmentation(
            name="seg-run-1",
            gt_annotation_source="gt",
            pred_annotation_source="pred",
        )


@pytest.mark.usefixtures("patch_collection")
def test_segmentation_evaluation__polygon_gt_mask_pred() -> None:
    dataset, sample_id = _create_segmentation_dataset(width=4, height=2)
    _add_polygon(
        dataset=dataset, sample_id=sample_id, source="gt", label_name="dog", polygons=LEFT_SQUARE
    )
    _add_mask(dataset=dataset, sample_id=sample_id, source="pred", label_name="dog", mask=FULL_MASK)

    assert _run_semantic_segmentation(dataset=dataset) == [pytest.approx(0.5)]


@pytest.mark.usefixtures("patch_collection")
def test_segmentation_evaluation__polygons_both_sides() -> None:
    dataset, sample_id = _create_segmentation_dataset(width=4, height=2)
    _add_polygon(
        dataset=dataset, sample_id=sample_id, source="gt", label_name="dog", polygons=LEFT_SQUARE
    )
    _add_polygon(
        dataset=dataset,
        sample_id=sample_id,
        source="pred",
        label_name="dog",
        polygons=MIDDLE_SQUARE,
    )

    assert _run_semantic_segmentation(dataset=dataset) == [pytest.approx(1 / 3)]


@pytest.mark.usefixtures("patch_collection")
def test_segmentation_evaluation__mixed_sources() -> None:
    dataset, sample_id = _create_segmentation_dataset(width=4, height=2)
    _add_polygon(
        dataset=dataset, sample_id=sample_id, source="gt", label_name="dog", polygons=LEFT_SQUARE
    )
    _add_mask(
        dataset=dataset, sample_id=sample_id, source="gt", label_name="cat", mask=TOP_ROW_MASK
    )
    _add_mask(dataset=dataset, sample_id=sample_id, source="pred", label_name="dog", mask=FULL_MASK)
    _add_polygon(
        dataset=dataset,
        sample_id=sample_id,
        source="pred",
        label_name="cat",
        polygons=TOP_ROW_POLYGON,
    )

    assert _run_semantic_segmentation(dataset=dataset) == [pytest.approx(0.75)]


@pytest.mark.usefixtures("patch_collection")
def test_segmentation_evaluation__skips_sample_with_only_empty_polygons(
    caplog: pytest.LogCaptureFixture,
) -> None:
    dataset, sample_id = _create_segmentation_dataset(width=4, height=2)
    _add_polygon(
        dataset=dataset,
        sample_id=sample_id,
        source="gt",
        label_name="dog",
        polygons=OFF_IMAGE_POLYGON,
    )
    _add_polygon(
        dataset=dataset,
        sample_id=sample_id,
        source="pred",
        label_name="dog",
        polygons=OFF_IMAGE_POLYGON,
    )

    with caplog.at_level("WARNING"):
        miou_values = _run_semantic_segmentation(dataset=dataset)

    assert miou_values == []
    warnings = [record for record in caplog.records if record.levelname == "WARNING"]
    assert len(warnings) == 1
    assert warnings[0].getMessage() == (
        "Semantic segmentation evaluation skipped 1 samples with nothing to score."
    )


def test_list_runs(
    patch_collection: None,  # noqa: ARG001
) -> None:
    """Returns a view per run, with resolved source names and the run configuration."""
    dataset = ImageDataset.create(name="test_dataset")
    label = create_annotation_label(
        session=db_manager.persistent_session(),
        root_collection_id=dataset.collection_id,
    )
    image = create_image(
        session=db_manager.persistent_session(), collection_id=dataset.collection_id
    )
    _create_gt_and_pred_collections(
        session=db_manager.persistent_session(), collection_id=dataset.collection_id
    )
    for source_name in ("gt", "pred"):
        create_annotation(
            session=db_manager.persistent_session(),
            collection_id=dataset.collection_id,
            sample_id=image.sample_id,
            annotation_label_id=label.annotation_label_id,
            annotation_collection_name=source_name,
        )
    for run_name in ("run-a", "run-b"):
        dataset.evaluate().object_detection(
            name=run_name,
            gt_annotation_source="gt",
            pred_annotation_source="pred",
        )

    views = dataset.evaluate().list_runs()

    assert len(views) == 2
    assert {view.name for view in views} == {"run-a", "run-b"}
    view = next(view for view in views if view.name == "run-a")
    assert view.gt_annotation_source == "gt"
    assert view.pred_annotation_source == "pred"
    assert set(view.evaluation_run_configuration) == {
        "iou_threshold",
        "classwise",
        "compute_average_precision",
    }


def test_list_runs__no_runs_returns_empty(
    patch_collection: None,  # noqa: ARG001
) -> None:
    """Returns an empty list when the dataset has no evaluation runs."""
    dataset = ImageDataset.create(name="test_dataset")

    assert dataset.evaluate().list_runs() == []


def test_confusion_matrix(
    patch_collection: None,  # noqa: ARG001
) -> None:
    """Returns the confusion matrix for a run from its persisted annotation pairings."""
    dataset = ImageDataset.create(name="test_dataset")
    gt_label = create_annotation_label(
        session=db_manager.persistent_session(),
        root_collection_id=dataset.collection_id,
        label_name="cat",
    )
    pred_label = create_annotation_label(
        session=db_manager.persistent_session(),
        root_collection_id=dataset.collection_id,
        label_name="dog",
    )
    image = create_image(
        session=db_manager.persistent_session(), collection_id=dataset.collection_id
    )
    _create_gt_and_pred_collections(
        session=db_manager.persistent_session(), collection_id=dataset.collection_id
    )
    create_annotation(
        session=db_manager.persistent_session(),
        collection_id=dataset.collection_id,
        sample_id=image.sample_id,
        annotation_label_id=gt_label.annotation_label_id,
        annotation_type=AnnotationType.CLASSIFICATION,
        annotation_collection_name="gt",
    )
    create_annotation(
        session=db_manager.persistent_session(),
        collection_id=dataset.collection_id,
        sample_id=image.sample_id,
        annotation_label_id=pred_label.annotation_label_id,
        annotation_type=AnnotationType.CLASSIFICATION,
        annotation_collection_name="pred",
    )
    dataset.evaluate().classification(
        name="run-1",
        gt_annotation_source="gt",
        pred_annotation_source="pred",
    )
    run_id = dataset.evaluate().list_runs()[0].id

    matrix = dataset.evaluate().confusion_matrix(run_id=run_id)

    assert matrix.row_labels == ["cat", "dog", NO_GROUND_TRUTH_ROW_LABEL]
    assert matrix.col_labels == ["cat", "dog", NO_PREDICTION_COL_LABEL]
    assert matrix.counts == [[0, 1, 0], [0, 0, 0], [0, 0, 0]]


def test_confusion_matrix__run_not_found_raises(
    patch_collection: None,  # noqa: ARG001
) -> None:
    """Raises ValueError when the run does not exist."""
    dataset = ImageDataset.create(name="test_dataset")

    with pytest.raises(ValueError, match="not found"):
        dataset.evaluate().confusion_matrix(run_id=uuid4())


@pytest.mark.usefixtures("both_transports")
def test_confusion_matrix__unsupported_task_type_raises(db_session: Session) -> None:
    """Raises NotImplementedError for a task type without a confusion matrix."""
    collection = create_collection(session=db_session, collection_name="test_dataset")
    gt_collection = create_collection(
        session=db_session,
        parent_collection_id=collection.collection_id,
        sample_type=SampleType.ANNOTATION,
    )
    pred_collection = create_collection(
        session=db_session,
        parent_collection_id=collection.collection_id,
        sample_type=SampleType.ANNOTATION,
    )
    run = evaluation_run_resolver.create(
        session=db_session,
        evaluation_run_input=EvaluationRunCreate(
            name="seg-run",
            gt_annotation_collection_id=gt_collection.collection_id,
            pred_annotation_collection_id=pred_collection.collection_id,
            dataset_id=collection.dataset_id,
            task_type=EvaluationTaskType.SEMANTIC_SEGMENTATION,
        ),
    )
    dataset = ImageDataset.load(name="test_dataset")

    with pytest.raises(NotImplementedError, match="semantic_segmentation"):
        dataset.evaluate().confusion_matrix(run_id=run.id)


def test_confusion_matrix__run_from_another_dataset_raises(
    patch_collection: None,  # noqa: ARG001
) -> None:
    """Rejects a run that belongs to a different dataset."""
    other_dataset = ImageDataset.create(name="other_dataset")
    gt_collection = create_collection(
        session=db_manager.persistent_session(),
        parent_collection_id=other_dataset.collection_id,
        sample_type=SampleType.ANNOTATION,
    )
    pred_collection = create_collection(
        session=db_manager.persistent_session(),
        parent_collection_id=other_dataset.collection_id,
        sample_type=SampleType.ANNOTATION,
    )
    run = evaluation_run_resolver.create(
        session=db_manager.persistent_session(),
        evaluation_run_input=EvaluationRunCreate(
            name="run-1",
            gt_annotation_collection_id=gt_collection.collection_id,
            pred_annotation_collection_id=pred_collection.collection_id,
            dataset_id=other_dataset.dataset_id,
            task_type=EvaluationTaskType.OBJECT_DETECTION,
        ),
    )
    dataset = ImageDataset.create(name="test_dataset")

    with pytest.raises(ValueError, match="not found in this dataset"):
        dataset.evaluate().confusion_matrix(run_id=run.id)


@pytest.mark.filterwarnings("ignore:filter_by_sample_ids is deprecated:DeprecationWarning")
def test_readback_does_not_materialize_sample_ids(
    patch_collection: None,  # noqa: ARG001
) -> None:
    """Reading back runs leaves the sample IDs unmaterialized; a write materializes them."""
    dataset = ImageDataset.create(name="test_dataset")
    label = create_annotation_label(
        session=db_manager.persistent_session(), root_collection_id=dataset.collection_id
    )
    image = create_image(
        session=db_manager.persistent_session(), collection_id=dataset.collection_id
    )
    _create_gt_and_pred_collections(
        session=db_manager.persistent_session(), collection_id=dataset.collection_id
    )
    for source_name in ("gt", "pred"):
        create_annotation(
            session=db_manager.persistent_session(),
            collection_id=dataset.collection_id,
            sample_id=image.sample_id,
            annotation_label_id=label.annotation_label_id,
            annotation_collection_name=source_name,
        )
    # A query with sample IDs uses the SQL path, which reads the sample IDs.
    query = dataset.query().filter_by_sample_ids(select(SampleTable.sample_id))
    evaluator = dataset.evaluate(query=query)

    evaluator.list_runs()
    # The cached property is absent until read, so readback did not scan the dataset.
    assert "sample_ids" not in vars(evaluator)

    evaluator.object_detection(
        name="run-1", gt_annotation_source="gt", pred_annotation_source="pred"
    )
    assert "sample_ids" in vars(evaluator)


def test_write_method_does_not_shrink_cached_sample_ids(
    patch_collection: None,  # noqa: ARG001
) -> None:
    """A write method restricts to covered samples without mutating the cached set."""
    dataset = ImageDataset.create(name="test_dataset")
    label = create_annotation_label(
        session=db_manager.persistent_session(), root_collection_id=dataset.collection_id
    )
    covered_image = create_image(
        session=db_manager.persistent_session(),
        collection_id=dataset.collection_id,
        file_path_abs="/path/to/covered.png",
    )
    uncovered_image = create_image(
        session=db_manager.persistent_session(),
        collection_id=dataset.collection_id,
        file_path_abs="/path/to/uncovered.png",
    )
    _create_gt_and_pred_collections(
        session=db_manager.persistent_session(), collection_id=dataset.collection_id
    )
    for source_name in ("gt", "pred"):
        create_annotation(
            session=db_manager.persistent_session(),
            collection_id=dataset.collection_id,
            sample_id=covered_image.sample_id,
            annotation_label_id=label.annotation_label_id,
            annotation_collection_name=source_name,
        )
    evaluator = dataset.evaluate(query=dataset.query()[:2])

    evaluator.object_detection(
        name="run-1", gt_annotation_source="gt", pred_annotation_source="pred"
    )

    assert evaluator.sample_ids == {covered_image.sample_id, uncovered_image.sample_id}


def test_metrics(
    patch_collection: None,  # noqa: ARG001
) -> None:
    """Derives aggregate metrics for a run from its persisted annotation pairings."""
    dataset = ImageDataset.create(name="test_dataset")
    label = create_annotation_label(
        session=db_manager.persistent_session(),
        root_collection_id=dataset.collection_id,
        label_name="cat",
    )
    image = create_image(
        session=db_manager.persistent_session(), collection_id=dataset.collection_id
    )
    _create_gt_and_pred_collections(
        session=db_manager.persistent_session(), collection_id=dataset.collection_id
    )
    for source_name in ("gt", "pred"):
        create_annotation(
            session=db_manager.persistent_session(),
            collection_id=dataset.collection_id,
            sample_id=image.sample_id,
            annotation_label_id=label.annotation_label_id,
            annotation_type=AnnotationType.CLASSIFICATION,
            annotation_collection_name=source_name,
        )
    dataset.evaluate().classification(
        name="run-1",
        gt_annotation_source="gt",
        pred_annotation_source="pred",
    )
    run_id = dataset.evaluate().list_runs()[0].id

    metrics = dataset.evaluate().metrics(run_id=run_id)

    assert [entry.label for entry in metrics.per_class] == ["cat"]
    assert metrics.per_class[0].precision == pytest.approx(1.0)
    assert metrics.per_class[0].recall == pytest.approx(1.0)
    assert metrics.per_class[0].f1 == pytest.approx(1.0)
    assert metrics.per_class[0].support == 1
    assert metrics.accuracy == pytest.approx(1.0)


def test_metrics__object_detection(
    patch_collection: None,  # noqa: ARG001
) -> None:
    """Derives aggregate metrics for an object-detection run; accuracy is undefined."""
    dataset = ImageDataset.create(name="test_dataset")
    label = create_annotation_label(
        session=db_manager.persistent_session(),
        root_collection_id=dataset.collection_id,
        label_name="cat",
    )
    image = create_image(
        session=db_manager.persistent_session(), collection_id=dataset.collection_id
    )
    _create_gt_and_pred_collections(
        session=db_manager.persistent_session(), collection_id=dataset.collection_id
    )
    # One TP: an overlapping gt box and prediction.
    create_annotation(
        session=db_manager.persistent_session(),
        collection_id=dataset.collection_id,
        sample_id=image.sample_id,
        annotation_label_id=label.annotation_label_id,
        annotation_collection_name="gt",
    )
    create_annotation(
        session=db_manager.persistent_session(),
        collection_id=dataset.collection_id,
        sample_id=image.sample_id,
        annotation_label_id=label.annotation_label_id,
        annotation_collection_name="pred",
    )
    # One FN: a gt box with no matching prediction.
    create_annotation(
        session=db_manager.persistent_session(),
        collection_id=dataset.collection_id,
        sample_id=image.sample_id,
        annotation_label_id=label.annotation_label_id,
        annotation_data={"x": 100, "y": 100, "width": 20, "height": 20},
        annotation_collection_name="gt",
    )
    # One FP: a prediction with no matching gt box.
    create_annotation(
        session=db_manager.persistent_session(),
        collection_id=dataset.collection_id,
        sample_id=image.sample_id,
        annotation_label_id=label.annotation_label_id,
        annotation_data={"x": 200, "y": 200, "width": 20, "height": 20},
        annotation_collection_name="pred",
    )
    dataset.evaluate().object_detection(
        name="run-1",
        gt_annotation_source="gt",
        pred_annotation_source="pred",
        config=ObjectDetectionEvaluationConfig(iou_threshold=0.5),
    )
    run_id = dataset.evaluate().list_runs()[0].id

    metrics = dataset.evaluate().metrics(run_id=run_id)

    assert [entry.label for entry in metrics.per_class] == ["cat"]
    assert metrics.per_class[0].precision == pytest.approx(0.5)  # 1 tp / (1 tp + 1 fp)
    assert metrics.per_class[0].recall == pytest.approx(0.5)  # 1 tp / (1 tp + 1 fn)
    assert metrics.per_class[0].f1 == pytest.approx(0.5)
    assert metrics.per_class[0].support == 2  # 1 tp + 1 fn
    assert metrics.precision == pytest.approx(0.5)
    assert metrics.recall == pytest.approx(0.5)
    assert metrics.f1 == pytest.approx(0.5)
    # Accuracy is undefined for detection: predictions and ground truths are matched.
    assert metrics.accuracy is None


def test_metrics__object_detection_average_precision(
    patch_collection: None,  # noqa: ARG001
) -> None:
    """Reads the stored average precision per class and averages it over the classes."""
    dataset = ImageDataset.create(name="test_dataset")
    run_id = _create_run_with_average_precision(dataset=dataset)

    metrics = dataset.evaluate().metrics(run_id=run_id)

    by_label = {entry.label: entry for entry in metrics.per_class}
    matched = [0.5, 0.55, 0.6, 0.65, 0.7]
    unmatched = [0.75, 0.8, 0.85, 0.9, 0.95]
    assert by_label["cat"].average_precision == pytest.approx(0.5)
    assert by_label["cat"].average_precision_by_iou_threshold == pytest.approx(
        {**dict.fromkeys(matched, 1.0), **dict.fromkeys(unmatched, 0.0)}
    )
    assert by_label["dog"].average_precision == pytest.approx(0.0)
    assert by_label["dog"].average_precision_by_iou_threshold == pytest.approx(
        dict.fromkeys(matched + unmatched, 0.0)
    )
    # The bird is only predicted, so it has no average precision and is not in the means.
    assert by_label["bird"].average_precision is None
    assert by_label["bird"].average_precision_by_iou_threshold is None
    assert metrics.mean_average_precision == pytest.approx(0.25)
    assert metrics.mean_average_precision_by_iou_threshold == pytest.approx(
        {**dict.fromkeys(matched, 0.5), **dict.fromkeys(unmatched, 0.0)}
    )


@pytest.mark.postgres_only  # DuckDB rejects renaming a label that annotations reference.
def test_metrics__object_detection_average_precision_after_label_rename(
    patch_collection: None,  # noqa: ARG001
) -> None:
    """Keeps the average precision of a class when its label is renamed."""
    dataset = ImageDataset.create(name="test_dataset")
    run_id = _create_run_with_average_precision(dataset=dataset)
    cat = annotation_label_resolver.get_by_label_name(
        session=db_manager.persistent_session(), dataset_id=dataset.dataset_id, label_name="cat"
    )
    assert cat is not None
    annotation_label_resolver.update(
        session=db_manager.persistent_session(),
        label_id=cat.annotation_label_id,
        label_data=AnnotationLabelCreate(
            dataset_id=dataset.dataset_id, annotation_label_name="kitten"
        ),
    )

    metrics = dataset.evaluate().metrics(run_id=run_id)

    by_label = {entry.label: entry for entry in metrics.per_class}
    assert by_label["kitten"].average_precision == pytest.approx(0.5)
    assert metrics.mean_average_precision == pytest.approx(0.25)


def test_metrics__object_detection_average_precision_skips_unknown_labels(
    patch_collection: None,  # noqa: ARG001
    mocker: MockerFixture,
) -> None:
    """Ignores stored values whose label no longer exists."""
    dataset = ImageDataset.create(name="test_dataset")
    run_id = _create_run_with_average_precision(dataset=dataset)
    fox_id = create_annotation_label(
        session=db_manager.persistent_session(),
        root_collection_id=dataset.collection_id,
        label_name="fox",
    ).annotation_label_id
    evaluation_class_metric_resolver.create_many(
        session=db_manager.persistent_session(),
        records=[
            EvaluationClassMetricCreate(
                evaluation_run_id=run_id,
                annotation_label_id=fox_id,
                metric_name=average_precision.METRIC_NAME,
                value=0.9,
            )
        ],
    )
    # The foreign key keeps a class metric of a deleted label out of the database. Databases
    # created before the foreign key can still have one, so the read hides the fox label.
    get_by_ids = annotation_label_resolver.get_by_ids
    mocker.patch.object(
        annotation_label_resolver,
        "get_by_ids",
        side_effect=lambda session, ids: [
            label
            for label in get_by_ids(session=session, ids=ids)
            if label.annotation_label_id != fox_id
        ],
    )

    metrics = dataset.evaluate().metrics(run_id=run_id)

    assert metrics.mean_average_precision == pytest.approx(0.25)


def test_metrics__object_detection_without_average_precision(
    patch_collection: None,  # noqa: ARG001
) -> None:
    """Leaves the average precision fields unset if the run did not compute them."""
    dataset = ImageDataset.create(name="test_dataset")
    label = create_annotation_label(
        session=db_manager.persistent_session(), root_collection_id=dataset.collection_id
    )
    image = create_image(
        session=db_manager.persistent_session(), collection_id=dataset.collection_id
    )
    _create_gt_and_pred_collections(
        session=db_manager.persistent_session(), collection_id=dataset.collection_id
    )
    for source_name in ("gt", "pred"):
        create_annotation(
            session=db_manager.persistent_session(),
            collection_id=dataset.collection_id,
            sample_id=image.sample_id,
            annotation_label_id=label.annotation_label_id,
            annotation_collection_name=source_name,
        )
    dataset.evaluate().object_detection(
        name="run-1", gt_annotation_source="gt", pred_annotation_source="pred"
    )
    run_id = dataset.evaluate().list_runs()[0].id

    metrics = dataset.evaluate().metrics(run_id=run_id)

    assert metrics.per_class[0].average_precision is None
    assert metrics.mean_average_precision is None
    assert metrics.mean_average_precision_by_iou_threshold is None


def test_metrics__run_not_found_raises(
    patch_collection: None,  # noqa: ARG001
) -> None:
    """Raises ValueError when the run does not exist."""
    dataset = ImageDataset.create(name="test_dataset")

    with pytest.raises(ValueError, match="not found"):
        dataset.evaluate().metrics(run_id=uuid4())


def test_metrics__unsupported_task_type_raises(
    patch_collection: None,  # noqa: ARG001
) -> None:
    """Raises NotImplementedError for a task type without confusion-derived metrics."""
    dataset = ImageDataset.create(name="test_dataset")
    gt_collection = create_collection(
        session=db_manager.persistent_session(),
        parent_collection_id=dataset.collection_id,
        sample_type=SampleType.ANNOTATION,
    )
    pred_collection = create_collection(
        session=db_manager.persistent_session(),
        parent_collection_id=dataset.collection_id,
        sample_type=SampleType.ANNOTATION,
    )
    run = evaluation_run_resolver.create(
        session=db_manager.persistent_session(),
        evaluation_run_input=EvaluationRunCreate(
            name="seg-run",
            gt_annotation_collection_id=gt_collection.collection_id,
            pred_annotation_collection_id=pred_collection.collection_id,
            dataset_id=dataset.dataset_id,
            task_type=EvaluationTaskType.SEMANTIC_SEGMENTATION,
        ),
    )

    with pytest.raises(NotImplementedError, match="semantic_segmentation"):
        dataset.evaluate().metrics(run_id=run.id)


def test_metrics__run_from_another_dataset_raises(
    patch_collection: None,  # noqa: ARG001
) -> None:
    """Rejects a run that belongs to a different dataset."""
    other_dataset = ImageDataset.create(name="other_dataset")
    gt_collection = create_collection(
        session=db_manager.persistent_session(),
        parent_collection_id=other_dataset.collection_id,
        sample_type=SampleType.ANNOTATION,
    )
    pred_collection = create_collection(
        session=db_manager.persistent_session(),
        parent_collection_id=other_dataset.collection_id,
        sample_type=SampleType.ANNOTATION,
    )
    run = evaluation_run_resolver.create(
        session=db_manager.persistent_session(),
        evaluation_run_input=EvaluationRunCreate(
            name="run-1",
            gt_annotation_collection_id=gt_collection.collection_id,
            pred_annotation_collection_id=pred_collection.collection_id,
            dataset_id=other_dataset.dataset_id,
            task_type=EvaluationTaskType.OBJECT_DETECTION,
        ),
    )
    dataset = ImageDataset.create(name="test_dataset")

    with pytest.raises(ValueError, match="not found in this dataset"):
        dataset.evaluate().metrics(run_id=run.id)


def test_sample_metrics(
    patch_collection: None,  # noqa: ARG001
) -> None:
    """Returns the metric values of each sample of the run, ordered by sample ID and metric name."""
    dataset = ImageDataset.create(name="test_dataset")
    session = db_manager.persistent_session()
    label = create_annotation_label(session=session, root_collection_id=dataset.collection_id)
    images = [
        create_image(
            session=session,
            collection_id=dataset.collection_id,
            file_path_abs=f"/path/to/{name}.png",
        )
        for name in ("image_a", "image_b")
    ]
    _create_gt_and_pred_collections(session=session, collection_id=dataset.collection_id)
    for image in images:
        for source_name in ("gt", "pred"):
            create_annotation(
                session=session,
                collection_id=dataset.collection_id,
                sample_id=image.sample_id,
                annotation_label_id=label.annotation_label_id,
                annotation_data=CAT_GT_BOX,
                annotation_collection_name=source_name,
            )
    result = dataset.evaluate().object_detection(
        name="run-1", gt_annotation_source="gt", pred_annotation_source="pred"
    )

    sample_metrics = dataset.evaluate().sample_metrics(run_id=result.evaluation_run_id)

    first_id, second_id = sorted(image.sample_id for image in images)
    assert sample_metrics == [
        EvaluationSampleMetricView(sample_id=first_id, metric_name="fn", value=0.0),
        EvaluationSampleMetricView(sample_id=first_id, metric_name="fp", value=0.0),
        EvaluationSampleMetricView(sample_id=first_id, metric_name="tp", value=1.0),
        EvaluationSampleMetricView(sample_id=second_id, metric_name="fn", value=0.0),
        EvaluationSampleMetricView(sample_id=second_id, metric_name="fp", value=0.0),
        EvaluationSampleMetricView(sample_id=second_id, metric_name="tp", value=1.0),
    ]


def test_sample_metrics__run_not_found_raises(
    patch_collection: None,  # noqa: ARG001
) -> None:
    """Raises ValueError when the run does not exist."""
    dataset = ImageDataset.create(name="test_dataset")

    with pytest.raises(ValueError, match="not found"):
        dataset.evaluate().sample_metrics(run_id=uuid4())


def test_sample_metrics__run_from_another_dataset_raises(
    patch_collection: None,  # noqa: ARG001
) -> None:
    """Rejects a run that belongs to a different dataset."""
    session = db_manager.persistent_session()
    other_dataset = ImageDataset.create(name="other_dataset")
    gt_collection = create_collection(
        session=session,
        parent_collection_id=other_dataset.collection_id,
        sample_type=SampleType.ANNOTATION,
    )
    pred_collection = create_collection(
        session=session,
        parent_collection_id=other_dataset.collection_id,
        sample_type=SampleType.ANNOTATION,
    )
    run = evaluation_run_resolver.create(
        session=session,
        evaluation_run_input=EvaluationRunCreate(
            name="run-1",
            gt_annotation_collection_id=gt_collection.collection_id,
            pred_annotation_collection_id=pred_collection.collection_id,
            dataset_id=other_dataset.dataset_id,
            task_type=EvaluationTaskType.OBJECT_DETECTION,
        ),
    )
    dataset = ImageDataset.create(name="test_dataset")

    with pytest.raises(ValueError, match="not found in this dataset"):
        dataset.evaluate().sample_metrics(run_id=run.id)


def test_instance_segmentation_evaluation(
    patch_collection: None,  # noqa: ARG001
) -> None:
    """Creates an instance-segmentation run and persists sample and match metrics."""
    dataset = ImageDataset.create(name="test_dataset")
    label = create_annotation_label(
        session=db_manager.persistent_session(),
        root_collection_id=dataset.collection_id,
    )
    image = create_image(
        session=db_manager.persistent_session(),
        collection_id=dataset.collection_id,
        width=4,
        height=4,
    )
    _create_gt_and_pred_collections(
        session=db_manager.persistent_session(), collection_id=dataset.collection_id
    )
    # The mask over the top two rows; the matching GT and prediction give one TP.
    top_rows = {"x": 0, "y": 0, "width": 4, "height": 2, "segmentation_mask": [0, 8, 8]}
    # The GT mask over the bottom row has no matching prediction and gives one FN.
    bottom_row = {"x": 0, "y": 3, "width": 4, "height": 1, "segmentation_mask": [12, 4]}
    # The prediction mask over the third row has no matching GT and gives one FP.
    third_row = {"x": 0, "y": 2, "width": 4, "height": 1, "segmentation_mask": [8, 4, 4]}

    gt_tp = create_annotation(
        session=db_manager.persistent_session(),
        collection_id=dataset.collection_id,
        sample_id=image.sample_id,
        annotation_label_id=label.annotation_label_id,
        annotation_type=AnnotationType.SEGMENTATION_MASK,
        annotation_data=top_rows,
        annotation_collection_name="gt",
    )
    gt_fn = create_annotation(
        session=db_manager.persistent_session(),
        collection_id=dataset.collection_id,
        sample_id=image.sample_id,
        annotation_label_id=label.annotation_label_id,
        annotation_type=AnnotationType.SEGMENTATION_MASK,
        annotation_data=bottom_row,
        annotation_collection_name="gt",
    )
    pred_tp = create_annotation(
        session=db_manager.persistent_session(),
        collection_id=dataset.collection_id,
        sample_id=image.sample_id,
        annotation_label_id=label.annotation_label_id,
        annotation_type=AnnotationType.SEGMENTATION_MASK,
        annotation_data=top_rows,
        annotation_collection_name="pred",
    )
    pred_fp = create_annotation(
        session=db_manager.persistent_session(),
        collection_id=dataset.collection_id,
        sample_id=image.sample_id,
        annotation_label_id=label.annotation_label_id,
        annotation_type=AnnotationType.SEGMENTATION_MASK,
        annotation_data=third_row,
        annotation_collection_name="pred",
    )

    result = dataset.evaluate().instance_segmentation(
        name="run-1",
        gt_annotation_source="gt",
        pred_annotation_source="pred",
        config=InstanceSegmentationEvaluationConfig(iou_threshold=0.5),
    )
    assert result.sample_count == 1
    assert result.gt_annotation_count == 2
    assert result.pred_annotation_count == 2

    evaluation_runs = evaluation_run_resolver.get_all_by_dataset_id(
        session=db_manager.persistent_session(),
        dataset_id=dataset.dataset_id,
    )
    assert len(evaluation_runs) == 1
    assert evaluation_runs[0].name == "run-1"
    assert evaluation_runs[0].task_type == EvaluationTaskType.INSTANCE_SEGMENTATION
    assert evaluation_runs[0].config_json == {"iou_threshold": 0.5, "classwise": True}

    sample_metrics = evaluation_sample_metric_resolver.get_all_by_evaluation_run_id(
        session=db_manager.persistent_session(),
        evaluation_run_id=evaluation_runs[0].id,
    )
    assert {(metric.sample_id, metric.metric_name): metric.value for metric in sample_metrics} == {
        (image.sample_id, "tp"): 1.0,
        (image.sample_id, "fp"): 1.0,
        (image.sample_id, "fn"): 1.0,
    }

    annotation_metrics = evaluation_annotation_metric_resolver.get_all_by_evaluation_run_id(
        session=db_manager.persistent_session(),
        evaluation_run_id=evaluation_runs[0].id,
    )
    assert len(annotation_metrics) == 3
    annotation_metrics_by_type = {
        (m.pred_annotation_id, m.gt_annotation_id): m for m in annotation_metrics
    }
    tp_metric = annotation_metrics_by_type[(pred_tp.sample_id, gt_tp.sample_id)]
    assert tp_metric.metric_name == "iou"
    assert tp_metric.value == pytest.approx(1.0)
    fp_metric = annotation_metrics_by_type[(pred_fp.sample_id, None)]
    assert fp_metric.metric_name is None
    assert fp_metric.value is None
    fn_metric = annotation_metrics_by_type[(None, gt_fn.sample_id)]
    assert fn_metric.metric_name is None
    assert fn_metric.value is None


def test_instance_segmentation_evaluation__raises_on_wrong_annotation_type(
    patch_collection: None,  # noqa: ARG001
) -> None:
    """Raises ValueError when a collection contains non-segmentation annotations."""
    dataset = ImageDataset.create(name="test_dataset")
    label = create_annotation_label(
        session=db_manager.persistent_session(), root_collection_id=dataset.collection_id
    )
    image = create_image(
        session=db_manager.persistent_session(), collection_id=dataset.collection_id
    )
    _create_gt_and_pred_collections(
        session=db_manager.persistent_session(), collection_id=dataset.collection_id
    )
    create_annotation(
        session=db_manager.persistent_session(),
        collection_id=dataset.collection_id,
        sample_id=image.sample_id,
        annotation_label_id=label.annotation_label_id,
        annotation_type=AnnotationType.OBJECT_DETECTION,
        annotation_collection_name="gt",
    )

    with pytest.raises(ValueError, match="segmentation_mask"):
        dataset.evaluate().instance_segmentation(
            name="run-1",
            gt_annotation_source="gt",
            pred_annotation_source="pred",
        )


@pytest.mark.usefixtures("patch_collection")
def test_instance_segmentation_evaluation__polygon_gt_mask_pred() -> None:
    dataset, sample_id = _create_segmentation_dataset(width=4, height=2)
    _add_polygon(
        dataset=dataset, sample_id=sample_id, source="gt", label_name="dog", polygons=LEFT_SQUARE
    )
    _add_mask(dataset=dataset, sample_id=sample_id, source="pred", label_name="dog", mask=FULL_MASK)

    counts, ious = _run_instance_segmentation(
        dataset=dataset, config=InstanceSegmentationEvaluationConfig(iou_threshold=0.4)
    )

    assert counts == {"tp": 1.0, "fp": 0.0, "fn": 0.0}
    assert ious == [pytest.approx(0.5)]


@pytest.mark.usefixtures("patch_collection")
def test_instance_segmentation_evaluation__polygons_both_sides() -> None:
    dataset, sample_id = _create_segmentation_dataset(width=4, height=2)
    _add_polygon(
        dataset=dataset, sample_id=sample_id, source="gt", label_name="dog", polygons=LEFT_SQUARE
    )
    _add_polygon(
        dataset=dataset,
        sample_id=sample_id,
        source="pred",
        label_name="dog",
        polygons=MIDDLE_SQUARE,
    )

    counts, ious = _run_instance_segmentation(
        dataset=dataset, config=InstanceSegmentationEvaluationConfig(iou_threshold=0.3)
    )

    assert counts == {"tp": 1.0, "fp": 0.0, "fn": 0.0}
    assert ious == [pytest.approx(1 / 3)]


@pytest.mark.usefixtures("patch_collection")
def test_instance_segmentation_evaluation__mixed_sources() -> None:
    dataset, sample_id = _create_segmentation_dataset(width=4, height=2)
    _add_polygon(
        dataset=dataset, sample_id=sample_id, source="gt", label_name="dog", polygons=LEFT_SQUARE
    )
    _add_mask(
        dataset=dataset, sample_id=sample_id, source="gt", label_name="cat", mask=TOP_ROW_MASK
    )
    _add_mask(dataset=dataset, sample_id=sample_id, source="pred", label_name="dog", mask=FULL_MASK)
    _add_polygon(
        dataset=dataset,
        sample_id=sample_id,
        source="pred",
        label_name="cat",
        polygons=TOP_ROW_POLYGON,
    )

    counts, ious = _run_instance_segmentation(
        dataset=dataset,
        config=InstanceSegmentationEvaluationConfig(iou_threshold=0.4, classwise=True),
    )

    assert counts == {"tp": 2.0, "fp": 0.0, "fn": 0.0}
    assert ious == [pytest.approx(0.5), pytest.approx(1.0)]


@pytest.mark.usefixtures("patch_collection")
def test_instance_segmentation_evaluation__triangle_gt_mask_pred() -> None:
    dataset, sample_id = _create_segmentation_dataset(width=4, height=2)
    _add_polygon(
        dataset=dataset, sample_id=sample_id, source="gt", label_name="dog", polygons=TRIANGLE
    )
    _add_mask(dataset=dataset, sample_id=sample_id, source="pred", label_name="dog", mask=FULL_MASK)

    counts, ious = _run_instance_segmentation(
        dataset=dataset, config=InstanceSegmentationEvaluationConfig(iou_threshold=0.4)
    )

    assert counts == {"tp": 1.0, "fp": 0.0, "fn": 0.0}
    assert ious == [pytest.approx(0.5)]


@pytest.mark.usefixtures("patch_collection")
def test_instance_segmentation_evaluation__off_image_polygon_is_fn() -> None:
    dataset, sample_id = _create_segmentation_dataset(width=4, height=2)
    _add_polygon(
        dataset=dataset,
        sample_id=sample_id,
        source="gt",
        label_name="dog",
        polygons=OFF_IMAGE_POLYGON,
    )
    _add_mask(dataset=dataset, sample_id=sample_id, source="pred", label_name="dog", mask=FULL_MASK)

    counts, _ = _run_instance_segmentation(
        dataset=dataset, config=InstanceSegmentationEvaluationConfig(iou_threshold=0.5)
    )

    assert counts == {"tp": 0.0, "fp": 1.0, "fn": 1.0}


def _create_gt_and_pred_collections(session: Session, collection_id: UUID) -> None:
    """Create child 'gt' and 'pred' annotation collections under the parent collection.

    Args:
        session: Database session used by resolver calls.
        collection_id: ID of the parent collection under which the child collections
            are created.
    """
    for name in ("gt", "pred"):
        collection_resolver.get_or_create_child_collection(
            session=session,
            collection_id=collection_id,
            sample_type=SampleType.ANNOTATION,
            name=name,
        )


def _create_run_with_average_precision(dataset: ImageDataset) -> UUID:
    """Create a detection run with average precision.

    The cat has the boxes CAT_GT_BOX and CAT_PRED_BOX. The dog is missed and the bird is a
    false positive.
    """
    labels = {
        name: create_annotation_label(
            session=db_manager.persistent_session(),
            root_collection_id=dataset.collection_id,
            label_name=name,
        )
        for name in ("bird", "cat", "dog")
    }
    image = create_image(
        session=db_manager.persistent_session(), collection_id=dataset.collection_id
    )
    _create_gt_and_pred_collections(
        session=db_manager.persistent_session(), collection_id=dataset.collection_id
    )
    for source_name, box in (("gt", CAT_GT_BOX), ("pred", CAT_PRED_BOX)):
        create_annotation(
            session=db_manager.persistent_session(),
            collection_id=dataset.collection_id,
            sample_id=image.sample_id,
            annotation_label_id=labels["cat"].annotation_label_id,
            annotation_data=box,
            annotation_collection_name=source_name,
        )
    create_annotation(
        session=db_manager.persistent_session(),
        collection_id=dataset.collection_id,
        sample_id=image.sample_id,
        annotation_label_id=labels["dog"].annotation_label_id,
        annotation_data={"x": 200, "y": 200, "width": 20, "height": 20},
        annotation_collection_name="gt",
    )
    create_annotation(
        session=db_manager.persistent_session(),
        collection_id=dataset.collection_id,
        sample_id=image.sample_id,
        annotation_label_id=labels["bird"].annotation_label_id,
        annotation_data={"x": 400, "y": 400, "width": 20, "height": 20},
        annotation_collection_name="pred",
    )
    result = dataset.evaluate().object_detection(
        name="run-1",
        gt_annotation_source="gt",
        pred_annotation_source="pred",
        config=ObjectDetectionEvaluationConfig(compute_average_precision=True),
    )
    return result.evaluation_run_id


def _create_segmentation_dataset(width: int, height: int) -> tuple[ImageDataset, UUID]:
    """Create a dataset with one image and the 'gt' and 'pred' annotation sources."""
    dataset = ImageDataset.create(name="test_dataset")
    session = db_manager.persistent_session()
    image = create_image(
        session=session, collection_id=dataset.collection_id, width=width, height=height
    )
    _create_gt_and_pred_collections(session=session, collection_id=dataset.collection_id)
    return dataset, image.sample_id


def _add_polygon(
    dataset: ImageDataset, sample_id: UUID, source: str, label_name: str, polygons: Polygons
) -> None:
    create_annotation(
        session=db_manager.persistent_session(),
        collection_id=dataset.collection_id,
        sample_id=sample_id,
        annotation_label_id=_get_or_create_label_id(dataset=dataset, label_name=label_name),
        annotation_type=AnnotationType.POLYGON,
        annotation_collection_name=source,
        polygons=polygons,
    )


def _add_mask(
    dataset: ImageDataset, sample_id: UUID, source: str, label_name: str, mask: dict[str, Any]
) -> None:
    create_annotation(
        session=db_manager.persistent_session(),
        collection_id=dataset.collection_id,
        sample_id=sample_id,
        annotation_label_id=_get_or_create_label_id(dataset=dataset, label_name=label_name),
        annotation_type=AnnotationType.SEGMENTATION_MASK,
        annotation_data=mask,
        annotation_collection_name=source,
    )


def _get_or_create_label_id(dataset: ImageDataset, label_name: str) -> UUID:
    return annotation_label_resolver.get_or_create_by_names(
        session=db_manager.persistent_session(),
        dataset_id=dataset.dataset_id,
        label_names=[label_name],
    )[0].annotation_label_id


def _run_instance_segmentation(
    dataset: ImageDataset, config: InstanceSegmentationEvaluationConfig
) -> tuple[dict[str, float], list[float]]:
    """Run the evaluation and return the sample counts and the match IoUs."""
    dataset.evaluate().instance_segmentation(
        name="run-1",
        gt_annotation_source="gt",
        pred_annotation_source="pred",
        config=config,
    )
    session = db_manager.persistent_session()
    run = evaluation_run_resolver.get_all_by_dataset_id(
        session=session, dataset_id=dataset.dataset_id
    )[0]
    sample_metrics = evaluation_sample_metric_resolver.get_all_by_evaluation_run_id(
        session=session, evaluation_run_id=run.id
    )
    annotation_metrics = evaluation_annotation_metric_resolver.get_all_by_evaluation_run_id(
        session=session, evaluation_run_id=run.id
    )
    counts = {metric.metric_name: metric.value for metric in sample_metrics}
    ious = sorted(
        metric.value
        for metric in annotation_metrics
        if metric.metric_name == "iou" and metric.value is not None
    )
    return counts, ious


def _run_semantic_segmentation(dataset: ImageDataset) -> list[float]:
    """Run the evaluation and return the per-image miou values."""
    dataset.evaluate().semantic_segmentation(
        name="seg-run-1", gt_annotation_source="gt", pred_annotation_source="pred"
    )
    session = db_manager.persistent_session()
    run = evaluation_run_resolver.get_all_by_dataset_id(
        session=session, dataset_id=dataset.dataset_id
    )[0]
    return [
        metric.value
        for metric in evaluation_sample_metric_resolver.get_all_by_evaluation_run_id(
            session=session, evaluation_run_id=run.id
        )
        if metric.metric_name == "miou"
    ]
