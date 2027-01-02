from datetime import datetime, timezone
from uuid import UUID, uuid4

import pytest
from sqlmodel import Session, col, select

from lightly_studio.core.dataset_query.image_sample_field import ImageSampleField
from lightly_studio.models.collection import SampleType
from lightly_studio.models.group import GroupTable
from lightly_studio.models.sample import SampleTable
from lightly_studio.models.video import VideoFrameTable
from lightly_studio.services.sample_services import dataset_query_service
from lightly_studio.services.sample_services.dataset_query_service import SqlSampleQuery
from tests.helpers_resolvers import create_collection, create_image
from tests.resolvers.video.helpers import create_video_with_sample_id


def test_get_samples__unsupported_sample_type(db_session: Session) -> None:
    with pytest.raises(NotImplementedError, match="No SQL query for sample type"):
        dataset_query_service.get_samples(
            session=db_session,
            collection_id=uuid4(),
            sample_type=SampleType.SEQUENCE,
            query=SqlSampleQuery(),
        )


def test_get_samples__groups(db_session: Session) -> None:
    collection_id = create_collection(
        session=db_session, sample_type=SampleType.GROUP
    ).collection_id
    # The insertion order and the sample ID order are not the order of creation time.
    # Groups 4 and 2 have the same creation time, so the sample ID breaks the tie.
    for sample_id, day in ((4, 2), (1, 3), (3, 1), (2, 2)):
        created_at = datetime(2024, 1, day, tzinfo=timezone.utc)
        db_session.add(
            SampleTable(
                sample_id=UUID(int=sample_id), collection_id=collection_id, created_at=created_at
            )
        )
        db_session.add(GroupTable(sample_id=UUID(int=sample_id)))
    db_session.commit()

    groups = dataset_query_service.get_samples(
        session=db_session,
        collection_id=collection_id,
        sample_type=SampleType.GROUP,
        query=SqlSampleQuery(),
    )

    assert [group.sample_id for group in groups] == [
        UUID(int=3),
        UUID(int=2),
        UUID(int=4),
        UUID(int=1),
    ]


def test_get_samples__video_frames__sample_id_breaks_ties(db_session: Session) -> None:
    video_collection_id = create_collection(
        session=db_session, sample_type=SampleType.VIDEO
    ).collection_id
    video = create_video_with_sample_id(
        session=db_session,
        collection_id=video_collection_id,
        sample_id=UUID(int=10),
        created_at=datetime(2024, 1, 1, tzinfo=timezone.utc),
    )
    frame_collection_id = create_collection(
        session=db_session, sample_type=SampleType.VIDEO_FRAME
    ).collection_id
    # The frames have the same video and frame number. The insertion order is not the ID order.
    for sample_id in (2, 1):
        db_session.add(
            SampleTable(sample_id=UUID(int=sample_id), collection_id=frame_collection_id)
        )
        db_session.add(
            VideoFrameTable(
                sample_id=UUID(int=sample_id),
                parent_sample_id=video.sample_id,
                frame_number=0,
                frame_timestamp_pts=0,
                frame_timestamp_s=0.0,
            )
        )
        db_session.commit()

    frames = dataset_query_service.get_samples(
        session=db_session,
        collection_id=frame_collection_id,
        sample_type=SampleType.VIDEO_FRAME,
        query=SqlSampleQuery(),
    )

    assert [frame.sample_id for frame in frames] == [UUID(int=1), UUID(int=2)]


def test_get_images(db_session: Session) -> None:
    collection_id = create_collection(session=db_session).collection_id
    # The insertion order is the reverse of the default order, which is by creation time.
    for width, day in ((10, 4), (20, 3), (30, 2), (40, 1)):
        image = create_image(
            session=db_session,
            collection_id=collection_id,
            file_path_abs=f"{width}.png",
            width=width,
        )
        image.created_at = datetime(2024, 1, day, tzinfo=timezone.utc)
    db_session.commit()

    query = SqlSampleQuery(match_expression=ImageSampleField.width > 10, offset=1, limit=2)
    images = dataset_query_service.get_images(
        session=db_session, collection_id=collection_id, query=query
    )

    assert [image.file_path_abs for image in images] == ["30.png", "20.png"]


def test_get_videos(db_session: Session) -> None:
    collection_id = create_collection(
        session=db_session, sample_type=SampleType.VIDEO
    ).collection_id
    # The insertion order and the sample ID order are not the order of creation time.
    for sample_id, day in ((2, 2), (1, 3), (3, 1)):
        create_video_with_sample_id(
            session=db_session,
            collection_id=collection_id,
            sample_id=UUID(int=sample_id),
            created_at=datetime(2024, 1, day, tzinfo=timezone.utc),
        )

    videos = dataset_query_service.get_videos(
        session=db_session, collection_id=collection_id, query=SqlSampleQuery()
    )

    assert [video.sample_id for video in videos] == [UUID(int=3), UUID(int=2), UUID(int=1)]


def test_get_images__sample_ids(db_session: Session) -> None:
    collection_id = create_collection(session=db_session).collection_id
    create_image(session=db_session, collection_id=collection_id, file_path_abs="a.png")
    image_b = create_image(session=db_session, collection_id=collection_id, file_path_abs="b.png")
    other_id = create_collection(session=db_session).collection_id
    create_image(session=db_session, collection_id=other_id, file_path_abs="c.png")

    sample_ids = select(SampleTable.sample_id).where(
        col(SampleTable.sample_id) != image_b.sample_id
    )
    images = dataset_query_service.get_images(
        session=db_session, collection_id=collection_id, query=SqlSampleQuery(sample_ids=sample_ids)
    )

    assert [image.file_path_abs for image in images] == ["a.png"]
