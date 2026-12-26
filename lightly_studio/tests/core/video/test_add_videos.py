from __future__ import annotations

import os
from argparse import ArgumentParser
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import fsspec
import pytest
from av.error import InvalidDataError
from labelformat.model.binary_mask_segmentation import BinaryMaskSegmentation
from labelformat.model.bounding_box import BoundingBox, BoundingBoxFormat
from labelformat.model.category import Category
from labelformat.model.instance_segmentation_track import (
    SingleInstanceSegmentationTrack,
    VideoInstanceSegmentationTrack,
)
from labelformat.model.multipolygon import MultiPolygon
from labelformat.model.object_detection_track import (
    ObjectDetectionTrackInput,
    SingleObjectDetectionTrack,
    VideoObjectDetectionTrack,
)
from labelformat.model.video import Video
from pytest_mock import MockerFixture
from sqlmodel import Session, select

from lightly_studio.core import labelformat_helpers
from lightly_studio.core.video import add_videos
from lightly_studio.core.video.add_videos import FrameExtractionContext
from lightly_studio.core.video.video_reader import VideoReader
from lightly_studio.models.annotation.object_track import ObjectTrackTable
from lightly_studio.models.collection import CollectionTable, SampleType
from lightly_studio.models.video import VideoCreate, VideoFrameCreate
from lightly_studio.resolvers import (
    annotation_resolver,
    collection_resolver,
    dataset_resolver,
    sample_embedding_resolver,
    video_frame_resolver,
    video_resolver,
)
from lightly_studio.transport import active_transport
from lightly_studio.transport.annotation_transport import AnnotationTransport
from tests.helpers_resolvers import create_collection, create_embedding_model
from tests.resolvers.video.helpers import VideoStub, create_video_file, create_videos

# Boxes per object and frame of the videos of `_create_two_annotated_videos`.
VIDEO_1_BOXES: list[list[list[float] | None]] = [
    [[1.0, 2.0, 3.0, 4.0], None],
    [None, [5.0, 6.0, 7.0, 8.0]],
]
VIDEO_2_BOXES: list[list[list[float] | None]] = [
    [[1.0, 2.0, 3.0, 4.0], [1.0, 2.0, 3.0, 4.0]],
    [[5.0, 6.0, 7.0, 8.0], None],
]


def test_collect_video_file_paths__allowed_extensions(tmp_path: Path) -> None:
    for name in ["a.mp4", "b.MOV", "c.avi"]:
        (tmp_path / name).touch()

    paths = add_videos.collect_video_file_paths(
        path=str(tmp_path), allowed_extensions=[".MOV", ".avi"], limit=None
    )

    assert sorted(Path(path).name for path in paths) == ["b.MOV", "c.avi"]


def test_load_into_collection_from_paths(persistent_session: Session, tmp_path: Path) -> None:
    collection = create_collection(persistent_session, sample_type=SampleType.VIDEO)
    # Create two temporary video files.
    first_video_path = create_video_file(
        output_path=tmp_path / "test_video_1.mp4",
        width=640,
        height=480,
        num_frames=30,
        fps=2,
    )
    second_video_path = create_video_file(
        output_path=tmp_path / "test_video_0.mp4",
        width=640,
        height=480,
        num_frames=30,
        fps=2,
    )
    video_path_to_id, frame_sample_ids = add_videos.load_into_collection_from_paths(
        session=persistent_session,
        collection_id=collection.collection_id,
        video_paths=[str(first_video_path), str(second_video_path)],
    )
    assert len(video_path_to_id) == 2
    assert len(frame_sample_ids) == 60

    # Check that video samples are created.
    videos = video_resolver.get_all_by_collection_id(
        session=persistent_session, collection_id=collection.collection_id
    ).samples
    assert len(videos) == 2

    video = videos[0]
    assert video.file_name == "test_video_0.mp4"
    assert video.file_path_abs == str(second_video_path)
    assert video.frame is not None
    assert video.frame.frame_number == 0
    assert video_path_to_id[str(second_video_path)] == video.sample_id
    video = videos[1]
    assert video.file_name == "test_video_1.mp4"
    assert video.file_path_abs == str(first_video_path)
    assert video_path_to_id[str(first_video_path)] == video.sample_id

    # Check the correct collection hierarchy was created. There should be one extra collection
    # created with the video frames.
    collection_hierarchy = dataset_resolver.get_hierarchy(
        session=persistent_session,
        dataset_id=collection.dataset_id,
    )
    assert len(collection_hierarchy) == 2
    assert collection_hierarchy[0].sample_type == SampleType.VIDEO
    assert collection_hierarchy[1].sample_type == SampleType.VIDEO_FRAME

    video_frames = video_frame_resolver.get_all_by_collection_id(
        session=persistent_session,
        collection_id=collection_hierarchy[1].collection_id,
    ).samples
    assert len(video_frames) == 60


