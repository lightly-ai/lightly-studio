from __future__ import annotations

import time
import uuid
from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from pydantic import JsonValue, ValidationError
from pytest_mock import MockerFixture
from sqlmodel import Session

from lightly_studio.api.app import app
from lightly_studio.errors import EvaluationNotFoundError
from lightly_studio.jobs import job_runner
from lightly_studio.jobs.in_process_job_runner import InProcessJobRunner
from lightly_studio.jobs.job_function import JobInput, ProgressCallback
from lightly_studio.models.collection import SampleType
from lightly_studio.models.compute_job import EvaluateBody, SamplingBody
from lightly_studio.models.evaluation_confusion_matrix import NO_GROUND_TRUTH_ROW_LABEL
from lightly_studio.models.evaluation_run import EvaluationTaskType
from lightly_studio.models.evaluation_task import (
    EvaluationResult,
    EvaluationTask,
    ObjectDetectionEvaluationConfig,
)
from lightly_studio.models.sample_query import SampleQueryRequest
from lightly_studio.sampling.sampling_config import EmbeddingDiversityStrategy, SamplingConfig
from lightly_studio.transport.remote.http_compute_transport import HttpComputeTransport
from lightly_studio.transport.remote.http_job import JobFailedError
from tests.api.routes.api.evaluation import helpers as evaluation_helpers
from tests.helpers_resolvers import create_collection, create_embedding_model, create_tag
from tests.jobs import helpers

_OBJECT_DETECTION_TASK = EvaluationTask(
    task_type=EvaluationTaskType.OBJECT_DETECTION,
    name="run",
    gt_annotation_source="gt",
    pred_annotation_source="pred",
    config=ObjectDetectionEvaluationConfig(),
)


@pytest.fixture
def transport(
    test_client: TestClient, mocker: MockerFixture
) -> Generator[HttpComputeTransport, None, None]:
    """The transport for the app in this process. The jobs run in a new runner."""
    runner = InProcessJobRunner()
    app.dependency_overrides[job_runner.get_job_runner] = lambda: runner
    mocker.patch.object(time, "sleep")
    yield HttpComputeTransport(client=test_client)
    runner.shutdown()
    app.dependency_overrides.pop(job_runner.get_job_runner, None)


