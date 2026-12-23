from __future__ import annotations

from datetime import date, datetime, timezone
from uuid import uuid4

import httpx
import numpy as np
import pytest
from fastapi.testclient import TestClient
from pytest_mock import MockerFixture
from sqlmodel import Session

from lightly_studio.errors import NotFoundError
from lightly_studio.models.collection import SampleType
from lightly_studio.models.mcap_group_sequence import McapSequenceRecordingView
from lightly_studio.models.recording import RecordingFormat, RecordingView
from lightly_studio.models.sample_query import (
    GroupSampleRecord,
    ImageSampleRecord,
    McapSampleRecord,
    SampleInclude,
    SampleQueryRequest,
    VideoFrameSampleRecord,
    VideoSampleRecord,
)
from lightly_studio.models.sequence import SampleSequenceLinkCreate, SampleSequenceLinkView
from lightly_studio.resolvers import collection_resolver, group_resolver, sequence_resolver
from lightly_studio.services.sample_services.dataset_query_service import SqlSampleQuery
from lightly_studio.transport.remote import http_requests, http_sample_transport
from lightly_studio.transport.remote.http_sample_transport import HttpSampleTransport
from lightly_studio.transport.sample_transport import SampleTransport
from tests.helpers_resolvers import create_collection, create_image, create_mcap
from tests.resolvers.mcap_group_sequence_resolver import helpers as mcap_sequence_helpers
from tests.resolvers.sequence_resolver import helpers as sequence_helpers
from tests.resolvers.video.helpers import VideoStub, create_video, create_video_with_frames


