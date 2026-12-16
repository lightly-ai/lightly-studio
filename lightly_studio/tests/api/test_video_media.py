"""Tests for video media streaming endpoints."""

from __future__ import annotations

import asyncio
import threading
from collections.abc import Generator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from uuid import uuid4

import boto3
import fsspec
import pytest
from fastapi.testclient import TestClient
from fsspec.implementations.memory import MemoryFile
from moto.server import ThreadedMotoServer
from pytest_mock import MockerFixture
from sqlmodel import Session

from lightly_studio.api.routes import video_media
from lightly_studio.errors import RangeNotSatisfiableError
from lightly_studio.models.collection import SampleType
from tests.helpers_resolvers import create_collection
from tests.resolvers.video.helpers import VideoStub, create_video

VIDEO_BYTES = bytes(range(32))

S3_BUCKET = "test-videos"
S3_KEY = "videos/video.mp4"
S3_URI = f"s3://{S3_BUCKET}/{S3_KEY}"
S3_ACCESS_KEY = "testing"
S3_SECRET_KEY = "testing"
S3_REGION = "us-east-1"

# Larger than the socket buffers, so a client that stops early does not get the full file.
HTTP_VIDEO_BYTES = VIDEO_BYTES * (1024 * 1024)
HTTP_WRITE_BYTES = 64 * 1024


class _HttpServerWithoutRanges(ThreadingHTTPServer):
    """An HTTP server that ignores the Range header and always sends the full video."""

    def __init__(self, accept_ranges: str | None) -> None:
        super().__init__(("localhost", 0), _FullVideoHandler)
        self.accept_ranges = accept_ranges
        self.sent_byte_count = 0

    @property
    def video_url(self) -> str:
        return f"http://localhost:{self.server_port}/video.mp4"


class _FullVideoHandler(BaseHTTPRequestHandler):
    server: _HttpServerWithoutRanges

    def do_HEAD(self) -> None:
        self.send_response(200)
        self.send_header("Content-Length", str(len(HTTP_VIDEO_BYTES)))
        if self.server.accept_ranges is not None:
            self.send_header("Accept-Ranges", self.server.accept_ranges)
        self.end_headers()

    def do_GET(self) -> None:
        self.do_HEAD()
        try:
            for offset in range(0, len(HTTP_VIDEO_BYTES), HTTP_WRITE_BYTES):
                self.wfile.write(HTTP_VIDEO_BYTES[offset : offset + HTTP_WRITE_BYTES])
                self.server.sent_byte_count += HTTP_WRITE_BYTES
        except ConnectionError:
            # The client has enough bytes and closed the connection.
            self.close_connection = True

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        """Keep the test output free of request logs."""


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
def s3_client(monkeypatch: pytest.MonkeyPatch) -> Generator[Any, None, None]:
    """A client of a mock S3 server with an empty bucket. fsspec uses the same server.

    The client does not share the caches of s3fs, so it acts as a different program that
    writes to the bucket.
    """
    server = ThreadedMotoServer(ip_address="localhost", port=0)
    server.start()
    host, port = server.get_host_and_port()
    endpoint_url = f"http://{host}:{port}"
    monkeypatch.setitem(
        fsspec.config.conf,
        "s3",
        {
            "key": S3_ACCESS_KEY,
            "secret": S3_SECRET_KEY,
            "client_kwargs": {"endpoint_url": endpoint_url, "region_name": S3_REGION},
        },
    )
    client = boto3.client(
        "s3",
        endpoint_url=endpoint_url,
        aws_access_key_id=S3_ACCESS_KEY,
        aws_secret_access_key=S3_SECRET_KEY,
        region_name=S3_REGION,
    )
    client.create_bucket(Bucket=S3_BUCKET)
    yield client
    server.stop()


@pytest.fixture
def http_server(request: pytest.FixtureRequest) -> Generator[_HttpServerWithoutRanges, None, None]:
    """A running server. The indirect parameter is the value of its Accept-Ranges header."""
    with _HttpServerWithoutRanges(accept_ranges=request.param) as server:
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        yield server
        server.shutdown()
        thread.join()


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


def test_serve_video_by_sample_id__cloud_short_read(
    media_test_client: TestClient,
    db_session: Session,
    cloud_video_path: str,
    mocker: MockerFixture,
) -> None:
    mocker.patch.object(MemoryFile, "read", return_value=b"abc")
    sample_id = _create_video(session=db_session, path=cloud_video_path)

    with pytest.raises(OSError, match=r"Read 3 bytes of '.*' at byte 4, expected 6\."):
        media_test_client.get(f"/videos/media/{sample_id}", headers={"Range": "bytes=4-9"})


def test_serve_video_by_sample_id__s3_object_replaced_after_listing(
    media_test_client: TestClient, db_session: Session, s3_client: Any
) -> None:
    sample_id = _create_video(session=db_session, path=S3_URI)
    s3_client.put_object(Bucket=S3_BUCKET, Key=S3_KEY, Body=b"old")
    # The listing puts the metadata of the old object in the cache of the file system.
    assert fsspec.filesystem("s3").glob(f"{S3_BUCKET}/videos/*.mp4") == [f"{S3_BUCKET}/{S3_KEY}"]
    s3_client.put_object(Bucket=S3_BUCKET, Key=S3_KEY, Body=b"replacement")

    response = media_test_client.get(f"/videos/media/{sample_id}", headers={"Range": "bytes=0-"})

    assert response.status_code == 206
    assert response.headers["content-range"] == "bytes 0-10/11"
    assert response.content == b"replacement"