class TestHttpComputeTransport:
    def test_compute_typicality(
        self, transport: HttpComputeTransport, db_session: Session, mocker: MockerFixture
    ) -> None:
        collection_id = create_collection(session=db_session).collection_id
        create_embedding_model(
            session=db_session, collection_id=collection_id, embedding_model_name="my_model"
        )
        job_inputs: list[JobInput] = []

        def compute_typicality(job_input: JobInput, _report_progress: ProgressCallback) -> None:
            job_inputs.append(job_input)

        helpers.register_job(
            mocker=mocker, job_name="compute_typicality", function=compute_typicality
        )

        transport.compute_typicality(
            collection_id=collection_id, embedding_model_name="my_model", metadata_name="typ"
        )

        assert job_inputs == [
            {
                "collection_id": str(collection_id),
                "embedding_model_name": "my_model",
                "metadata_name": "typ",
            }
        ]

    def test_compute_typicality__unknown_embedding_model(
        self, transport: HttpComputeTransport, db_session: Session
    ) -> None:
        collection_id = create_collection(session=db_session).collection_id

        with pytest.raises(ValueError, match=r"^Embedding model with name `unknown` not found\.$"):
            transport.compute_typicality(
                collection_id=collection_id, embedding_model_name="unknown", metadata_name="typ"
            )

    def test_compute_typicality__failed_job(
        self, transport: HttpComputeTransport, db_session: Session, mocker: MockerFixture
    ) -> None:
        collection_id = create_collection(session=db_session).collection_id
        create_embedding_model(session=db_session, collection_id=collection_id, set_as_default=True)

        def fail(_job_input: JobInput, _report_progress: ProgressCallback) -> None:
            raise RuntimeError("No embeddings.")

        helpers.register_job(mocker=mocker, job_name="compute_typicality", function=fail)

        with pytest.raises(JobFailedError, match=r"^RuntimeError: No embeddings\.$"):
            transport.compute_typicality(
                collection_id=collection_id, embedding_model_name=None, metadata_name="typicality"
            )

    def test_compute_similarity(
        self, transport: HttpComputeTransport, db_session: Session, mocker: MockerFixture
    ) -> None:
        collection_id = _create_collection_with_query_tag(session=db_session)
        job_inputs: list[JobInput] = []

        def compute_similarity(
            job_input: JobInput, _report_progress: ProgressCallback
        ) -> JsonValue:
            job_inputs.append(job_input)
            return "similarity_query"

        helpers.register_job(
            mocker=mocker, job_name="compute_similarity", function=compute_similarity
        )

        metadata_name = transport.compute_similarity(
            collection_id=collection_id,
            query_tag_name="query",
            embedding_model_name=None,
            metadata_name=None,
        )

        assert metadata_name == "similarity_query"
        assert job_inputs == [
            {
                "collection_id": str(collection_id),
                "query_tag_name": "query",
                "embedding_model_name": None,
                "metadata_name": None,
            }
        ]

    def test_compute_similarity__result_not_a_string(
        self, transport: HttpComputeTransport, db_session: Session, mocker: MockerFixture
    ) -> None:
        collection_id = _create_collection_with_query_tag(session=db_session)

        def compute_similarity(_job_input: JobInput, _report_progress: ProgressCallback) -> int:
            return 1

        helpers.register_job(
            mocker=mocker, job_name="compute_similarity", function=compute_similarity
        )

        with pytest.raises(ValidationError):
            transport.compute_similarity(
                collection_id=collection_id,
                query_tag_name="query",
                embedding_model_name=None,
                metadata_name=None,
            )

    def test_compute_similarity__unknown_tag(
        self, transport: HttpComputeTransport, db_session: Session
    ) -> None:
        collection_id = create_collection(session=db_session).collection_id

        with pytest.raises(ValueError, match=r"^Query tag not found$"):
            transport.compute_similarity(
                collection_id=collection_id,
                query_tag_name="unknown",
                embedding_model_name=None,
                metadata_name=None,
            )

    def test_sampling(
        self, transport: HttpComputeTransport, db_session: Session, mocker: MockerFixture
    ) -> None:
        collection_id = create_collection(session=db_session).collection_id
        job_inputs: list[JobInput] = []

        def sampling(job_input: JobInput, _report_progress: ProgressCallback) -> None:
            job_inputs.append(job_input)

        helpers.register_job(mocker=mocker, job_name="sampling", function=sampling)
        config = _sampling_config(collection_id=collection_id)

        transport.sampling(config=config, request=SampleQueryRequest(offset=2), limit=5)

        assert len(job_inputs) == 1
        assert job_inputs[0]["collection_id"] == str(collection_id)
        assert SamplingBody.model_validate(job_inputs[0], extra="ignore") == SamplingBody(
            config=config, request=SampleQueryRequest(offset=2), limit=5
        )

    def test_sampling__video_collection(
        self, transport: HttpComputeTransport, db_session: Session
    ) -> None:
        collection_id = create_collection(
            session=db_session, sample_type=SampleType.VIDEO
        ).collection_id

        with pytest.raises(ValueError, match=r"is not an image collection\.$"):
            transport.sampling(
                config=_sampling_config(collection_id=collection_id),
                request=SampleQueryRequest(),
                limit=None,
            )

    def test_sampling_by_ids__not_implemented(self, transport: HttpComputeTransport) -> None:
        with pytest.raises(NotImplementedError, match=r"^Sampling by sample IDs"):
            transport.sampling_by_ids(
                config=_sampling_config(collection_id=uuid.uuid4()), sample_ids=[uuid.uuid4()]
            )

    def test_evaluate(
        self, transport: HttpComputeTransport, db_session: Session, mocker: MockerFixture
    ) -> None:
        collection_id = evaluation_helpers.create_dataset_with_annotations(
            db_session=db_session
        ).collection_id
        job_inputs: list[JobInput] = []
        result = EvaluationResult(
            evaluation_run_id=uuid.uuid4(),
            sample_count=3,
            gt_annotation_count=4,
            pred_annotation_count=5,
        )

        def evaluate(job_input: JobInput, _report_progress: ProgressCallback) -> JsonValue:
            job_inputs.append(job_input)
            return result.model_dump(mode="json")

        helpers.register_job(mocker=mocker, job_name="evaluate", function=evaluate)
        request = SampleQueryRequest(offset=1)

        evaluation_result = transport.evaluate(
            collection_id=collection_id, request=request, limit=2, task=_OBJECT_DETECTION_TASK
        )

        assert evaluation_result == result
        assert len(job_inputs) == 1
        assert job_inputs[0]["collection_id"] == str(collection_id)
        assert EvaluateBody.model_validate(job_inputs[0], extra="ignore") == EvaluateBody(
            request=request, limit=2, task=_OBJECT_DETECTION_TASK
        )

    def test_evaluate__unknown_annotation_source(
        self, transport: HttpComputeTransport, db_session: Session
    ) -> None:
        collection_id = evaluation_helpers.create_dataset_with_annotations(
            db_session=db_session
        ).collection_id

        with pytest.raises(ValueError, match=r"^Annotation source 'unknown' not found\.$"):
            transport.evaluate(
                collection_id=collection_id,
                request=SampleQueryRequest(),
                limit=None,
                task=_OBJECT_DETECTION_TASK.model_copy(update={"gt_annotation_source": "unknown"}),
            )

    @pytest.mark.parametrize(
        ("sample_query", "limit", "out_of_bounds_count"),
        [
            (SampleQueryRequest(offset=1), 1, 0),
            (SampleQueryRequest(), None, 2),
        ],
    )
    def test_validate_annotations(
        self,
        transport: HttpComputeTransport,
        db_session: Session,
        sample_query: SampleQueryRequest,
        limit: int | None,
        out_of_bounds_count: int,
    ) -> None:
        # Each box spans x from 50 to 70, so it is out of bounds only in the images of width 60.
        # It spans y from 0 to 10, inside the image height of 1080 that the helper sets.
        collection_id = evaluation_helpers.create_dataset_with_annotations(
            db_session=db_session,
            image_widths=(60, 100, 60),
            annotation_data={"x": 50, "y": 0, "width": 20, "height": 10},
        ).collection_id

        report = transport.validate_annotations(
            collection_id=collection_id, request=sample_query, limit=limit, annotation_source="pred"
        )

        assert report.degenerate_boxes == []
        assert len(report.out_of_bounds_boxes) == out_of_bounds_count

    def test_validate_annotations__unknown_annotation_source(
        self, transport: HttpComputeTransport, db_session: Session
    ) -> None:
        collection_id = evaluation_helpers.create_dataset_with_annotations(
            db_session=db_session
        ).collection_id

        with pytest.raises(ValueError, match=r"^Annotation source 'unknown' not found\.$"):
            transport.validate_annotations(
                collection_id=collection_id,
                request=SampleQueryRequest(),
                limit=None,
                annotation_source="unknown",
            )

    def test_list_evaluation_runs(
        self, transport: HttpComputeTransport, db_session: Session
    ) -> None:
        collection_id, run_id = evaluation_helpers.create_object_detection_run(
            db_session=db_session, image_widths=(10,), run_name="run", label_name="cat"
        )

        runs = transport.list_evaluation_runs(collection_id=collection_id)

        assert [(run.id, run.name) for run in runs] == [(run_id, "run")]

    def test_list_evaluation_runs__unknown_collection(
        self, transport: HttpComputeTransport
    ) -> None:
        with pytest.raises(ValueError, match=r"^Collection .* not found\.$"):
            transport.list_evaluation_runs(collection_id=uuid.uuid4())

    def test_get_evaluation_metrics__unknown_run(
        self, transport: HttpComputeTransport, db_session: Session
    ) -> None:
        collection_id, _ = evaluation_helpers.create_object_detection_run(
            db_session=db_session, image_widths=(10,), run_name="run", label_name="cat"
        )

        with pytest.raises(EvaluationNotFoundError, match=r"^Collection .* not found\.$"):
            transport.get_evaluation_metrics(collection_id=collection_id, run_id=uuid.uuid4())

    def test_get_evaluation_confusion_matrix(
        self, transport: HttpComputeTransport, db_session: Session
    ) -> None:
        collection_id, run_id = evaluation_helpers.create_object_detection_run(
            db_session=db_session, image_widths=(10, 20), run_name="run", label_name="cat"
        )

        matrix = transport.get_evaluation_confusion_matrix(
            collection_id=collection_id, run_id=run_id
        )

        assert matrix.row_labels == ["cat", NO_GROUND_TRUTH_ROW_LABEL]
        assert matrix.counts == [[2, 0], [0, 0]]

    def test_get_evaluation_metrics(
        self, transport: HttpComputeTransport, db_session: Session
    ) -> None:
        collection_id, run_id = evaluation_helpers.create_object_detection_run(
            db_session=db_session, image_widths=(10,), run_name="run", label_name="cat"
        )

        metrics = transport.get_evaluation_metrics(collection_id=collection_id, run_id=run_id)

        assert metrics.precision == 1.0
        assert metrics.recall == 1.0

    def test_get_evaluation_sample_metrics(
        self, transport: HttpComputeTransport, db_session: Session
    ) -> None:
        collection_id, run_id = evaluation_helpers.create_object_detection_run(
            db_session=db_session, image_widths=(10,), run_name="run", label_name="cat"
        )

        sample_metrics = transport.get_evaluation_sample_metrics(
            collection_id=collection_id, run_id=run_id
        )

        assert [(metric.metric_name, metric.value) for metric in sample_metrics] == [
            ("fn", 0.0),
            ("fp", 0.0),
            ("tp", 1.0),
        ]


def _create_collection_with_query_tag(session: Session) -> uuid.UUID:
    collection_id = create_collection(session=session).collection_id
    create_embedding_model(session=session, collection_id=collection_id, set_as_default=True)
    create_tag(session=session, collection_id=collection_id, tag_name="query")
    return collection_id


def _sampling_config(collection_id: uuid.UUID) -> SamplingConfig:
    return SamplingConfig(
        collection_id=collection_id,
        n_samples_to_select=1,
        sampling_result_tag_name="selected",
        strategies=[EmbeddingDiversityStrategy()],
    )