def test_load_into_collection_from_paths__normalizes_relative_path(
    persistent_session: Session, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A relative video path is normalized to an absolute file_path_abs, matching images."""
    collection = create_collection(persistent_session, sample_type=SampleType.VIDEO)
    video_path = create_video_file(output_path=tmp_path / "video.mp4", num_frames=2, fps=1)
    monkeypatch.chdir(tmp_path)

    video_path_to_id, _ = add_videos.load_into_collection_from_paths(
        session=persistent_session,
        collection_id=collection.collection_id,
        video_paths=["video.mp4"],
    )

    normalized_path = str(video_path.absolute())
    assert video_path_to_id.keys() == {normalized_path}
    videos = video_resolver.get_all_by_collection_id(
        session=persistent_session, collection_id=collection.collection_id
    ).samples
    assert len(videos) == 1
    assert videos[0].file_path_abs == normalized_path
    assert video_path_to_id[normalized_path] == videos[0].sample_id


def test_load_into_collection_from_paths__records_missing_broken_already_present_outcomes(
    persistent_session: Session, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    # Arrange: a folder mixing good / already-present / missing / broken videos. Each outcome
    # gets a distinct count so a mix-up between two outcomes cannot pass the assertions.
    collection = create_collection(persistent_session, sample_type=SampleType.VIDEO)

    # 1 good video -> added=1.
    good_paths = [
        create_video_file(output_path=tmp_path / "good0.mp4", num_frames=2, fps=1),
    ]

    # 2 already-present videos: created on disk and pre-inserted into the database.
    already_present_paths = [tmp_path / "present0.mp4", tmp_path / "present1.mp4"]
    for path in already_present_paths:
        create_video_file(output_path=path, num_frames=2, fps=1)
    create_videos(
        persistent_session,
        collection.collection_id,
        [VideoStub(path=str(path)) for path in already_present_paths],
    )

    # 3 missing videos: never created on disk.
    missing_paths = [tmp_path / f"missing{i}.mp4" for i in range(3)]

    # 4 broken videos: present on disk but not decodable.
    broken_paths = [tmp_path / f"broken{i}.mp4" for i in range(4)]
    for path in broken_paths:
        path.write_bytes(b"not a real video")

    # Act
    with caplog.at_level("INFO"):
        video_path_to_id, _ = add_videos.load_into_collection_from_paths(
            session=persistent_session,
            collection_id=collection.collection_id,
            video_paths=[
                str(path)
                for path in good_paths + already_present_paths + missing_paths + broken_paths
            ],
        )

    # Assert: the mapping only contains entries for the newly-created (good) video, correctly
    # matched to the sample actually created for that path. Already-present, missing, and
    # broken paths have no entry.
    assert set(video_path_to_id.keys()) == {str(path) for path in good_paths}
    videos = video_resolver.get_all_by_collection_id(
        session=persistent_session, collection_id=collection.collection_id
    ).samples
    assert {video.file_name for video in videos} == {
        "good0.mp4",
        "present0.mp4",
        "present1.mp4",
    }
    good_video = next(video for video in videos if video.file_name == "good0.mp4")
    assert video_path_to_id[str(good_paths[0])] == good_video.sample_id

    # Assert: the end-of-run summary records the distinct per-outcome counts.
    assert "added=1" in caplog.text
    assert "already_present=2" in caplog.text
    assert "missing=3" in caplog.text
    assert "broken=4" in caplog.text


def test_load_into_collection_from_paths__mid_decode_failure_is_cleaned_up(
    persistent_session: Session,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
    mocker: MockerFixture,
) -> None:
    collection = create_collection(session=persistent_session, sample_type=SampleType.VIDEO)
    good_path = create_video_file(output_path=tmp_path / "good.mp4", num_frames=2, fps=1)
    broken_path = create_video_file(output_path=tmp_path / "broken.mp4", num_frames=2, fps=1)
    _fail_after_frame_creation(mocker=mocker, failing_file_name=broken_path.name)

    with caplog.at_level("INFO"):
        video_path_to_id, _ = add_videos.load_into_collection_from_paths(
            session=persistent_session,
            collection_id=collection.collection_id,
            video_paths=[str(broken_path), str(good_path)],
        )

    videos = video_resolver.get_all_by_collection_id(
        session=persistent_session, collection_id=collection.collection_id
    ).samples
    assert [video.file_name for video in videos] == [good_path.name]
    assert video_path_to_id == {str(good_path): videos[0].sample_id}
    assert "added=1" in caplog.text
    assert "broken=1" in caplog.text


def _fail_after_frame_creation(
    mocker: MockerFixture,
    failing_file_name: str,
) -> None:
    """Make one video fail after its frame rows have been committed."""
    original_create = add_videos._create_video_frame_samples

    def create_frames_then_maybe_fail(
        context: FrameExtractionContext,
        reader: VideoReader,
        target_fps: float | None = None,
    ) -> list[UUID]:
        video = video_resolver.get_by_id(session=context.session, sample_id=context.video_sample_id)
        assert video is not None
        if video.file_name == failing_file_name:
            video_frame_resolver.create_many(
                session=context.session,
                collection_id=context.collection_id,
                samples=[
                    VideoFrameCreate(
                        frame_number=0,
                        frame_timestamp_s=0.0,
                        frame_timestamp_pts=0,
                        parent_sample_id=context.video_sample_id,
                    )
                ],
            )
            raise InvalidDataError(1094995529, "Invalid data found while decoding a frame")

        return original_create(
            context=context,
            reader=reader,
            target_fps=target_fps,
        )

    mocker.patch.object(
        add_videos,
        "_create_video_frame_samples",
        side_effect=create_frames_then_maybe_fail,
    )


@pytest.mark.parametrize("reported_size", [None, 128 * 2**20, 128 * 2**20 + 1])
def test_load_into_collection_from_paths__reads_remote_videos(
    persistent_session: Session, tmp_path: Path, mocker: MockerFixture, reported_size: int | None
) -> None:
    collection = create_collection(session=persistent_session, sample_type=SampleType.VIDEO)
    local_path = create_video_file(output_path=tmp_path / "video.mp4", num_frames=5, fps=5)
    remote_path = _write_to_memory_filesystem(local_path=local_path, name="video.mp4")

    fs, _ = fsspec.core.url_to_fs(url=remote_path)
    mocker.patch.object(type(fs), "info", return_value={"size": reported_size})
    download = mocker.spy(type(fs), "cat_file")

    video_path_to_id, frame_sample_ids = add_videos.load_into_collection_from_paths(
        session=persistent_session,
        collection_id=collection.collection_id,
        video_paths=[remote_path, remote_path],
        show_progress=False,
    )

    assert set(video_path_to_id) == {remote_path}
    video = video_resolver.get_by_id(
        session=persistent_session, sample_id=video_path_to_id[remote_path]
    )
    assert video is not None
    assert video.file_path_abs == remote_path
    assert video.fps == 5
    assert sorted(frame.frame_number for frame in video.frames) == list(range(5))
    assert download.call_count == (reported_size == 128 * 2**20)
    assert len(frame_sample_ids) == 5


def test__fetch_video__leaves_local_files_unread(tmp_path: Path, mocker: MockerFixture) -> None:
    """A local file is decoded straight from disk, so reading it up front is skipped."""
    local_path = create_video_file(output_path=tmp_path / "video.mp4", num_frames=2, fps=1)

    fs, _ = fsspec.core.url_to_fs(url=str(local_path))
    download = mocker.spy(type(fs), "cat_file")

    fetched = add_videos._fetch_video(video_path=str(local_path))

    assert fetched.error is None
    assert fetched.content is None
    download.assert_not_called()


def test_load_into_collection_from_paths__continues_after_download_failure(
    persistent_session: Session,
    tmp_path: Path,
    mocker: MockerFixture,
    caplog: pytest.LogCaptureFixture,
) -> None:
    collection = create_collection(session=persistent_session, sample_type=SampleType.VIDEO)
    local_path = create_video_file(output_path=tmp_path / "video.mp4", num_frames=2, fps=1)
    remote_path = _write_to_memory_filesystem(local_path=local_path, name="broken.mp4")
    fs, _ = fsspec.core.url_to_fs(url=remote_path)
    mocker.patch.object(type(fs), "cat_file", side_effect=OSError("Download failed"))

    with caplog.at_level("INFO"):
        videos, frames = add_videos.load_into_collection_from_paths(
            session=persistent_session,
            collection_id=collection.collection_id,
            video_paths=[remote_path, str(local_path)],
            show_progress=False,
        )

    assert set(videos) == {str(local_path)}
    assert len(frames) == 2
    assert "broken=1" in caplog.text


def _write_to_memory_filesystem(local_path: Path, name: str) -> str:
    """Copy a file onto fsspec's in-memory filesystem and return its remote-style path."""
    memory_path = f"memory://videos/{name}"
    filesystem, filesystem_path = fsspec.core.url_to_fs(url=memory_path)
    filesystem.pipe_file(filesystem_path, local_path.read_bytes())
    return memory_path


def test__create_video_frame_samples(persistent_session: Session, tmp_path: Path) -> None:
    """Test _create_video_frame_samples function directly."""
    collection = create_collection(persistent_session, sample_type=SampleType.VIDEO)

    # Create a temporary video file
    video_path = create_video_file(
        output_path=tmp_path / "test_video_frames.mp4",
        width=320,
        height=240,
        num_frames=2,
        fps=1,
    )

    # Create video sample in database
    video_sample_ids = video_resolver.create_many(
        session=persistent_session,
        collection_id=collection.collection_id,
        samples=[
            VideoCreate(
                file_path_abs=str(video_path),
                file_name=video_path.name,
                width=320,
                height=240,
                duration_s=2.0,  # 2 frames / 1 fps = 2 seconds
                fps=1,
            )
        ],
    )
    assert len(video_sample_ids) == 1
    video_sample_id = video_sample_ids[0]

    # Create video frames collection
    video_frames_collection_id = collection_resolver.get_or_create_child_collection(
        session=persistent_session,
        collection_id=collection.collection_id,
        sample_type=SampleType.VIDEO_FRAME,
    )

    fs, fs_path = fsspec.core.url_to_fs(url=str(video_path))
    video_file = fs.open(path=fs_path, mode="rb")
    reader = VideoReader(file=video_file)

    frame_sample_ids = add_videos._create_video_frame_samples(
        context=FrameExtractionContext(
            session=persistent_session,
            collection_id=video_frames_collection_id,
            video_sample_id=video_sample_id,
        ),
        reader=reader,
    )

    # Verify all frames were created
    assert len(frame_sample_ids) == 2

    # Verify frames are in the database
    video_frames = video_frame_resolver.get_all_by_collection_id(
        session=persistent_session,
        collection_id=video_frames_collection_id,
    ).samples
    assert len(video_frames) == 2

    # Verify frame properties
    assert video_frames[0].frame_number == 0
    assert video_frames[0].parent_sample_id == video_sample_id
    assert video_frames[0].frame_timestamp_s == 0
    assert video_frames[1].frame_number == 1
    assert video_frames[1].parent_sample_id == video_sample_id
    assert video_frames[1].frame_timestamp_s == 1
    reader.close()
    video_file.close()


@pytest.mark.usefixtures("patch_collection")
def test__create_video_frame_samples__embed_frames(
    persistent_session: Session,
    tmp_path: Path,
) -> None:
    collection = create_collection(persistent_session, sample_type=SampleType.VIDEO)
    video_path = create_video_file(
        output_path=tmp_path / "test_video_frames_embed.mp4",
        width=320,
        height=240,
        num_frames=2,
        fps=1,
    )
    video_sample_ids = video_resolver.create_many(
        session=persistent_session,
        collection_id=collection.collection_id,
        samples=[
            VideoCreate(
                file_path_abs=str(video_path),
                file_name=video_path.name,
                width=320,
                height=240,
                duration_s=2.0,
                fps=1,
            )
        ],
    )
    video_sample_id = video_sample_ids[0]
    video_frames_collection_id = collection_resolver.get_or_create_child_collection(
        session=persistent_session,
        collection_id=collection.collection_id,
        sample_type=SampleType.VIDEO_FRAME,
    )

    model_id = create_embedding_model(
        session=persistent_session,
        collection_id=video_frames_collection_id,
        embedding_model_name="random_model",
        embedding_dimension=3,
        set_as_default=True,
    ).embedding_model_id

    fs, fs_path = fsspec.core.url_to_fs(url=str(video_path))
    video_file = fs.open(path=fs_path, mode="rb")
    reader = VideoReader(file=video_file)

    frame_sample_ids = add_videos._create_video_frame_samples(
        context=FrameExtractionContext(
            session=persistent_session,
            collection_id=video_frames_collection_id,
            video_sample_id=video_sample_id,
            embed_frames=True,
        ),
        reader=reader,
    )

    assert len(frame_sample_ids) == 2
    frame_embeddings = sample_embedding_resolver.get_by_sample_ids(
        session=persistent_session,
        sample_ids=frame_sample_ids,
        embedding_model_id=model_id,
    )
    assert len(frame_embeddings) == 2

    reader.close()
    video_file.close()


@pytest.mark.parametrize(
    ("num_frames", "target_fps", "original_fps", "expected"),
    [
        # Subsample 30 fps -> 10 fps: keep every third frame, original numbers preserved.
        (30, 10, 30, [0, 3, 6, 9, 12, 15, 18, 21, 24, 27]),
        # Subsample 30 fps -> 15 fps: keep every other frame.
        (30, 15, 30, list(range(0, 30, 2))),
        # Fractional frame intervals
        (30, 7, 30, [0, 5, 9, 13, 18, 22, 26]),
        (10, 3, 8, [0, 3, 6, 8]),
        # No target fps: keep all frames.
        (10, None, 30, list(range(10))),
        # Target fps not lower than source: keep all frames.
        (10, 30, 10, list(range(10))),
        (10, 10, 10, list(range(10))),
        # Unknown source fps: keep all frames.
        (10, 5, 0, list(range(10))),
    ],
)
def test__should_keep_frame(
    num_frames: int,
    target_fps: float | None,
    original_fps: float,
    expected: list[int],
) -> None:
    """The retained frame indices match the expected subsampling pattern."""
    kept = [
        decoded_index
        for decoded_index in range(num_frames)
        if add_videos._should_keep_frame(
            decoded_index=decoded_index, target_fps=target_fps, original_fps=original_fps
        )
    ]
    assert kept == expected


@pytest.mark.parametrize("target_fps", [0, -5])
def test_load_into_collection_from_paths__invalid_fps_raises(
    persistent_session: Session, target_fps: float
) -> None:
    with pytest.raises(ValueError, match="target_fps must be greater than 0"):
        add_videos.load_into_collection_from_paths(
            session=persistent_session,
            collection_id=uuid4(),
            video_paths=[],
            target_fps=target_fps,
        )


@pytest.mark.parametrize(("cores", "expected"), [(8, 7), (32, 16), (1, 1)])
def test_default_decode_threads(mocker: MockerFixture, cores: int, expected: int) -> None:
    mocker.patch.object(os, "cpu_count", return_value=cores)
    assert add_videos._default_decode_threads() == expected


def test_load_video_annotations_from_labelformat(
    persistent_session: Session,
    tmp_path: Path,
) -> None:
    # Arrange
    create_video_file(
        output_path=tmp_path / "video_1.mp4",
        width=640,
        height=480,
        num_frames=2,
        fps=2,
    )

    categories = [Category(id=0, name="cat"), Category(id=1, name="dog")]
    video_annotation = _get_object_detection_track(
        filename=str(tmp_path / "video_1"),
        number_of_frames=2,
        categories=categories,
        boxes_by_object=[
            [[1.0, 2.0, 3.0, 4.0], None],
            [None, [5.0, 6.0, 7.0, 8.0]],
        ],
    )
    input_labels = _ObjectDetectionTrackInput(
        categories=categories,
        video_annotations=[video_annotation],
    )

    video_paths = add_videos.collect_video_file_paths(
        path=str(tmp_path), allowed_extensions=None, limit=None
    )

    # Act
    collection = create_collection(persistent_session, sample_type=SampleType.VIDEO)
    created_video_sample_ids = add_videos.load_video_annotations_from_labelformat(
        collection_id=collection.collection_id,
        dataset_id=collection.dataset_id,
        video_paths=video_paths,
        input_labels=input_labels,
        input_labels_paths_root=tmp_path,
    )

    # Assert
    video = video_resolver.get_by_id(
        session=persistent_session, sample_id=created_video_sample_ids[0]
    )
    assert video is not None
    annotations = annotation_resolver.get_all(persistent_session).annotations
    assert len(annotations) == 2
    assert {annotations[0].parent_sample_id, annotations[1].parent_sample_id} == {
        frame.sample_id for frame in video.frames
    }

    # Check annotation content
    assert annotations[0].annotation_type == "object_detection"
    assert annotations[0].annotation_label.annotation_label_name == "cat"
    assert annotations[1].annotation_type == "object_detection"
    assert annotations[1].annotation_label.annotation_label_name == "dog"


@pytest.mark.usefixtures("both_transports")
def test_load_video_annotations_from_labelformat__multiple_videos(
    persistent_session: Session,
    tmp_path: Path,
) -> None:
    # Arrange
    create_video_file(
        output_path=tmp_path / "video_1.mp4",
        width=640,
        height=480,
        num_frames=2,
        fps=2,
    )
    create_video_file(
        output_path=tmp_path / "video_2.mp4",
        width=640,
        height=480,
        num_frames=2,
        fps=2,
    )

    categories = [Category(id=0, name="cat"), Category(id=1, name="dog")]
    video_annotation_1 = _get_object_detection_track(
        filename=str(tmp_path / "video_1"),
        number_of_frames=2,
        categories=categories,
        boxes_by_object=[
            [[1.0, 2.0, 3.0, 4.0], None],
            [None, [5.0, 6.0, 7.0, 8.0]],
        ],
    )
    video_annotation_2 = _get_object_detection_track(
        filename=str(tmp_path / "video_2"),
        number_of_frames=2,
        categories=categories,
        boxes_by_object=[
            [[10.0, 20.0, 30.0, 40.0], [11.0, 21.0, 31.0, 41.0]],
            [[50.0, 60.0, 70.0, 80.0], None],
        ],
    )
    input_labels = _ObjectDetectionTrackInput(
        categories=categories,
        video_annotations=[video_annotation_1, video_annotation_2],
    )

    video_paths = add_videos.collect_video_file_paths(
        path=str(tmp_path), allowed_extensions=None, limit=None
    )

    # Act
    collection = create_collection(persistent_session, sample_type=SampleType.VIDEO)
    add_videos.load_video_annotations_from_labelformat(
        collection_id=collection.collection_id,
        dataset_id=collection.dataset_id,
        video_paths=video_paths,
        input_labels=input_labels,
        input_labels_paths_root=tmp_path,
    )

    # Assert
    annotations = annotation_resolver.get_all(persistent_session).annotations
    assert len(annotations) == 5  # 2 from video_1, 3 from video_2

    # Check annotation content
    assert all(a.annotation_type == "object_detection" for a in annotations)
    label_names = {a.annotation_label.annotation_label_name for a in annotations}
    assert label_names == {"cat", "dog"}


def test_load_video_annotations_from_labelformat__same_name_in_different_folders(
    persistent_session: Session,
    tmp_path: Path,
) -> None:
    # Arrange
    first_dir = tmp_path / "dir_1"
    second_dir = tmp_path / "dir_2"
    first_dir.mkdir()
    second_dir.mkdir()

    create_video_file(
        output_path=first_dir / "video.mp4",
        width=640,
        height=480,
        num_frames=2,
        fps=2,
    )
    create_video_file(
        output_path=second_dir / "video.mp4",
        width=640,
        height=480,
        num_frames=2,
        fps=2,
    )

    categories = [Category(id=0, name="cat")]
    video_annotation_1 = _get_object_detection_track(
        filename="dir_1/video",
        number_of_frames=2,
        categories=categories,
        boxes_by_object=[[[1.0, 2.0, 3.0, 4.0], None]],
    )
    video_annotation_2 = _get_object_detection_track(
        filename="dir_2/video",
        number_of_frames=2,
        categories=categories,
        boxes_by_object=[[[5.0, 6.0, 7.0, 8.0], None]],
    )
    input_labels = _ObjectDetectionTrackInput(
        categories=categories,
        video_annotations=[video_annotation_1, video_annotation_2],
    )
    video_paths = add_videos.collect_video_file_paths(
        path=str(tmp_path), allowed_extensions=None, limit=None
    )

    # Act
    collection = create_collection(persistent_session, sample_type=SampleType.VIDEO)
    created_video_sample_ids = add_videos.load_video_annotations_from_labelformat(
        collection_id=collection.collection_id,
        dataset_id=collection.dataset_id,
        video_paths=video_paths,
        input_labels=input_labels,
        input_labels_paths_root=tmp_path,
    )

    # Assert
    assert len(created_video_sample_ids) == 2
    videos = video_resolver.get_all_by_collection_id(
        session=persistent_session,
        collection_id=collection.collection_id,
    ).samples
    assert len(videos) == 2


def test_resolve_video_paths_from_labelformat__same_name_in_different_folders(
    tmp_path: Path,
) -> None:
    video_paths = [
        str(tmp_path / "dir_1" / "video.mp4"),
        str(tmp_path / "dir_2" / "video.mp4"),
        str(
            tmp_path / "dir_2" / "video1.mp4"
        ),  # This should not appear as it is not in the labels.
    ]
    categories = [Category(id=0, name="cat")]
    input_labels = _ObjectDetectionTrackInput(
        categories=categories,
        video_annotations=[
            _get_object_detection_track(
                filename="dir_1/video",
                number_of_frames=1,
                categories=categories,
                boxes_by_object=[[[1.0, 2.0, 3.0, 4.0]]],
            ),
            _get_object_detection_track(
                filename="dir_2/video",
                number_of_frames=1,
                categories=categories,
                boxes_by_object=[[[5.0, 6.0, 7.0, 8.0]]],
            ),
        ],
    )

    resolved_paths = add_videos._resolve_video_paths_from_labelformat(
        input_labels=input_labels,
        root_path=tmp_path.as_posix(),
        video_paths=video_paths,
    )

    assert len(resolved_paths) == 2
    assert set(resolved_paths) == {
        str(tmp_path / "dir_1" / "video.mp4"),
        str(tmp_path / "dir_2" / "video.mp4"),
    }


def test_resolve_video_paths_from_labelformat__raises_on_duplicate_path_without_suffix(
    tmp_path: Path,
) -> None:
    categories = [Category(id=0, name="cat")]
    input_labels = _ObjectDetectionTrackInput(
        categories=categories,
        video_annotations=[
            _get_object_detection_track(
                filename="dir_1/video",
                number_of_frames=1,
                categories=categories,
                boxes_by_object=[[[1.0, 2.0, 3.0, 4.0]]],
            )
        ],
    )

    with pytest.raises(ValueError, match="Duplicate video path"):
        add_videos._resolve_video_paths_from_labelformat(
            input_labels=input_labels,
            root_path=tmp_path.as_posix(),
            video_paths=[
                str(tmp_path / "dir_1" / "video.mp4"),
                str(tmp_path / "dir_1" / "video.mov"),
            ],
        )


def test_resolve_video_paths_from_labelformat__prefers_explicit_extension(
    tmp_path: Path,
) -> None:
    categories = [Category(id=0, name="cat")]
    input_labels = _ObjectDetectionTrackInput(
        categories=categories,
        video_annotations=[
            _get_object_detection_track(
                filename="dir_1/video.mp4",
                number_of_frames=1,
                categories=categories,
                boxes_by_object=[[[1.0, 2.0, 3.0, 4.0]]],
            )
        ],
    )

    resolved_paths = add_videos._resolve_video_paths_from_labelformat(
        input_labels=input_labels,
        root_path=tmp_path.as_posix(),
        video_paths=[
            str(tmp_path / "dir_1" / "video.mov"),
        ],
    )

    assert resolved_paths == [str(tmp_path / "dir_1" / "video.mp4")]


@pytest.mark.usefixtures("both_transports")
def test_load_video_annotations_from_labelformat__raises_on_frame_mismatch(
    persistent_session: Session,
    tmp_path: Path,
) -> None:
    # Arrange - create video with 2 frames but annotation says 1 frame
    create_video_file(
        output_path=tmp_path / "video_2.mp4",
        width=640,
        height=480,
        num_frames=2,
        fps=2,
    )
    categories = [Category(id=0, name="cat")]
    video_annotation = _get_object_detection_track(
        filename=str(tmp_path / "video_2"),
        number_of_frames=1,
        categories=categories,
        boxes_by_object=[[[1.0, 2.0, 3.0, 4.0]]],
        object_track_id=1,
    )
    input_labels = _ObjectDetectionTrackInput(
        categories=categories,
        video_annotations=[video_annotation],
    )

    video_paths = add_videos.collect_video_file_paths(
        path=str(tmp_path), allowed_extensions=None, limit=None
    )

    # Act / Assert
    collection = create_collection(persistent_session, sample_type=SampleType.VIDEO)
    with pytest.raises(ValueError, match="Number of frames in annotation"):
        add_videos.load_video_annotations_from_labelformat(
            collection_id=collection.collection_id,
            dataset_id=collection.dataset_id,
            video_paths=video_paths,
            input_labels=input_labels,
            input_labels_paths_root=tmp_path,
        )

    # The check comes before the object track and annotation writes.
    assert persistent_session.exec(select(ObjectTrackTable)).all() == []
    assert annotation_resolver.get_all(persistent_session).annotations == []


def test_load_video_annotations_from_labelformat__raises_on_missing_video(
    persistent_session: Session,
    tmp_path: Path,
) -> None:
    # Arrange - create video_3.mp4 but annotation references missing_video
    create_video_file(
        output_path=tmp_path / "video_3.mp4",
        width=640,
        height=480,
        num_frames=2,
        fps=2,
    )
    categories = [Category(id=0, name="cat")]
    video_annotation = _get_object_detection_track(
        filename=str(tmp_path / "missing_video"),
        number_of_frames=1,
        categories=categories,
        boxes_by_object=[[[1.0, 2.0, 3.0, 4.0]]],
    )
    input_labels = _ObjectDetectionTrackInput(
        categories=categories,
        video_annotations=[video_annotation],
    )

    video_paths = add_videos.collect_video_file_paths(
        path=str(tmp_path), allowed_extensions=None, limit=None
    )

    # Act / Assert
    collection = create_collection(persistent_session, sample_type=SampleType.VIDEO)
    with pytest.raises(FileNotFoundError, match="No video file found"):
        add_videos.load_video_annotations_from_labelformat(
            collection_id=collection.collection_id,
            dataset_id=collection.dataset_id,
            video_paths=video_paths,
            input_labels=input_labels,
            input_labels_paths_root=tmp_path,
        )


@pytest.mark.usefixtures("both_transports")
def test_load_video_annotations_from_labelformat__skips_annotations_for_broken_video(
    persistent_session: Session,
    tmp_path: Path,
) -> None:
    # Arrange: a good video plus a broken one, each referenced by annotations. The broken
    # video is recorded by the per-run report and never created, so its annotations must be
    # skipped instead of crashing the run.
    create_video_file(
        output_path=tmp_path / "good.mp4",
        width=640,
        height=480,
        num_frames=2,
        fps=2,
    )
    (tmp_path / "broken.mp4").write_bytes(b"not a real video")

    categories = [Category(id=0, name="cat")]
    good_annotation = _get_object_detection_track(
        filename="good.mp4",
        number_of_frames=2,
        categories=categories,
        boxes_by_object=[[[1.0, 2.0, 3.0, 4.0], None]],
    )
    broken_annotation = _get_object_detection_track(
        filename="broken.mp4",
        number_of_frames=2,
        categories=categories,
        boxes_by_object=[[[5.0, 6.0, 7.0, 8.0], None]],
    )
    input_labels = _ObjectDetectionTrackInput(
        categories=categories,
        video_annotations=[good_annotation, broken_annotation],
    )

    # Act: no exception is raised even though the broken video was not created.
    collection = create_collection(persistent_session, sample_type=SampleType.VIDEO)
    created_video_sample_ids = add_videos.load_video_annotations_from_labelformat(
        collection_id=collection.collection_id,
        dataset_id=collection.dataset_id,
        video_paths=[str(tmp_path / "good.mp4"), str(tmp_path / "broken.mp4")],
        input_labels=input_labels,
        input_labels_paths_root=tmp_path,
    )

    # Assert: only the good video is created, and only its annotation is added.
    assert len(created_video_sample_ids) == 1
    annotations = annotation_resolver.get_all(persistent_session).annotations
    assert len(annotations) == 1
    assert annotations[0].annotation_label.annotation_label_name == "cat"


@pytest.mark.usefixtures("both_transports")
def test_load_video_annotations_from_labelformat__second_run_adds_missing_annotations(
    persistent_session: Session, tmp_path: Path, mocker: MockerFixture
) -> None:
    # Arrange: the first run adds both videos and stops before their annotations.
    input_labels = _create_two_annotated_videos(tmp_path=tmp_path)
    collection = create_collection(session=persistent_session, sample_type=SampleType.VIDEO)
    interruption = mocker.patch.object(
        labelformat_helpers, "create_label_map", side_effect=RuntimeError("interrupted")
    )
    with pytest.raises(RuntimeError, match="interrupted"):
        _load_two_annotated_videos(
            collection=collection, input_labels=input_labels, tmp_path=tmp_path
        )
    mocker.stop(interruption)

    # Act
    created_sample_ids = _load_two_annotated_videos(
        collection=collection, input_labels=input_labels, tmp_path=tmp_path
    )

    # Assert: 2 boxes in VIDEO_1_BOXES and 3 boxes in VIDEO_2_BOXES.
    assert created_sample_ids == []
    assert len(annotation_resolver.get_all(session=persistent_session).annotations) == 5


@pytest.mark.usefixtures("both_transports")
def test_load_video_annotations_from_labelformat__runs_again_without_duplicates(
    persistent_session: Session, tmp_path: Path, mocker: MockerFixture
) -> None:
    # Arrange: the first run stops after the 2 annotations of VIDEO_1_BOXES.
    input_labels = _create_two_annotated_videos(tmp_path=tmp_path)
    collection = create_collection(session=persistent_session, sample_type=SampleType.VIDEO)
    interruption = mocker.patch.object(
        add_videos, "_create_object_tracks", side_effect=[{}, RuntimeError("interrupted")]
    )
    with pytest.raises(RuntimeError, match="interrupted"):
        _load_two_annotated_videos(
            collection=collection, input_labels=input_labels, tmp_path=tmp_path
        )
    mocker.stop(interruption)
    assert len(annotation_resolver.get_all(session=persistent_session).annotations) == 2

    # Act
    _load_two_annotated_videos(collection=collection, input_labels=input_labels, tmp_path=tmp_path)
    _load_two_annotated_videos(collection=collection, input_labels=input_labels, tmp_path=tmp_path)

    # Assert: 2 boxes in VIDEO_1_BOXES and 3 boxes in VIDEO_2_BOXES.
    assert len(annotation_resolver.get_all(session=persistent_session).annotations) == 5


@pytest.mark.usefixtures("both_transports")
def test_load_video_annotations_from_labelformat__second_run_leaves_no_empty_object_tracks(
    persistent_session: Session, tmp_path: Path, mocker: MockerFixture
) -> None:
    # Arrange: the first run stops after it adds the object track of the video.
    create_video_file(
        output_path=tmp_path / "video.mp4", width=640, height=480, num_frames=2, fps=2
    )
    categories = [Category(id=0, name="cat")]
    input_labels = _ObjectDetectionTrackInput(
        categories=categories,
        video_annotations=[
            _get_object_detection_track(
                filename="video.mp4",
                number_of_frames=2,
                categories=categories,
                boxes_by_object=[[[1.0, 2.0, 3.0, 4.0], None]],
                object_track_id=7,
            )
        ],
    )
    collection = create_collection(session=persistent_session, sample_type=SampleType.VIDEO)
    interruption = mocker.patch.object(
        add_videos, "_process_video_annotations_object_detection", side_effect=KeyboardInterrupt
    )
    with pytest.raises(KeyboardInterrupt):
        add_videos.load_video_annotations_from_labelformat(
            collection_id=collection.collection_id,
            dataset_id=collection.dataset_id,
            video_paths=[str(tmp_path / "video.mp4")],
            input_labels=input_labels,
            input_labels_paths_root=tmp_path,
        )
    mocker.stop(interruption)

    # Act
    add_videos.load_video_annotations_from_labelformat(
        collection_id=collection.collection_id,
        dataset_id=collection.dataset_id,
        video_paths=[str(tmp_path / "video.mp4")],
        input_labels=input_labels,
        input_labels_paths_root=tmp_path,
    )

    # Assert
    tracks = persistent_session.exec(select(ObjectTrackTable)).all()
    annotations = annotation_resolver.get_all(session=persistent_session).annotations
    assert len(tracks) == 1
    assert [annotation.object_track_id for annotation in annotations] == [tracks[0].object_track_id]


@pytest.mark.usefixtures("both_transports")
def test_load_video_annotations_from_labelformat__second_run_completes_partly_added_video(
    persistent_session: Session, tmp_path: Path, mocker: MockerFixture
) -> None:
    # Arrange: 2 tracked objects with a box on each of the 2 frames, 1 without boxes.
    create_video_file(
        output_path=tmp_path / "video.mp4", width=640, height=480, num_frames=2, fps=2
    )
    categories = [Category(id=0, name="cat"), Category(id=1, name="dog")]
    box = BoundingBox.from_format(bbox=[1.0, 2.0, 3.0, 4.0], format=BoundingBoxFormat.XYWH)
    input_labels = _ObjectDetectionTrackInput(
        categories=categories,
        video_annotations=[
            VideoObjectDetectionTrack(
                video=Video(id=0, filename="video.mp4", width=640, height=480, number_of_frames=2),
                objects=[
                    SingleObjectDetectionTrack(
                        category=category, boxes=[box, box], object_track_id=track_number
                    )
                    for track_number, category in enumerate(categories, start=1)
                ]
                + [
                    SingleObjectDetectionTrack(
                        category=categories[0], boxes=[None, None], object_track_id=3
                    )
                ],
            )
        ],
    )
    collection = create_collection(session=persistent_session, sample_type=SampleType.VIDEO)

    # The first run adds 3 of the 4 annotations, then a later request fails.
    annotations_transport = active_transport.get_transport().annotations
    original_create = type(annotations_transport).create

    def create_part_then_fail(self: AnnotationTransport, **kwargs: Any) -> None:
        original_create(self, **{**kwargs, "annotations": kwargs["annotations"][:3]})
        raise RuntimeError("request failed")

    failure = mocker.patch.object(
        type(annotations_transport), "create", autospec=True, side_effect=create_part_then_fail
    )
    with pytest.raises(RuntimeError, match="request failed"):
        add_videos.load_video_annotations_from_labelformat(
            collection_id=collection.collection_id,
            dataset_id=collection.dataset_id,
            video_paths=[str(tmp_path / "video.mp4")],
            input_labels=input_labels,
            input_labels_paths_root=tmp_path,
        )
    mocker.stop(failure)
    assert len(annotation_resolver.get_all(session=persistent_session).annotations) == 3

    # Act: run 2 times, the second run must not add annotations again.
    for _ in range(2):
        add_videos.load_video_annotations_from_labelformat(
            collection_id=collection.collection_id,
            dataset_id=collection.dataset_id,
            video_paths=[str(tmp_path / "video.mp4")],
            input_labels=input_labels,
            input_labels_paths_root=tmp_path,
        )

    # Assert: each object has one track with a box on each frame.
    tracks = persistent_session.exec(select(ObjectTrackTable)).all()
    annotations = annotation_resolver.get_all(session=persistent_session).annotations
    assert sorted(track.object_track_number for track in tracks) == [1, 2]
    assert len(annotations) == 4
    assert len({annotation.parent_sample_id for annotation in annotations}) == 2
    assert {
        (annotation.parent_sample_id, annotation.object_track_id) for annotation in annotations
    } == {
        (frame_id, track.object_track_id)
        for frame_id in {annotation.parent_sample_id for annotation in annotations}
        for track in tracks
    }


@pytest.mark.usefixtures("both_transports")
def test_load_video_annotations_from_labelformat__failed_cleanup_keeps_original_error(
    persistent_session: Session, tmp_path: Path, mocker: MockerFixture
) -> None:
    create_video_file(
        output_path=tmp_path / "video.mp4", width=640, height=480, num_frames=2, fps=2
    )
    categories = [Category(id=0, name="cat")]
    input_labels = _ObjectDetectionTrackInput(
        categories=categories,
        video_annotations=[
            _get_object_detection_track(
                filename="video.mp4",
                number_of_frames=2,
                categories=categories,
                boxes_by_object=[[[1.0, 2.0, 3.0, 4.0], None]],
                object_track_id=7,
            )
        ],
    )
    collection = create_collection(session=persistent_session, sample_type=SampleType.VIDEO)
    mocker.patch.object(
        add_videos, "_process_video_annotations_object_detection", side_effect=KeyboardInterrupt
    )
    annotations_transport = active_transport.get_transport().annotations
    mocker.patch.object(
        type(annotations_transport), "delete_empty_object_tracks", side_effect=RuntimeError
    )

    with pytest.raises(KeyboardInterrupt):
        add_videos.load_video_annotations_from_labelformat(
            collection_id=collection.collection_id,
            dataset_id=collection.dataset_id,
            video_paths=[str(tmp_path / "video.mp4")],
            input_labels=input_labels,
            input_labels_paths_root=tmp_path,
        )


@pytest.mark.usefixtures("both_transports")
def test_load_video_annotations_from_labelformat__skips_existing_video_on_frame_mismatch(
    persistent_session: Session, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    # Arrange: an earlier import adds 1 of the 2 frames of each video.
    input_labels = _create_two_annotated_videos(tmp_path=tmp_path)
    collection = create_collection(session=persistent_session, sample_type=SampleType.VIDEO)
    add_videos.load_into_collection_from_paths(
        session=persistent_session,
        collection_id=collection.collection_id,
        video_paths=[str(tmp_path / "video_1.mp4"), str(tmp_path / "video_2.mp4")],
        target_fps=1,
    )

    # Act
    with caplog.at_level("WARNING"):
        _load_two_annotated_videos(
            collection=collection, input_labels=input_labels, tmp_path=tmp_path
        )

    # Assert
    assert annotation_resolver.get_all(session=persistent_session).annotations == []
    assert "Skipping annotations: Number of frames in annotation (2)" in caplog.text


def test_process_video_annotations_object_detection() -> None:
    # Arrange
    frame_number_to_id = {0: uuid4(), 1: uuid4()}
    label_map = {0: uuid4(), 1: uuid4()}
    categories = [Category(id=0, name="cat"), Category(id=1, name="dog")]
    video_annotation = _get_object_detection_track(
        filename="video",
        number_of_frames=2,
        categories=categories,
        boxes_by_object=[
            [[0.0, 1.0, 2.0, 3.0], None],
            [None, [4.0, 5.0, 6.0, 7.0]],
        ],
    )
    # Create object track map with one track for each object
    object_track_map = {
        0: uuid4(),
        1: uuid4(),
    }

    # Act
    annotations = add_videos._process_video_annotations_object_detection(
        frame_number_to_id=frame_number_to_id,
        video_annotation=video_annotation,
        label_map=label_map,
        object_track_map=object_track_map,
    )

    # Assert
    assert len(annotations) == 2
    assert annotations[0].parent_sample_id == frame_number_to_id[0]
    assert annotations[0].annotation_label_id == label_map[0]
    assert annotations[0].annotation_type == "object_detection"
    assert annotations[0].x == 0
    assert annotations[0].y == 1
    assert annotations[0].width == 2
    assert annotations[0].height == 3
    assert annotations[0].object_track_id == object_track_map[0]
    assert annotations[1].parent_sample_id == frame_number_to_id[1]
    assert annotations[1].annotation_label_id == label_map[1]
    assert annotations[1].object_track_id == object_track_map[1]


def test_process_video_annotations_segmentation_mask() -> None:
    # Arrange
    frame_number_to_id = {0: uuid4(), 1: uuid4()}
    label_map = {0: uuid4(), 1: uuid4()}
    categories = [Category(id=0, name="cat"), Category(id=1, name="dog")]
    video_annotation = _get_segmentation_mask_track(
        filename="video",
        number_of_frames=2,
        categories=categories,
        segmentations_by_object=[
            [
                MultiPolygon(polygons=[[(1.0, 2.0), (4.0, 2.0), (4.0, 5.0), (1.0, 5.0)]]),
                MultiPolygon(polygons=[[(1.0, 2.0), (4.0, 2.0), (4.0, 5.0), (1.0, 5.0)]]),
            ],
            [
                None,
                MultiPolygon(polygons=[[(1.0, 2.0), (4.0, 2.0), (4.0, 5.0), (1.0, 5.0)]]),
            ],
        ],
    )
    # Create object track map with one track for the second object and no track for the first object
    object_track_map = {
        1: uuid4(),
    }

    # Act
    annotations = add_videos._process_video_annotations_segmentation_mask(
        frame_number_to_id=frame_number_to_id,
        video_annotation=video_annotation,
        label_map=label_map,
        object_track_map=object_track_map,
    )

    # Assert
    assert len(annotations) == 3
    assert annotations[0].annotation_type == "polygon"
    assert annotations[0].polygons == [[(1.0, 2.0), (4.0, 2.0), (4.0, 5.0), (1.0, 5.0)]]
    assert annotations[0].segmentation_mask is None
    assert annotations[0].annotation_label_id == label_map[0]
    assert annotations[0].parent_sample_id == frame_number_to_id[0]
    assert annotations[0].object_track_id is None  # No track for first object
    assert annotations[1].annotation_type == "polygon"
    assert annotations[1].polygons == [[(1.0, 2.0), (4.0, 2.0), (4.0, 5.0), (1.0, 5.0)]]
    assert annotations[1].segmentation_mask is None
    assert annotations[1].annotation_label_id == label_map[0]
    assert annotations[1].parent_sample_id == frame_number_to_id[1]
    assert annotations[1].object_track_id is None  # No track for first object
    assert annotations[2].annotation_type == "polygon"
    assert annotations[2].polygons == [[(1.0, 2.0), (4.0, 2.0), (4.0, 5.0), (1.0, 5.0)]]
    assert annotations[2].segmentation_mask is None
    assert annotations[2].annotation_label_id == label_map[1]
    assert annotations[2].parent_sample_id == frame_number_to_id[1]
    assert annotations[2].object_track_id == object_track_map[1]


class _ObjectDetectionTrackInput(ObjectDetectionTrackInput):
    def __init__(
        self,
        categories: list[Category],
        video_annotations: list[VideoObjectDetectionTrack],
    ) -> None:
        self._categories = categories
        self._video_annotations = video_annotations

    def get_categories(self) -> list[Category]:
        return self._categories

    def get_labels(self) -> list[VideoObjectDetectionTrack]:
        return self._video_annotations

    @staticmethod
    def add_cli_arguments(parser: ArgumentParser) -> None:
        pass

    def get_videos(self) -> list[Video]:
        return list({annotation.video for annotation in self._video_annotations})


def _create_two_annotated_videos(tmp_path: Path) -> _ObjectDetectionTrackInput:
    for name in ("video_1.mp4", "video_2.mp4"):
        create_video_file(output_path=tmp_path / name, width=640, height=480, num_frames=2, fps=2)
    categories = [Category(id=0, name="cat"), Category(id=1, name="dog")]
    return _ObjectDetectionTrackInput(
        categories=categories,
        video_annotations=[
            _get_object_detection_track(
                filename="video_1.mp4",
                number_of_frames=2,
                categories=categories,
                boxes_by_object=VIDEO_1_BOXES,
            ),
            _get_object_detection_track(
                filename="video_2.mp4",
                number_of_frames=2,
                categories=categories,
                boxes_by_object=VIDEO_2_BOXES,
            ),
        ],
    )


def _load_two_annotated_videos(
    collection: CollectionTable, input_labels: _ObjectDetectionTrackInput, tmp_path: Path
) -> list[UUID]:
    return add_videos.load_video_annotations_from_labelformat(
        collection_id=collection.collection_id,
        dataset_id=collection.dataset_id,
        video_paths=[str(tmp_path / "video_1.mp4"), str(tmp_path / "video_2.mp4")],
        input_labels=input_labels,
        input_labels_paths_root=tmp_path,
    )


def _get_object_detection_track(
    filename: str,
    number_of_frames: int,
    categories: list[Category],
    boxes_by_object: list[list[list[float] | None]],
    object_track_id: int | None = None,
) -> VideoObjectDetectionTrack:
    objects = [
        SingleObjectDetectionTrack(
            category=category,
            boxes=[
                BoundingBox.from_format(bbox=box, format=BoundingBoxFormat.XYWH)
                if box is not None
                else None
                for box in boxes
            ],
            object_track_id=object_track_id,
        )
        for category, boxes in zip(categories, boxes_by_object)
    ]
    return VideoObjectDetectionTrack(
        video=Video(
            id=0,
            filename=filename,
            width=640,
            height=480,
            number_of_frames=number_of_frames,
        ),
        objects=objects,
    )


def _get_segmentation_mask_track(
    filename: str,
    number_of_frames: int,
    categories: list[Category],
    segmentations_by_object: list[list[MultiPolygon | BinaryMaskSegmentation | None]],
) -> VideoInstanceSegmentationTrack:
    objects = [
        SingleInstanceSegmentationTrack(
            category=category,
            segmentations=segmentations,
        )
        for category, segmentations in zip(categories, segmentations_by_object)
    ]
    return VideoInstanceSegmentationTrack(
        video=Video(
            id=0,
            filename=filename,
            width=640,
            height=480,
            number_of_frames=number_of_frames,
        ),
        objects=objects,
    )
