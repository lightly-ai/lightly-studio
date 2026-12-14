from __future__ import annotations

from datetime import date

import pytest
from sqlmodel import Session

from lightly_studio.models.collection import SampleType
from lightly_studio.resolvers import (
    image_resolver,
    mcap_resolver,
    sample_resolver,
    video_frame_resolver,
    video_resolver,
)
from tests.helpers_resolvers import create_collection, create_image, create_mcap
from tests.resolvers.video.helpers import VideoStub, create_video, create_video_with_frames


def test_update_fields(db_session: Session) -> None:
    collection_id = create_collection(session=db_session).collection_id
    image_a = create_image(
        session=db_session, collection_id=collection_id, file_path_abs="/a.png", width=10, height=20
    )
    image_b = create_image(
        session=db_session, collection_id=collection_id, file_path_abs="/b.png", width=30, height=40
    )
    image_c = create_image(
        session=db_session, collection_id=collection_id, file_path_abs="/c.png", width=50, height=60
    )

    sample_resolver.update_fields(
        session=db_session,
        sample_type=SampleType.IMAGE,
        sample_fields=[
            (image_a.sample_id, {"width": 11, "height": 21}),
            (image_b.sample_id, {"height": 41}),
        ],
    )

    db_session.expire_all()
    sizes = [
        (image.width, image.height)
        for image in image_resolver.get_many_by_id(
            session=db_session,
            sample_ids=[image_a.sample_id, image_b.sample_id, image_c.sample_id],
        )
    ]
    assert sorted(sizes) == [(11, 21), (30, 41), (50, 60)]


def test_update_fields__video(db_session: Session) -> None:
    collection_id = create_collection(
        session=db_session, sample_type=SampleType.VIDEO
    ).collection_id
    video = create_video(session=db_session, collection_id=collection_id, video=VideoStub(fps=30.0))

    sample_resolver.update_fields(
        session=db_session,
        sample_type=SampleType.VIDEO,
        sample_fields=[(video.sample_id, {"fps": 25.0})],
    )

    db_session.expire_all()
    video_in_db = video_resolver.get_by_id(session=db_session, sample_id=video.sample_id)
    assert video_in_db is not None
    assert video_in_db.fps == 25.0


def test_update_fields__video_frame(db_session: Session) -> None:
    collection_id = create_collection(
        session=db_session, sample_type=SampleType.VIDEO
    ).collection_id
    frame_id = create_video_with_frames(
        session=db_session, collection_id=collection_id, video=VideoStub(duration_s=1.0, fps=1.0)
    ).frame_sample_ids[0]

    sample_resolver.update_fields(
        session=db_session,
        sample_type=SampleType.VIDEO_FRAME,
        sample_fields=[(frame_id, {"rotation_deg": 90})],
    )

    db_session.expire_all()
    frame = video_frame_resolver.get_by_id(session=db_session, sample_id=frame_id)
    assert frame is not None
    assert frame.rotation_deg == 90


def test_update_fields__mcap(db_session: Session) -> None:
    collection_id = create_collection(session=db_session, sample_type=SampleType.MCAP).collection_id
    mcap = create_mcap(session=db_session, collection_id=collection_id, channel_id=1)

    sample_resolver.update_fields(
        session=db_session,
        sample_type=SampleType.MCAP,
        sample_fields=[(mcap.sample_id, {"channel_id": 2})],
    )

    db_session.expire_all()
    mcap_in_db = mcap_resolver.get_by_id(session=db_session, sample_id=mcap.sample_id)
    assert mcap_in_db is not None
    assert mcap_in_db.channel_id == 2


def test_update_fields__value_from_json(db_session: Session) -> None:
    collection_id = create_collection(session=db_session).collection_id
    image = create_image(session=db_session, collection_id=collection_id)

    sample_resolver.update_fields(
        session=db_session,
        sample_type=SampleType.IMAGE,
        sample_fields=[(image.sample_id, {"created_at": "2020-01-02T12:00:00Z"})],
    )

    db_session.expire_all()
    image_in_db = image_resolver.get_by_id(session=db_session, sample_id=image.sample_id)
    assert image_in_db is not None
    # The database can keep the time in the local time zone. Noon keeps the date.
    assert image_in_db.created_at.date() == date(2020, 1, 2)


@pytest.mark.parametrize(
    ("fields", "match"),
    [
        ({"sample_id": "x"}, r"cannot set \['sample_id'\]"),
        ({"width": "wide"}, r"error for width\s+Input should be a valid integer"),
    ],
)
def test_update_fields__invalid_fields(
    db_session: Session, fields: dict[str, str], match: str
) -> None:
    collection_id = create_collection(session=db_session).collection_id
    image = create_image(session=db_session, collection_id=collection_id, width=10)

    with pytest.raises(ValueError, match=match):
        sample_resolver.update_fields(
            session=db_session,
            sample_type=SampleType.IMAGE,
            sample_fields=[(image.sample_id, {"width": 20}), (image.sample_id, fields)],
        )

    db_session.expire_all()
    image_in_db = image_resolver.get_by_id(session=db_session, sample_id=image.sample_id)
    assert image_in_db is not None
    assert image_in_db.width == 10


def test_update_fields__sample_type_without_fields(db_session: Session) -> None:
    with pytest.raises(ValueError, match="Samples of type 'group' have no fields to set"):
        sample_resolver.update_fields(
            session=db_session, sample_type=SampleType.GROUP, sample_fields=[]
        )
