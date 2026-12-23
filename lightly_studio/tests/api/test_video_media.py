"""Tests for video media streaming endpoints."""

from __future__ import annotations

import asyncio
import io
import threading
from collections.abc import AsyncGenerator, Generator, Mapping
from concurrent.futures import Future, ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
from pathlib import Path
from typing import Any, cast
from uuid import UUID, uuid4

import av
import boto3
import fsspec
import pytest
from fastapi.responses import StreamingResponse
from fastapi.testclient import TestClient
from fsspec.implementations.memory import MemoryFile, MemoryFileSystem
from moto.server import ThreadedMotoServer
from pytest_mock import MockerFixture
from sqlmodel import Session
from starlette.requests import ClientDisconnect
from starlette.types import Message, Scope

from lightly_studio.analytics import tracking
from lightly_studio.api.routes import video_media
from lightly_studio.core.video import preview, preview_cache
from lightly_studio.dataset import env
from lightly_studio.errors import RangeNotSatisfiableError
from lightly_studio.models.collection import SampleType
from lightly_studio.models.video import VideoTable
from tests.helpers_gcs_server import FakeGcsServer
from tests.helpers_resolvers import create_collection
from tests.resolvers.video.helpers import VideoStub, create_video, create_video_file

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
HTTP_LENGTH_HEADER = {"Content-Length": str(len(HTTP_VIDEO_BYTES))}


class _HttpServerWithoutRanges(ThreadingHTTPServer):
    """An HTTP server that ignores the Range header and always sends the full video."""

    def __init__(self, headers: Mapping[str, str]) -> None:
        super().__init__(("localhost", 0), _FullVideoHandler)
        self.headers = headers
        self.get_status = 200
        self.sent_byte_count = 0

    @property
    def video_url(self) -> str:
        return f"http://localhost:{self.server_port}/video.mp4"


class _FullVideoHandler(BaseHTTPRequestHandler):
    server: _HttpServerWithoutRanges

    def do_HEAD(self) -> None:
        self._send_headers(status=200)

    def do_GET(self) -> None:
        self._send_headers(status=self.server.get_status)
        try:
            for offset in range(0, len(HTTP_VIDEO_BYTES), HTTP_WRITE_BYTES):
                self.wfile.write(HTTP_VIDEO_BYTES[offset : offset + HTTP_WRITE_BYTES])
                self.server.sent_byte_count += HTTP_WRITE_BYTES
        except ConnectionError:
            # The client has enough bytes and closed the connection.
            self.close_connection = True

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        """Keep the test output free of request logs."""

    def _send_headers(self, status: int) -> None:
        self.send_response(status)
        for name, value in self.server.headers.items():
            self.send_header(name, value)
        self.end_headers()


class _RangeHandler(BaseHTTPRequestHandler):
    """Sends the requested range of `VIDEO_BYTES`."""

    def do_HEAD(self) -> None:
        self.send_response(200)
        self.send_header("Content-Length", str(len(VIDEO_BYTES)))
        self.end_headers()

    def do_GET(self) -> None:
        first, last = self.headers["Range"].removeprefix("bytes=").split("-")
        content = VIDEO_BYTES[int(first) : int(last) + 1]
        self.send_response(206)
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        """Keep the test output free of request logs."""


class _BlockingReader(io.BytesIO):
    """A reader of `VIDEO_BYTES` that waits in its first read until the test continues it."""

    def __init__(self) -> None:
        super().__init__(VIDEO_BYTES)
        self.read_started = threading.Event()
        self.unblock = threading.Event()

    def read(self, size: int | None = -1) -> bytes:
        self.read_started.set()
        assert self.unblock.wait(timeout=10)
        return super().read(size)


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
def gcs_server(monkeypatch: pytest.MonkeyPatch) -> Generator[FakeGcsServer, None, None]:
    """A local GCS server with `VIDEO_BYTES`. fsspec uses the same server."""
    with FakeGcsServer(content=VIDEO_BYTES) as server:
        monkeypatch.setitem(
            fsspec.config.conf, "gs", {"token": "anon", "endpoint_url": server.endpoint_url}
        )
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        yield server
        server.shutdown()
        thread.join()