class TestHttpSampleTransport:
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

    def test_get_group_component(self, test_client: TestClient, db_session: Session) -> None:
        group = create_collection(session=db_session, sample_type=SampleType.GROUP)
        components = collection_resolver.create_group_components(
            session=db_session,
            parent_collection_id=group.collection_id,
            components=[
                ("front", SampleType.VIDEO),
                ("lidar", SampleType.MCAP),
                ("back", SampleType.IMAGE),
            ],
        )
        video = create_video(
            session=db_session,
            collection_id=components["front"].collection_id,
            video=VideoStub(path="/front.mp4", fps=25.0),
        )
        mcap = create_mcap(
            session=db_session, collection_id=components["lidar"].collection_id, channel_id=7
        )
        [group_id] = group_resolver.create_many(
            session=db_session,
            collection_id=group.collection_id,
            groups=[{video.sample_id, mcap.sample_id}],
        )
        transport: SampleTransport = HttpSampleTransport(client=test_client)

        front = transport.get_group_component(group_sample_id=group_id, key="front")
        lidar = transport.get_group_component(group_sample_id=group_id, key="lidar")
        back = transport.get_group_component(group_sample_id=group_id, key="back")

        assert isinstance(front, VideoSampleRecord)
        assert (front.sample_id, front.file_name, front.fps) == (video.sample_id, "front.mp4", 25.0)
        assert isinstance(lidar, McapSampleRecord)
        assert (lidar.sample_id, lidar.channel_id) == (mcap.sample_id, 7)
        assert back is None

    def test_get_group_component__unknown_key(
        self, test_client: TestClient, db_session: Session
    ) -> None:
        group = create_collection(session=db_session, sample_type=SampleType.GROUP)
        collection_resolver.create_group_components(
            session=db_session,
            parent_collection_id=group.collection_id,
            components=[("front", SampleType.IMAGE)],
        )
        [group_id] = group_resolver.create_many(
            session=db_session, collection_id=group.collection_id, groups=[set()]
        )
        transport: SampleTransport = HttpSampleTransport(client=test_client)

        with pytest.raises(KeyError, match="side"):
            transport.get_group_component(group_sample_id=group_id, key="side")

    def test_get_group_component__empty_type_without_records(
        self, test_client: TestClient, db_session: Session
    ) -> None:
        group = create_collection(session=db_session, sample_type=SampleType.GROUP)
        collection_resolver.create_group_components(
            session=db_session,
            parent_collection_id=group.collection_id,
            components=[("scene", SampleType.SEQUENCE)],
        )
        [group_id] = group_resolver.create_many(
            session=db_session, collection_id=group.collection_id, groups=[set()]
        )
        transport: SampleTransport = HttpSampleTransport(client=test_client)

        assert transport.get_group_component(group_sample_id=group_id, key="scene") is None

    def test_get_group_component__key_with_slash(
        self, test_client: TestClient, db_session: Session
    ) -> None:
        group = create_collection(session=db_session, sample_type=SampleType.GROUP)
        components = collection_resolver.create_group_components(
            session=db_session,
            parent_collection_id=group.collection_id,
            components=[("/camera/front", SampleType.IMAGE)],
        )
        image = create_image(
            session=db_session, collection_id=components["/camera/front"].collection_id
        )
        [group_id] = group_resolver.create_many(
            session=db_session, collection_id=group.collection_id, groups=[{image.sample_id}]
        )
        transport: SampleTransport = HttpSampleTransport(client=test_client)

        record = transport.get_group_component(group_sample_id=group_id, key="/camera/front")

        assert record is not None
        assert record.sample_id == image.sample_id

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

        [record] = first.samples
        [next_record] = second.samples
        assert isinstance(record, ImageSampleRecord)
        assert isinstance(next_record, ImageSampleRecord)
        assert (record.file_name, next_record.file_name) == ("a.png", "b.png")
        assert record.tags == []
        assert second.next_cursor is None

    def test_query__group_collection(self, test_client: TestClient, db_session: Session) -> None:
        group = create_collection(session=db_session, sample_type=SampleType.GROUP)
        [group_id] = group_resolver.create_many(
            session=db_session, collection_id=group.collection_id, groups=[set()]
        )
        transport: SampleTransport = HttpSampleTransport(client=test_client)

        page = transport.query(collection_id=group.collection_id, request=SampleQueryRequest())

        [record] = page.samples
        assert page.sample_type == SampleType.GROUP
        assert isinstance(record, GroupSampleRecord)
        assert (record.sample_id, record.collection_id) == (group_id, group.collection_id)

    def test_query__video_frame_collection(
        self, test_client: TestClient, db_session: Session
    ) -> None:
        collection = create_collection(session=db_session, sample_type=SampleType.VIDEO)
        # The video has 1 frame.
        video = create_video_with_frames(
            session=db_session,
            collection_id=collection.collection_id,
            video=VideoStub(path="/a.mp4", duration_s=0.1, fps=10.0),
        )
        transport: SampleTransport = HttpSampleTransport(client=test_client)

        page = transport.query(
            collection_id=video.video_frames_collection_id, request=SampleQueryRequest()
        )

        [record] = page.samples
        assert page.sample_type == SampleType.VIDEO_FRAME
        assert isinstance(record, VideoFrameSampleRecord)
        assert record.sample_id == video.frame_sample_ids[0]
        assert record.video.file_path_abs == "/a.mp4"

    def test_query__no_sample_type(self) -> None:
        # A server of version 1.6.0 sends image pages without the sample type.
        created_at = datetime(2024, 1, 1, tzinfo=timezone.utc)
        record = ImageSampleRecord(
            sample_id=uuid4(),
            collection_id=uuid4(),
            created_at=created_at,
            updated_at=created_at,
            file_name="a.png",
            file_path_abs="/a.png",
            width=640,
            height=480,
        )
        body = {"samples": [record.model_dump(mode="json")], "next_cursor": None}
        client = httpx.Client(
            transport=httpx.MockTransport(lambda _: httpx.Response(status_code=200, json=body)),
            base_url="http://studio",
        )
        transport: SampleTransport = HttpSampleTransport(client=client)

        page = transport.query(collection_id=record.collection_id, request=SampleQueryRequest())

        assert page.sample_type == SampleType.IMAGE
        assert page.samples == [record]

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

    def test_get_image_ids_by_paths__in_batches(
        self, test_client: TestClient, db_session: Session, mocker: MockerFixture
    ) -> None:
        mocker.patch.object(http_sample_transport, "MAX_SAMPLE_IDS_PER_REQUEST", 2)
        collection_id = create_collection(session=db_session).collection_id
        other_collection_id = create_collection(session=db_session).collection_id
        image_a = create_image(
            session=db_session, collection_id=collection_id, file_path_abs="/a.png"
        )
        image_c = create_image(
            session=db_session, collection_id=collection_id, file_path_abs="/c.png"
        )
        create_image(session=db_session, collection_id=other_collection_id, file_path_abs="/b.png")
        transport: SampleTransport = HttpSampleTransport(client=test_client)
        post_spy = mocker.spy(http_requests, "post")

        ids_by_path = transport.get_image_ids_by_paths(
            collection_id=collection_id, file_paths=["/a.png", "/b.png", "/c.png"]
        )

        assert ids_by_path == {"/a.png": image_a.sample_id, "/c.png": image_c.sample_id}
        assert post_spy.call_count == 2

    def test_get_video_ids_by_stems(self, test_client: TestClient, db_session: Session) -> None:
        collection_id = create_collection(
            session=db_session, sample_type=SampleType.VIDEO
        ).collection_id
        video = create_video(
            session=db_session, collection_id=collection_id, video=VideoStub(path="/v/clip.mp4")
        )
        transport: SampleTransport = HttpSampleTransport(client=test_client)

        ids_by_stem = transport.get_video_ids_by_stems(collection_id=collection_id)

        assert ids_by_stem == {"clip": video.sample_id}

    def test_get_video_ids_by_stems__duplicate_stem(
        self, test_client: TestClient, db_session: Session
    ) -> None:
        collection_id = create_collection(
            session=db_session, sample_type=SampleType.VIDEO
        ).collection_id
        create_video(
            session=db_session, collection_id=collection_id, video=VideoStub(path="/a/clip.mp4")
        )
        create_video(
            session=db_session, collection_id=collection_id, video=VideoStub(path="/b/clip.avi")
        )
        transport: SampleTransport = HttpSampleTransport(client=test_client)

        with pytest.raises(ValueError, match="Duplicate video stem 'clip'"):
            transport.get_video_ids_by_stems(collection_id=collection_id)

    def test_get_mcap_sequences(self, test_client: TestClient, db_session: Session) -> None:
        fixture = mcap_sequence_helpers.create_mcap_sequence(
            session=db_session, uri="/data/drive.mcap"
        )
        transport: SampleTransport = HttpSampleTransport(client=test_client)

        sequences = transport.get_mcap_sequences(dataset_id=fixture.sequence_collection.dataset_id)

        assert sequences == [
            McapSequenceRecordingView(
                sample_id=fixture.sample_id,
                recording_id=fixture.recording_id,
                uri="/data/drive.mcap",
            )
        ]

    def test_get_mcap_sequences__dataset_not_found(self, test_client: TestClient) -> None:
        transport: SampleTransport = HttpSampleTransport(client=test_client)

        with pytest.raises(NotFoundError, match=r"Dataset with ID .* not found"):
            transport.get_mcap_sequences(dataset_id=uuid4())

    def test_get_recording(self, test_client: TestClient, db_session: Session) -> None:
        fixture = mcap_sequence_helpers.create_mcap_sequence(
            session=db_session, uri="/data/drive.mcap"
        )
        transport: SampleTransport = HttpSampleTransport(client=test_client)

        recording = transport.get_recording(recording_id=fixture.recording_id)

        assert recording == RecordingView(
            recording_id=fixture.recording_id,
            dataset_id=fixture.sequence_collection.dataset_id,
            format=RecordingFormat.MCAP,
            uri="/data/drive.mcap",
            reference_frame_ids=[],
        )

    def test_get_recording__not_found(self, test_client: TestClient) -> None:
        transport: SampleTransport = HttpSampleTransport(client=test_client)

        assert transport.get_recording(recording_id=uuid4()) is None

    def test_get_sequence_samples(self, test_client: TestClient, db_session: Session) -> None:
        sequence_sample_id, sample_ids = sequence_helpers.create_sequence_and_samples(
            session=db_session, sample_count=2
        )
        sequence_resolver.add_samples(
            session=db_session,
            sequence_sample_id=sequence_sample_id,
            links=[
                SampleSequenceLinkCreate(sample_id=sample_ids[0], seq_number=1),
                SampleSequenceLinkCreate(sample_id=sample_ids[1], seq_number=0, timestamp_ns=100),
            ],
        )
        transport: SampleTransport = HttpSampleTransport(client=test_client)

        links = transport.get_sequence_samples(sequence_sample_id=sequence_sample_id)

        assert links == [
            SampleSequenceLinkView(sample_id=sample_ids[1], seq_number=0, timestamp_ns=100),
            SampleSequenceLinkView(sample_id=sample_ids[0], seq_number=1, timestamp_ns=None),
        ]

    def test_get_sequence_samples__sequence_not_found(self, test_client: TestClient) -> None:
        transport: SampleTransport = HttpSampleTransport(client=test_client)

        with pytest.raises(NotFoundError, match=r"Sequence with ID .* not found"):
            transport.get_sequence_samples(sequence_sample_id=uuid4())

    def test_update_fields__in_batches(
        self, test_client: TestClient, db_session: Session, mocker: MockerFixture
    ) -> None:
        mocker.patch.object(http_sample_transport, "MAX_SAMPLE_IDS_PER_REQUEST", 1)
        collection_id = create_collection(session=db_session).collection_id
        images = [
            create_image(
                session=db_session, collection_id=collection_id, file_path_abs=path, width=10
            )
            for path in ["/a.png", "/b.png"]
        ]
        created_at = datetime(2020, 1, 2, 12, tzinfo=timezone.utc)
        transport: SampleTransport = HttpSampleTransport(client=test_client)
        post_spy = mocker.spy(http_requests, "post")

        transport.update_fields(
            sample_type=SampleType.IMAGE,
            sample_fields=[
                (images[0].sample_id, {"width": 20}),
                (images[1].sample_id, {"created_at": created_at}),
            ],
        )

        db_session.expire_all()
        assert [image.width for image in images] == [20, 10]
        assert images[1].created_at.date() == date(2020, 1, 2)
        assert post_spy.call_count == 2

    def test_update_fields__numpy_scalar(
        self, test_client: TestClient, db_session: Session
    ) -> None:
        collection_id = create_collection(session=db_session).collection_id
        image = create_image(session=db_session, collection_id=collection_id, width=10)
        transport: SampleTransport = HttpSampleTransport(client=test_client)

        transport.update_fields(
            sample_type=SampleType.IMAGE,
            sample_fields=[(image.sample_id, {"width": np.int64(640)})],
        )

        db_session.expire_all()
        assert image.width == 640

    def test_update_fields__field_that_cannot_be_set(self, test_client: TestClient) -> None:
        transport: SampleTransport = HttpSampleTransport(client=test_client)

        with pytest.raises(ValueError, match="cannot set"):
            transport.update_fields(
                sample_type=SampleType.IMAGE, sample_fields=[(uuid4(), {"sample_id": uuid4()})]
            )
