from __future__ import annotations

from collections.abc import Callable
from uuid import UUID, uuid4

import pytest
from pytest_mock import MockerFixture
from sqlmodel import Session, select

from lightly_studio.core.dataset_query import ImageSampleField, OrderByField
from lightly_studio.core.dataset_query.dataset_query import DatasetQuery
from lightly_studio.core.image.image_dataset import ImageDataset
from lightly_studio.core.image.transport_image_dataset_evaluate import TransportImageDatasetEvaluate
from lightly_studio.database import db_manager
from lightly_studio.errors import EvaluationNotFoundError
from lightly_studio.evaluation.image_dataset_evaluate import ImageDatasetEvaluate
from lightly_studio.models.annotation.annotation_base import AnnotationType
from lightly_studio.models.evaluation_run import EvaluationTaskType
from lightly_studio.models.evaluation_task import (
    ClassificationEvaluationConfig,
    EvaluationConfig,
    EvaluationTask,
    InstanceSegmentationEvaluationConfig,
    ObjectDetectionEvaluationConfig,
    SemanticSegmentationEvaluationConfig,
)
from lightly_studio.models.query_expr import (
    FieldRef,
    IntegerExpr,
    OrdinalComparisonOperator,
    QueryExpr,
)
from lightly_studio.models.sample import SampleTable
from lightly_studio.models.sample_query import SampleQueryRequest
from lightly_studio.resolvers import (
    collection_resolver,
    evaluation_run_resolver,
    evaluation_sample_metric_resolver,
)
from lightly_studio.transport import active_transport
from lightly_studio.transport.local.local_compute_transport import LocalComputeTransport
from tests.api.routes.api.evaluation import helpers as evaluation_helpers
from tests.helpers_resolvers import create_annotation, create_annotation_label, create_image

RUN_ID = uuid4()


