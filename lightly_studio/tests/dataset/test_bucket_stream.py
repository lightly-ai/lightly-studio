from __future__ import annotations

import asyncio
import logging
import threading
from collections.abc import Generator

import fsspec
import pytest
from fsspec.implementations.memory import MemoryFileSystem

from lightly_studio.dataset import bucket_stream
from tests.helpers_gcs_server import FakeGcsServer

CONTENT = bytes(range(32))
FS_PATH = "bucket/videos/video.mp4"


@pytest.fixture
def gcs_server() -> Generator[FakeGcsServer, None, None]:
    with FakeGcsServer(content=CONTENT) as server:
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        yield server
        server.shutdown()
        thread.join()


@pytest.fixture
def gcs_fs(gcs_server: FakeGcsServer) -> fsspec.AbstractFileSystem:
    return fsspec.filesystem(
        "gs", token="anon", endpoint_url=gcs_server.endpoint_url, skip_instance_cache=True
    )


def test_supports_streaming() -> None:
    assert bucket_stream.supports_streaming(fs=fsspec.filesystem("s3", anon=True))
    assert bucket_stream.supports_streaming(fs=fsspec.filesystem("gs", token="anon"))
    assert not bucket_stream.supports_streaming(fs=MemoryFileSystem())


@pytest.mark.parametrize(
    ("byte_range", "start", "end"),
    [
        ("bytes=0-", 0, 31),
        ("bytes=4-11", 4, 11),
        ("bytes=28-99", 28, 31),
        ("bytes=-5", 27, 31),
    ],
)
def test_open_stream(
    gcs_server: FakeGcsServer,
    gcs_fs: fsspec.AbstractFileSystem,
    byte_range: str,
    start: int,
    end: int,
) -> None:
    async def read_stream() -> tuple[bucket_stream.BucketStream, bytes]:
        stream = await bucket_stream.open_stream(fs=gcs_fs, fs_path=FS_PATH, byte_range=byte_range)
        return stream, await _read_all(stream=stream)

    stream, content = asyncio.run(read_stream())

    assert (stream.start, stream.end, stream.file_size) == (start, end, 32)
    assert content == CONTENT[start : end + 1]
    assert gcs_server.byte_ranges == [byte_range]


def test_open_stream__range_after_end(
    gcs_server: FakeGcsServer, gcs_fs: fsspec.AbstractFileSystem
) -> None:
    with pytest.raises(OSError, match="416"):
        asyncio.run(bucket_stream.open_stream(fs=gcs_fs, fs_path=FS_PATH, byte_range="bytes=32-40"))
    assert gcs_server.byte_ranges == ["bytes=32-40"]


def test_read_stream__resumes_after_lost_connection(
    gcs_server: FakeGcsServer, gcs_fs: fsspec.AbstractFileSystem
) -> None:
    gcs_server.dropped_after = 10

    async def read_stream() -> bytes:
        stream = await bucket_stream.open_stream(
            fs=gcs_fs, fs_path=FS_PATH, byte_range="bytes=4-27"
        )
        chunks = bucket_stream.read_stream(stream=stream)
        first_chunk = await chunks.__anext__()
        gcs_server.drop_connection.set()
        return first_chunk + b"".join([chunk async for chunk in chunks])

    assert asyncio.run(read_stream()) == CONTENT[4:28]
    assert gcs_server.byte_ranges == ["bytes=4-27", "bytes=14-27"]


def test_read_stream__file_replaced_before_resume(
    gcs_server: FakeGcsServer, gcs_fs: fsspec.AbstractFileSystem, caplog: pytest.LogCaptureFixture
) -> None:
    gcs_server.dropped_after = 10

    async def read_stream() -> None:
        stream = await bucket_stream.open_stream(
            fs=gcs_fs, fs_path=FS_PATH, byte_range="bytes=4-27"
        )
        chunks = bucket_stream.read_stream(stream=stream)
        await chunks.__anext__()
        gcs_server.content = b"B" * 32
        gcs_server.generation = "2"
        gcs_server.drop_connection.set()
        await chunks.__anext__()

    with (
        caplog.at_level(logging.WARNING),
        pytest.raises(OSError, match=r"^A read from the storage failed\.$") as exc_info,
    ):
        asyncio.run(read_stream())

    assert "at byte 14" in caplog.text
    # Error tracking follows the chain, and the storage error contains the file path.
    assert exc_info.value.__suppress_context__


def test_read_stream__no_progress(
    gcs_server: FakeGcsServer, gcs_fs: fsspec.AbstractFileSystem, caplog: pytest.LogCaptureFixture
) -> None:
    gcs_server.dropped_after = 0
    gcs_server.drop_connection.set()

    async def read_stream() -> None:
        stream = await bucket_stream.open_stream(
            fs=gcs_fs, fs_path=FS_PATH, byte_range="bytes=4-27"
        )
        await _read_all(stream=stream)

    with caplog.at_level(logging.WARNING), pytest.raises(OSError, match="storage failed"):
        asyncio.run(read_stream())

    assert gcs_server.byte_ranges == ["bytes=4-27"]


def test_read_stream__client_leaves(
    gcs_server: FakeGcsServer, gcs_fs: fsspec.AbstractFileSystem
) -> None:
    # Larger than the socket buffers, so the download is not complete when the client leaves.
    gcs_server.content = bytes(32 * 1024 * 1024)

    async def leave_after_first_chunk() -> None:
        stream = await bucket_stream.open_stream(fs=gcs_fs, fs_path=FS_PATH, byte_range="bytes=0-")
        chunks = bucket_stream.read_stream(stream=stream)
        await chunks.__anext__()
        assert not gcs_server.client_left.is_set()
        await chunks.aclose()

    asyncio.run(leave_after_first_chunk())

    assert gcs_server.client_left.wait(timeout=10)


async def _read_all(stream: bucket_stream.BucketStream) -> bytes:
    return b"".join([chunk async for chunk in bucket_stream.read_stream(stream=stream)])
