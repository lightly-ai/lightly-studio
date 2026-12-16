from __future__ import annotations

import contextlib
from pathlib import Path
from uuid import UUID

import pytest
from PIL import Image
from pydantic import JsonValue
from pytest_mock import MockerFixture
from sqlmodel import Session

from lightly_studio.core.mcap.component_spec import McapComponentSpec
from lightly_studio.core.mcap.mcap_dataset import McapDataset
from lightly_studio.database import db_manager
from lightly_studio.jobs import ingestion_jobs
from lightly_studio.models.collection import SampleType
from lightly_studio.models.mcap_group_component_definition import McapDataType
from lightly_studio.resolvers import (
    image_resolver,
    recording_resolver,
    tag_resolver,
    video_resolver,
)
from lightly_studio.transport.local.local_ingestion_transport import LocalIngestionTransport
from tests.core.mcap import helpers as mcap_helpers
from tests.helpers_resolvers import count_sample_embeddings, create_collection, create_image
from tests.resolvers.video.helpers import create_video_file

MCAP_COMPONENTS = [
    McapComponentSpec(
        name="pcl_front",
        mcap_data_type=McapDataType.POINT_CLOUD,
        topic=mcap_helpers.LIDAR_POINTS_TOPIC,
        frame_id=mcap_helpers.LIDAR_FRAME_ID,
    ),
]
MCAP_COMPONENTS_JSON: list[JsonValue] = [
    {
        "name": "pcl_front",
        "mcap_data_type": "point_cloud",
        "topic": mcap_helpers.LIDAR_POINTS_TOPIC,
        "frame_id": mcap_helpers.LIDAR_FRAME_ID,
    }
]


@pytest.fixture
def mcap_job_session(persistent_session: Session, mocker: MockerFixture) -> Session:
    """The session that the jobs open. `McapDataset.create` writes through the same session."""
    mocker.patch.object(
        db_manager, "session", return_value=contextlib.nullcontext(persistent_session)
    )
    return persistent_session


@pytest.fixture
def job_session(
    db_session: Session,
    patch_collection: None,  # noqa: ARG001
    mocker: MockerFixture,
) -> Session:
    """The session that the jobs open. DuckDB has one connection, so it is the test session."""
    mocker.patch.object(db_manager, "session", return_value=contextlib.nullcontext(db_session))
    return db_session


def test_add_images_from_path(job_session: Session, tmp_path: Path) -> None:
    collection_id = create_collection(session=job_session).collection_id
    _create_images(image_paths=[tmp_path / "image1.jpg", tmp_path / "cats" / "image2.png"])

    result = ingestion_jobs.add_images_from_path(
        job_input={"collection_id": str(collection_id), "path": str(tmp_path), "tag_depth": 1},
        _report_progress=_no_progress,
    )

    assert result is None
    images = image_resolver.get_all_by_collection_id(
        session=job_session, collection_id=collection_id
    ).samples
    assert sorted(image.file_name for image in images) == ["image1.jpg", "image2.png"]
    assert all(
        count_sample_embeddings(session=job_session, sample_id=image.sample_id) == 1
        for image in images
    )
    tags = tag_resolver.get_all_by_collection_id(session=job_session, collection_id=collection_id)
    assert [tag.name for tag in tags] == ["cats"]


def test_add_images_from_path__no_embed(job_session: Session, tmp_path: Path) -> None:
    collection_id = create_collection(session=job_session).collection_id
    _create_images(image_paths=[tmp_path / "image1.jpg"])

    ingestion_jobs.add_images_from_path(
        job_input={"collection_id": str(collection_id), "path": str(tmp_path), "embed": False},
        _report_progress=_no_progress,
    )

    images = image_resolver.get_all_by_collection_id(
        session=job_session, collection_id=collection_id
    ).samples
    assert len(images) == 1
    assert count_sample_embeddings(session=job_session, sample_id=images[0].sample_id) == 0