@pytest.fixture
def http_server(request: pytest.FixtureRequest) -> Generator[_HttpServerWithoutRanges, None, None]:
    """A running server. The indirect parameter is the headers of its responses."""
    with _HttpServerWithoutRanges(headers=request.param) as server:
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        yield server
        server.shutdown()
        thread.join()


@pytest.fixture
def http_range_server() -> Generator[ThreadingHTTPServer, None, None]:
    with ThreadingHTTPServer(("localhost", 0), _RangeHandler) as server:
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        yield server
        server.shutdown()
        thread.join()


@pytest.fixture
def preview_cache_dir(tmp_path: Path, mocker: MockerFixture) -> Path:
    cache_dir = tmp_path / "previews"
    mocker.patch.object(env, "LIGHTLY_STUDIO_VIDEO_PREVIEW_CACHE_DIR", cache_dir)
    return cache_dir


def test_serve_video_by_sample_id__local_range(
    media_test_client: TestClient,
    db_session: Session,
    local_video_path: Path,
    mocker: MockerFixture,
) -> None:
    sample_id = _create_video(session=db_session, path=str(local_video_path))
    spy_url_to_fs = mocker.spy(fsspec.core, "url_to_fs")

    response = media_test_client.get(f"/videos/media/{sample_id}", headers={"Range": "bytes=10-19"})

    # Only the local file path resolves the file, not the bucket path.
    spy_url_to_fs.assert_called_once()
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


def test_serve_video_by_sample_id__cloud_detail_open_range_is_limited(
    media_test_client: TestClient,
    db_session: Session,
    cloud_video_path: str,
    mocker: MockerFixture,
) -> None:
    mocker.patch.object(video_media, "MAX_OPEN_RANGE_BYTES", 8)
    mocker.patch.object(video_media, "MAX_DETAIL_OPEN_RANGE_BYTES", 16)
    sample_id = _create_video(session=db_session, path=cloud_video_path)

    response = media_test_client.get(
        f"/videos/media/{sample_id}?playback=detail", headers={"Range": "bytes=4-"}
    )

    # Only S3 and GCS use the detail limit.
    assert response.status_code == 206
    assert response.headers["content-range"] == "bytes 4-11/32"
    assert response.content == VIDEO_BYTES[4:12]


def test_serve_video_by_sample_id__cloud_short_reads(
    media_test_client: TestClient,
    db_session: Session,
    cloud_video_path: str,
    mocker: MockerFixture,
) -> None:
    mocker.patch.object(MemoryFile, "read", side_effect=[b"abc", b"def"])
    sample_id = _create_video(session=db_session, path=cloud_video_path)

    response = media_test_client.get(f"/videos/media/{sample_id}", headers={"Range": "bytes=4-9"})

    assert response.status_code == 206
    assert response.content == b"abcdef"


def test_serve_video_by_sample_id__cloud_file_ends_early(
    media_test_client: TestClient,
    db_session: Session,
    cloud_video_path: str,
    mocker: MockerFixture,
    caplog: pytest.LogCaptureFixture,
) -> None:
    mock_track_exception = mocker.patch.object(tracking, "track_exception")
    mocker.patch.object(MemoryFile, "read", side_effect=[b"abc", b""])
    sample_id = _create_video(session=db_session, path=cloud_video_path)

    with pytest.raises(OSError, match=r"^A read from the video storage failed\.$"):
        media_test_client.get(f"/videos/media/{sample_id}", headers={"Range": "bytes=4-9"})

    assert "at byte 7: Read 0 bytes, expected 1 to 3." in caplog.text
    # The tracked error is the one above, which does not contain the file path.
    mock_track_exception.assert_called_once()


def test_serve_video_by_sample_id__cloud_listing_cache_is_kept(
    media_test_client: TestClient,
    db_session: Session,
    cloud_video_path: str,
    mocker: MockerFixture,
) -> None:
    spy_invalidate_cache = mocker.spy(MemoryFileSystem, "invalidate_cache")
    sample_id = _create_video(session=db_session, path=cloud_video_path)

    response = media_test_client.get(f"/videos/media/{sample_id}", headers={"Range": "bytes=0-9"})

    assert response.status_code == 206
    spy_invalidate_cache.assert_not_called()


