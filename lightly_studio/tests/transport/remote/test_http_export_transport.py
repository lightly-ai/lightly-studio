from __future__ import annotations

import json
from pathlib import Path

import httpx
from fastapi.testclient import TestClient
from pytest_mock import MockerFixture
from sqlmodel import Session

from lightly_studio.models.export_format import ExportFormat
from lightly_studio.models.export_task import ExportTask
from lightly_studio.models.query_expr import FieldRef
from lightly_studio.models.sample_query import SampleQueryRequest, SortKey
from lightly_studio.transport.export_transport import ExportTransport
from lightly_studio.transport.remote import http_requests
from lightly_studio.transport.remote.http_export_transport import HttpExportTransport
from tests.helpers_resolvers import create_collection, create_image


class TestHttpExportTransport:
    def test_export(
        self,
        mocker: MockerFixture,
        media_test_client: TestClient,
        db_session: Session,
        tmp_path: Path,
    ) -> None:
        collection_id = create_collection(session=db_session).collection_id
        for path, width in [("/a.png", 300), ("/b.png", 100), ("/c.png", 200), ("/d.png", 400)]:
            create_image(
                session=db_session, collection_id=collection_id, file_path_abs=path, width=width
            )
        output_json = tmp_path / "out" / "coco.json"
        post = mocker.spy(http_requests, "post")
        stream = mocker.spy(http_requests, "stream")
        transport: ExportTransport = HttpExportTransport(client=media_test_client)

        transport.export(
            collection_id=collection_id,
            request=SampleQueryRequest(
                sort=[SortKey(field=FieldRef(table="image", name="width"))], offset=1
            ),
            limit=2,
            task=ExportTask(
                export_format=ExportFormat.OBJECT_DETECTION_COCO,
                output_path=output_json,
                annotation_collection_id=None,
            ),
        )

        coco = json.loads(output_json.read_text())
        assert [image["file_name"] for image in coco["images"]] == ["/c.png", "/a.png"]
        assert post.call_args.kwargs["timeout"] == httpx.Timeout(timeout=5.0, read=None)
        assert stream.call_args.kwargs["timeout"] == httpx.Timeout(timeout=5.0, read=None)

    def test_export__folder(
        self, media_test_client: TestClient, db_session: Session, tmp_path: Path
    ) -> None:
        collection_id = create_collection(session=db_session).collection_id
        create_image(session=db_session, collection_id=collection_id, file_path_abs="/a.png")
        output_folder = tmp_path / "yolo"

        HttpExportTransport(client=media_test_client).export(
            collection_id=collection_id,
            request=SampleQueryRequest(),
            limit=None,
            task=ExportTask(
                export_format=ExportFormat.OBJECT_DETECTION_YOLO,
                output_path=output_folder,
                annotation_collection_id=None,
            ),
        )

        files = sorted(
            path.relative_to(output_folder).as_posix() for path in output_folder.rglob("*")
        )
        assert files == ["data.yaml", "labels", "labels/a.txt"]
        assert list(tmp_path.iterdir()) == [output_folder]
