from __future__ import annotations

from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from pytest_mock import MockerFixture
from sqlmodel import Session

from lightly_studio.models.collection import SampleType
from lightly_studio.models.sample_query import (
    ImageSampleRecord,
    SampleInclude,
    SampleQueryRequest,
    VideoSampleRecord,
)
from lightly_studio.services.sample_services.dataset_query_service import SqlSampleQuery
from lightly_studio.transport.remote import http_requests, http_sample_transport
from lightly_studio.transport.remote.http_sample_transport import HttpSampleTransport
from lightly_studio.transport.sample_transport import SampleTransport
from tests.helpers_resolvers import create_collection, create_image
from tests.resolvers.video.helpers import VideoStub, create_video


class TestHttpSampleTransport:
    def test_get_by_ids(self, test_client: TestClient) -> None:
        transport: SampleTransport = HttpSampleTransport(client=test_client)

        with pytest.raises(NotImplementedError):
            transport.get_by_ids(sample_ids=[])

    def test_get_records(self, test_client: TestClient, db_session: Session) -> None:
        collection_id = create_collection(session=db_session).collection_id
        image = create_image(
            session=db_session,
            collection_id=collection_id,
            file_path_abs="/a.png",
            width=640,
            height=480,
        )
        transport: SampleTransport = HttpSampleTransport(client=test_client)

        records = transport.get_records(
            sample_type=SampleType.IMAGE,
            sample_ids=[image.sample_id, uuid4()],
            include=[SampleInclude.TAGS],
        )

        assert records == [
            ImageSampleRecord(
                sample_id=image.sample_id,
                collection_id=collection_id,
                created_at=image.created_at,
                updated_at=image.updated_at,
                file_name="a.png",
                file_path_abs="/a.png",
                width=640,
                height=480,
                tags=[],
            )
        ]

    def test_get_records__batches(
        self, test_client: TestClient, db_session: Session, mocker: MockerFixture
    ) -> None:
        collection_id = create_collection(session=db_session).collection_id
        a = create_image(session=db_session, collection_id=collection_id, file_path_abs="/a.png")
        b = create_image(session=db_session, collection_id=collection_id, file_path_abs="/b.png")
        mocker.patch.object(http_sample_transport, "MAX_SAMPLE_IDS_PER_REQUEST", 2)
        post = mocker.spy(http_requests, "post")
        transport: SampleTransport = HttpSampleTransport(client=test_client)

        records = transport.get_records(
            sample_type=SampleType.IMAGE,
            sample_ids=[a.sample_id, b.sample_id, a.sample_id, uuid4(), b.sample_id],
            include=[],
        )

        assert [record.sample_id for record in records] == [
            a.sample_id,
            b.sample_id,
            a.sample_id,
            b.sample_id,
        ]
        assert post.call_count == 3

    def test_get_records__video(self, test_client: TestClient, db_session: Session) -> None:
        collection_id = create_collection(
            session=db_session, sample_type=SampleType.VIDEO
        ).collection_id
        video = create_video(
            session=db_session,
            collection_id=collection_id,
            video=VideoStub(path="/v.mp4", fps=25.0),
        )
        transport: SampleTransport = HttpSampleTransport(client=test_client)

        [record] = transport.get_records(
            sample_type=SampleType.VIDEO, sample_ids=[video.sample_id], include=[]
        )

        assert isinstance(record, VideoSampleRecord)
        assert (record.file_name, record.fps) == ("v.mp4", 25.0)

    def test_get_records__type_without_records(self, test_client: TestClient) -> None:
        transport: SampleTransport = HttpSampleTransport(client=test_client)

        with pytest.raises(ValueError, match="have no records"):
            transport.get_records(sample_type=SampleType.ANNOTATION, sample_ids=[], include=[])

    def test_get_group_component(self, test_client: TestClient) -> None:
        transport: SampleTransport = HttpSampleTransport(client=test_client)

        with pytest.raises(NotImplementedError, match="Getting group components over HTTP"):
            transport.get_group_component(group_sample_id=uuid4(), key="img")

    def test_query(self, test_client: TestClient, db_session: Session) -> None:
        collection_id = create_collection(session=db_session).collection_id
        for path in ["/a.png", "/b.png"]:
            create_image(session=db_session, collection_id=collection_id, file_path_abs=path)
        transport: SampleTransport = HttpSampleTransport(client=test_client)
        request = SampleQueryRequest(limit=1, include=[SampleInclude.TAGS])

        first = transport.query(collection_id=collection_id, request=request)
        second = transport.query(
            collection_id=collection_id,
            request=request.model_copy(update={"cursor": first.next_cursor}),
        )

        assert [s.file_name for s in first.samples + second.samples] == ["a.png", "b.png"]
        assert first.samples[0].tags == []
        assert second.next_cursor is None

    def test_query__bad_cursor(self, test_client: TestClient, db_session: Session) -> None:
        collection_id = create_collection(session=db_session).collection_id
        transport: SampleTransport = HttpSampleTransport(client=test_client)

        with pytest.raises(ValueError, match="not valid"):
            transport.query(collection_id=collection_id, request=SampleQueryRequest(cursor="x"))

    def test_iter_sql_records(self, test_client: TestClient) -> None:
        transport: SampleTransport = HttpSampleTransport(client=test_client)

        with pytest.raises(NotImplementedError, match="SQL queries over HTTP"):
            transport.iter_sql_records(
                collection_id=uuid4(),
                sample_type=SampleType.IMAGE,
                query=SqlSampleQuery(),
                include=[],
            )

    def test_get_sql_sample_ids(self, test_client: TestClient) -> None:
        transport: SampleTransport = HttpSampleTransport(client=test_client)

        with pytest.raises(NotImplementedError, match="SQL queries over HTTP"):
            transport.get_sql_sample_ids(
                collection_id=uuid4(), sample_type=SampleType.IMAGE, query=SqlSampleQuery()
            )

    def test_get_image_ids_by_paths(self, test_client: TestClient) -> None:
        transport: SampleTransport = HttpSampleTransport(client=test_client)

        with pytest.raises(NotImplementedError):
            transport.get_image_ids_by_paths(collection_id=uuid4(), file_paths=["/a.png"])

    def test_get_video_ids_by_stems(self, test_client: TestClient) -> None:
        transport: SampleTransport = HttpSampleTransport(client=test_client)

        with pytest.raises(NotImplementedError):
            transport.get_video_ids_by_stems(collection_id=uuid4())

    def test_update_fields(self, test_client: TestClient) -> None:
        transport: SampleTransport = HttpSampleTransport(client=test_client)

        with pytest.raises(NotImplementedError, match="Setting sample fields over HTTP"):
            transport.update_fields(
                sample_type=SampleType.IMAGE, sample_fields=[(uuid4(), {"width": 20})]
            )