def test_serve_video_by_sample_id__cloud_reader_without_size(
    media_test_client: TestClient, db_session: Session, cloud_video_path: str
) -> None:
    # `simplecache` opens a plain Python file, which has no `size` attribute.
    sample_id = _create_video(session=db_session, path=f"simplecache::{cloud_video_path}")

    response = media_test_client.get(f"/videos/media/{sample_id}", headers={"Range": "bytes=10-19"})

    assert response.status_code == 206
    assert response.headers["content-range"] == "bytes 10-19/32"
    assert response.content == VIDEO_BYTES[10:20]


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


@pytest.mark.parametrize(
    # The Range header, the range of the bucket request, the Content-Range header, the content.
    "case",
    [
        ("bytes=4-", "bytes=4-11", "bytes 4-11/32", VIDEO_BYTES[4:12]),
        ("bytes=28-", "bytes=28-35", "bytes 28-31/32", VIDEO_BYTES[28:]),
        ("bytes=2-20", "bytes=2-20", "bytes 2-20/32", VIDEO_BYTES[2:21]),
        ("bytes=-5", "bytes=-5", "bytes 27-31/32", VIDEO_BYTES[27:]),
    ],
)
def test_serve_video_by_sample_id__bucket_range(
    media_test_client: TestClient,
    db_session: Session,
    gcs_server: FakeGcsServer,
    mocker: MockerFixture,
    case: tuple[str, str, str, bytes],
) -> None:
    range_header, bucket_range, content_range, content = case
    mocker.patch.object(video_media, "MAX_OPEN_RANGE_BYTES", 8)
    sample_id = _create_video(session=db_session, path="gs://bucket/video.mp4")

    response = media_test_client.get(f"/videos/media/{sample_id}", headers={"Range": range_header})

    assert response.status_code == 206
    assert response.headers["content-range"] == content_range
    assert response.headers["content-length"] == str(len(content))
    assert response.headers["content-type"] == "video/mp4"
    assert response.content == content
    # The range needs only one request to the bucket.
    assert gcs_server.byte_ranges == [bucket_range]


@pytest.mark.parametrize(
    # The query, the range of the bucket request, the Content-Range header.
    "case",
    [
        ("", "bytes=4-11", "bytes 4-11/32"),
        ("?playback=grid", "bytes=4-11", "bytes 4-11/32"),
        ("?playback=detail", "bytes=4-19", "bytes 4-19/32"),
    ],
)
def test_serve_video_by_sample_id__bucket_open_range_by_playback(
    media_test_client: TestClient,
    db_session: Session,
    gcs_server: FakeGcsServer,
    mocker: MockerFixture,
    case: tuple[str, str, str],
) -> None:
    query, bucket_range, content_range = case
    mocker.patch.object(video_media, "MAX_OPEN_RANGE_BYTES", 8)
    mocker.patch.object(video_media, "MAX_DETAIL_OPEN_RANGE_BYTES", 16)
    sample_id = _create_video(session=db_session, path="gs://bucket/video.mp4")

    response = media_test_client.get(
        f"/videos/media/{sample_id}{query}", headers={"Range": "bytes=4-"}
    )

    assert response.status_code == 206
    assert response.headers["content-range"] == content_range
    assert gcs_server.byte_ranges == [bucket_range]


def test_serve_video_by_sample_id__unknown_playback(
    media_test_client: TestClient, db_session: Session, cloud_video_path: str
) -> None:
    sample_id = _create_video(session=db_session, path=cloud_video_path)

    response = media_test_client.get(f"/videos/media/{sample_id}?playback=hover")

    assert response.status_code == 422


@pytest.mark.parametrize("headers", [{}, {"Range": "bytes=0-1,4-5"}])
def test_serve_video_by_sample_id__bucket_full_file(
    media_test_client: TestClient,
    db_session: Session,
    gcs_server: FakeGcsServer,
    headers: dict[str, str],
) -> None:
    sample_id = _create_video(session=db_session, path="gs://bucket/video.mp4")

    response = media_test_client.get(f"/videos/media/{sample_id}", headers=headers)

    assert response.status_code == 200
    assert response.headers["content-length"] == "32"
    assert response.headers["accept-ranges"] == "bytes"
    assert "content-range" not in response.headers
    assert response.content == VIDEO_BYTES
    assert gcs_server.byte_ranges == ["bytes=0-"]


