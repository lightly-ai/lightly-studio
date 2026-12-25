from __future__ import annotations

import json
import uuid
from collections.abc import Sequence
from pathlib import Path
from uuid import UUID

import av
import fsspec
import pytest
from lightly_studio_serve.embedder import Capability
from pytest_mock import MockerFixture
from sqlmodel import Session, select

from lightly_studio.analytics import tracking
from lightly_studio.core.dataset_query import transport_query
from lightly_studio.core.dataset_query.order_by import OrderByField
from lightly_studio.core.dataset_query.video_sample_field import VideoSampleField
from lightly_studio.core.video import add_videos, video_reader
from lightly_studio.core.video.video_dataset import VideoDataset
from lightly_studio.database import db_manager
from lightly_studio.dataset import media_path
from lightly_studio.embed import embedder_registry
from lightly_studio.embed.embedder_registry import EmbedderRegistry
from lightly_studio.embed.random_embedder import RandomEmbedder
from lightly_studio.models.annotation.annotation_base import AnnotationType
from lightly_studio.models.annotation.object_track import ObjectTrackTable
from lightly_studio.models.collection import SampleType
from lightly_studio.models.video import VideoFrameTable
from lightly_studio.resolvers import (
    annotation_resolver,
    collection_embedding_model_resolver,
    collection_resolver,
    sample_embedding_resolver,
    video_frame_resolver,
    video_resolver,
)
from lightly_studio.transport import active_transport
from tests.helpers_resolvers import count_sample_embeddings
from tests.resolvers.video.helpers import VideoStub, create_video, create_video_file


def _count_sample_embeddings(session: Session, collection_id: UUID) -> int:
    """Return the number of embeddings stored for a collection's default model.

    A collection with no default model has no embeddings, so this returns 0.
    """
    model_id = collection_embedding_model_resolver.get_default_by_collection_id(
        session=session,
        collection_id=collection_id,
    )
    if model_id is None:
        return 0
    return len(
        sample_embedding_resolver.get_all_by_collection_id(
            session=session,
            collection_id=collection_id,
            embedding_model_id=model_id,
        )
    )


@pytest.mark.usefixtures("patch_collection")
def test_frame_embeddings_survive_hardware_download_failure(
    mocker: MockerFixture, tmp_path: Path
) -> None:
    path = create_video_file(output_path=tmp_path / "video.mp4", num_frames=5, fps=2)
    with av.open(str(path)) as container:
        stream = container.streams.video[0]
        frames = list(container.decode(stream))
        hardware = mocker.MagicMock()
        hardware.streams.video = [
            mocker.Mock(
                width=stream.width,
                height=stream.height,
                duration=stream.duration,
                time_base=stream.time_base,
                average_rate=stream.average_rate,
                codec_context=mocker.Mock(is_hwaccel=True),
            )
        ]
        failed_frame = mocker.Mock()
        failed_frame.format.components = ()
        failed_frame.reformat.side_effect = av.FFmpegError(1, "hardware download failed")
        hardware.decode.return_value = iter([frames[0], frames[1], failed_frame])
        mocker.patch.object(video_reader, "_open_hardware", return_value=hardware)
        mocker.patch.object(add_videos, "SAMPLE_BATCH_SIZE", 1)

        dataset = VideoDataset.create(name="test_dataset")
        dataset.add_videos_from_path(path=path, embed=False, target_fps=1)

    failed_frame.reformat.assert_called_once()
    session = db_manager.persistent_session()
    frames_id = collection_resolver.get_or_create_child_collection(
        session=session, collection_id=dataset.collection_id, sample_type=SampleType.VIDEO_FRAME
    )
    stored = video_frame_resolver.get_all_by_collection_id(
        session=session, collection_id=frames_id
    ).samples
    assert sorted((f.frame_number, f.frame_timestamp_pts) for f in stored) == [
        (i, frames[i].pts) for i in (0, 2, 4)
    ]
    assert _count_sample_embeddings(session=session, collection_id=frames_id) == 3


