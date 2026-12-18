"""Streams a byte range of an S3 or GCS file with one request to the bucket.

The public functions of fsspec return a range only when all its bytes are there. A caller that
wants the first bytes soon must then split the range, and each part costs a network round trip.
This module uses the request methods of s3fs and gcsfs, so the bytes are available when they arrive.
"""

from __future__ import annotations

import asyncio
import logging
import re
from collections.abc import AsyncGenerator, Callable, Coroutine
from dataclasses import dataclass
from typing import Any, TypeVar

import fsspec

logger = logging.getLogger(__name__)

_T = TypeVar("_T")

_READ_BYTES = 256 * 1024
_CONNECT_TIMEOUT_S = 30
_READ_TIMEOUT_S = 60
_CONTENT_RANGE_PATTERN = re.compile(r"bytes (\d+)-(\d+)/(\d+)")


@dataclass(frozen=True)
class BucketStream:
    """An open download. Pass it to `read_stream`, which also closes it."""

    fs: fsspec.AbstractFileSystem
    fs_path: str
    start: int
    """The first byte of the download."""
    end: int
    """The last byte of the download, inclusive."""
    file_size: int
    version: str
    """Identifies the content of the file: the ETag for S3, the generation for GCS."""
    read: Callable[[int], Coroutine[Any, Any, bytes]]
    """Returns the next bytes, at most the given number. Runs in the event loop of `fs`."""
    close: Callable[[], None]
    """Stops the download. Runs in the event loop of `fs`."""


def supports_streaming(fs: fsspec.AbstractFileSystem) -> bool:
    """Return whether `open_stream` can read from this file system."""
    return _is_s3(fs=fs) or _is_gcs(fs=fs)


async def open_stream(
    fs: fsspec.AbstractFileSystem, fs_path: str, byte_range: str, version: str | None = None
) -> BucketStream:
    """Start the download of a byte range.

    Args:
        fs: An S3 or GCS file system.
        fs_path: The path of the file in `fs`.
        byte_range: The range in the format of the HTTP Range header, for example "bytes=0-99".
        version: If given, the download fails if the file has a different version.

    Returns:
        The download. Its range can be shorter than `byte_range` if the file ends earlier.

    Raises:
        OSError: If the file cannot be read or has no bytes in the range.
    """
    open_response = _open_s3_stream if _is_s3(fs=fs) else _open_gcs_stream
    opened = asyncio.wrap_future(
        asyncio.run_coroutine_threadsafe(
            open_response(fs=fs, fs_path=fs_path, byte_range=byte_range, version=version), fs.loop
        )
    )
    try:
        # The shield keeps the result if the caller is cancelled, so that it can be closed.
        stream = await asyncio.shield(opened)
    except asyncio.CancelledError:
        opened.add_done_callback(_close_opened_stream)
        raise
    except OSError:
        raise
    # s3fs and gcsfs have many error types with no common base class.
    except Exception as exc:
        raise OSError(str(exc)) from exc
    # Some S3-compatible stores ignore If-Match and send the current version.
    is_other_version = version is not None and stream.version != version
    if is_other_version:
        close_stream(stream=stream)
        raise OSError("The file changed since the download started.")
    return stream


async def read_stream(stream: BucketStream) -> AsyncGenerator[bytes, None]:
    """Yield the bytes of a download as they arrive, and close it at the end.

    A storage server can close the connection while a video is paused. The download then
    continues at the same byte, from the same version of the file.

    Raises:
        OSError: If a read fails. The log has the reason. The error does not, because error
            tracking reports it and the reason can contain the file path or a storage URL.
    """
    position = stream.start
    try:
        while position <= stream.end:
            try:
                chunk = await _read_chunk(stream=stream)
            except Exception as exc:
                has_progress = position > stream.start
                if not has_progress:
                    raise
                logger.info("Resuming %s at byte %d: %s", stream.fs_path, position, exc)
                close_stream(stream=stream)
                stream = await open_stream(
                    fs=stream.fs,
                    fs_path=stream.fs_path,
                    byte_range=f"bytes={position}-{stream.end}",
                    version=stream.version,
                )
                continue
            yield chunk
            position += len(chunk)
    # Each file system has its own error types, and none of them may reach error tracking.
    except Exception as exc:
        logger.warning("Error reading file %s at byte %d: %s", stream.fs_path, position, exc)
        raise OSError("A read from the storage failed.") from None
    finally:
        close_stream(stream=stream)


