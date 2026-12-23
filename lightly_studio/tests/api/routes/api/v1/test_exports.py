from __future__ import annotations

import io
import json
import shutil
import tempfile
import zipfile
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from pydantic import JsonValue
from pytest_mock import MockerFixture
from sqlmodel import Session

from lightly_studio.api.app import app
from lightly_studio.api.dependencies import authorization
from lightly_studio.api.routes.api.status import (
    HTTP_STATUS_ACCEPTED,
    HTTP_STATUS_BAD_REQUEST,
    HTTP_STATUS_FORBIDDEN,
    HTTP_STATUS_NOT_FOUND,
    HTTP_STATUS_OK,
)
from lightly_studio.database import db_manager
from lightly_studio.jobs import job_runner
from lightly_studio.models.collection import SampleType
from lightly_studio.models.export_format import ExportFormat
from lightly_studio.models.export_task import ExportSamplesBody
from lightly_studio.models.query_expr import FieldRef
from lightly_studio.models.sample_query import SampleQueryRequest, SortKey
from lightly_studio.resolvers import export_job_resolver
from tests.api.dependencies import helpers
from tests.helpers_resolvers import create_collection, create_image


def test_v1_create_export(media_test_client: TestClient, db_session: Session) -> None:
    collection_id = create_collection(session=db_session).collection_id
    for path, width in [("/a.png", 300), ("/b.png", 100), ("/c.png", 200)]:
        create_image(
            session=db_session, collection_id=collection_id, file_path_abs=path, width=width
        )
    body = ExportSamplesBody(
        request=SampleQueryRequest(sort=[SortKey(field=FieldRef(table="image", name="width"))]),
        limit=2,
        export_format=ExportFormat.OBJECT_DETECTION_COCO,
    )
    url = f"/api/v1/collections/{collection_id}/exports"

    export_key = media_test_client.post(url, json=body.model_dump(mode="json")).json()["export_key"]
    download = media_test_client.get(f"{url}/{export_key}")
    second_download = media_test_client.get(f"{url}/{export_key}")

    assert download.headers["content-type"] == "application/json"
    assert download.headers["content-disposition"] == "attachment; filename=coco_export.json"
    coco = json.loads(download.content)
    assert [image["file_name"] for image in coco["images"]] == ["/b.png", "/c.png"]
    assert second_download.status_code == HTTP_STATUS_NOT_FOUND


def test_v1_create_export__folder(
    mocker: MockerFixture, media_test_client: TestClient, db_session: Session
) -> None:
    collection_id = create_collection(session=db_session).collection_id
    create_image(session=db_session, collection_id=collection_id)
    body = ExportSamplesBody(
        request=SampleQueryRequest(), export_format=ExportFormat.OBJECT_DETECTION_YOLO
    )
    url = f"/api/v1/collections/{collection_id}/exports"
    mkdtemp = mocker.spy(tempfile, "mkdtemp")

    created = media_test_client.post(url, json=body.model_dump(mode="json"))
    download = media_test_client.get(f"{url}/{created.json()['export_key']}")

    assert download.headers["content-type"] == "application/zip"
    with zipfile.ZipFile(io.BytesIO(download.content)) as archive:
        assert "yolo/data.yaml" in archive.namelist()
    assert not Path(mkdtemp.spy_return).exists()


def test_v1_create_export__format_not_for_videos(
    media_test_client: TestClient, db_session: Session
) -> None:
    collection_id = create_collection(
        session=db_session, sample_type=SampleType.VIDEO
    ).collection_id
    body = ExportSamplesBody(
        request=SampleQueryRequest(), export_format=ExportFormat.OBJECT_DETECTION_COCO
    )

    response = media_test_client.post(
        f"/api/v1/collections/{collection_id}/exports", json=body.model_dump(mode="json")
    )

    assert response.status_code == HTTP_STATUS_BAD_REQUEST
    assert "is not supported for videos" in response.json()["error"]


def test_v1_export_mcap_annotations(
    test_client: TestClient, db_session: Session, mocker: MockerFixture
) -> None:
    collection_id = _create_mcap_collection(session=db_session)
    job_id = uuid4()
    runner = mocker.MagicMock()
    runner.submit.return_value = job_id
    app.dependency_overrides[job_runner.get_job_runner] = lambda: runner
    body = _mcap_annotations_body(annotation_source="ground_truth")

    response = test_client.post(
        f"/api/v1/collections/{collection_id}/annotations:exportMcap", json=body
    )

    assert response.status_code == HTTP_STATUS_ACCEPTED
    assert response.json() == {"job_id": str(job_id)}
    runner.submit.assert_called_once_with(
        job_name="export_mcap_annotations",
        job_input={**body, "collection_id": str(collection_id)},
    )


