from __future__ import annotations

from collections.abc import Generator, Mapping
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from pydantic import JsonValue
from sqlmodel import Session

from lightly_studio.api.app import app
from lightly_studio.api.routes.api.status import HTTP_STATUS_BAD_REQUEST, HTTP_STATUS_OK
from lightly_studio.jobs import auto_label_job, job_runner
from lightly_studio.models.collection import SampleType
from lightly_studio.models.job import JobView
from tests.helpers_resolvers import create_collection, create_image

_JOB_ID = UUID(int=7)


class _RecordingJobRunner:
    def __init__(self) -> None:
        self.submitted: list[tuple[str, Mapping[str, JsonValue]]] = []

    def submit(self, job_name: str, job_input: Mapping[str, JsonValue]) -> UUID:
        self.submitted.append((job_name, job_input))
        return _JOB_ID

    def get(self, job_id: UUID) -> JobView | None:  # noqa: ARG002
        return None


@pytest.fixture
def recording_job_runner() -> Generator[_RecordingJobRunner, None, None]:
    runner = _RecordingJobRunner()
    app.dependency_overrides[job_runner.get_job_runner] = lambda: runner
    yield runner
    app.dependency_overrides.pop(job_runner.get_job_runner)


def test_estimate_auto_label(test_client: TestClient, db_session: Session) -> None:
    collection = create_collection(session=db_session)
    first = create_image(
        session=db_session, collection_id=collection.collection_id, file_path_abs="/a.png"
    )
    create_image(session=db_session, collection_id=collection.collection_id, file_path_abs="/b.png")

    response = test_client.post(
        "/api/annotate/auto_label/estimate",
        json={
            "collection_id": str(collection.collection_id),
            "context_filter": {"filter_type": "sample", "sample_ids": [str(first.sample_id)]},
            "annotation_source": "sam3",
            "labeler": {"kind": "sam3", "prompts": ["cat"]},
        },
    )

    assert response.status_code == HTTP_STATUS_OK
    assert response.json() == {"matched_samples": 1, "covered_samples": 0, "samples_to_label": 1}


def test_estimate_auto_label__videos_not_supported(
    test_client: TestClient, db_session: Session
) -> None:
    collection = create_collection(session=db_session, sample_type=SampleType.VIDEO)

    response = test_client.post(
        "/api/annotate/auto_label/estimate",
        json={
            "collection_id": str(collection.collection_id),
            "annotation_source": "sam3",
            "labeler": {"kind": "sam3", "prompts": ["cat"]},
        },
    )

    assert response.status_code == HTTP_STATUS_BAD_REQUEST


def test_start_auto_label(
    test_client: TestClient, db_session: Session, recording_job_runner: _RecordingJobRunner
) -> None:
    collection = create_collection(session=db_session)

    response = test_client.post(
        "/api/annotate/auto_label",
        json={
            "collection_id": str(collection.collection_id),
            "annotation_source": "detector",
            "labeler": {"kind": "model", "model_id": "detector", "threshold": 0.4},
        },
    )

    assert response.status_code == HTTP_STATUS_OK
    assert response.json() == {"job_id": str(_JOB_ID)}
    assert recording_job_runner.submitted == [
        (
            auto_label_job.AUTO_LABEL_JOB_NAME,
            {
                "collection_id": str(collection.collection_id),
                "context_filter": None,
                "annotation_source": "detector",
                "labeler": {
                    "kind": "model",
                    "model_id": "detector",
                    "threshold": 0.4,
                    "class_names": None,
                },
                "relabel": False,
            },
        )
    ]
