from __future__ import annotations

import uuid
from typing import cast

import pytest
from pytest_mock import MockerFixture

from lightly_studio.core.dataset_query.image_sample_field import ImageSampleField
from lightly_studio.core.dataset_query.order_by import OrderByField
from lightly_studio.database import db_manager
from lightly_studio.models.collection import SampleType
from lightly_studio.models.mcap_group_sequence import McapSequenceRecordingView
from lightly_studio.models.recording import RecordingFormat, RecordingView
from lightly_studio.models.sample import SampleCreate
from lightly_studio.models.sample_query import ImageSampleRecord, SampleInclude, SampleQueryRequest
from lightly_studio.models.sequence import SampleSequenceLinkCreate, SampleSequenceLinkView
from lightly_studio.resolvers import (
    collection_resolver,
    group_resolver,
    sample_resolver,
    sequence_resolver,
    tag_resolver,
)
from lightly_studio.services.sample_services.dataset_query_service import SqlSampleQuery
from lightly_studio.transport.local import local_sample_transport
from lightly_studio.transport.local.local_sample_transport import LocalSampleTransport
from lightly_studio.transport.sample_transport import SampleTransport
from tests.helpers_resolvers import create_collection, create_image, create_tag
from tests.resolvers.mcap_group_sequence_resolver import helpers as mcap_sequence_helpers
from tests.resolvers.sequence_resolver import helpers as sequence_helpers
from tests.resolvers.video.helpers import VideoStub, create_video


