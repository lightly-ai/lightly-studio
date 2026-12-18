from __future__ import annotations

import contextvars
import math
import threading
import time
import uuid
from collections.abc import Generator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import JsonValue, ValidationError
from pytest_mock import MockerFixture
from sqlmodel import Session, col

from lightly_studio.api.app import app
from lightly_studio.api.routes.api.status import HTTP_STATUS_OK
from lightly_studio.database import db_manager
from lightly_studio.database.db_manager import DatabaseEngine
from lightly_studio.errors import QueryExprError
from lightly_studio.jobs import in_process_job_runner, job_function, job_registry
from lightly_studio.jobs.in_process_job_runner import InProcessJobRunner
from lightly_studio.jobs.job_function import JobInput, ProgressCallback
from lightly_studio.models.collection import CollectionTable, SampleType
from lightly_studio.models.dataset import DatasetTable
from lightly_studio.models.job import JobStatus, JobView
from lightly_studio.models.sample import SampleTable
from lightly_studio.resolvers import image_resolver, named_filters
from lightly_studio.resolvers.image_filter import ImageFilter
from lightly_studio.resolvers.sample_resolver.sample_filter import SampleFilter
from tests.helpers_resolvers import ImageStub, create_collection, create_images
from tests.jobs import helpers

_EVENT_TIMEOUT_SECONDS = 10.0
_CALLER_VALUE: contextvars.ContextVar[str] = contextvars.ContextVar("caller_value")


@pytest.fixture
def runner() -> Generator[InProcessJobRunner, None, None]:
    runner = InProcessJobRunner()
    yield runner
    runner.shutdown()


