from __future__ import annotations

import uuid
from pathlib import Path

import pytest
from sqlmodel import Session

from lightly_studio.core.dataset_query.order_by import OrderByField
from lightly_studio.core.dataset_query.video_frame_sample_field import VideoFrameSampleField
from lightly_studio.core.video.video_dataset import VideoDataset
from lightly_studio.core.video.video_frame_dataset import VideoFrameDataset
from lightly_studio.core.video.video_frame_sample import VideoFrameSample
from tests.resolvers.video.helpers import (
    VideoStub,
    create_video_file,
    create_video_with_frames,
)


class TestVideoFrameDataset:
    @pytest.mark.usefixtures("both_transports")
    def test_frames_iterates_video_frame_samples(self, db_session: Session) -> None:
        dataset = VideoDataset.create(name="test_dataset")
        result = create_video_with_frames(
            session=db_session,
            collection_id=dataset.collection_id,
            video=VideoStub(path="/data/a.mp4", duration_s=1.0, fps=3.0),
        )

        frames = dataset.frames()

        assert isinstance(frames, VideoFrameDataset)
        frame_list = list(frames)
        assert len(frame_list) == len(result.frame_sample_ids) == 3
        assert all(isinstance(frame, VideoFrameSample) for frame in frame_list)

    @pytest.mark.usefixtures("both_transports")
    def test_get_sample(self, db_session: Session) -> None:
        dataset = VideoDataset.create(name="test_dataset")
        result = create_video_with_frames(
            session=db_session,
            collection_id=dataset.collection_id,
            video=VideoStub(path="/data/a.mp4", duration_s=1.0, fps=3.0),
        )

        sample_id = result.frame_sample_ids[0]
        frame = dataset.frames().get_sample(sample_id)

        assert isinstance(frame, VideoFrameSample)
        assert frame.sample_id == sample_id

    @pytest.mark.usefixtures("both_transports")
    def test_get_sample__unknown_id(self) -> None:
        dataset = VideoDataset.create(name="test_dataset")

        with pytest.raises(IndexError, match="No sample found"):
            dataset.frames().get_sample(uuid.uuid4())

    @pytest.mark.usefixtures("both_transports")
    def test_frames__query(self, db_session: Session) -> None:
        dataset = VideoDataset.create(name="test_dataset")
        # Each video has 3 frames.
        for path in ["/data/b.mp4", "/data/a.mp4"]:
            create_video_with_frames(
                session=db_session,
                collection_id=dataset.collection_id,
                video=VideoStub(path=path, duration_s=1.0, fps=3.0),
            )
        frames = dataset.frames()

        frames.match(VideoFrameSampleField.frame_number >= 1).add_tag("late")
        sorted_frames = frames.match(VideoFrameSampleField.tags.contains("late")).order_by(
            OrderByField(VideoFrameSampleField.frame_timestamp_s).desc()
        )[1:4]

        assert [frame.frame_number for frame in sorted_frames] == [2, 1, 1]
        in_video_a = frames.match(
            VideoFrameSampleField.parent_video.file_path_abs == "/data/a.mp4"
        ).to_list()
        assert [frame.tags for frame in in_video_a] == [set(), {"late"}, {"late"}]
        assert {frame.parent_video.file_name for frame in in_video_a} == {"a.mp4"}

    @pytest.mark.usefixtures("both_transports")
    def test_frames__sampling(self, db_session: Session) -> None:
        dataset = VideoDataset.create(name="test_dataset")
        # The video has 3 frames.
        create_video_with_frames(
            session=db_session,
            collection_id=dataset.collection_id,
            video=VideoStub(path="/data/a.mp4", duration_s=1.0, fps=3.0),
        )
        frames = dataset.frames()
        for frame, weight in zip(frames, [1.0, 1.0, 0.0]):
            frame.metadata["weight"] = weight

        frames.match(VideoFrameSampleField.frame_number >= 1).sampling().metadata_weighting(
            n_samples_to_select=1, sampling_result_tag_name="selected", metadata_key="weight"
        )

        assert [frame.frame_number for frame in frames if "selected" in frame.tags] == [1]

    @pytest.mark.usefixtures("both_transports")
    def test_frames_empty_without_videos(self) -> None:
        dataset = VideoDataset.create(name="empty_dataset")
        assert list(dataset.frames()) == []

    @pytest.mark.usefixtures("both_transports")
    def test_frames_end_to_end_from_real_videos(self, tmp_path: Path) -> None:
        create_video_file(
            output_path=tmp_path / "vid.mp4",
            width=320,
            height=240,
            num_frames=5,
            fps=5,
        )

        dataset = VideoDataset.create(name="real_dataset")
        dataset.add_videos_from_path(path=tmp_path, embed=False, embed_frames=False)

        frame_list = list(dataset.frames())
        assert len(frame_list) > 0
        frame_numbers = [frame.frame_number for frame in frame_list]
        assert frame_numbers == sorted(frame_numbers)
        assert all(frame.parent_video.file_name == "vid.mp4" for frame in frame_list)
