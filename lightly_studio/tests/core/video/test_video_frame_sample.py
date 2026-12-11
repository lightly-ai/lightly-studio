from __future__ import annotations

from typing import Any

import pytest
from sqlmodel import Session

from lightly_studio.core.video.video_dataset import VideoDataset
from lightly_studio.core.video.video_frame_sample import VideoFrameSample
from lightly_studio.core.video.video_sample import VideoSample
from lightly_studio.database import db_manager
from lightly_studio.models.collection import SampleType
from lightly_studio.resolvers import video_frame_resolver, video_resolver
from tests.helpers_resolvers import create_collection, to_sample
from tests.resolvers.video.helpers import VideoStub, create_video_with_frames


class TestVideoFrameSample:
    def test_field_reads(
        self,
        patch_collection: None,  # noqa: ARG002
    ) -> None:
        dataset = VideoDataset.create(name="test_dataset")
        result = create_video_with_frames(
            session=db_manager.persistent_session(),
            collection_id=dataset.collection_id,
            video=VideoStub(path="/data/a.mp4", width=640, height=480, duration_s=1.0, fps=3.0),
        )

        frame = dataset.frames().get_sample(result.frame_sample_ids[1])

        assert frame.frame_number == 1
        assert frame.frame_timestamp_s == pytest.approx(1 / 3.0)
        assert frame.frame_timestamp_pts == 1
        assert frame.rotation_deg == 0

    def test_parent_video(
        self,
        patch_collection: None,  # noqa: ARG002
    ) -> None:
        dataset = VideoDataset.create(name="test_dataset")
        result = create_video_with_frames(
            session=db_manager.persistent_session(),
            collection_id=dataset.collection_id,
            video=VideoStub(path="/data/a.mp4", width=640, height=480, duration_s=1.0, fps=3.0),
        )

        frame = dataset.frames().get_sample(result.frame_sample_ids[1])

        parent = frame.parent_video
        assert isinstance(parent, VideoSample)
        assert parent.file_path_abs == "/data/a.mp4"
        assert parent.width == 640
        assert parent.height == 480

    def test_parent_video__set_field_changes_only_its_own_copy(
        self,
        patch_collection: None,  # noqa: ARG002
    ) -> None:
        dataset = VideoDataset.create(name="test_dataset")
        result = create_video_with_frames(
            session=db_manager.persistent_session(),
            collection_id=dataset.collection_id,
            video=VideoStub(path="/data/a.mp4", width=640, height=480, duration_s=1.0, fps=3.0),
        )
        frame = dataset.frames().get_sample(result.frame_sample_ids[1])
        parent = frame.parent_video
        other_parent = frame.parent_video

        parent.width = 800

        assert parent.width == 800
        assert other_parent.width == 640
        db_manager.persistent_session().expire_all()
        video_in_db = video_resolver.get_by_id(
            session=db_manager.persistent_session(), sample_id=parent.sample_id
        )
        assert video_in_db is not None
        assert video_in_db.width == 800

    def test_parent_video__frames_of_one_page_do_not_share_the_parent(
        self,
        patch_collection: None,  # noqa: ARG002
    ) -> None:
        dataset = VideoDataset.create(name="test_dataset")
        create_video_with_frames(
            session=db_manager.persistent_session(),
            collection_id=dataset.collection_id,
            video=VideoStub(path="/data/a.mp4", width=640, height=480, duration_s=1.0, fps=2.0),
        )
        first_frame, second_frame = list(dataset.frames())
        parent = first_frame.parent_video

        parent.width = 800

        assert parent.width == 800
        assert second_frame.parent_video.width == 640
        db_manager.persistent_session().expire_all()
        video_in_db = video_resolver.get_by_id(
            session=db_manager.persistent_session(), sample_id=parent.sample_id
        )
        assert video_in_db is not None
        assert video_in_db.width == 800

    @pytest.mark.usefixtures("both_transports")
    @pytest.mark.parametrize(
        ("field", "value"),
        [
            ("frame_number", 7),
            ("frame_timestamp_s", 2.5),
            ("frame_timestamp_pts", 9),
            ("rotation_deg", 90),
        ],
    )
    def test_set_field(self, db_session: Session, field: str, value: Any) -> None:
        collection = create_collection(session=db_session, sample_type=SampleType.VIDEO)
        result = create_video_with_frames(
            session=db_session,
            collection_id=collection.collection_id,
            video=VideoStub(path="/data/a.mp4", duration_s=1.0, fps=3.0),
        )
        frame_row = video_frame_resolver.get_by_id(
            session=db_session, sample_id=result.frame_sample_ids[1]
        )
        assert frame_row is not None
        frame = to_sample(session=db_session, row=frame_row, sample_class=VideoFrameSample)

        setattr(frame, field, value)

        assert getattr(frame, field) == value
        db_session.expire_all()
        frame_in_db = video_frame_resolver.get_by_id(session=db_session, sample_id=frame.sample_id)
        assert getattr(frame_in_db, field) == value
