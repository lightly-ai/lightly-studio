from __future__ import annotations

from typing import Any

import pytest

from lightly_studio.core.video.video_dataset import VideoDataset
from lightly_studio.core.video.video_sample import VideoSample
from lightly_studio.resolvers import video_frame_resolver
from tests.resolvers.video.helpers import VideoStub, create_video_with_frames


class TestVideoFrameSample:
    def test_field_reads(
        self,
        patch_collection: None,  # noqa: ARG002
    ) -> None:
        dataset = VideoDataset.create(name="test_dataset")
        result = create_video_with_frames(
            session=dataset.session,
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
            session=dataset.session,
            collection_id=dataset.collection_id,
            video=VideoStub(path="/data/a.mp4", width=640, height=480, duration_s=1.0, fps=3.0),
        )

        frame = dataset.frames().get_sample(result.frame_sample_ids[1])

        parent = frame.parent_video
        assert isinstance(parent, VideoSample)
        assert parent.file_path_abs == "/data/a.mp4"
        assert parent.width == 640
        assert parent.height == 480

    @pytest.mark.parametrize(
        ("field", "value"),
        [
            ("frame_number", 7),
            ("frame_timestamp_s", 2.5),
            ("frame_timestamp_pts", 9),
            ("rotation_deg", 90),
        ],
    )
    def test_set_field(
        self,
        patch_collection: None,  # noqa: ARG002
        field: str,
        value: Any,
    ) -> None:
        dataset = VideoDataset.create(name="test_dataset")
        result = create_video_with_frames(
            session=dataset.session,
            collection_id=dataset.collection_id,
            video=VideoStub(path="/data/a.mp4", duration_s=1.0, fps=3.0),
        )
        frame = dataset.frames().get_sample(result.frame_sample_ids[1])

        setattr(frame, field, value)

        assert getattr(frame, field) == value
        dataset.session.expire_all()
        frame_in_db = video_frame_resolver.get_by_id(
            session=dataset.session, sample_id=frame.sample_id
        )
        assert getattr(frame_in_db, field) == value