@pytest.mark.usefixtures("patch_collection")
class TestTransportImageDatasetEvaluate:
    def test_object_detection(self, mocker: MockerFixture) -> None:
        dataset = ImageDataset.create(name="test_dataset")
        query = dataset.match(ImageSampleField.width > 10)
        transport = mocker.patch.object(active_transport, "get_transport").return_value
        evaluate = TransportImageDatasetEvaluate(collection_id=dataset.collection_id, query=query)

        result = evaluate.object_detection(
            name="run",
            gt_annotation_source="gt",
            pred_annotation_source="pred",
            config=ObjectDetectionEvaluationConfig(iou_threshold=0.7),
        )

        transport.compute.evaluate.assert_called_once_with(
            collection_id=dataset.collection_id,
            request=SampleQueryRequest(
                query_expr=QueryExpr(
                    match_expr=IntegerExpr(
                        field=FieldRef(table="image", name="width"),
                        operator=OrdinalComparisonOperator.GT,
                        value=10,
                    )
                )
            ),
            limit=None,
            task=EvaluationTask(
                task_type=EvaluationTaskType.OBJECT_DETECTION,
                name="run",
                gt_annotation_source="gt",
                pred_annotation_source="pred",
                config=ObjectDetectionEvaluationConfig(iou_threshold=0.7),
            ),
        )
        assert result == transport.compute.evaluate.return_value
        assert "sample_ids" not in vars(evaluate)

    @pytest.mark.usefixtures("both_transports")
    def test_object_detection__both_transports(self, db_session: Session) -> None:
        collection = evaluation_helpers.create_dataset_with_annotations(
            db_session=db_session, image_widths=(10, 20)
        )
        dataset = ImageDataset.load(name=collection.name)
        query = dataset.match(ImageSampleField.width > 15)

        result = dataset.evaluate(query=query).object_detection(
            name="run", gt_annotation_source="gt", pred_annotation_source="pred"
        )

        assert result.sample_count == 1
        assert result.gt_annotation_count == 1
        assert result.pred_annotation_count == 1
        run = evaluation_run_resolver.get_by_id(
            session=db_session, evaluation_id=result.evaluation_run_id
        )
        assert run is not None
        assert run.name == "run"

    @pytest.mark.usefixtures("both_transports")
    @pytest.mark.parametrize(
        ("annotation_type", "task_type"),
        [
            (AnnotationType.CLASSIFICATION, EvaluationTaskType.CLASSIFICATION),
            (AnnotationType.SEGMENTATION_MASK, EvaluationTaskType.SEMANTIC_SEGMENTATION),
            (AnnotationType.SEGMENTATION_MASK, EvaluationTaskType.INSTANCE_SEGMENTATION),
        ],
    )
    def test_evaluate__task_types(
        self, db_session: Session, annotation_type: AnnotationType, task_type: EvaluationTaskType
    ) -> None:
        dataset = ImageDataset.create(name="dataset")
        # The image has 4 x 2 pixels. The mask covers the first row.
        image = create_image(
            session=db_session, collection_id=dataset.collection_id, width=4, height=2
        )
        label = create_annotation_label(
            session=db_session, root_collection_id=dataset.collection_id
        )
        is_mask = annotation_type == AnnotationType.SEGMENTATION_MASK
        mask = {"x": 0, "y": 0, "width": 4, "height": 1, "segmentation_mask": [0, 4, 4]}
        for annotation_source in ("gt", "pred"):
            create_annotation(
                session=db_session,
                collection_id=dataset.collection_id,
                sample_id=image.sample_id,
                annotation_label_id=label.annotation_label_id,
                annotation_type=annotation_type,
                annotation_data=mask if is_mask else {},
                annotation_collection_name=annotation_source,
            )
        evaluate = dataset.evaluate()

        result = getattr(evaluate, task_type.value)(
            name="run", gt_annotation_source="gt", pred_annotation_source="pred"
        )

        assert result.sample_count == 1
        run = evaluation_run_resolver.get_by_id(
            session=db_session, evaluation_id=result.evaluation_run_id
        )
        assert run is not None
        assert run.task_type == task_type

    def test_object_detection__ordered_and_sliced_query(self, mocker: MockerFixture) -> None:
        session = db_manager.persistent_session()
        collection = evaluation_helpers.create_dataset_with_annotations(
            db_session=session, image_widths=(30, 10, 20, 40)
        )
        query = DatasetQuery(dataset=collection).order_by(OrderByField(ImageSampleField.width))[1:3]
        sql_sample_ids = {sample.sample_id for sample in query}
        transport_evaluate = mocker.spy(LocalComputeTransport, "evaluate")

        result = TransportImageDatasetEvaluate(
            collection_id=collection.collection_id, query=query
        ).object_detection(name="run", gt_annotation_source="gt", pred_annotation_source="pred")

        metrics = evaluation_sample_metric_resolver.get_all_by_evaluation_run_id(
            session=session, evaluation_run_id=result.evaluation_run_id
        )
        assert {metric.sample_id for metric in metrics} == sql_sample_ids
        assert {sample.width for sample in query} == {20, 30}
        transport_evaluate.assert_called_once()

    @pytest.mark.filterwarnings("ignore:filter_by_sample_ids is deprecated:DeprecationWarning")
    @pytest.mark.parametrize(
        ("method_name", "default_config"),
        [
            ("object_detection", ObjectDetectionEvaluationConfig()),
            ("classification", ClassificationEvaluationConfig()),
            ("semantic_segmentation", SemanticSegmentationEvaluationConfig()),
            ("instance_segmentation", InstanceSegmentationEvaluationConfig()),
        ],
    )
    def test_evaluate__unsupported_query(
        self,
        mocker: MockerFixture,
        method_name: str,
        default_config: EvaluationConfig,
    ) -> None:
        dataset = ImageDataset.create(name="test_dataset")
        evaluate_locally = mocker.patch.object(ImageDatasetEvaluate, method_name)
        transport_evaluate = mocker.spy(LocalComputeTransport, "evaluate")
        evaluate = TransportImageDatasetEvaluate(
            collection_id=dataset.collection_id,
            query=dataset.query().filter_by_sample_ids(select(SampleTable.sample_id)),
        )

        result = getattr(evaluate, method_name)(
            name="run", gt_annotation_source="gt", pred_annotation_source="pred"
        )

        evaluate_locally.assert_called_once_with(
            name="run",
            gt_annotation_source="gt",
            pred_annotation_source="pred",
            config=default_config,
        )
        assert result == evaluate_locally.return_value
        transport_evaluate.assert_not_called()

    @pytest.mark.parametrize(
        ("read", "transport_method", "run_kwargs"),
        [
            (lambda evaluate: evaluate.list_runs(), "list_evaluation_runs", {}),
            (
                lambda evaluate: evaluate.confusion_matrix(run_id=RUN_ID),
                "get_evaluation_confusion_matrix",
                {"run_id": RUN_ID},
            ),
            (
                lambda evaluate: evaluate.metrics(run_id=RUN_ID),
                "get_evaluation_metrics",
                {"run_id": RUN_ID},
            ),
            (
                lambda evaluate: evaluate.sample_metrics(run_id=RUN_ID),
                "get_evaluation_sample_metrics",
                {"run_id": RUN_ID},
            ),
        ],
    )
    def test_read_methods(
        self,
        mocker: MockerFixture,
        read: Callable[[TransportImageDatasetEvaluate], object],
        transport_method: str,
        run_kwargs: dict[str, UUID],
    ) -> None:
        dataset = ImageDataset.create(name="test_dataset")
        transport = mocker.patch.object(active_transport, "get_transport").return_value
        evaluate = TransportImageDatasetEvaluate(
            collection_id=dataset.collection_id, query=dataset.query()
        )

        result = read(evaluate)

        transport_read = getattr(transport.compute, transport_method)
        transport_read.assert_called_once_with(collection_id=dataset.collection_id, **run_kwargs)
        assert result == transport_read.return_value

    @pytest.mark.usefixtures("both_transports")
    def test_read_methods__both_transports(self, db_session: Session) -> None:
        collection_id, run_id = evaluation_helpers.create_object_detection_run(
            db_session=db_session, image_widths=(10,), run_name="run", label_name="cat"
        )
        collection = collection_resolver.get_by_id(session=db_session, collection_id=collection_id)
        assert collection is not None
        evaluate = ImageDataset.load(name=collection.name).evaluate()

        runs = evaluate.list_runs()
        matrix = evaluate.confusion_matrix(run_id=run_id)
        metrics = evaluate.metrics(run_id=run_id)
        sample_metrics = evaluate.sample_metrics(run_id=run_id)

        assert [(run.id, run.name) for run in runs] == [(run_id, "run")]
        assert matrix.row_labels[0] == "cat"
        assert matrix.counts == [[1, 0], [0, 0]]
        assert metrics.precision == 1.0
        assert [(metric.metric_name, metric.value) for metric in sample_metrics] == [
            ("fn", 0.0),
            ("fp", 0.0),
            ("tp", 1.0),
        ]
        with pytest.raises(EvaluationNotFoundError):
            evaluate.sample_metrics(run_id=uuid4())