class TestDataset:
    @pytest.mark.usefixtures("both_transports")
    def test_query(self, db_session: Session) -> None:
        dataset = VideoDataset.create(name="test_dataset")
        for path, width, duration_s in [
            ("/a.mp4", 10, 2.0),
            ("/b.mp4", 20, 1.0),
            ("/c.mp4", 30, 3.0),
            ("/d.mp4", 40, 4.0),
        ]:
            create_video(
                session=db_session,
                collection_id=dataset.collection_id,
                video=VideoStub(path=path, width=width, duration_s=duration_s),
            )

        dataset.match(VideoSampleField.width < 35).add_tag("narrow")
        dataset.query().split({"train": 3, "val": 1})
        narrow = dataset.match(VideoSampleField.tags.contains("narrow")).order_by(
            OrderByField(VideoSampleField.duration_s)
        )[1:]

        assert [video.file_name for video in dataset] == ["a.mp4", "b.mp4", "c.mp4", "d.mp4"]
        assert [video.file_name for video in narrow] == ["a.mp4", "c.mp4"]
        train = dataset.match(VideoSampleField.tags.contains("train")).to_list()
        assert len(train) == 3

    @pytest.mark.usefixtures("both_transports")
    def test_query_sampling(self, db_session: Session) -> None:
        dataset = VideoDataset.create(name="test_dataset")
        for path in ["/a.mp4", "/b.mp4", "/c.mp4"]:
            create_video(
                session=db_session,
                collection_id=dataset.collection_id,
                video=VideoStub(path=path),
            )
        for video, weight in zip(dataset, [0.0, 1.0, 0.0]):
            video.metadata["weight"] = weight

        dataset.query().sampling().metadata_weighting(
            n_samples_to_select=1, sampling_result_tag_name="selected", metadata_key="weight"
        )

        assert [video.file_name for video in dataset if "selected" in video.tags] == ["b.mp4"]

    @pytest.mark.usefixtures("both_transports")
    def test_add_annotations_from_activitynet(self, db_session: Session, tmp_path: Path) -> None:
        dataset = VideoDataset.create(name="test_dataset")
        create_video(
            session=db_session,
            collection_id=dataset.collection_id,
            video=VideoStub(path="/run.mp4", duration_s=30.0),
        )
        run = {
            "duration": 30.0,
            "subset": "training",
            "annotations": [{"label": "Running", "segment": [1.0, 5.5]}],
        }
        annotations_json = tmp_path / "activitynet.json"
        annotations_json.write_text(json.dumps({"database": {"run": run}}))

        dataset.add_annotations_from_activitynet(annotations_json=annotations_json)

        (video,) = dataset
        (annotation,) = video.annotations
        assert annotation.class_name == "Running"
        assert (annotation.start_time_s, annotation.end_time_s) == (1.0, 5.5)

    @pytest.mark.usefixtures("both_transports")
    def test_dataset_add_videos_from_path__valid(
        self,
        db_session: Session,
        tmp_path: Path,
        mocker: MockerFixture,
    ) -> None:
        open_hardware = mocker.patch.object(video_reader, "_open_hardware", return_value=None)
        create_video_file(
            output_path=tmp_path / "test_video_1.mp4",
            width=640,
            height=480,
            num_frames=30,
            fps=2,
        )
        create_video_file(
            output_path=tmp_path / "test_video_0.mp4",
            width=640,
            height=480,
            num_frames=30,
            fps=2,
        )

        dataset = VideoDataset.create(name="test_dataset")
        dataset.add_videos_from_path(path=tmp_path)

        assert open_hardware.call_count == 2
        # Verify frames are in the database
        videos = video_resolver.get_all_by_collection_id(
            session=db_session,
            collection_id=dataset.collection_id,
        ).samples
        assert len(videos) == 2
        assert {s.file_name for s in videos} == {
            "test_video_1.mp4",
            "test_video_0.mp4",
        }
        # Check that embeddings were created
        model_id = collection_embedding_model_resolver.get_default_by_collection_id(
            session=db_session,
            collection_id=dataset.collection_id,
        )
        assert model_id is not None
        embeddings = sample_embedding_resolver.get_all_by_collection_id(
            session=db_session,
            collection_id=dataset.collection_id,
            embedding_model_id=model_id,
        )
        assert len(embeddings) == 2

    @pytest.mark.usefixtures("patch_collection")
    def test_dataset_add_videos_from_path__relative_path(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        mocker: MockerFixture,
    ) -> None:
        dataset = VideoDataset.create(name="test_dataset")
        transport = mocker.Mock()
        mocker.patch.object(active_transport._active, "transport", transport)
        monkeypatch.chdir(tmp_path)

        dataset.add_videos_from_path(path="videos", embed=False)

        transport.ingestion.add_videos_from_path.assert_called_once_with(
            collection_id=dataset.collection_id,
            path=(tmp_path / "videos").as_posix(),
            allowed_extensions=None,
            num_decode_threads=None,
            use_hardware_decoder=True,
            embed=False,
            embed_frames=True,
            target_fps=None,
            limit=None,
        )

    @pytest.mark.usefixtures("both_transports")
    def test_dataset_add_videos_from_path__tracks_ingest(
        self,
        mocker: MockerFixture,
        tmp_path: Path,
    ) -> None:
        mock_track = mocker.patch.object(tracking, "track")
        open_hardware = mocker.spy(video_reader, "_open_hardware")
        create_video_file(
            output_path=tmp_path / "test_video.mp4", width=64, height=48, num_frames=2, fps=2
        )

        dataset = VideoDataset.create(name="test_dataset")
        dataset.add_videos_from_path(
            path=tmp_path, embed=False, embed_frames=False, use_hardware_decoder=False
        )

        open_hardware.assert_not_called()
        mock_track.assert_called_once_with(
            event="samples_ingested",
            properties={
                "source": "local",
                "sample_type": "video",
                "format": "folder",
                "use_hardware_decoder": False,
            },
        )

    @pytest.mark.usefixtures("both_transports")
    @pytest.mark.parametrize(
        ("embed", "embed_frames", "expected_video_embeddings", "expected_frame_embeddings"),
        [
            pytest.param(False, False, 0, 0, id="embed_neither"),
            pytest.param(True, False, 1, 0, id="embed_videos_only"),
            pytest.param(False, True, 0, 3, id="embed_frames_only"),
            pytest.param(True, True, 1, 3, id="embed_both"),
        ],
    )
    def test_dataset_add_videos_from_path__embed_combinations(  # noqa: PLR0913
        self,
        db_session: Session,
        tmp_path: Path,
        embed: bool,
        embed_frames: bool,
        expected_video_embeddings: int,
        expected_frame_embeddings: int,
    ) -> None:
        create_video_file(
            output_path=tmp_path / "test_video.mp4",
            width=640,
            height=480,
            num_frames=3,
            fps=1,
        )

        dataset = VideoDataset.create(name="test_dataset")
        dataset.add_videos_from_path(path=tmp_path, embed=embed, embed_frames=embed_frames)

        frames_collection_id = collection_resolver.get_or_create_child_collection(
            session=db_session,
            collection_id=dataset.collection_id,
            sample_type=SampleType.VIDEO_FRAME,
        )
        frame_samples = video_frame_resolver.get_all_by_collection_id(
            session=db_session,
            collection_id=frames_collection_id,
        ).samples
        assert len(frame_samples) == 3

        assert (
            _count_sample_embeddings(session=db_session, collection_id=dataset.collection_id)
            == expected_video_embeddings
        )
        assert (
            _count_sample_embeddings(session=db_session, collection_id=frames_collection_id)
            == expected_frame_embeddings
        )

    @pytest.mark.usefixtures("both_transports")
    def test_dataset_add_videos_from_path__rerun_embeds_videos_without_embedding(
        self,
        db_session: Session,
        tmp_path: Path,
    ) -> None:
        create_video_file(output_path=tmp_path / "a.mp4", width=16, height=16, num_frames=2)
        create_video_file(output_path=tmp_path / "b.mp4", width=16, height=16, num_frames=2)
        dataset = VideoDataset.create(name="test_dataset")
        # A run with embed=False leaves the videos as an ingestion interrupted before embedding
        dataset.add_videos_from_path(path=tmp_path, embed=False, embed_frames=False)

        dataset.add_videos_from_path(path=tmp_path, embed=True, embed_frames=False)
        dataset.add_videos_from_path(path=tmp_path, embed=True, embed_frames=False)

        videos = video_resolver.get_all_by_collection_id(
            session=db_session, collection_id=dataset.collection_id
        ).samples
        assert len(videos) == 2
        for video in videos:
            assert count_sample_embeddings(session=db_session, sample_id=video.sample_id) == 1

    @pytest.mark.usefixtures("both_transports")
    def test_dataset_add_videos_from_path__rerun_embeds_videos_with_existing_default_model(
        self,
        db_session: Session,
        tmp_path: Path,
    ) -> None:
        create_video_file(output_path=tmp_path / "a.mp4", width=16, height=16, num_frames=2)
        dataset = VideoDataset.create(name="test_dataset")
        dataset.add_videos_from_path(path=tmp_path, embed=True, embed_frames=False)
        create_video_file(output_path=tmp_path / "b.mp4", width=16, height=16, num_frames=2)
        dataset.add_videos_from_path(path=tmp_path, embed=False, embed_frames=False)

        dataset.add_videos_from_path(path=tmp_path, embed=True, embed_frames=False)

        videos = video_resolver.get_all_by_collection_id(
            session=db_session, collection_id=dataset.collection_id
        ).samples
        assert len(videos) == 2
        for video in videos:
            assert count_sample_embeddings(session=db_session, sample_id=video.sample_id) == 1

    @pytest.mark.usefixtures("both_transports")
    def test_dataset_add_videos_from_path__frames_added_later_use_the_video_space(
        self,
        db_session: Session,
        tmp_path: Path,
        mocker: MockerFixture,
    ) -> None:
        registry = EmbedderRegistry()
        # A registration sets the video bootstrap only. The frames have the built-in bootstrap.
        registry.register(
            embedder=RandomEmbedder(dimension=3), bootstrap_for={Capability.VIDEO_PATH}
        )
        mocker.patch.object(embedder_registry, "get_registry", return_value=registry)
        # No built-in model loads in this test
        mocker.patch.object(embedder_registry, "_load_builtin_embedder", return_value=None)
        create_video_file(
            output_path=tmp_path / "first" / "a.mp4", width=16, height=16, num_frames=3, fps=1
        )
        create_video_file(
            output_path=tmp_path / "second" / "b.mp4", width=16, height=16, num_frames=3, fps=1
        )
        dataset = VideoDataset.create(name="test_dataset")
        dataset.add_videos_from_path(path=tmp_path / "first", embed=True, embed_frames=False)

        dataset.add_videos_from_path(path=tmp_path / "second", embed=True, embed_frames=True)

        # The frames take the space of the videos, because the videos got a default first
        frames_collection_id = collection_resolver.get_or_create_child_collection(
            session=db_session,
            collection_id=dataset.collection_id,
            sample_type=SampleType.VIDEO_FRAME,
        )
        frame_model = collection_embedding_model_resolver.get_default_model_by_collection_id(
            session=db_session, collection_id=frames_collection_id
        )
        assert frame_model is not None
        assert frame_model.name == "random_model"
        assert _count_sample_embeddings(session=db_session, collection_id=frames_collection_id) == 3

    @pytest.mark.usefixtures("both_transports")
    def test_dataset_add_videos_from_path__limit(
        self,
        db_session: Session,
        tmp_path: Path,
    ) -> None:
        create_video_file(
            output_path=tmp_path / "test_video_0.mp4", width=640, height=480, num_frames=30, fps=2
        )
        create_video_file(
            output_path=tmp_path / "test_video_1.mp4", width=640, height=480, num_frames=30, fps=2
        )

        dataset = VideoDataset.create(name="test_dataset")
        dataset.add_videos_from_path(path=tmp_path, limit=1, embed=False, embed_frames=False)

        videos = video_resolver.get_all_by_collection_id(
            session=db_session,
            collection_id=dataset.collection_id,
        ).samples
        assert len(videos) == 1

    @pytest.mark.usefixtures("both_transports")
    @pytest.mark.parametrize("limit", [0, -1])
    def test_dataset_add_videos_from_path__invalid_limit_raises(
        self,
        tmp_path: Path,
        limit: int,
    ) -> None:
        dataset = VideoDataset.create(name="test_dataset")
        with pytest.raises(ValueError, match="limit must be greater than 0"):
            dataset.add_videos_from_path(path=tmp_path, limit=limit)

    @pytest.mark.usefixtures("both_transports")
    def test_dataset_add_videos_from_path__fps_subsamples(
        self,
        db_session: Session,
        tmp_path: Path,
    ) -> None:
        create_video_file(
            output_path=tmp_path / "test_video.mp4",
            width=640,
            height=480,
            num_frames=30,
            fps=30,
        )

        dataset = VideoDataset.create(name="test_dataset")
        dataset.add_videos_from_path(path=tmp_path, target_fps=10, embed=False, embed_frames=False)

        # The video-level fps remains the original source rate.
        videos = video_resolver.get_all_by_collection_id(
            session=db_session,
            collection_id=dataset.collection_id,
        ).samples
        assert len(videos) == 1
        assert videos[0].fps == 30.0

        # Only a subset of frames is kept, with their original frame numbers preserved.
        frames_collection_id = collection_resolver.get_or_create_child_collection(
            session=db_session,
            collection_id=dataset.collection_id,
            sample_type=SampleType.VIDEO_FRAME,
        )
        frames = video_frame_resolver.get_all_by_collection_id(
            session=db_session,
            collection_id=frames_collection_id,
        ).samples
        assert [frame.frame_number for frame in frames] == [0, 3, 6, 9, 12, 15, 18, 21, 24, 27]

    @pytest.mark.usefixtures("both_transports")
    @pytest.mark.parametrize("target_fps", [0, -5])
    def test_dataset_add_videos_from_path__invalid_fps_raises(
        self,
        tmp_path: Path,
        target_fps: float,
    ) -> None:
        dataset = VideoDataset.create(name="test_dataset")
        with pytest.raises(ValueError, match="target_fps must be greater than 0"):
            dataset.add_videos_from_path(path=tmp_path, target_fps=target_fps)

    @pytest.mark.usefixtures("both_transports")
    def test_add_videos_from_youtube_vis__object_detection(
        self,
        db_session: Session,
        tmp_path: Path,
    ) -> None:
        # Create a video file.
        create_video_file(
            output_path=tmp_path / "video_001.mp4",
            width=640,
            height=480,
            num_frames=2,
            fps=1,
        )

        # Create a YouTube-VIS style annotations JSON.
        annotations = {
            "info": {"description": "Test dataset"},
            "categories": [
                {"id": 1, "name": "cat"},
                {"id": 2, "name": "dog"},
            ],
            "videos": [
                {
                    "id": 1,
                    "file_names": ["video_001/00000.jpg", "video_001/00001.jpg"],
                    "width": 640,
                    "height": 480,
                    "length": 2,
                }
            ],
            "annotations": [
                {
                    "id": 1,
                    "video_id": 1,
                    "category_id": 1,
                    "bboxes": [[10.0, 20.0, 30.0, 40.0], [15.0, 25.0, 35.0, 45.0]],
                    "areas": [1200.0, 1575.0],
                },
            ],
        }
        annotations_path = tmp_path / "annotations.json"
        annotations_path.write_text(json.dumps(annotations))

        dataset = VideoDataset.create(name="test_dataset")
        dataset.add_videos_from_youtube_vis(
            annotations_json=annotations_path,
            videos_path=tmp_path,
            annotation_type=AnnotationType.OBJECT_DETECTION,
            embed=False,
            embed_frames=False,
        )

        # Verify videos are in the database.
        videos = video_resolver.get_all_by_collection_id(
            session=db_session,
            collection_id=dataset.collection_id,
        ).samples
        assert len(videos) == 1
        assert videos[0].file_name == "video_001.mp4"

        # Verify annotations were created.
        all_annotations = annotation_resolver.get_all(db_session).annotations
        assert len(all_annotations) == 2
        assert all(a.annotation_type == "object_detection" for a in all_annotations)
        frame_numbers = _frame_numbers(session=db_session)
        boxes = {
            frame_numbers[a.parent_sample_id]: (d.x, d.y, d.width, d.height)
            for a in all_annotations
            if (d := a.object_detection_details) is not None
        }
        assert boxes == {0: (10, 20, 30, 40), 1: (15, 25, 35, 45)}

        [track] = db_session.exec(select(ObjectTrackTable)).all()
        assert (track.object_track_number, track.dataset_id) == (1, dataset.dataset_id)
        assert {a.object_track_id for a in all_annotations} == {track.object_track_id}

    @pytest.mark.usefixtures("both_transports")
    def test_add_videos_from_youtube_vis__limit(
        self,
        db_session: Session,
        tmp_path: Path,
    ) -> None:
        for video_name in ["video_001", "video_002"]:
            create_video_file(
                output_path=tmp_path / f"{video_name}.mp4",
                width=640,
                height=480,
                num_frames=2,
                fps=1,
            )

        annotations = {
            "info": {"description": "Test dataset"},
            "categories": [{"id": 1, "name": "cat"}],
            "videos": [
                {
                    "id": video_id,
                    "file_names": [f"{video_name}/00000.jpg", f"{video_name}/00001.jpg"],
                    "width": 640,
                    "height": 480,
                    "length": 2,
                }
                for video_id, video_name in [(1, "video_001"), (2, "video_002")]
            ],
            "annotations": [
                {
                    "id": video_id,
                    "video_id": video_id,
                    "category_id": 1,
                    "bboxes": [[10.0, 20.0, 30.0, 40.0], [15.0, 25.0, 35.0, 45.0]],
                    "areas": [1200.0, 1575.0],
                }
                for video_id in [1, 2]
            ],
        }
        annotations_path = tmp_path / "annotations.json"
        annotations_path.write_text(json.dumps(annotations))

        dataset = VideoDataset.create(name="test_dataset")
        dataset.add_videos_from_youtube_vis(
            annotations_json=annotations_path,
            videos_path=tmp_path,
            annotation_type=AnnotationType.OBJECT_DETECTION,
            embed=False,
            embed_frames=False,
            limit=1,
        )

        # Only the first video from the annotations file is loaded.
        videos = video_resolver.get_all_by_collection_id(
            session=db_session,
            collection_id=dataset.collection_id,
        ).samples
        assert len(videos) == 1
        assert videos[0].file_name == "video_001.mp4"

        # Annotations of the video beyond the limit are skipped.
        all_annotations = annotation_resolver.get_all(db_session).annotations
        assert len(all_annotations) == 2

    @pytest.mark.usefixtures("both_transports")
    def test_add_videos_from_youtube_vis__segmentation_mask(
        self,
        db_session: Session,
        tmp_path: Path,
    ) -> None:
        # Create a video file.
        create_video_file(
            output_path=tmp_path / "video_001.mp4",
            width=4,
            height=4,
            num_frames=2,
            fps=1,
        )

        # Create a YouTube-VIS style annotations JSON with segmentation.
        annotations = {
            "info": {"description": "Test dataset"},
            "categories": [
                {"id": 1, "name": "cat"},
            ],
            "videos": [
                {
                    "id": 1,
                    "file_names": ["video_001/00000.jpg", "video_001/00001.jpg"],
                    "width": 4,
                    "height": 4,
                    "length": 2,
                }
            ],
            "annotations": [
                {
                    "id": 1,
                    "video_id": 1,
                    "category_id": 1,
                    "segmentations": [
                        [[0, 0, 1, 1, 2, 1]],
                        {"counts": [0, 1, 15], "size": [4, 4]},
                    ],
                    "bboxes": [[1.0, 1.0, 1.0, 1.0], [2.0, 2.0, 2.0, 2.0]],
                    "areas": [4.0, 4.0],
                },
            ],
        }
        annotations_path = tmp_path / "annotations.json"
        annotations_path.write_text(json.dumps(annotations))

        dataset = VideoDataset.create(name="test_dataset")
        dataset.add_videos_from_youtube_vis(
            annotations_json=annotations_path,
            videos_path=tmp_path,
            annotation_type=AnnotationType.SEGMENTATION_MASK,
            embed=False,
            embed_frames=False,
        )

        # Verify videos are in the database.
        videos = video_resolver.get_all_by_collection_id(
            session=db_session,
            collection_id=dataset.collection_id,
        ).samples
        assert len(videos) == 1

        # Verify annotations were created.
        all_annotations = annotation_resolver.get_all(db_session).annotations
        assert len(all_annotations) == 2
        assert all(a.annotation_type == "segmentation_mask" for a in all_annotations)
        frame_numbers = _frame_numbers(session=db_session)
        masks = {
            frame_numbers[a.parent_sample_id]: d.segmentation_mask
            for a in all_annotations
            if (d := a.segmentation_details) is not None
        }
        # A polygon has only a bounding box.
        assert masks == {0: None, 1: [0, 1, 15]}

        [track] = db_session.exec(select(ObjectTrackTable)).all()
        assert (track.object_track_number, track.dataset_id) == (1, dataset.dataset_id)
        assert {a.object_track_id for a in all_annotations} == {track.object_track_id}

    @pytest.mark.usefixtures("both_transports")
    def test_add_videos_from_youtube_vis__more_frames_than_one_page(
        self, db_session: Session, tmp_path: Path, mocker: MockerFixture
    ) -> None:
        mocker.patch.object(transport_query, "DEFAULT_PAGE_SIZE", 2)
        create_video_file(output_path=tmp_path / "video_001.mp4", num_frames=5, fps=1)
        annotations_path = tmp_path / "annotations.json"
        _write_boxes(path=annotations_path, video_name="video_001", x_by_frame=[1, 2, 3, 4, 5])

        dataset = VideoDataset.create(name="test_dataset")
        dataset.add_videos_from_youtube_vis(
            annotations_json=annotations_path,
            videos_path=tmp_path,
            embed=False,
            embed_frames=False,
        )

        frame_numbers = _frame_numbers(session=db_session)
        annotations = annotation_resolver.get_all(db_session).annotations
        assert sorted(
            (frame_numbers[a.parent_sample_id], d.x)
            for a in annotations
            if (d := a.object_detection_details) is not None
        ) == [(0, 1), (1, 2), (2, 3), (3, 4), (4, 5)]

    @pytest.mark.usefixtures("both_transports")
    def test_add_videos_from_youtube_vis__relative_path(
        self,
        db_session: Session,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        mocker: MockerFixture,
    ) -> None:
        (tmp_path / "videos").mkdir()
        video_path = tmp_path / "videos" / "video_001.mp4"
        create_video_file(output_path=video_path, num_frames=2, fps=1)
        _write_boxes(path=tmp_path / "annotations.json", video_name="video_001", x_by_frame=[1, 2])
        monkeypatch.chdir(tmp_path)
        add_videos_spy = mocker.spy(active_transport.get_transport().ingestion, "add_videos")

        dataset = VideoDataset.create(name="test_dataset")
        dataset.add_videos_from_youtube_vis(
            annotations_json="annotations.json",
            videos_path="videos",
            embed=False,
            embed_frames=False,
        )

        # The server can have a different working directory, so the client sends absolute paths.
        assert add_videos_spy.call_args.kwargs["paths"] == [str(video_path)]
        [video] = video_resolver.get_all_by_collection_id(
            session=db_session, collection_id=dataset.collection_id
        ).samples
        assert add_videos_spy.spy_return == {video.file_path_abs: video.sample_id}
        assert len(annotation_resolver.get_all(db_session).annotations) == 2

    @pytest.mark.usefixtures("both_transports")
    def test_add_videos_from_youtube_vis__cloud_path(
        self,
        db_session: Session,
        tmp_path: Path,
        mocker: MockerFixture,
    ) -> None:
        local_video_path = tmp_path / "video_001.mp4"
        create_video_file(output_path=local_video_path, num_frames=2, fps=1)
        videos_path = f"memory://videos_{uuid.uuid4().hex}"
        video_path = f"{videos_path}/video_001.mp4"
        filesystem, filesystem_path = fsspec.core.url_to_fs(url=video_path)
        filesystem.pipe_file(path=filesystem_path, value=local_video_path.read_bytes())
        _write_boxes(path=tmp_path / "annotations.json", video_name="video_001", x_by_frame=[1, 2])
        # The memory filesystem lists paths without the protocol, a cloud filesystem keeps it.
        mocker.patch.object(add_videos, "collect_video_file_paths", return_value=[video_path])
        mocker.patch.object(
            media_path, "_ALLOWED_PROTOCOLS", {*media_path._ALLOWED_PROTOCOLS, "memory"}
        )

        dataset = VideoDataset.create(name="test_dataset")
        dataset.add_videos_from_youtube_vis(
            annotations_json=tmp_path / "annotations.json",
            videos_path=videos_path,
            embed=False,
            embed_frames=False,
        )

        [video] = video_resolver.get_all_by_collection_id(
            session=db_session, collection_id=dataset.collection_id
        ).samples
        assert video.file_path_abs == video_path
        all_annotations = annotation_resolver.get_all(db_session).annotations
        assert sorted(
            d.x for a in all_annotations if (d := a.object_detection_details) is not None
        ) == [1, 2]

    def test_add_videos_from_youtube_vis__multiple_videos_same_stem(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
    ) -> None:
        # Create two video files with the same stem but different extensions,
        # plus one additional video with a different stem.
        create_video_file(
            output_path=tmp_path / "video_001.mp4",
            width=640,
            height=480,
            num_frames=2,
            fps=1,
        )
        create_video_file(
            output_path=tmp_path / "video_001.mov",
            width=640,
            height=480,
            num_frames=2,
            fps=1,
        )
        create_video_file(
            output_path=tmp_path / "video_002.mp4",
            width=640,
            height=480,
            num_frames=3,
            fps=1,
        )

        # Create annotations
        annotations = {
            "info": {"description": "Test dataset"},
            "categories": [{"id": 1, "name": "cat"}],
            "videos": [
                {
                    "id": 1,
                    "file_names": ["video_001/00000.jpg", "video_001/00001.jpg"],
                    "width": 640,
                    "height": 480,
                    "length": 2,
                },
                {
                    "id": 2,
                    "file_names": [
                        "video_002/00000.jpg",
                        "video_002/00001.jpg",
                        "video_002/00002.jpg",
                    ],
                    "width": 640,
                    "height": 480,
                    "length": 3,
                },
            ],
            "annotations": [],
        }
        annotations_path = tmp_path / "annotations.json"
        annotations_path.write_text(json.dumps(annotations))

        dataset = VideoDataset.create(name="test_dataset")
        with pytest.raises(ValueError, match="Duplicate video path"):
            dataset.add_videos_from_youtube_vis(
                annotations_json=annotations_path,
                videos_path=tmp_path,
                annotation_type=AnnotationType.OBJECT_DETECTION,
                embed=False,
                embed_frames=False,
            )

    @pytest.mark.usefixtures("both_transports")
    def test_add_videos_from_youtube_vis__with_embedding(
        self,
        db_session: Session,
        tmp_path: Path,
    ) -> None:
        # Create a video file.
        create_video_file(
            output_path=tmp_path / "video_001.mp4",
            width=640,
            height=480,
            num_frames=2,
            fps=1,
        )

        # Create a YouTube-VIS style annotations JSON.
        annotations = {
            "info": {"description": "Test dataset"},
            "categories": [{"id": 1, "name": "cat"}],
            "videos": [
                {
                    "id": 1,
                    "file_names": ["video_001/00000.jpg", "video_001/00001.jpg"],
                    "width": 640,
                    "height": 480,
                    "length": 2,
                }
            ],
            "annotations": [
                {
                    "id": 1,
                    "video_id": 1,
                    "category_id": 1,
                    "bboxes": [[10.0, 20.0, 30.0, 40.0], None],
                    "areas": [1200.0, None],
                },
            ],
        }
        annotations_path = tmp_path / "annotations.json"
        annotations_path.write_text(json.dumps(annotations))

        dataset = VideoDataset.create(name="test_dataset")
        dataset.add_videos_from_youtube_vis(
            annotations_json=annotations_path,
            videos_path=tmp_path,
            annotation_type=AnnotationType.OBJECT_DETECTION,
            embed=True,
        )

        # Verify embeddings were created
        [video] = video_resolver.get_all_by_collection_id(
            session=db_session, collection_id=dataset.collection_id
        ).samples
        assert count_sample_embeddings(session=db_session, sample_id=video.sample_id) == 1

    @pytest.mark.usefixtures("both_transports")
    def test_add_videos_from_youtube_vis__rerun_embeds_videos_without_embedding(
        self,
        db_session: Session,
        tmp_path: Path,
    ) -> None:
        create_video_file(
            output_path=tmp_path / "video_001.mp4", width=16, height=16, num_frames=2, fps=1
        )
        annotations = {
            "categories": [{"id": 1, "name": "cat"}],
            "videos": [
                {
                    "id": 1,
                    "file_names": ["video_001/00000.jpg", "video_001/00001.jpg"],
                    "width": 16,
                    "height": 16,
                    "length": 2,
                }
            ],
            "annotations": [],
        }
        annotations_path = tmp_path / "annotations.json"
        annotations_path.write_text(json.dumps(annotations))
        dataset = VideoDataset.create(name="test_dataset")
        # A run with embed=False leaves the video as an ingestion interrupted before embedding
        for embed in [False, True, True]:
            dataset.add_videos_from_youtube_vis(
                annotations_json=annotations_path,
                videos_path=tmp_path,
                embed=embed,
                embed_frames=False,
            )

        [video] = video_resolver.get_all_by_collection_id(
            session=db_session, collection_id=dataset.collection_id
        ).samples
        assert count_sample_embeddings(session=db_session, sample_id=video.sample_id) == 1

    def test_add_videos_from_youtube_vis__invalid_file(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
    ) -> None:
        dataset = VideoDataset.create(name="test_dataset")

        # Test with non-existent file.
        with pytest.raises(FileNotFoundError, match="YouTube-VIS annotations json file not found"):
            dataset.add_videos_from_youtube_vis(
                annotations_json=tmp_path / "nonexistent.json",
                videos_path=tmp_path,
            )

        # Test with non-JSON file.
        non_json_file = tmp_path / "annotations.txt"
        non_json_file.write_text("not a json file")
        with pytest.raises(FileNotFoundError, match="YouTube-VIS annotations json file not found"):
            dataset.add_videos_from_youtube_vis(
                annotations_json=non_json_file,
                videos_path=tmp_path,
            )

    def test_add_videos_from_youtube_vis__invalid_annotation_type(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
    ) -> None:
        # Create a minimal JSON file.
        annotations_path = tmp_path / "annotations.json"
        annotations_path.write_text(
            json.dumps({"info": {}, "categories": [], "videos": [], "annotations": []})
        )

        dataset = VideoDataset.create(name="test_dataset")

        with pytest.raises(ValueError, match="Invalid annotation type"):
            dataset.add_videos_from_youtube_vis(
                annotations_json=annotations_path,
                videos_path=tmp_path,
                annotation_type=AnnotationType.CLASSIFICATION,
            )


def _frame_numbers(session: Session) -> dict[UUID, int]:
    """Get the frame number of each video frame by sample ID."""
    return {frame.sample_id: frame.frame_number for frame in session.exec(select(VideoFrameTable))}


def _write_boxes(path: Path, video_name: str, x_by_frame: Sequence[int]) -> None:
    """Write a YouTube-VIS file with one object that has a box in each frame of one video."""
    annotations = {
        "info": {"description": "Test dataset"},
        "categories": [{"id": 1, "name": "cat"}],
        "videos": [
            {
                "id": 1,
                "file_names": [f"{video_name}/{i:05d}.jpg" for i in range(len(x_by_frame))],
                "width": 640,
                "height": 480,
                "length": len(x_by_frame),
            }
        ],
        "annotations": [
            {
                "id": 1,
                "video_id": 1,
                "category_id": 1,
                "bboxes": [[x, 20, 30, 40] for x in x_by_frame],
                "areas": [1200] * len(x_by_frame),
            }
        ],
    }
    path.write_text(json.dumps(annotations))