def test_serve_video_by_sample_id__s3_range(
    media_test_client: TestClient, db_session: Session, s3_client: Any, mocker: MockerFixture
) -> None:
    spy_open_cloud_file = mocker.spy(video_media, "_open_cloud_file")
    s3_client.put_object(Bucket=S3_BUCKET, Key=S3_KEY, Body=VIDEO_BYTES)
    sample_id = _create_video(session=db_session, path=S3_URI)

    response = media_test_client.get(f"/videos/media/{sample_id}", headers={"Range": "bytes=4-9"})

    assert response.status_code == 206
    assert response.headers["content-range"] == "bytes 4-9/32"
    assert response.content == VIDEO_BYTES[4:10]
    spy_open_cloud_file.assert_not_called()


@pytest.mark.parametrize(
    ("range_header", "expected_status"), [("bytes=32-", 416), ("bytes=9-4", 400), ("lines=1", 400)]
)
def test_serve_video_by_sample_id__s3_bad_range(
    media_test_client: TestClient,
    db_session: Session,
    s3_client: Any,
    range_header: str,
    expected_status: int,
) -> None:
    s3_client.put_object(Bucket=S3_BUCKET, Key=S3_KEY, Body=VIDEO_BYTES)
    sample_id = _create_video(session=db_session, path=S3_URI)

    response = media_test_client.get(f"/videos/media/{sample_id}", headers={"Range": range_header})

    assert response.status_code == expected_status


def test_serve_video_by_sample_id__s3_missing_file(
    media_test_client: TestClient,
    db_session: Session,
    s3_client: Any,  # noqa: ARG001
) -> None:
    sample_id = _create_video(session=db_session, path=f"s3://{S3_BUCKET}/missing.mp4")

    response = media_test_client.get(f"/videos/media/{sample_id}", headers={"Range": "bytes=0-"})

    assert response.status_code == 404
    assert response.json() == {"error": "File not found: s3://test-videos/missing.mp4"}


@pytest.mark.parametrize("path", [S3_URI, f"s3a://{S3_BUCKET}/{S3_KEY}"])
def test_serve_video_by_sample_id__paused_s3_videos(
    media_test_client: TestClient,  # noqa: ARG001
    db_session: Session,
    s3_client: Any,
    path: str,
) -> None:
    # Larger than the read buffer of the S3 client, so a paused video keeps its connection.
    content = bytes(1024 * 1024)
    # One more than the number of connections that botocore allows by default.
    paused_video_count = 11
    s3_client.put_object(Bucket=S3_BUCKET, Key=S3_KEY, Body=content)
    sample_id = _create_video(session=db_session, path=path)

    async def start_video() -> AsyncGenerator[bytes, None]:
        response = await video_media.serve_video_by_sample_id(
            sample_id=sample_id, range_header="bytes=0-"
        )
        assert isinstance(response, StreamingResponse)
        chunks = cast(AsyncGenerator[bytes, None], response.body_iterator)
        await chunks.__anext__()
        return chunks

    async def start_and_pause_videos() -> int:
        videos: list[AsyncGenerator[bytes, None]] = []
        try:
            for _ in range(paused_video_count):
                videos.append(await asyncio.wait_for(start_video(), timeout=10))
        finally:
            for chunks in videos:
                await chunks.aclose()
        return len(videos)

    assert asyncio.run(start_and_pause_videos()) == 11