def close_stream(stream: BucketStream) -> None:
    """Stop a download. It is safe to close a download more than once."""
    stream.fs.loop.call_soon_threadsafe(stream.close)


def _close_opened_stream(opened: asyncio.Future[BucketStream]) -> None:
    if not opened.cancelled() and opened.exception() is None:
        close_stream(stream=opened.result())


async def _read_chunk(stream: BucketStream) -> bytes:
    chunk = await _run_in_fs_loop(fs=stream.fs, coroutine=stream.read(_READ_BYTES))
    if not chunk:
        raise OSError("The download ended early.")
    return chunk


async def _open_s3_stream(
    fs: Any, fs_path: str, byte_range: str, version: str | None
) -> BucketStream:
    bucket, key, version_id = fs.split_path(fs_path)
    optional_args = {"VersionId": version_id, "IfMatch": version}
    response = await fs._call_s3(  # noqa: SLF001
        "get_object",
        Bucket=bucket,
        Key=key,
        Range=byte_range,
        **{name: value for name, value in optional_args.items() if value is not None},
        **fs.req_kw,
    )
    body = response["Body"]
    try:
        start, end, file_size = _parse_content_range(content_range=response["ContentRange"])
        stream_version = response["ETag"]
    except BaseException:
        body.close()
        raise
    return BucketStream(
        fs=fs,
        fs_path=fs_path,
        start=start,
        end=end,
        file_size=file_size,
        version=stream_version,
        read=body.read,
        close=body.close,
    )


async def _open_gcs_stream(
    fs: Any, fs_path: str, byte_range: str, version: str | None
) -> BucketStream:
    # `aiohttp` is an optional dependency. It is installed if `fs` is a GCS file system.
    import aiohttp  # noqa: PLC0415

    session = await fs._set_session()  # noqa: SLF001
    response = await session.get(
        url=fs.url(fs_path),
        params=fs._get_params({"generation": version}),  # noqa: SLF001
        headers=fs._get_headers({"Range": byte_range}),  # noqa: SLF001
        # The default is a limit for the full download, which a paused video exceeds.
        timeout=aiohttp.ClientTimeout(
            total=None, sock_connect=_CONNECT_TIMEOUT_S, sock_read=_READ_TIMEOUT_S
        ),
    )
    try:
        if not response.ok:
            raise OSError(f"The storage returned the HTTP status {response.status}.")
        start, end, file_size = _parse_content_range(
            content_range=response.headers["Content-Range"]
        )
        stream_version = response.headers["X-Goog-Generation"]
    except BaseException:
        response.close()
        raise
    return BucketStream(
        fs=fs,
        fs_path=fs_path,
        start=start,
        end=end,
        file_size=file_size,
        version=stream_version,
        read=response.content.read,
        close=response.close,
    )


def _parse_content_range(content_range: str) -> tuple[int, int, int]:
    """Return the first byte, the last byte and the file size of a `Content-Range` header."""
    match = _CONTENT_RANGE_PATTERN.fullmatch(content_range)
    if match is None:
        raise ValueError(f"Unexpected Content-Range header '{content_range}'.")
    start, end, file_size = match.groups()
    return int(start), int(end), int(file_size)


def _is_s3(fs: fsspec.AbstractFileSystem) -> bool:
    return "s3" in fs.protocol


def _is_gcs(fs: fsspec.AbstractFileSystem) -> bool:
    return "gs" in fs.protocol


async def _run_in_fs_loop(fs: fsspec.AbstractFileSystem, coroutine: Coroutine[Any, Any, _T]) -> _T:
    """Run a coroutine in the event loop of `fs`, which is in a different thread."""
    return await asyncio.wrap_future(asyncio.run_coroutine_threadsafe(coroutine, fs.loop))
