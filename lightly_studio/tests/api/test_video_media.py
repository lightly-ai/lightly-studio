"""Tests for video media streaming endpoints."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Generator
from pathlib import Path
from uuid import uuid4

import fsspec
import pytest
from fastapi.testclient import TestClient
from fsspec.implementations.memory import MemoryFileSystem
from pytest_mock import MockerFixture
from sqlmodel import Session

from lightly_studio.api.routes import video_media
from lightly_studio.core.video import preview
from lightly_studio.dataset import env
from lightly_studio.models.collection import SampleType
from tests.helpers_resolvers import create_collection
from tests.resolvers.video.helpers import VideoStub, create_video, create_video_file

VIDEO_BYTES = bytes(range(32))


@pytest.fixture
def local_video_path(tmp_path: Path) -> Path:
    path = tmp_path / "video.mp4"
    path.write_bytes(VIDEO_BYTES)
    return path


@pytest.fixture
def cloud_video_path() -> Generator[str, None, None]:
    """A video in the fsspec memory file system, which takes the cloud code path."""
    memory_fs = fsspec.filesystem("memory")
    fs_path = f"/bucket/{uuid4()}/video.mp4"
    memory_fs.pipe_file(fs_path, VIDEO_BYTES)
    yield f"memory://{fs_path}"
    memory_fs.rm(fs_path)


@pytest.fixture
def preview_cache_dir(tmp_path: Path, mocker: MockerFixture) -> Path:
    cache_dir = tmp_path / "previews"
    mocker.patch.object(env, "LIGHTLY_STUDIO_VIDEO_PREVIEW_CACHE_DIR", cache_dir)
    return cache_dir


def test_serve_video_by_sample_id__local_range(
    media_test_client: TestClient, db_session: Session, local_video_path: Path
) -> None:
    sample_id = _create_video(session=db_session, path=str(local_video_path))

    response = media_test_client.get(f"/videos/media/{sample_id}", headers={"Range": "bytes=10-19"})

    assert response.status_code == 206
    assert response.headers["content-range"] == "bytes 10-19/32"
    assert response.headers["content-type"] == "video/mp4"
    assert response.content == VIDEO_BYTES[10:20]


def test_serve_video_by_sample_id__local_full_file(
    media_test_client: TestClient, db_session: Session, local_video_path: Path
) -> None:
    sample_id = _create_video(session=db_session, path=str(local_video_path))

    response = media_test_client.get(f"/videos/media/{sample_id}")

    assert response.status_code == 200
    assert response.headers["accept-ranges"] == "bytes"
    assert response.content == VIDEO_BYTES


def test_serve_video_by_sample_id__cloud_range_over_many_chunks(
    media_test_client: TestClient,
    db_session: Session,
    cloud_video_path: str,
    mocker: MockerFixture,
) -> None:
    mocker.patch.object(video_media, "STREAM_CHUNK_BYTES", 4)
    sample_id = _create_video(session=db_session, path=cloud_video_path)

    response = media_test_client.get(f"/videos/media/{sample_id}", headers={"Range": "bytes=2-11"})

    assert response.status_code == 206
    assert response.headers["content-range"] == "bytes 2-11/32"
    assert response.headers["content-length"] == "10"
    assert response.content == VIDEO_BYTES[2:12]


def test_serve_video_by_sample_id__cloud_suffix_range(
    media_test_client: TestClient, db_session: Session, cloud_video_path: str
) -> None:
    sample_id = _create_video(session=db_session, path=cloud_video_path)

    response = media_test_client.get(f"/videos/media/{sample_id}", headers={"Range": "bytes=-5"})

    assert response.status_code == 206
    assert response.headers["content-range"] == "bytes 27-31/32"
    assert response.content == VIDEO_BYTES[27:]


def test_serve_video_by_sample_id__cloud_open_range_is_limited(
    media_test_client: TestClient,
    db_session: Session,
    cloud_video_path: str,
    mocker: MockerFixture,
) -> None:
    mocker.patch.object(video_media, "MAX_OPEN_RANGE_BYTES", 8)
    sample_id = _create_video(session=db_session, path=cloud_video_path)

    response = media_test_client.get(f"/videos/media/{sample_id}", headers={"Range": "bytes=4-"})

    assert response.status_code == 206
    assert response.headers["content-range"] == "bytes 4-11/32"
    assert response.headers["content-length"] == "8"
    assert response.content == VIDEO_BYTES[4:12]


def test_serve_video_by_sample_id__cloud_server_ignores_range(
    media_test_client: TestClient,
    db_session: Session,
    cloud_video_path: str,
    mocker: MockerFixture,
) -> None:
    mocker.patch.object(MemoryFileSystem, "cat_file", return_value=VIDEO_BYTES)
    sample_id = _create_video(session=db_session, path=cloud_video_path)

    with pytest.raises(OSError, match=r"Read 32 bytes of '.*' at byte 4, expected 6\."):
        media_test_client.get(f"/videos/media/{sample_id}", headers={"Range": "bytes=4-9"})


def test_serve_video_by_sample_id__cloud_full_file(
    media_test_client: TestClient, db_session: Session, cloud_video_path: str
) -> None:
    sample_id = _create_video(session=db_session, path=cloud_video_path)

    response = media_test_client.get(f"/videos/media/{sample_id}")

    assert response.status_code == 200
    assert response.headers["content-length"] == "32"
    assert response.content == VIDEO_BYTES


def test_serve_video_by_sample_id__unknown_sample(media_test_client: TestClient) -> None:
    sample_id = uuid4()

    response = media_test_client.get(f"/videos/media/{sample_id}")

    assert response.status_code == 404
    assert response.json()["error"] == f"Video sample not found: {sample_id}"


def test_serve_video_by_sample_id__missing_file(
    media_test_client: TestClient, db_session: Session, tmp_path: Path
) -> None:
    missing_path = tmp_path / "missing.mp4"
    sample_id = _create_video(session=db_session, path=str(missing_path))

    response = media_test_client.get(f"/videos/media/{sample_id}")

    assert response.status_code == 404
    assert response.json()["error"] == f"File not found: {missing_path}"


def test_serve_video_by_sample_id__access_error_without_strerror(
    media_test_client: TestClient,
    db_session: Session,
    mocker: MockerFixture,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Test that an OSError without strerror logs its message and returns only its class name."""
    sample_id = _create_video(session=db_session, path="s3://bucket/video.mp4")
    mocker.patch.object(
        fsspec.core,
        "url_to_fs",
        side_effect=OSError(
            "SSL validation failed for https://minio:9000/bucket [SSL: CERTIFICATE_VERIFY_FAILED]"
        ),
    )

    response = media_test_client.get(f"/videos/media/{sample_id}")

    assert response.status_code == 404
    assert response.json()["error"] == "Error accessing file s3://bucket/video.mp4: OSError"
    assert "https://minio:9000" in caplog.text


