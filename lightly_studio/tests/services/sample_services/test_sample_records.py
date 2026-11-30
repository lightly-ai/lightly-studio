from __future__ import annotations

from uuid import uuid4

import pytest
from sqlalchemy import event
from sqlmodel import Session

from lightly_studio.models.collection import SampleType
from lightly_studio.models.sample_query import (
    GroupSampleRecord,
    ImageSampleRecord,
    McapSampleRecord,
    MetadataRecord,
    SampleInclude,
    VideoFrameSampleRecord,
    VideoSampleRecord,
)
from lightly_studio.models.video import VideoFrameTable
from lightly_studio.resolvers import (
    group_resolver,
    metadata_resolver,
    sample_resolver,
    tag_resolver,
    video_frame_resolver,
)
from lightly_studio.services.sample_services import sample_records
from tests.helpers_resolvers import (
    create_collection,
    create_groups,
    create_image,
    create_mcap,
    create_tag,
)
from tests.resolvers.video.helpers import VideoStub, create_video, create_video_with_frames


def test_get_records(db_session: Session) -> None:
    collection_id = create_collection(session=db_session).collection_id
    image_a = create_image(session=db_session, collection_id=collection_id, file_path_abs="/a.png")
    image_b = create_image(session=db_session, collection_id=collection_id, file_path_abs="/b.png")

    records = sample_records.get_records(
        session=db_session,
        sample_type=SampleType.IMAGE,
        sample_ids=[image_b.sample_id, uuid4(), image_a.sample_id],
        include=[],
    )

    assert [record.sample_id for record in records] == [image_b.sample_id, image_a.sample_id]


def test_get_records__other_sample_type(db_session: Session) -> None:
    collection_id = create_collection(session=db_session).collection_id
    image = create_image(session=db_session, collection_id=collection_id)

    records = sample_records.get_records(
        session=db_session, sample_type=SampleType.VIDEO, sample_ids=[image.sample_id], include=[]
    )

    assert records == []


def test_get_records__sample_type_without_records(db_session: Session) -> None:
    with pytest.raises(ValueError, match="Samples of type caption have no records"):
        sample_records.get_records(
            session=db_session, sample_type=SampleType.CAPTION, sample_ids=[], include=[]
        )


def test_to_records__image(db_session: Session) -> None:
    collection_id = create_collection(session=db_session).collection_id
    image = create_image(
        session=db_session, collection_id=collection_id, file_path_abs="/a.png", width=3, height=4
    )

    records = sample_records.to_records(session=db_session, rows=[image], include=[])

    assert records == [
        ImageSampleRecord(
            sample_id=image.sample_id,
            collection_id=collection_id,
            created_at=image.created_at,
            updated_at=image.updated_at,
            file_name="a.png",
            file_path_abs="/a.png",
            width=3,
            height=4,
        )
    ]


def test_to_records__video(db_session: Session) -> None:
    collection_id = create_collection(
        session=db_session, sample_type=SampleType.VIDEO
    ).collection_id
    video = create_video(
        session=db_session,
        collection_id=collection_id,
        video=VideoStub(path="/v.mp4", width=3, height=4, duration_s=2.0, fps=5.0),
    )
    sample = sample_resolver.get_by_id(session=db_session, sample_id=video.sample_id)
    assert sample is not None

    records = sample_records.to_records(session=db_session, rows=[video], include=[])

    assert records == [
        VideoSampleRecord(
            sample_id=video.sample_id,
            collection_id=collection_id,
            created_at=sample.created_at,
            updated_at=sample.updated_at,
            file_name="v.mp4",
            file_path_abs="/v.mp4",
            width=3,
            height=4,
            duration_s=2.0,
            fps=5.0,
        )
    ]


def test_to_records__video_frame(db_session: Session) -> None:
    collection_id = create_collection(
        session=db_session, sample_type=SampleType.VIDEO
    ).collection_id
    video_with_frames = create_video_with_frames(
        session=db_session,
        collection_id=collection_id,
        video=VideoStub(path="/v.mp4", duration_s=1.0, fps=2.0),
    )
    frame = video_frame_resolver.get_by_id(
        session=db_session, sample_id=video_with_frames.frame_sample_ids[1]
    )

    records = sample_records.to_records(session=db_session, rows=[frame], include=[])

    assert len(records) == 1
    record = records[0]
    assert isinstance(record, VideoFrameSampleRecord)
    assert record.sample_id == frame.sample_id
    assert record.collection_id == video_with_frames.video_frames_collection_id
    assert (record.frame_number, record.frame_timestamp_s) == (1, 0.5)
    assert (record.frame_timestamp_pts, record.rotation_deg) == (1, 0)
    assert record.video.sample_id == video_with_frames.video_sample_id
    assert record.video.collection_id == collection_id
    assert record.video.file_path_abs == "/v.mp4"