@pytest.mark.parametrize("http_server", [None], indirect=True)
def test_serve_video_by_sample_id__http_server_ignores_range(
    media_test_client: TestClient, db_session: Session, http_server: _HttpServerWithoutRanges
) -> None:
    sample_id = _create_video(session=db_session, path=http_server.video_url)

    response = media_test_client.get(f"/videos/media/{sample_id}", headers={"Range": "bytes=0-9"})

    assert response.status_code == 206
    assert response.content == HTTP_VIDEO_BYTES[:10]
    assert http_server.sent_byte_count < len(HTTP_VIDEO_BYTES)


@pytest.mark.parametrize("http_server", [None], indirect=True)
def test_serve_video_by_sample_id__http_server_ignores_range_after_start(
    media_test_client: TestClient, db_session: Session, http_server: _HttpServerWithoutRanges
) -> None:
    sample_id = _create_video(session=db_session, path=http_server.video_url)

    with pytest.raises(RuntimeError) as exc_info:
        media_test_client.get(f"/videos/media/{sample_id}", headers={"Range": "bytes=4-9"})

    assert "doesn't appear to support range requests" in str(exc_info.value.__cause__)
    assert http_server.sent_byte_count < len(HTTP_VIDEO_BYTES)


@pytest.mark.parametrize("http_server", ["none"], indirect=True)
def test_serve_video_by_sample_id__http_server_without_range_support(
    media_test_client: TestClient, db_session: Session, http_server: _HttpServerWithoutRanges
) -> None:
    sample_id = _create_video(session=db_session, path=http_server.video_url)

    response = media_test_client.get(f"/videos/media/{sample_id}", headers={"Range": "bytes=0-9"})

    assert response.status_code == 404
    assert response.json()["error"] == (
        f"Error accessing file {http_server.video_url}: The server does not support range "
        "requests or does not report the file size"
    )
    assert http_server.sent_byte_count < len(HTTP_VIDEO_BYTES)


def test_serve_video_by_sample_id__cloud_full_file(
    media_test_client: TestClient, db_session: Session, cloud_video_path: str
) -> None:
    sample_id = _create_video(session=db_session, path=cloud_video_path)

    response = media_test_client.get(f"/videos/media/{sample_id}")

    assert response.status_code == 200
    assert response.headers["content-length"] == "32"
    assert response.content == VIDEO_BYTES


def test_serve_video_by_sample_id__cloud_range_after_end(
    media_test_client: TestClient, db_session: Session, cloud_video_path: str
) -> None:
    sample_id = _create_video(session=db_session, path=cloud_video_path)

    response = media_test_client.get(f"/videos/media/{sample_id}", headers={"Range": "bytes=32-"})

    assert response.status_code == 416
    assert response.headers["content-range"] == "bytes */32"
    assert response.json()["error"] == (
        "The range starts at or after the end of the file of 32 bytes."
    )


def test_serve_video_by_sample_id__cloud_malformed_range(
    media_test_client: TestClient, db_session: Session, cloud_video_path: str
) -> None:
    sample_id = _create_video(session=db_session, path=cloud_video_path)

    response = media_test_client.get(f"/videos/media/{sample_id}", headers={"Range": "bytes=a-9"})

    assert response.status_code == 400
    assert response.json()["error"] == "The Range header 'bytes=a-9' is not a byte range."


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


@pytest.mark.parametrize(
    ("range_header", "expected"),
    [
        ("bytes=0-9", (0, 9)),
        ("Bytes=0-9", (0, 9)),
        ("bytes=5-", (5, None)),
        ("bytes=31-31", (31, 31)),
        ("bytes=0-100", (0, 31)),
        ("bytes=-5", (27, 31)),
        ("bytes=-100", (0, 31)),
    ],
)
def test_parse_range_header(range_header: str, expected: tuple[int, int | None]) -> None:
    file_size = 32

    assert video_media._parse_range_header(range_header=range_header, file_size=file_size) == (
        expected
    )


@pytest.mark.parametrize(
    "range_header",
    ["", "items=0-9", "bytes=10", "bytes=-", "bytes=a-9", "bytes=0-1,4-5", "bytes=9-5"],
)
def test_parse_range_header__malformed(range_header: str) -> None:
    file_size = 32

    with pytest.raises(ValueError, match=r"is not a byte range|before its first byte"):
        video_media._parse_range_header(range_header=range_header, file_size=file_size)


@pytest.mark.parametrize("range_header", ["bytes=32-", "bytes=40-50", "bytes=-0"])
def test_parse_range_header__not_satisfiable(range_header: str) -> None:
    file_size = 32

    with pytest.raises(RangeNotSatisfiableError) as exc_info:
        video_media._parse_range_header(range_header=range_header, file_size=file_size)
    assert exc_info.value.file_size == 32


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


def test_read_byte_range__s3_object_replaced(mocker: MockerFixture, s3_client: Any) -> None:
    mocker.patch.object(video_media, "STREAM_CHUNK_BYTES", 4)
    s3_client.put_object(Bucket=S3_BUCKET, Key=S3_KEY, Body=b"AAAAAAAA")
    reader = video_media._open_video_file(file_path=S3_URI).reader
    assert reader is not None

    async def replace_object_after_first_chunk() -> None:
        chunks = video_media._read_byte_range(reader=reader, start=0, end=7)
        assert await chunks.__anext__() == b"AAAA"
        s3_client.put_object(Bucket=S3_BUCKET, Key=S3_KEY, Body=b"BBBBBBBB")
        await chunks.__anext__()

    with pytest.raises(OSError, match=r"no longer exists"):
        asyncio.run(replace_object_after_first_chunk())


def _create_video(session: Session, path: str) -> str:
    collection = create_collection(session=session, sample_type=SampleType.VIDEO)
    video = create_video(
        session=session, collection_id=collection.collection_id, video=VideoStub(path=path)
    )
    return str(video.sample_id)
