from __future__ import annotations

import contextlib
from pathlib import Path

import pytest
from PIL import Image
from pytest_mock import MockerFixture
from sqlmodel import Session

from lightly_studio.database import db_manager
from lightly_studio.jobs import ingestion_jobs
from lightly_studio.models.collection import SampleType
from lightly_studio.resolvers import image_resolver, tag_resolver, video_resolver
from tests.helpers_resolvers import count_sample_embeddings, create_collection
from tests.resolvers.video.helpers import create_video_file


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


def _create_images(image_paths: list[Path]) -> None:
    for image_path in image_paths:
        image_path.parent.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (10, 10)).save(image_path)


def _no_progress(current: int, total: int) -> None:
    pass