def test_to_records__video_frame__loads_parent_videos_at_once(db_session: Session) -> None:
    collection_id = create_collection(
        session=db_session, sample_type=SampleType.VIDEO
    ).collection_id
    frame_ids = [
        create_video_with_frames(
            session=db_session,
            collection_id=collection_id,
            video=VideoStub(path=path, duration_s=1.0, fps=1.0),
        ).frame_sample_ids[0]
        for path in ["/a.mp4", "/b.mp4"]
    ]
    # Each count starts without cached rows, so that a lazy load of a parent video is counted.
    db_session.expunge_all()
    one_frame = [video_frame_resolver.get_by_id(session=db_session, sample_id=frame_ids[0])]
    one_frame_statements = _count_statements(session=db_session, rows=one_frame)
    db_session.expunge_all()
    two_frames = [
        video_frame_resolver.get_by_id(session=db_session, sample_id=i) for i in frame_ids
    ]
    two_frames_statements = _count_statements(session=db_session, rows=two_frames)

    assert one_frame_statements == two_frames_statements


def test_to_records__group(db_session: Session) -> None:
    collection_id, group_ids = create_groups(session=db_session)
    group = group_resolver.get_by_id(session=db_session, sample_id=group_ids[0])
    assert group is not None

    records = sample_records.to_records(session=db_session, rows=[group], include=[])

    assert [type(record) for record in records] == [GroupSampleRecord]
    assert records[0].sample_id == group.sample_id
    assert records[0].collection_id == collection_id


def test_to_records__mcap(db_session: Session) -> None:
    collection_id = create_collection(session=db_session, sample_type=SampleType.MCAP).collection_id
    mcap = create_mcap(
        session=db_session,
        collection_id=collection_id,
        channel_id=1,
        log_time_ns=2,
        capture_timestamp_ns=3,
        keyframe_log_time_ns=None,
    )

    records = sample_records.to_records(session=db_session, rows=[mcap], include=[])

    assert records == [
        McapSampleRecord(
            sample_id=mcap.sample_id,
            collection_id=collection_id,
            created_at=mcap.created_at,
            updated_at=mcap.updated_at,
            channel_id=1,
            log_time_ns=2,
            capture_timestamp_ns=3,
            keyframe_log_time_ns=None,
        )
    ]


def test_to_records__include(db_session: Session) -> None:
    collection_id = create_collection(
        session=db_session, sample_type=SampleType.VIDEO
    ).collection_id
    tagged = create_video(
        session=db_session, collection_id=collection_id, video=VideoStub(path="/a.mp4")
    )
    untagged = create_video(
        session=db_session, collection_id=collection_id, video=VideoStub(path="/b.mp4")
    )
    tag = create_tag(session=db_session, collection_id=collection_id, tag_name="good")
    tag_resolver.add_sample_ids_to_tag_id(
        session=db_session, tag_id=tag.tag_id, sample_ids=[tagged.sample_id]
    )
    metadata_resolver.bulk_update_metadata(
        session=db_session, sample_metadata=[(tagged.sample_id, {"score": 0.5})]
    )
    include = [SampleInclude.TAGS, SampleInclude.METADATA]

    records = sample_records.to_records(
        session=db_session, rows=[tagged, untagged], include=include
    )

    assert [record.tags for record in records] == [["good"], []]
    assert records[0].metadata == MetadataRecord(
        data={"score": 0.5}, metadata_schema={"score": "float"}
    )
    assert records[1].metadata == MetadataRecord()
    assert [(record.captions, record.annotations) for record in records] == [(None, None)] * 2


def test_to_records__no_rows(db_session: Session) -> None:
    records = sample_records.to_records(session=db_session, rows=[], include=[SampleInclude.TAGS])

    assert records == []


def _count_statements(session: Session, rows: list[VideoFrameTable]) -> int:
    statements: list[str] = []
    engine = session.get_bind()

    def _record(*args: object) -> None:
        statements.append(str(args[2]))

    event.listen(engine, "before_cursor_execute", _record)
    try:
        sample_records.to_records(session=session, rows=rows, include=[])
    finally:
        event.remove(engine, "before_cursor_execute", _record)
    return len(statements)