def test_serve_video_preview_by_sample_id(
    media_test_client: TestClient,
    db_session: Session,
    tmp_path: Path,
    preview_cache_dir: Path,
    mocker: MockerFixture,
) -> None:
    video_path = create_video_file(output_path=tmp_path / "video.mp4", width=640, height=480)
    sample_id = _create_video(session=db_session, path=str(video_path))
    generate_spy = mocker.spy(preview, "generate_preview")

    first_response = media_test_client.get(f"/videos/media/{sample_id}/preview")
    second_response = media_test_client.get(f"/videos/media/{sample_id}/preview")

    cached_preview = (preview_cache_dir / f"{sample_id}.mp4").read_bytes()
    assert first_response.status_code == 200
    assert first_response.headers["content-type"] == "video/mp4"
    assert first_response.content == cached_preview
    assert second_response.content == cached_preview
    assert generate_spy.call_count == 1


def test_serve_video_preview_by_sample_id__falls_back_to_original(
    media_test_client: TestClient,
    db_session: Session,
    local_video_path: Path,
    preview_cache_dir: Path,
    mocker: MockerFixture,
) -> None:
    sample_id = _create_video(session=db_session, path=str(local_video_path))
    generate_spy = mocker.spy(preview, "generate_preview")

    first_response = media_test_client.get(f"/videos/media/{sample_id}/preview")
    second_response = media_test_client.get(f"/videos/media/{sample_id}/preview")

    assert first_response.content == VIDEO_BYTES
    assert second_response.content == VIDEO_BYTES
    assert generate_spy.call_count == 1
    assert list(preview_cache_dir.iterdir()) == []


def test_serve_video_preview_by_sample_id__unknown_sample(media_test_client: TestClient) -> None:
    sample_id = uuid4()

    response = media_test_client.get(f"/videos/media/{sample_id}/preview")

    assert response.status_code == 404
    assert response.json()["error"] == f"Video sample not found: {sample_id}"


def test_get_or_create_preview__requests_share_one_job(
    preview_cache_dir: Path, mocker: MockerFixture
) -> None:
    def create_preview(_video_path: str, preview_path: Path) -> None:
        time.sleep(0.05)
        preview_path.parent.mkdir(parents=True, exist_ok=True)
        preview_path.write_bytes(b"clip")

    create_mock = mocker.patch.object(video_media, "_create_preview", side_effect=create_preview)
    sample_id = uuid4()

    async def request_three_times() -> list[Path]:
        return await asyncio.gather(
            *(
                video_media._get_or_create_preview(sample_id=sample_id, video_path="video.mp4")
                for _ in range(3)
            )
        )

    preview_paths = asyncio.run(request_three_times())

    assert preview_paths == [preview_cache_dir / f"{sample_id}.mp4"] * 3
    assert create_mock.call_count == 1


@pytest.mark.parametrize(
    ("range_header", "expected"),
    [
        ("bytes=0-9", (0, 9)),
        ("bytes=5-", (5, None)),
        ("bytes=-5", (27, 31)),
        ("bytes=-100", (0, 31)),
        (None, None),
        ("items=0-9", None),
        ("bytes=10", None),
        ("bytes=a-9", None),
        ("bytes=9-5", None),
        ("bytes=0-32", None),
        ("bytes=32-", None),
        ("bytes=-0", None),
    ],
)
def test_parse_range_header(range_header: str | None, expected: tuple[int, int | None]) -> None:
    file_size = 32

    assert video_media._parse_range_header(range_header=range_header, file_size=file_size) == (
        expected
    )


@pytest.mark.parametrize(
    ("start", "expected_end"),
    [
        (0, 7),
        (20, 27),
        (28, 31),
        (31, 31),
    ],
)
def test_open_range_end(mocker: MockerFixture, start: int, expected_end: int) -> None:
    mocker.patch.object(video_media, "MAX_OPEN_RANGE_BYTES", 8)
    file_size = 32

    assert video_media._open_range_end(start=start, file_size=file_size) == expected_end


def _create_video(session: Session, path: str) -> str:
    collection = create_collection(session=session, sample_type=SampleType.VIDEO)
    video = create_video(
        session=session, collection_id=collection.collection_id, video=VideoStub(path=path)
    )
    return str(video.sample_id)