def test_add_images_from_path__missing_path(job_session: Session, tmp_path: Path) -> None:
    collection_id = create_collection(session=job_session).collection_id

    with pytest.raises(ValueError, match=r"^Path does not exist: .*missing$"):
        ingestion_jobs.add_images_from_path(
            job_input={"collection_id": str(collection_id), "path": str(tmp_path / "missing")},
            _report_progress=_no_progress,
        )


def test_add_images_from_path__negative_tag_depth(job_session: Session, tmp_path: Path) -> None:
    collection_id = create_collection(session=job_session).collection_id

    with pytest.raises(ValueError, match=r"^tag_depth must be non-negative, got -1\.$"):
        ingestion_jobs.add_images_from_path(
            job_input={"collection_id": str(collection_id), "path": str(tmp_path), "tag_depth": -1},
            _report_progress=_no_progress,
        )


def test_add_images_from_path__http_url() -> None:
    with pytest.raises(
        ValueError, match=r"^Path is not on the server or in a cloud bucket: http://host/a\.png$"
    ):
        ingestion_jobs.add_images_from_path(
            job_input={
                "collection_id": str(UUID(int=1)),
                "path": "http://host/a.png",
            },
            _report_progress=_no_progress,
        )


def test_add_videos_from_path(job_session: Session, tmp_path: Path) -> None:
    collection_id = create_collection(
        session=job_session, sample_type=SampleType.VIDEO
    ).collection_id
    create_video_file(output_path=tmp_path / "video1.mp4", width=16, height=16, num_frames=2)

    result = ingestion_jobs.add_videos_from_path(
        job_input={
            "collection_id": str(collection_id),
            "path": str(tmp_path),
            "embed_frames": False,
            "use_hardware_decoder": False,
        },
        _report_progress=_no_progress,
    )

    assert result is None
    videos = video_resolver.get_all_by_collection_id(
        session=job_session, collection_id=collection_id
    ).samples
    assert [video.file_name for video in videos] == ["video1.mp4"]
    assert count_sample_embeddings(session=job_session, sample_id=videos[0].sample_id) == 1


def test_add_videos_from_path__missing_path(job_session: Session, tmp_path: Path) -> None:
    collection_id = create_collection(
        session=job_session, sample_type=SampleType.VIDEO
    ).collection_id

    with pytest.raises(ValueError, match=r"^Path does not exist: .*missing$"):
        ingestion_jobs.add_videos_from_path(
            job_input={"collection_id": str(collection_id), "path": str(tmp_path / "missing")},
            _report_progress=_no_progress,
        )


def test_add_videos_from_path__invalid_limit(job_session: Session, tmp_path: Path) -> None:
    collection_id = create_collection(
        session=job_session, sample_type=SampleType.VIDEO
    ).collection_id

    with pytest.raises(ValueError, match=r"^limit must be greater than 0, got 0\.$"):
        ingestion_jobs.add_videos_from_path(
            job_input={"collection_id": str(collection_id), "path": str(tmp_path), "limit": 0},
            _report_progress=_no_progress,
        )


def test_add_videos_from_path__http_url() -> None:
    with pytest.raises(
        ValueError, match=r"^Path is not on the server or in a cloud bucket: http://host/a\.mp4$"
    ):
        ingestion_jobs.add_videos_from_path(
            job_input={
                "collection_id": str(UUID(int=1)),
                "path": "http://host/a.mp4",
            },
            _report_progress=_no_progress,
        )


def test_add_videos_from_path__not_a_video_extension(job_session: Session, tmp_path: Path) -> None:
    collection_id = create_collection(
        session=job_session, sample_type=SampleType.VIDEO
    ).collection_id
    # FFmpeg decodes a `.txt` file as a video.
    (tmp_path / "secret.txt").write_text("secret\n" * 100)

    with pytest.raises(ValueError, match=r"^Not a video file extension: '\.txt'$"):
        ingestion_jobs.add_videos_from_path(
            job_input={
                "collection_id": str(collection_id),
                "path": str(tmp_path),
                "allowed_extensions": [".MP4", ".txt"],
            },
            _report_progress=_no_progress,
        )


