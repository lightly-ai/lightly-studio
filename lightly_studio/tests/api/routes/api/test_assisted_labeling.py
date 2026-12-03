from __future__ import annotations

import importlib.util
import threading
import uuid
from typing import Any
from uuid import UUID

import numpy as np
import pytest
from fastapi.testclient import TestClient
from httpx import Response
from pytest_mock import MockerFixture
from sqlmodel import Session

from lightly_studio.api.app import app
from lightly_studio.api.dependencies import identity
from lightly_studio.api.routes.api.status import (
    HTTP_STATUS_BAD_GATEWAY,
    HTTP_STATUS_NOT_FOUND,
    HTTP_STATUS_OK,
    HTTP_STATUS_SERVICE_UNAVAILABLE,
    HTTP_STATUS_UNPROCESSABLE_ENTITY,
)
from lightly_studio.assisted_labeling import fal_sam3_provider
from lightly_studio.assisted_labeling.fal_sam3_provider import FalSam3Provider
from lightly_studio.assisted_labeling.provider import (
    Prediction,
    ProviderError,
    SegmentationPrompt,
)
from lightly_studio.models.collection import SampleType
from lightly_studio.usage import usage_reporter
from tests.helpers_resolvers import create_collection, create_image
from tests.resolvers.video.helpers import VideoStub, create_video_with_frames
from tests.services.assisted_labeling_service.helpers import StubProvider

POSITIVE_POINT = {"x": 0.5, "y": 0.5, "positive": True}


@pytest.fixture
def stub_provider(mocker: MockerFixture) -> StubProvider:
    provider = StubProvider()
    mocker.patch.object(fal_sam3_provider, "get_provider", return_value=provider)
    return provider