@pytest.mark.parametrize(
    "case",
    [
        # The client leaves before the body.
        (None, 0, 1),
        # The client leaves after the download resumed: the first message is the headers.
        (10, 2, 2),
    ],
)
def test_serve_video_by_sample_id__client_leaves(
    media_test_client: TestClient,  # noqa: ARG001
    db_session: Session,
    gcs_server: FakeGcsServer,
    case: tuple[int | None, int, int],
) -> None:
    dropped_after, sent_messages, bucket_requests = case
    # Larger than the socket buffers, so the download is not complete when the client leaves.
    gcs_server.content = bytes(32 * 1024 * 1024)
    gcs_server.dropped_after = dropped_after
    sample_id = _create_video(session=db_session, path="gs://bucket/video.mp4")
    messages: list[Message] = []

    async def receive() -> Message:
        return {"type": "http.disconnect"}

    async def send(message: Message) -> None:
        if len(messages) == sent_messages:
            raise OSError("The client left.")
        messages.append(message)
        # The first download ends after the client got its first bytes.
        if message["type"] == "http.response.body":
            gcs_server.drop_connection.set()

    async def serve_until_client_leaves() -> None:
        response = await video_media.serve_video_by_sample_id(
            sample_id=sample_id, range_header=None
        )
        scope: Scope = {"type": "http", "asgi": {"spec_version": "2.4"}}
        with pytest.raises(ClientDisconnect):
            await response(scope=scope, receive=receive, send=send)
        # Wait here: at the end of `asyncio.run`, Python closes all open generators.
        assert await asyncio.to_thread(gcs_server.client_left.wait, 10)

    asyncio.run(serve_until_client_leaves())

    assert len(gcs_server.byte_ranges) == bucket_requests


def test_serve_video_by_sample_id__http_range(
    media_test_client: TestClient, db_session: Session, http_range_server: ThreadingHTTPServer
) -> None:
    video_url = f"http://localhost:{http_range_server.server_port}/video.mp4"
    sample_id = _create_video(session=db_session, path=video_url)

    response = media_test_client.get(f"/videos/media/{sample_id}", headers={"Range": "bytes=4-9"})

    assert response.status_code == 206
    assert response.headers["content-range"] == "bytes 4-9/32"
    assert response.content == VIDEO_BYTES[4:10]


@pytest.mark.parametrize("range_header", ["bytes=0-", "bytes=4-9"])
@pytest.mark.parametrize(
    "http_server",
    [HTTP_LENGTH_HEADER, {**HTTP_LENGTH_HEADER, "Accept-Ranges": "none"}],
    ids=["ignores_range", "declares_no_ranges"],
    indirect=True,
)
def test_serve_video_by_sample_id__http_server_without_ranges(
    media_test_client: TestClient,
    db_session: Session,
    http_server: _HttpServerWithoutRanges,
    range_header: str,
) -> None:
    sample_id = _create_video(session=db_session, path=http_server.video_url)

    response = media_test_client.get(f"/videos/media/{sample_id}", headers={"Range": range_header})

    assert response.status_code == 200
    assert response.headers["accept-ranges"] == "none"
    assert response.headers["content-length"] == str(len(HTTP_VIDEO_BYTES))
    assert response.content == HTTP_VIDEO_BYTES
    # The check for range support does not download the full video.
    assert http_server.sent_byte_count < 2 * len(HTTP_VIDEO_BYTES)


@pytest.mark.parametrize("http_server", [{}], indirect=True)
def test_serve_video_by_sample_id__http_server_without_file_size(
    media_test_client: TestClient, db_session: Session, http_server: _HttpServerWithoutRanges
) -> None:
    sample_id = _create_video(session=db_session, path=http_server.video_url)

    response = media_test_client.get(f"/videos/media/{sample_id}", headers={"Range": "bytes=0-9"})

    assert response.status_code == 404
    assert response.json()["error"] == (
        f"Error accessing file {http_server.video_url}: The storage does not report the file size"
    )


@pytest.mark.parametrize("http_server", [HTTP_LENGTH_HEADER], indirect=True)
def test_serve_video_by_sample_id__http_server_denies_access(
    media_test_client: TestClient,
    db_session: Session,
    http_server: _HttpServerWithoutRanges,
    mocker: MockerFixture,
) -> None:
    mock_track_exception = mocker.patch.object(tracking, "track_exception")
    http_server.get_status = 403
    sample_id = _create_video(session=db_session, path=http_server.video_url)

    response = media_test_client.get(f"/videos/media/{sample_id}", headers={"Range": "bytes=0-9"})

    assert response.status_code == 404
    assert response.json()["error"] == f"Error accessing file {http_server.video_url}: OSError"
    mock_track_exception.assert_not_called()