def test_add_mcaps_from_path(mcap_job_session: Session, tmp_path: Path) -> None:
    mcap_helpers.write_mcap(tmp_path / "recording.mcap")
    dataset = McapDataset.create(components=MCAP_COMPONENTS, name="perception")

    result = ingestion_jobs.add_mcaps_from_path(
        job_input={
            "collection_id": str(dataset.collection_id),
            "path": str(tmp_path),
            "sync_component": "pcl_front",
            "components": MCAP_COMPONENTS_JSON,
            "sync_rule": {"kind": "closest", "max_diff_ns": 50_000_000},
            "embed": False,
        },
        _report_progress=_no_progress,
    )

    assert result is None
    recordings = recording_resolver.get_all_by_dataset_id(
        session=mcap_job_session, dataset_id=dataset.dataset_id
    )
    assert [Path(recording.uri).name for recording in recordings] == ["recording.mcap"]


@pytest.mark.usefixtures("mcap_job_session")
def test_add_mcaps_from_path__unknown_sync_component(tmp_path: Path) -> None:
    mcap_helpers.write_mcap(tmp_path / "recording.mcap")
    dataset = McapDataset.create(components=MCAP_COMPONENTS, name="perception")

    with pytest.raises(ValueError, match=r"^sync_component 'missing' is not a component"):
        ingestion_jobs.add_mcaps_from_path(
            job_input={
                "collection_id": str(dataset.collection_id),
                "path": str(tmp_path),
                "sync_component": "missing",
                "components": MCAP_COMPONENTS_JSON,
                "sync_rule": {"kind": "latest_at_or_before", "max_diff_ns": None},
                "embed": False,
            },
            _report_progress=_no_progress,
        )


def test_add_mcaps_from_path__http_url() -> None:
    with pytest.raises(
        ValueError, match=r"^Path is not on the server or in a cloud bucket: http://host/a\.mcap$"
    ):
        ingestion_jobs.add_mcaps_from_path(
            job_input={
                "collection_id": str(UUID(int=1)),
                "path": "http://host/a.mcap",
                "sync_component": "pcl_front",
                "components": MCAP_COMPONENTS_JSON,
                "sync_rule": {"kind": "latest_at_or_before", "max_diff_ns": None},
            },
            _report_progress=_no_progress,
        )


def test_add_images(job_session: Session, tmp_path: Path) -> None:
    collection_id = create_collection(session=job_session).collection_id
    image_path = tmp_path / "image1.jpg"
    _create_images(image_paths=[image_path])

    result = ingestion_jobs.add_images(
        job_input={
            "collection_id": str(collection_id),
            "images": [
                {
                    "file_name": "image1.jpg",
                    "file_path_abs": str(image_path),
                    "width": 10,
                    "height": 10,
                },
                {
                    "file_name": "missing.jpg",
                    "file_path_abs": str(tmp_path / "missing.jpg"),
                    "width": 10,
                    "height": 10,
                },
            ],
        },
        _report_progress=_no_progress,
    )

    images = image_resolver.get_all_by_collection_id(
        session=job_session, collection_id=collection_id
    ).samples
    assert result == {
        "sample_ids": {str(image_path): str(images[0].sample_id)},
        "outcomes": ["added", "missing"],
    }
    assert count_sample_embeddings(session=job_session, sample_id=images[0].sample_id) == 0


def test_add_videos(job_session: Session, tmp_path: Path) -> None:
    collection_id = create_collection(
        session=job_session, sample_type=SampleType.VIDEO
    ).collection_id
    video_path = tmp_path / "video1.mp4"
    create_video_file(output_path=video_path, width=16, height=16, num_frames=2)

    result = ingestion_jobs.add_videos(
        job_input={
            "collection_id": str(collection_id),
            "paths": [str(video_path)],
            "embed_frames": False,
        },
        _report_progress=_no_progress,
    )

    videos = video_resolver.get_all_by_collection_id(
        session=job_session, collection_id=collection_id
    ).samples
    assert result == {str(video_path): str(videos[0].sample_id)}