@pytest.mark.usefixtures("patch_collection")
class TestLocalSampleTransport:
    def test_get_records(self) -> None:
        session = db_manager.persistent_session()
        collection_id = create_collection(session=session).collection_id
        image = create_image(session=session, collection_id=collection_id, file_path_abs="/a.png")
        tag = create_tag(session=session, collection_id=collection_id, tag_name="good")
        tag_resolver.add_sample_ids_to_tag_id(
            session=session, tag_id=tag.tag_id, sample_ids=[image.sample_id]
        )
        transport: SampleTransport = LocalSampleTransport()

        records = transport.get_records(
            sample_type=SampleType.IMAGE,
            sample_ids=[uuid.uuid4(), image.sample_id],
            include=[SampleInclude.TAGS],
        )

        assert len(records) == 1
        assert isinstance(records[0], ImageSampleRecord)
        assert records[0].file_path_abs == "/a.png"
        assert records[0].tags == ["good"]

    def test_get_group_component(self) -> None:
        session = db_manager.persistent_session()
        group_collection = create_collection(session=session, sample_type=SampleType.GROUP)
        components = collection_resolver.create_group_components(
            session=session,
            parent_collection_id=group_collection.collection_id,
            components=[("img", SampleType.IMAGE), ("extra", SampleType.IMAGE)],
        )
        image = create_image(
            session=session, collection_id=components["img"].collection_id, file_path_abs="/a.png"
        )
        group_id = group_resolver.create_many(
            session=session,
            collection_id=group_collection.collection_id,
            groups=[{image.sample_id}],
        )[0]
        transport: SampleTransport = LocalSampleTransport()

        record = transport.get_group_component(group_sample_id=group_id, key="img")
        unset_record = transport.get_group_component(group_sample_id=group_id, key="extra")

        assert isinstance(record, ImageSampleRecord)
        assert record.sample_id == image.sample_id
        assert record.file_path_abs == "/a.png"
        assert unset_record is None
        with pytest.raises(KeyError, match="'unknown'"):
            transport.get_group_component(group_sample_id=group_id, key="unknown")

    def test_get_group_component__no_sample_of_component_type(self) -> None:
        session = db_manager.persistent_session()
        group_collection = create_collection(session=session, sample_type=SampleType.GROUP)
        components = collection_resolver.create_group_components(
            session=session,
            parent_collection_id=group_collection.collection_id,
            components=[("vid", SampleType.VIDEO)],
        )
        # A sample without a video row, so that the video component has no record.
        sample = sample_resolver.create(
            session=session, sample=SampleCreate(collection_id=components["vid"].collection_id)
        )
        group_id = group_resolver.create_many(
            session=session,
            collection_id=group_collection.collection_id,
            groups=[{sample.sample_id}],
        )[0]
        transport: SampleTransport = LocalSampleTransport()

        with pytest.raises(ValueError, match="of type 'video' does not exist"):
            transport.get_group_component(group_sample_id=group_id, key="vid")

    def test_query(self) -> None:
        session = db_manager.persistent_session()
        collection_id = create_collection(session=session).collection_id
        for path in ["/a.png", "/b.png"]:
            create_image(session=session, collection_id=collection_id, file_path_abs=path)
        transport: SampleTransport = LocalSampleTransport()

        page = transport.query(collection_id=collection_id, request=SampleQueryRequest(limit=1))
        next_page = transport.query(
            collection_id=collection_id,
            request=SampleQueryRequest(limit=1, cursor=page.next_cursor),
        )

        [record] = page.samples
        [next_record] = next_page.samples
        assert isinstance(record, ImageSampleRecord)
        assert isinstance(next_record, ImageSampleRecord)
        assert (record.file_name, next_record.file_name) == ("a.png", "b.png")
        assert next_page.next_cursor is None

    def test_iter_sql_records(self, mocker: MockerFixture) -> None:
        mocker.patch.object(local_sample_transport, "DEFAULT_PAGE_SIZE", 2)
        session = db_manager.persistent_session()
        collection_id = create_collection(session=session).collection_id
        images = [
            create_image(
                session=session, collection_id=collection_id, file_path_abs=path, width=width
            )
            for path, width in [("/a.png", 30), ("/b.png", 10), ("/c.png", 20), ("/d.png", 40)]
        ]
        tag = create_tag(session=session, collection_id=collection_id, tag_name="good")
        tag_resolver.add_sample_ids_to_tag_id(
            session=session, tag_id=tag.tag_id, sample_ids=[images[0].sample_id]
        )
        transport: SampleTransport = LocalSampleTransport()

        pages = transport.iter_sql_records(
            collection_id=collection_id,
            sample_type=SampleType.IMAGE,
            query=SqlSampleQuery(
                match_expression=ImageSampleField.width < 35,
                order_by=[OrderByField(ImageSampleField.width)],
            ),
            include=[SampleInclude.TAGS],
        )

        records = [[cast(ImageSampleRecord, record) for record in page] for page in pages]
        assert [[record.file_name for record in page] for page in records] == [
            ["b.png", "c.png"],
            ["a.png"],
        ]
        assert [[record.tags for record in page] for page in records] == [[[], []], [["good"]]]

    def test_get_sql_sample_ids(self) -> None:
        session = db_manager.persistent_session()
        collection_id = create_collection(
            session=session, sample_type=SampleType.VIDEO
        ).collection_id
        video = create_video(
            session=session, collection_id=collection_id, video=VideoStub(path="/v/clip.mp4")
        )
        transport: SampleTransport = LocalSampleTransport()

        sample_ids = transport.get_sql_sample_ids(
            collection_id=collection_id, sample_type=SampleType.VIDEO, query=SqlSampleQuery()
        )

        assert sample_ids == [video.sample_id]

    def test_get_image_ids_by_paths(self) -> None:
        session = db_manager.persistent_session()
        collection_id = create_collection(session=session).collection_id
        other_collection_id = create_collection(session=session).collection_id
        image = create_image(session=session, collection_id=collection_id, file_path_abs="/a.png")
        create_image(session=session, collection_id=other_collection_id, file_path_abs="/b.png")
        transport: SampleTransport = LocalSampleTransport()

        ids_by_path = transport.get_image_ids_by_paths(
            collection_id=collection_id, file_paths=["/a.png", "/b.png", "/c.png"]
        )

        assert ids_by_path == {"/a.png": image.sample_id}

    def test_get_video_ids_by_stems(self) -> None:
        session = db_manager.persistent_session()
        collection_id = create_collection(
            session=session, sample_type=SampleType.VIDEO
        ).collection_id
        video = create_video(
            session=session, collection_id=collection_id, video=VideoStub(path="/v/clip.mp4")
        )
        transport: SampleTransport = LocalSampleTransport()

        ids_by_stem = transport.get_video_ids_by_stems(collection_id=collection_id)

        assert ids_by_stem == {"clip": video.sample_id}

    def test_get_mcap_sequences(self) -> None:
        session = db_manager.persistent_session()
        fixture = mcap_sequence_helpers.create_mcap_sequence(
            session=session, uri="/data/drive.mcap"
        )
        # This sequence is in another dataset.
        mcap_sequence_helpers.create_mcap_sequence(session=session, uri="/data/other.mcap")
        transport: SampleTransport = LocalSampleTransport()

        sequences = transport.get_mcap_sequences(dataset_id=fixture.sequence_collection.dataset_id)

        assert sequences == [
            McapSequenceRecordingView(
                sample_id=fixture.sample_id,
                recording_id=fixture.recording_id,
                uri="/data/drive.mcap",
            )
        ]

    def test_get_recording(self) -> None:
        session = db_manager.persistent_session()
        fixture = mcap_sequence_helpers.create_mcap_sequence(
            session=session, uri="/data/drive.mcap"
        )
        transport: SampleTransport = LocalSampleTransport()

        recording = transport.get_recording(recording_id=fixture.recording_id)

        assert recording == RecordingView(
            recording_id=fixture.recording_id,
            dataset_id=fixture.sequence_collection.dataset_id,
            format=RecordingFormat.MCAP,
            uri="/data/drive.mcap",
            reference_frame_ids=[],
        )

    def test_get_recording__not_found(self) -> None:
        transport: SampleTransport = LocalSampleTransport()

        assert transport.get_recording(recording_id=uuid.uuid4()) is None

    def test_get_sequence_samples(self) -> None:
        session = db_manager.persistent_session()
        sequence_sample_id, sample_ids = sequence_helpers.create_sequence_and_samples(
            session=session, sample_count=2
        )
        sequence_resolver.add_samples(
            session=session,
            sequence_sample_id=sequence_sample_id,
            links=[
                SampleSequenceLinkCreate(sample_id=sample_ids[0], seq_number=1),
                SampleSequenceLinkCreate(sample_id=sample_ids[1], seq_number=0, timestamp_ns=100),
            ],
        )
        transport: SampleTransport = LocalSampleTransport()

        links = transport.get_sequence_samples(sequence_sample_id=sequence_sample_id)

        assert links == [
            SampleSequenceLinkView(sample_id=sample_ids[1], seq_number=0, timestamp_ns=100),
            SampleSequenceLinkView(sample_id=sample_ids[0], seq_number=1, timestamp_ns=None),
        ]

    def test_update_fields(self) -> None:
        session = db_manager.persistent_session()
        collection_id = create_collection(session=session).collection_id
        image = create_image(session=session, collection_id=collection_id, width=10)
        transport: SampleTransport = LocalSampleTransport()

        transport.update_fields(
            sample_type=SampleType.IMAGE, sample_fields=[(image.sample_id, {"width": 20})]
        )

        session.expire_all()
        assert image.width == 20