class TestInProcessJobRunner:
    def test_submit(self, runner: InProcessJobRunner, mocker: MockerFixture) -> None:
        def count_items(_job_input: JobInput, report_progress: ProgressCallback) -> int:
            report_progress(current=3, total=3)
            return 3

        job_name = helpers.register_job(mocker=mocker, job_name="count_items", function=count_items)
        job_id = runner.submit(job_name=job_name, job_input={})
        runner.shutdown()

        assert runner.get(job_id=job_id) == JobView(
            job_id=job_id,
            status=JobStatus.SUCCEEDED,
            progress_current=3,
            progress_total=3,
            result=3,
        )

    def test_submit__job_sees_the_context_of_the_caller(
        self, runner: InProcessJobRunner, mocker: MockerFixture
    ) -> None:
        def read_caller_value(_job_input: JobInput, _report_progress: ProgressCallback) -> str:
            return _CALLER_VALUE.get()

        job_name = helpers.register_job(
            mocker=mocker, job_name="read_caller_value", function=read_caller_value
        )

        def submit_as_caller() -> uuid.UUID:
            _CALLER_VALUE.set("request of ana")
            return runner.submit(job_name=job_name, job_input={})

        job_id = contextvars.Context().run(submit_as_caller)
        runner.shutdown()

        job = runner.get(job_id=job_id)
        assert job is not None
        assert job.result == "request of ana"

    def test_submit__job_applies_the_named_filters_of_the_caller(
        self, runner: InProcessJobRunner, db_session: Session, mocker: MockerFixture
    ) -> None:
        collection_id = create_collection(session=db_session).collection_id
        even_id, _odd_id = _create_two_images(session=db_session, collection_id=collection_id)
        job_name = _register_list_even_job(session=db_session, mocker=mocker)

        with named_filters.activate(
            filters={"parity": lambda _values: col(SampleTable.sample_id) == even_id}
        ):
            job_id = runner.submit(
                job_name=job_name, job_input={"collection_id": str(collection_id)}
            )
        runner.shutdown()

        assert runner.get(job_id=job_id) == JobView(
            job_id=job_id, status=JobStatus.SUCCEEDED, result=[str(even_id)]
        )

    def test_submit__named_filter_is_not_registered(
        self, runner: InProcessJobRunner, db_session: Session, mocker: MockerFixture
    ) -> None:
        collection_id = create_collection(session=db_session).collection_id
        job_name = _register_list_even_job(session=db_session, mocker=mocker)

        job_id = runner.submit(job_name=job_name, job_input={"collection_id": str(collection_id)})
        runner.shutdown()

        assert runner.get(job_id=job_id) == JobView(
            job_id=job_id,
            status=JobStatus.FAILED,
            error="NamedFilterError: There is no filter with the name 'parity'.",
            invalid_input=True,
        )

    @pytest.mark.parametrize(
        ("error", "invalid_input"),
        [
            (ValueError("No file."), True),
            (QueryExprError("No file."), True),
            (SystemExit("No file."), False),
        ],
    )
    def test_submit__failed_job(
        self,
        runner: InProcessJobRunner,
        error: BaseException,
        invalid_input: bool,
        mocker: MockerFixture,
    ) -> None:
        def fail(_job_input: JobInput, report_progress: ProgressCallback) -> None:
            report_progress(current=1, total=2)
            raise error

        job_name = helpers.register_job(mocker=mocker, job_name="fail", function=fail)
        job_id = runner.submit(job_name=job_name, job_input={})
        runner.shutdown()

        assert runner.get(job_id=job_id) == JobView(
            job_id=job_id,
            status=JobStatus.FAILED,
            progress_current=1,
            progress_total=2,
            error=f"{type(error).__name__}: No file.",
            invalid_input=invalid_input,
        )

    @pytest.mark.parametrize(
        ("result", "error"),
        [
            ({"sample_id": uuid.uuid4()}, "input was not a valid JSON value"),
            ({"scores": [math.nan]}, "Input should be a finite number"),
            (math.inf, "Input should be a finite number"),
        ],
    )
    def test_submit__result_is_not_json(
        self, runner: InProcessJobRunner, result: Any, error: str, mocker: MockerFixture
    ) -> None:
        def get_result(_job_input: JobInput, _report_progress: ProgressCallback) -> Any:
            return result

        job_name = helpers.register_job(mocker=mocker, job_name="get_result", function=get_result)
        job_id = runner.submit(job_name=job_name, job_input={})
        runner.shutdown()

        job = runner.get(job_id=job_id)
        assert job is not None
        assert job.status == JobStatus.FAILED
        assert error in str(job.error)

    def test_submit__runs_one_job_at_a_time(
        self, runner: InProcessJobRunner, mocker: MockerFixture
    ) -> None:
        first_started = threading.Event()
        release_first = threading.Event()
        finished_jobs: list[str] = []

        def first(_job_input: JobInput, _report_progress: ProgressCallback) -> str:
            first_started.set()
            release_first.wait(timeout=_EVENT_TIMEOUT_SECONDS)
            finished_jobs.append("first")
            return "first"

        def second(_job_input: JobInput, _report_progress: ProgressCallback) -> str:
            finished_jobs.append("second")
            return "second"

        job_name = helpers.register_job(mocker=mocker, job_name="first", function=first)
        first_id = runner.submit(job_name=job_name, job_input={})
        try:
            assert first_started.wait(timeout=_EVENT_TIMEOUT_SECONDS)
            job_name = helpers.register_job(mocker=mocker, job_name="second", function=second)
            second_id = runner.submit(job_name=job_name, job_input={})
            first_job = runner.get(job_id=first_id)
            second_job = runner.get(job_id=second_id)
        finally:
            release_first.set()
        runner.shutdown()

        assert first_job == JobView(job_id=first_id, status=JobStatus.RUNNING)
        assert second_job == JobView(job_id=second_id, status=JobStatus.QUEUED)
        assert runner.get(job_id=first_id) == JobView(
            job_id=first_id, status=JobStatus.SUCCEEDED, result="first"
        )
        assert runner.get(job_id=second_id) == JobView(
            job_id=second_id, status=JobStatus.SUCCEEDED, result="second"
        )
        assert finished_jobs == ["first", "second"]

    def test_submit__passes_input(self, runner: InProcessJobRunner, mocker: MockerFixture) -> None:
        release_job = threading.Event()

        def echo(job_input: JobInput, _report_progress: ProgressCallback) -> JsonValue:
            release_job.wait(timeout=_EVENT_TIMEOUT_SECONDS)
            return job_input

        tags: list[JsonValue] = ["a"]
        job_name = helpers.register_job(mocker=mocker, job_name="echo", function=echo)
        job_id = runner.submit(job_name=job_name, job_input={"tags": tags})
        tags.append("b")
        release_job.set()
        runner.shutdown()

        assert runner.get(job_id=job_id) == JobView(
            job_id=job_id, status=JobStatus.SUCCEEDED, result={"tags": ["a"]}
        )

    def test_submit__unknown_job(self, runner: InProcessJobRunner) -> None:
        with pytest.raises(ValueError, match=r"Job 'unknown' does not exist\."):
            runner.submit(job_name="unknown", job_input={})

    def test_submit__input_is_not_json(
        self, runner: InProcessJobRunner, mocker: MockerFixture
    ) -> None:
        calls: list[JobInput] = []

        def record(job_input: JobInput, _report_progress: ProgressCallback) -> None:
            calls.append(job_input)

        job_name = helpers.register_job(mocker=mocker, job_name="record", function=record)
        job_input: Any = {"sample_id": uuid.uuid4()}
        with pytest.raises(ValidationError, match="input was not a valid JSON value"):
            runner.submit(job_name=job_name, job_input=job_input)
        runner.shutdown()

        assert calls == []

    def test_get__returns_a_copy(self, runner: InProcessJobRunner, mocker: MockerFixture) -> None:
        def list_items(_job_input: JobInput, _report_progress: ProgressCallback) -> JsonValue:
            return {"items": [1]}

        job_name = helpers.register_job(mocker=mocker, job_name="list_items", function=list_items)
        job_id = runner.submit(job_name=job_name, job_input={})
        runner.shutdown()
        job = runner.get(job_id=job_id)
        assert job is not None
        assert isinstance(job.result, dict)
        assert isinstance(job.result["items"], list)
        job.result["items"][0] = 9

        assert runner.get(job_id=job_id) == JobView(
            job_id=job_id, status=JobStatus.SUCCEEDED, result={"items": [1]}
        )

    @pytest.mark.usefixtures("_db_engine")  # Its teardown deletes the rows on Postgres.
    def test_submit__job_writes_while_gui_reads(
        self,
        runner: InProcessJobRunner,
        tmp_path: Path,
        postgres_url: str | None,
        mocker: MockerFixture,
    ) -> None:
        # The test engine has one connection, but the job and the request need two.
        engine = DatabaseEngine(
            engine_url=postgres_url or f"duckdb:///{tmp_path / 'jobs.db'}", single_threaded=False
        )
        mocker.patch.object(db_manager, "get_engine", return_value=engine)
        job_wrote = threading.Event()
        gui_read_done = threading.Event()

        def write_collection(_job_input: JobInput, _report_progress: ProgressCallback) -> None:
            with db_manager.session() as session:
                dataset = DatasetTable()
                session.add(dataset)
                session.flush()
                collection = CollectionTable(
                    name="job", sample_type=SampleType.IMAGE, dataset_id=dataset.dataset_id
                )
                session.add(collection)
                session.flush()
                job_wrote.set()
                if not gui_read_done.wait(timeout=_EVENT_TIMEOUT_SECONDS):
                    raise TimeoutError(
                        "The GUI read did not finish while the job held the write open."
                    )

        job_name = helpers.register_job(
            mocker=mocker, job_name="write_collection", function=write_collection
        )
        client = TestClient(app)
        try:
            job_id = runner.submit(job_name=job_name, job_input={})
            try:
                assert job_wrote.wait(timeout=_EVENT_TIMEOUT_SECONDS)
                read_during_write = client.get("/api/v1/collections")
            finally:
                gui_read_done.set()
            runner.shutdown()
            read_after_write = client.get("/api/v1/collections")
        finally:
            runner.shutdown()
            engine.close()

        assert runner.get(job_id=job_id) == JobView(job_id=job_id, status=JobStatus.SUCCEEDED)
        assert read_during_write.status_code == HTTP_STATUS_OK
        assert read_during_write.json() == []
        assert [collection["name"] for collection in read_after_write.json()] == ["job"]

    def test_get__unknown_job(self, runner: InProcessJobRunner) -> None:
        assert runner.get(job_id=uuid.uuid4()) is None

    def test_get__removes_old_finished_job(
        self, runner: InProcessJobRunner, mocker: MockerFixture
    ) -> None:
        clock = mocker.patch.object(time, "monotonic", return_value=1000.0)
        job_name = helpers.register_job(mocker=mocker, job_name="noop", function=_noop)
        job_id = runner.submit(job_name=job_name, job_input={})
        runner.shutdown()

        clock.return_value = 1000.0 + in_process_job_runner.FINISHED_JOB_RETENTION_SECONDS
        assert runner.get(job_id=job_id) == JobView(job_id=job_id, status=JobStatus.SUCCEEDED)
        clock.return_value = 1000.0 + in_process_job_runner.FINISHED_JOB_RETENTION_SECONDS + 1
        assert runner.get(job_id=job_id) is None