def test_serve_video_by_sample_id__cloud_full_file(
    media_test_client: TestClient, db_session: Session, cloud_video_path: str
) -> None:
    sample_id = _create_video(session=db_session, path=cloud_video_path)

    response = media_test_client.get(f"/videos/media/{sample_id}")

    assert response.status_code == 200
    assert response.headers["content-length"] == "32"
    assert response.content == VIDEO_BYTES


def test_serve_video_by_sample_id__cloud_multiple_ranges(
    media_test_client: TestClient, db_session: Session, cloud_video_path: str
) -> None:
    sample_id = _create_video(session=db_session, path=cloud_video_path)

    response = media_test_client.get(
        f"/videos/media/{sample_id}", headers={"Range": "bytes=0-1,4-5"}
    )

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


@pytest.mark.parametrize("range_header", ["bytes=a-9", "bytes=32-"])
def test_serve_video_by_sample_id__cloud_rejected_range_closes_reader(
    media_test_client: TestClient,
    db_session: Session,
    cloud_video_path: str,
    mocker: MockerFixture,
    range_header: str,
) -> None:
    # The memory file system returns this same object to the route. A spy on the class also counts
    # the files of other tests, because the garbage collector closes them.
    video_file = fsspec.filesystem("memory").open(cloud_video_path)
    spy_close = mocker.spy(video_file, "close")
    sample_id = _create_video(session=db_session, path=cloud_video_path)

    media_test_client.get(f"/videos/media/{sample_id}", headers={"Range": range_header})

    spy_close.assert_called_once()


def test_serve_video_by_sample_id__unknown_sample(media_test_client: TestClient) -> None:
    sample_id = uuid4()

    response = media_test_client.get(f"/videos/media/{sample_id}")

    assert response.status_code == 404
    assert response.json()["error"] == f"Video sample not found: {sample_id}"


def test_serve_video_by_sample_id__missing_file(
    media_test_client: TestClient, db_session: Session, tmp_path: Path, mocker: MockerFixture
) -> None:
    mock_track_exception = mocker.patch.object(tracking, "track_exception")
    missing_path = tmp_path / "missing.mp4"
    sample_id = _create_video(session=db_session, path=str(missing_path))

    response = media_test_client.get(f"/videos/media/{sample_id}")

    assert response.status_code == 404
    assert response.json()["error"] == f"File not found: {missing_path}"
    mock_track_exception.assert_not_called()