def test_add_videos__invalid_target_fps(job_session: Session) -> None:
    collection_id = create_collection(
        session=job_session, sample_type=SampleType.VIDEO
    ).collection_id

    with pytest.raises(ValueError, match=r"^target_fps must be greater than 0, got -1\.0\.$"):
        ingestion_jobs.add_videos(
            job_input={
                "collection_id": str(collection_id),
                "paths": [],
                "embed_frames": False,
                "target_fps": -1,
            },
            _report_progress=_no_progress,
        )


def test_add_videos__not_a_video(job_session: Session, tmp_path: Path) -> None:
    collection_id = create_collection(
        session=job_session, sample_type=SampleType.VIDEO
    ).collection_id
    # FFmpeg decodes a `.txt` file as a video.
    secret_path = tmp_path / "secret.txt"
    secret_path.write_text("secret\n" * 100)

    with pytest.raises(
        ValueError, match=r"^File is not a video on the server or in a cloud bucket: .*secret\.txt$"
    ):
        ingestion_jobs.add_videos(
            job_input={
                "collection_id": str(collection_id),
                "paths": [str(secret_path)],
                "embed_frames": False,
            },
            _report_progress=_no_progress,
        )
    assert (
        video_resolver.get_all_by_collection_id(
            session=job_session, collection_id=collection_id
        ).samples
        == []
    )


def test_add_videos__http_url() -> None:
    with pytest.raises(
        ValueError,
        match=r"^File is not a video on the server or in a cloud bucket: http://host/b\.mp4$",
    ):
        ingestion_jobs.add_videos(
            job_input={
                "collection_id": str(UUID(int=1)),
                "paths": ["/a.mp4", "http://host/b.mp4"],
                "embed_frames": False,
            },
            _report_progress=_no_progress,
        )


def test_embed_images(job_session: Session) -> None:
    collection_id = create_collection(session=job_session).collection_id
    image = create_image(session=job_session, collection_id=collection_id)

    result = ingestion_jobs.embed_images(
        job_input={"collection_id": str(collection_id), "sample_ids": [str(image.sample_id)]},
        _report_progress=_no_progress,
    )

    assert result is None
    assert count_sample_embeddings(session=job_session, sample_id=image.sample_id) == 1


def test_embed_videos(job_session: Session, tmp_path: Path) -> None:
    collection_id = create_collection(
        session=job_session, sample_type=SampleType.VIDEO
    ).collection_id
    video_path = tmp_path / "video1.mp4"
    create_video_file(output_path=video_path, width=16, height=16, num_frames=2)
    video_path_to_id = LocalIngestionTransport(session=job_session).add_videos(
        collection_id=collection_id, paths=[str(video_path)], embed_frames=False, target_fps=None
    )
    sample_id = video_path_to_id[str(video_path)]

    result = ingestion_jobs.embed_videos(
        job_input={"collection_id": str(collection_id), "sample_ids": [str(sample_id)]},
        _report_progress=_no_progress,
    )

    assert result is None
    assert count_sample_embeddings(session=job_session, sample_id=sample_id) == 1


def _create_images(image_paths: list[Path]) -> None:
    for image_path in image_paths:
        image_path.parent.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (10, 10)).save(image_path)


def _no_progress(current: int, total: int) -> None:
    pass


@pytest.mark.parametrize("suffix", ["", "::a.png"])
def test_add_images__not_an_image(job_session: Session, tmp_path: Path, suffix: str) -> None:
    collection_id = create_collection(session=job_session).collection_id
    secret_path = tmp_path / "secret.txt"
    secret_path.write_text("secret")

    # The error has no path, because a path can contain credentials.
    with pytest.raises(
        ValueError,
        match=r"^The file at index 0 is not an image on the server or in a cloud bucket\.$",
    ):
        ingestion_jobs.add_images(
            job_input={
                "collection_id": str(collection_id),
                "images": [
                    {
                        "file_name": "secret.txt",
                        "file_path_abs": f"{secret_path}{suffix}",
                        "width": 1,
                        "height": 1,
                    }
                ],
            },
            _report_progress=_no_progress,
        )
    assert (
        image_resolver.get_all_by_collection_id(
            session=job_session, collection_id=collection_id
        ).samples
        == []
    )