def test_job_definition__named_filters_without_an_app(
    db_session: Session, mocker: MockerFixture
) -> None:
    collection_id = create_collection(session=db_session).collection_id
    even_id, _odd_id = _create_two_images(session=db_session, collection_id=collection_id)
    job_name = _register_list_even_job(session=db_session, mocker=mocker)
    definition = job_registry.get_job_definition(job_name=job_name)

    with named_filters.activate(
        filters={"parity": lambda _values: col(SampleTable.sample_id) == even_id}
    ):
        result = definition.function({"collection_id": str(collection_id)}, mocker.MagicMock())

    assert result == [str(even_id)]


def _noop(_job_input: JobInput, _report_progress: ProgressCallback) -> None:
    pass


def _register_list_even_job(session: Session, mocker: MockerFixture) -> str:
    """Registers a job that returns the IDs of the images with the parity `even`."""

    def list_even(job_input: JobInput, _report_progress: ProgressCallback) -> JsonValue:
        sample_ids = image_resolver.get_sample_ids(
            session=session,
            collection_id=job_function.get_collection_id(job_input=job_input),
            filters=ImageFilter(sample_filter=SampleFilter(named_filters={"parity": ["even"]})),
        )
        return [str(sample_id) for sample_id in sample_ids]

    return helpers.register_job(mocker=mocker, job_name="list_even", function=list_even)


def _create_two_images(session: Session, collection_id: uuid.UUID) -> list[uuid.UUID]:
    images = create_images(
        db_session=session,
        collection_id=collection_id,
        images=[ImageStub(path="0.png"), ImageStub(path="1.png")],
    )
    return [image.sample_id for image in images]