def test_get_assisted_labeling_status(
    test_client: TestClient, mocker: MockerFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FAL_KEY", "secret")
    mocker.patch.object(importlib.util, "find_spec", return_value=mocker.sentinel.spec)

    response = test_client.get("/api/annotate/status")

    assert response.status_code == HTTP_STATUS_OK
    assert response.json() == {"unavailable_reason": None}


def test_get_assisted_labeling_status__without_key(
    test_client: TestClient, mocker: MockerFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("FAL_KEY", raising=False)
    mocker.patch.object(importlib.util, "find_spec", return_value=mocker.sentinel.spec)

    response = test_client.get("/api/annotate/status")

    assert response.status_code == HTTP_STATUS_OK
    assert response.json() == {"unavailable_reason": "Set the FAL_KEY environment variable."}


def test_get_assisted_labeling_status__without_extra(
    test_client: TestClient, mocker: MockerFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FAL_KEY", "secret")
    mocker.patch.object(importlib.util, "find_spec", return_value=None)

    response = test_client.get("/api/annotate/status")

    assert response.status_code == HTTP_STATUS_OK
    assert response.json() == {
        "unavailable_reason": 'Install the fal extra: pip install "lightly-studio[fal]".'
    }


def test_create_interactive_annotation_preview(
    db_session: Session, media_test_client: TestClient, stub_provider: StubProvider
) -> None:
    mask = np.zeros((50, 100), dtype=np.bool_)
    mask[20:31, 45:56] = True
    stub_provider.predictions = [Prediction(mask=mask, score=0.9)]
    collection = create_collection(session=db_session)
    image = create_image(
        session=db_session, collection_id=collection.collection_id, width=100, height=50
    )

    response = _post_interactive(
        client=media_test_client, collection_id=collection.collection_id, sample_id=image.sample_id
    )

    assert response.status_code == HTTP_STATUS_OK
    prediction = response.json()["prediction"]
    assert prediction["bbox"] == {"x": 45, "y": 20, "width": 11, "height": 11}
    assert prediction["score"] == 0.9


def test_create_interactive_annotation_preview__provider_thread(
    db_session: Session,
    media_test_client: TestClient,
    mocker: MockerFixture,
    stub_provider: StubProvider,
) -> None:
    thread_names: list[str] = []

    def segment(*_args: Any, **_kwargs: Any) -> list[Prediction]:
        thread_names.append(threading.current_thread().name)
        return []

    mocker.patch.object(stub_provider, "segment", side_effect=segment)
    collection = create_collection(session=db_session)
    image = create_image(session=db_session, collection_id=collection.collection_id)

    response = _post_interactive(
        client=media_test_client, collection_id=collection.collection_id, sample_id=image.sample_id
    )

    assert response.status_code == HTTP_STATUS_OK
    assert response.json() == {"prediction": None}
    assert len(thread_names) == 1
    assert thread_names[0].startswith("assisted_labeling")


@pytest.mark.usefixtures("stub_provider")
@pytest.mark.parametrize(
    ("headers", "expected_user_email"),
    [
        ({"X-User-Email": "ada@example.com", "X-User-Role": "labeler"}, "ada@example.com"),
        ({}, None),
    ],
)
def test_create_interactive_annotation_preview__reports_usage(
    headers: dict[str, str],
    expected_user_email: str | None,
    db_session: Session,
    media_test_client: TestClient,
    mocker: MockerFixture,
) -> None:
    report = mocker.patch.object(usage_reporter, "report")
    if headers:
        _use_proxy_identity(mocker=mocker)
    collection = create_collection(session=db_session)
    image = create_image(session=db_session, collection_id=collection.collection_id)

    response = _post_interactive(
        client=media_test_client,
        collection_id=collection.collection_id,
        sample_id=image.sample_id,
        headers=headers,
    )

    assert response.status_code == HTTP_STATUS_OK
    (event,) = report.call_args.kwargs["events"]
    assert event.user_email == expected_user_email
    assert event.operation == "segment_interactive"
    assert event.collection_id == collection.collection_id


def test_create_interactive_annotation_preview__points_and_boxes(
    db_session: Session, media_test_client: TestClient
) -> None:
    collection = create_collection(session=db_session)
    image = create_image(session=db_session, collection_id=collection.collection_id)

    response = _post_interactive(
        client=media_test_client,
        collection_id=collection.collection_id,
        sample_id=image.sample_id,
        boxes=[{"x": 0.1, "y": 0.2, "width": 0.4, "height": 0.6}],
    )

    assert response.status_code == HTTP_STATUS_UNPROCESSABLE_ENTITY


def test_create_interactive_annotation_preview__other_collection(
    db_session: Session, media_test_client: TestClient, stub_provider: StubProvider
) -> None:
    collection = create_collection(session=db_session, collection_name="first")
    other_collection = create_collection(session=db_session, collection_name="second")
    image = create_image(session=db_session, collection_id=other_collection.collection_id)

    response = _post_interactive(
        client=media_test_client, collection_id=collection.collection_id, sample_id=image.sample_id
    )

    assert response.status_code == HTTP_STATUS_NOT_FOUND
    assert stub_provider.prompts == []


def test_create_interactive_annotation_preview__unknown_sample(
    db_session: Session, media_test_client: TestClient, stub_provider: StubProvider
) -> None:
    collection = create_collection(session=db_session)

    response = _post_interactive(
        client=media_test_client, collection_id=collection.collection_id, sample_id=uuid.uuid4()
    )

    assert response.status_code == HTTP_STATUS_NOT_FOUND
    assert stub_provider.prompts == []


def test_create_interactive_annotation_preview__unknown_image_size(
    db_session: Session, media_test_client: TestClient, stub_provider: StubProvider
) -> None:
    collection = create_collection(session=db_session)
    image = create_image(session=db_session, collection_id=collection.collection_id, width=0)

    response = _post_interactive(
        client=media_test_client, collection_id=collection.collection_id, sample_id=image.sample_id
    )

    assert response.status_code == HTTP_STATUS_UNPROCESSABLE_ENTITY
    assert response.json() == {"error": f"Image {image.sample_id} has no known size."}
    assert stub_provider.prompts == []


def test_create_interactive_annotation_preview__provider_error(
    db_session: Session, media_test_client: TestClient, stub_provider: StubProvider
) -> None:
    stub_provider.error = ProviderError("Request timed out.")
    collection = create_collection(session=db_session)
    image = create_image(session=db_session, collection_id=collection.collection_id)

    response = _post_interactive(
        client=media_test_client, collection_id=collection.collection_id, sample_id=image.sample_id
    )

    assert response.status_code == HTTP_STATUS_BAD_GATEWAY
    assert response.json() == {"error": "Request timed out."}


def test_create_interactive_annotation_preview__unavailable(
    db_session: Session,
    media_test_client: TestClient,
    mocker: MockerFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("FAL_KEY", raising=False)
    mocker.patch.object(importlib.util, "find_spec", return_value=mocker.sentinel.spec)
    create_client = mocker.patch.object(fal_sam3_provider, "_create_client")
    mocker.patch.object(fal_sam3_provider, "get_provider", return_value=FalSam3Provider())
    collection = create_collection(session=db_session)
    image = create_image(session=db_session, collection_id=collection.collection_id)

    response = _post_interactive(
        client=media_test_client, collection_id=collection.collection_id, sample_id=image.sample_id
    )

    assert response.status_code == HTTP_STATUS_SERVICE_UNAVAILABLE
    assert response.json() == {"error": "Set the FAL_KEY environment variable."}
    create_client.assert_not_called()


def test_create_instances_annotation_preview(
    db_session: Session, media_test_client: TestClient, stub_provider: StubProvider
) -> None:
    mask = np.zeros((50, 100), dtype=np.bool_)
    mask[20:31, 45:56] = True
    stub_provider.predictions = [Prediction(mask=mask, score=0.8)]
    collection = create_collection(session=db_session)
    image = create_image(
        session=db_session, collection_id=collection.collection_id, width=100, height=50
    )

    response = media_test_client.post(
        "/api/annotate/instances",
        json={
            "collection_id": str(collection.collection_id),
            "sample_id": str(image.sample_id),
            "text_prompt": "dog",
            "max_instances": 2,
        },
    )

    assert response.status_code == HTTP_STATUS_OK
    assert stub_provider.prompts == [
        SegmentationPrompt(points=[], boxes=[], text="dog", max_masks=2)
    ]
    predictions = response.json()["predictions"]
    assert [prediction["bbox"] for prediction in predictions] == [
        {"x": 45, "y": 20, "width": 11, "height": 11}
    ]
    assert [prediction["score"] for prediction in predictions] == [0.8]


def test_create_instances_annotation_preview__video_frame(
    db_session: Session, media_test_client: TestClient, stub_provider: StubProvider
) -> None:
    mask = np.zeros((50, 100), dtype=np.bool_)
    mask[20:31, 45:56] = True
    stub_provider.predictions = [Prediction(mask=mask, score=0.8)]
    collection = create_collection(session=db_session, sample_type=SampleType.VIDEO)
    video = create_video_with_frames(
        session=db_session,
        collection_id=collection.collection_id,
        video=VideoStub(width=100, height=50, duration_s=1.0, fps=1.0),
    )

    response = _post_instances(
        client=media_test_client,
        collection_id=video.video_frames_collection_id,
        sample_id=video.frame_sample_ids[0],
    )

    assert response.status_code == HTTP_STATUS_OK
    predictions = response.json()["predictions"]
    assert [prediction["bbox"] for prediction in predictions] == [
        {"x": 45, "y": 20, "width": 11, "height": 11}
    ]


@pytest.mark.usefixtures("stub_provider")
def test_create_instances_annotation_preview__reports_usage(
    db_session: Session,
    media_test_client: TestClient,
    mocker: MockerFixture,
) -> None:
    report = mocker.patch.object(usage_reporter, "report")
    _use_proxy_identity(mocker=mocker)
    collection = create_collection(session=db_session)
    image = create_image(session=db_session, collection_id=collection.collection_id)

    response = _post_instances(
        client=media_test_client,
        collection_id=collection.collection_id,
        sample_id=image.sample_id,
        headers={"X-User-Email": "ada@example.com", "X-User-Role": "labeler"},
    )

    assert response.status_code == HTTP_STATUS_OK
    (event,) = report.call_args.kwargs["events"]
    assert event.user_email == "ada@example.com"
    assert event.operation == "segment_instances"
    assert event.collection_id == collection.collection_id


def test_create_instances_annotation_preview__too_many_instances(
    db_session: Session, media_test_client: TestClient
) -> None:
    collection = create_collection(session=db_session)
    image = create_image(session=db_session, collection_id=collection.collection_id)

    response = media_test_client.post(
        "/api/annotate/instances",
        json={
            "collection_id": str(collection.collection_id),
            "sample_id": str(image.sample_id),
            "text_prompt": "dog",
            "max_instances": 33,
        },
    )

    assert response.status_code == HTTP_STATUS_UNPROCESSABLE_ENTITY


def test_create_instances_annotation_preview__provider_error(
    db_session: Session, media_test_client: TestClient, stub_provider: StubProvider
) -> None:
    stub_provider.error = ProviderError("Request timed out.")
    collection = create_collection(session=db_session)
    image = create_image(session=db_session, collection_id=collection.collection_id)

    response = _post_instances(
        client=media_test_client, collection_id=collection.collection_id, sample_id=image.sample_id
    )

    assert response.status_code == HTTP_STATUS_BAD_GATEWAY
    assert response.json() == {"error": "Request timed out."}


def test_create_instances_annotation_preview__unavailable(
    db_session: Session,
    media_test_client: TestClient,
    mocker: MockerFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("FAL_KEY", raising=False)
    mocker.patch.object(importlib.util, "find_spec", return_value=mocker.sentinel.spec)
    create_client = mocker.patch.object(fal_sam3_provider, "_create_client")
    mocker.patch.object(fal_sam3_provider, "get_provider", return_value=FalSam3Provider())
    collection = create_collection(session=db_session)
    image = create_image(session=db_session, collection_id=collection.collection_id)

    response = _post_instances(
        client=media_test_client, collection_id=collection.collection_id, sample_id=image.sample_id
    )

    assert response.status_code == HTTP_STATUS_SERVICE_UNAVAILABLE
    assert response.json() == {"error": "Set the FAL_KEY environment variable."}
    create_client.assert_not_called()


def _post_interactive(
    client: TestClient,
    collection_id: UUID,
    sample_id: UUID,
    boxes: list[dict[str, float]] | None = None,
    headers: dict[str, str] | None = None,
) -> Response:
    response: Response = client.post(
        "/api/annotate/interactive",
        json={
            "collection_id": str(collection_id),
            "sample_id": str(sample_id),
            "points": [POSITIVE_POINT],
            "boxes": boxes,
        },
        headers=headers,
    )
    return response


def _post_instances(
    client: TestClient,
    collection_id: UUID,
    sample_id: UUID,
    headers: dict[str, str] | None = None,
) -> Response:
    response: Response = client.post(
        "/api/annotate/instances",
        json={
            "collection_id": str(collection_id),
            "sample_id": str(sample_id),
            "text_prompt": "dog",
        },
        headers=headers,
    )
    return response


def _use_proxy_identity(mocker: MockerFixture) -> None:
    # The user headers are only valid behind an auth proxy. A local run rejects them.
    mocker.patch.dict(
        app.dependency_overrides, {identity.get_identity: identity.get_proxy_identity}
    )