@pytest.mark.parametrize(
    ("body_fields", "error"),
    [
        ({"annotation_source": "x"}, "Annotation source 'x' not found. Available: 'ground_truth'."),
        ({"output_dir": "/tmp/labels"}, "The output folder is not in a cloud bucket."),
    ],
)
def test_v1_export_mcap_annotations__invalid_body(
    test_client: TestClient,
    db_session: Session,
    mocker: MockerFixture,
    body_fields: dict[str, str],
    error: str,
) -> None:
    collection_id = _create_mcap_collection(session=db_session)
    runner = mocker.MagicMock()
    app.dependency_overrides[job_runner.get_job_runner] = lambda: runner

    response = test_client.post(
        f"/api/v1/collections/{collection_id}/annotations:exportMcap",
        json={**_mcap_annotations_body(annotation_source="ground_truth"), **body_fields},
    )

    assert response.status_code == HTTP_STATUS_BAD_REQUEST
    assert response.json() == {"error": error}
    runner.submit.assert_not_called()


def test_v1_export_mcap_annotations__forbidden(test_client: TestClient) -> None:
    app.dependency_overrides[authorization.get_policy] = helpers.get_deny_all_policy

    response = test_client.post(
        f"/api/v1/collections/{uuid4()}/annotations:exportMcap",
        json=_mcap_annotations_body(annotation_source="ground_truth"),
    )

    assert response.status_code == HTTP_STATUS_FORBIDDEN
    assert response.json() == {"error": "The action 'export.write' is not allowed."}


def test_v1_download_export__other_collection(
    media_test_client: TestClient, db_session: Session
) -> None:
    collection_id = create_collection(session=db_session).collection_id
    other_id = create_collection(session=db_session).collection_id
    body = ExportSamplesBody(
        request=SampleQueryRequest(), export_format=ExportFormat.CLASSIFICATION_CSV
    )
    url = f"/api/v1/collections/{collection_id}/exports"
    export_key = media_test_client.post(url, json=body.model_dump(mode="json")).json()["export_key"]

    other = media_test_client.get(f"/api/v1/collections/{other_id}/exports/{export_key}")
    own = media_test_client.get(f"{url}/{export_key}")

    assert other.status_code == HTTP_STATUS_NOT_FOUND
    assert own.status_code == HTTP_STATUS_OK


def test_v1_download_export__unknown_key(
    media_test_client: TestClient, db_session: Session
) -> None:
    collection_id = create_collection(session=db_session).collection_id

    response = media_test_client.get(f"/api/v1/collections/{collection_id}/exports/{uuid4()}")

    assert response.status_code == HTTP_STATUS_NOT_FOUND


@pytest.mark.usefixtures("patch_collection")
def test_v1_download_export__short_lived_sessions() -> None:
    collection_id = create_collection(session=db_manager.persistent_session()).collection_id
    body = ExportSamplesBody(
        request=SampleQueryRequest(), export_format=ExportFormat.CLASSIFICATION_CSV
    )
    client = TestClient(app)
    url = f"/api/v1/collections/{collection_id}/exports"
    export_key = client.post(url, json=body.model_dump(mode="json")).json()["export_key"]

    download = client.get(f"{url}/{export_key}")

    assert download.status_code == HTTP_STATUS_OK


def test_v1_download_export__zip_fails(
    mocker: MockerFixture, media_test_client: TestClient, db_session: Session
) -> None:
    collection_id = create_collection(session=db_session).collection_id
    body = ExportSamplesBody(
        request=SampleQueryRequest(), export_format=ExportFormat.OBJECT_DETECTION_YOLO
    )
    url = f"/api/v1/collections/{collection_id}/exports"
    mkdtemp = mocker.spy(tempfile, "mkdtemp")
    export_key = media_test_client.post(url, json=body.model_dump(mode="json")).json()["export_key"]
    mocker.patch.object(shutil, "make_archive", side_effect=OSError("disk full"))

    with pytest.raises(OSError, match="disk full"):
        media_test_client.get(f"{url}/{export_key}")

    assert not Path(mkdtemp.spy_return).exists()
    assert export_job_resolver.get(session=db_session, export_key=UUID(export_key)) is None


def _create_mcap_collection(session: Session) -> UUID:
    collection_id = create_collection(session=session, sample_type=SampleType.GROUP).collection_id
    create_collection(
        session=session,
        collection_name="ground_truth",
        parent_collection_id=collection_id,
        sample_type=SampleType.ANNOTATION,
    )
    return collection_id


def _mcap_annotations_body(annotation_source: str) -> dict[str, JsonValue]:
    return {
        "sequence_ids": [str(uuid4())],
        "annotation_source": annotation_source,
        "target_frame_id": None,
        "topic": "/labels",
        "suffix": "_labeled",
        "output_dir": "s3://bucket/labels",
    }