def test_serve_video_by_sample_id__access_error_without_strerror(
    media_test_client: TestClient,
    db_session: Session,
    mocker: MockerFixture,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Test that an OSError without strerror logs its message and returns only its class name."""
    mock_track_exception = mocker.patch.object(tracking, "track_exception")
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
    mock_track_exception.assert_not_called()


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

    (cached_path,) = preview_cache_dir.iterdir()
    cached_preview = cached_path.read_bytes()
    assert first_response.status_code == 200
    assert first_response.headers["content-type"] == "video/mp4"
    assert first_response.headers["cache-control"] == "public, max-age=3600"
    assert first_response.content == cached_preview
    assert second_response.content == cached_preview
    assert generate_spy.call_count == 1


def test_serve_video_preview_by_sample_id__redirects_to_original(
    media_test_client: TestClient,
    db_session: Session,
    local_video_path: Path,
    preview_cache_dir: Path,
    mocker: MockerFixture,
) -> None:
    sample_id = _create_video(session=db_session, path=str(local_video_path))
    generate_spy = mocker.spy(preview, "generate_preview")

    first_response = media_test_client.get(
        f"/videos/media/{sample_id}/preview", follow_redirects=False
    )
    second_response = media_test_client.get(f"/videos/media/{sample_id}/preview")

    assert first_response.status_code == 307
    assert first_response.headers["location"] == f"../{sample_id}"
    # A later request can get the clip.
    assert first_response.headers["cache-control"] == "no-store"
    assert second_response.url.path == f"/videos/media/{sample_id}"
    assert second_response.content == VIDEO_BYTES
    assert generate_spy.call_count == 1
    assert list(preview_cache_dir.iterdir()) == []


@pytest.mark.usefixtures("preview_cache_dir")
def test_serve_video_preview_by_sample_id__cloud_redirect_keeps_range(
    media_test_client: TestClient, db_session: Session, cloud_video_path: str
) -> None:
    sample_id = _create_video(session=db_session, path=cloud_video_path)

    response = media_test_client.get(
        f"/videos/media/{sample_id}/preview", headers={"Range": "bytes=10-19"}
    )

    assert response.status_code == 206
    assert response.url.path == f"/videos/media/{sample_id}"
    assert response.content == VIDEO_BYTES[10:20]


@pytest.mark.usefixtures("preview_cache_dir")
def test_serve_video_preview_by_sample_id__pending_limit_ends_during_playback(
    media_test_client: TestClient, db_session: Session, tmp_path: Path, mocker: MockerFixture
) -> None:
    video_path = create_video_file(output_path=tmp_path / "video.mp4", width=640, height=480)
    original_size = video_path.stat().st_size
    sample_id = _create_video(session=db_session, path=str(video_path))
    mocker.patch.object(preview_cache, "MAX_PENDING_JOBS", 0)
    first_range = media_test_client.get(
        f"/videos/media/{sample_id}/preview", headers={"Range": "bytes=0-1"}
    )
    mocker.patch.object(preview_cache, "MAX_PENDING_JOBS", 1)

    clip = media_test_client.get(f"/videos/media/{sample_id}/preview")
    next_range = media_test_client.get(first_range.url, headers={"Range": "bytes=2-3"})

    assert first_range.headers["content-range"] == f"bytes 0-1/{original_size}"
    assert next_range.headers["content-range"] == f"bytes 2-3/{original_size}"
    assert clip.url.path == f"/videos/media/{sample_id}/preview"
    assert _get_video_width(content=clip.content) == 480


@pytest.mark.usefixtures("preview_cache_dir")
def test_serve_video_preview_by_sample_id__retry_succeeds_during_playback(
    media_test_client: TestClient, db_session: Session, tmp_path: Path, mocker: MockerFixture
) -> None:
    video_path = create_video_file(output_path=tmp_path / "video.mp4", width=640, height=480)
    original_size = video_path.stat().st_size
    sample_id = _create_video(session=db_session, path=str(video_path))
    mocker.patch.object(preview_cache, "RETRY_DELAY_SECONDS", 0)
    failing_generate = mocker.patch.object(
        preview, "generate_preview", side_effect=OSError("Storage is not available")
    )
    first_range = media_test_client.get(
        f"/videos/media/{sample_id}/preview", headers={"Range": "bytes=0-1"}
    )
    mocker.stop(failing_generate)

    clip = media_test_client.get(f"/videos/media/{sample_id}/preview")
    next_range = media_test_client.get(first_range.url, headers={"Range": "bytes=2-3"})

    assert first_range.headers["content-range"] == f"bytes 0-1/{original_size}"
    assert next_range.headers["content-range"] == f"bytes 2-3/{original_size}"
    assert _get_video_width(content=clip.content) == 480


@pytest.mark.usefixtures("preview_cache_dir")
def test_serve_video_preview_by_sample_id__video_path_changes(
    media_test_client: TestClient, db_session: Session, tmp_path: Path
) -> None:
    old_path = create_video_file(output_path=tmp_path / "old.mp4", width=640, height=480)
    new_path = create_video_file(output_path=tmp_path / "new.mp4", width=320, height=240)
    sample_id = _create_video(session=db_session, path=str(old_path))
    old_response = media_test_client.get(f"/videos/media/{sample_id}/preview")
    sample = db_session.get_one(VideoTable, UUID(sample_id))
    sample.file_path_abs = str(new_path)
    db_session.commit()

    new_response = media_test_client.get(f"/videos/media/{sample_id}/preview")

    assert _get_video_width(content=old_response.content) == 480
    assert _get_video_width(content=new_response.content) == 320


@pytest.mark.parametrize("http_server", [HTTP_LENGTH_HEADER], indirect=True)
def test_serve_video_preview_by_sample_id__http_server_denies_access(
    media_test_client: TestClient,
    db_session: Session,
    http_server: _HttpServerWithoutRanges,
    preview_cache_dir: Path,
    mocker: MockerFixture,
) -> None:
    mock_track_exception = mocker.patch.object(tracking, "track_exception")
    http_server.get_status = 403
    sample_id = _create_video(session=db_session, path=http_server.video_url)

    response = media_test_client.get(f"/videos/media/{sample_id}/preview")

    assert response.status_code == 404
    assert response.json()["error"] == f"Error accessing file {http_server.video_url}: OSError"
    assert list(preview_cache_dir.iterdir()) == []
    mock_track_exception.assert_not_called()


def test_serve_video_preview_by_sample_id__unknown_sample(media_test_client: TestClient) -> None:
    sample_id = uuid4()

    response = media_test_client.get(f"/videos/media/{sample_id}/preview")

    assert response.status_code == 404
    assert response.json()["error"] == f"Video sample not found: {sample_id}"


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
    ["", "items=0-9", "bytes=10", "bytes=-", "bytes=a-9", "bytes=9-5"],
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


def test_read_byte_range__client_leaves_during_read(mocker: MockerFixture) -> None:
    reader = _BlockingReader()
    cloud_file = video_media._CloudFile(
        fs_path="bucket/video.mp4", size=32, reader=reader, supports_ranges=True
    )

    async def leave_during_first_read() -> None:
        chunks = video_media._read_byte_range(cloud_file=cloud_file, start=0, end=31)
        first_chunk = asyncio.ensure_future(chunks.__anext__())
        await asyncio.to_thread(reader.read_started.wait, 10)
        first_chunk.cancel()
        with pytest.raises(asyncio.CancelledError):
            await first_chunk

    with ThreadPoolExecutor(max_workers=1) as executor:
        mocker.patch.object(video_media, "_get_stream_executor", return_value=executor)
        try:
            asyncio.run(leave_during_first_read())
            is_closed_during_read = reader.closed
        finally:
            reader.unblock.set()

    assert not is_closed_during_read
    assert reader.closed


def test_read_byte_range__s3_object_replaced(
    mocker: MockerFixture, s3_client: Any, caplog: pytest.LogCaptureFixture
) -> None:
    mocker.patch.object(video_media, "STREAM_CHUNK_BYTES", 4)
    s3_client.put_object(Bucket=S3_BUCKET, Key=S3_KEY, Body=b"AAAAAAAA")
    fs, fs_path = fsspec.core.url_to_fs(S3_URI)
    cloud_file = video_media._open_cloud_file(fs=fs, fs_path=fs_path)

    async def replace_object_after_first_chunk() -> None:
        chunks = video_media._read_byte_range(cloud_file=cloud_file, start=0, end=7)
        assert await chunks.__anext__() == b"AAAA"
        s3_client.put_object(Bucket=S3_BUCKET, Key=S3_KEY, Body=b"BBBBBBBB")
        await chunks.__anext__()

    with pytest.raises(OSError, match=r"^A read from the video storage failed\.$") as exc_info:
        asyncio.run(replace_object_after_first_chunk())

    assert "no longer exists" in caplog.text
    # Error tracking follows the chain, and the S3 error contains the file path.
    assert exc_info.value.__cause__ is None
    assert exc_info.value.__suppress_context__


def test_close_after_read__queued_read_is_canceled() -> None:
    reader = io.BytesIO(VIDEO_BYTES)
    queued_read: Future[bytes] = Future()

    video_media._close_after_read(reader=reader, read=queued_read)

    assert queued_read.cancelled()
    assert reader.closed


def _create_video(session: Session, path: str) -> str:
    collection = create_collection(session=session, sample_type=SampleType.VIDEO)
    video = create_video(
        session=session, collection_id=collection.collection_id, video=VideoStub(path=path)
    )
    return str(video.sample_id)


def _get_video_width(content: bytes) -> int:
    with av.open(BytesIO(content)) as container:
        return container.streams.video[0].width
