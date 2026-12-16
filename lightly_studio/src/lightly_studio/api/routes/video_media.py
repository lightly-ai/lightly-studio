"""Video serving endpoint with HTTP Range support for local and cloud files."""

from __future__ import annotations

import asyncio
import errno
import logging
import os
from collections.abc import AsyncGenerator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

import fsspec
from fastapi import APIRouter, Header
from fastapi.responses import FileResponse, Response, StreamingResponse
from fsspec.implementations.local import LocalFileSystem
from fsspec.spec import AbstractBufferedFile

from lightly_studio.database import db_manager
from lightly_studio.errors import NotFoundError, RangeNotSatisfiableError
from lightly_studio.models import video
from lightly_studio.utils import executor

logger = logging.getLogger(__name__)

app_router = APIRouter(prefix="/videos/media")

STREAM_CHUNK_BYTES = 1024 * 1024
# A browser that stops early, for example at the end of a hover, then wastes at most this
# many bucket bytes. Continuous playback asks for the next range.
MAX_OPEN_RANGE_BYTES = 8 * STREAM_CHUNK_BYTES
# The workers wait for storage, not for the CPU, so the pool is larger than the CPU count.
STREAM_WORKER_COUNT = 32
CACHE_CONTROL = "public, max-age=3600"


@dataclass(frozen=True)
class _VideoFile:
    fs_path: str
    size: int
    reader: AbstractBufferedFile | None
    """The open file in cloud storage. `None` for a local file."""


@app_router.get("/{sample_id}")
async def serve_video_by_sample_id(
    sample_id: str,
    range_header: str | None = Header(None, alias="range"),
) -> Response:
    """Serve a video by sample ID with HTTP Range request support.

    Browsers use Range requests to start playback before the full file is loaded and
    to seek. All file access runs in a thread pool, so a slow read from cloud storage
    does not block other requests.

    Args:
        sample_id: The ID of the video sample.
        range_header: The HTTP Range header value.

    Returns:
        A `FileResponse` for a local file, or a `StreamingResponse` for a cloud file.

    Raises:
        NotFoundError: If the sample does not exist or the file cannot be read.
        ValueError: If the Range header of a cloud file is not a single byte range.
        RangeNotSatisfiableError: If the range of a cloud file starts at or after its end.
    """
    file_path = _get_video_file_path(sample_id=sample_id)
    video_file = await _resolve_video_file(file_path=file_path)
    media_type = _get_content_type(file_path=file_path)

    if video_file.reader is None:
        return FileResponse(
            path=video_file.fs_path,
            media_type=media_type,
            headers={"Cache-Control": CACHE_CONTROL},
        )
    return _stream_cloud_file(
        reader=video_file.reader,
        file_size=video_file.size,
        media_type=media_type,
        range_header=range_header,
    )


def _get_video_file_path(sample_id: str) -> str:
    # Avoid SessionDep here: FastAPI runs its sync-generator dependency on
    # Starlette's threadpool, exhausting threadpool slots under load. Manage
    # the session inline and close it before any file I/O.
    with db_manager.session() as sess:
        sample_record = sess.get(video.VideoTable, sample_id)
        if not sample_record:
            raise NotFoundError(f"Video sample not found: {sample_id}")
        return sample_record.file_path_abs


async def _resolve_video_file(file_path: str) -> _VideoFile:
    try:
        return await asyncio.get_running_loop().run_in_executor(
            _get_stream_executor(), _open_video_file, file_path
        )
    except FileNotFoundError as exc:
        raise NotFoundError(f"File not found: {file_path}") from exc
    except OSError as exc:
        logger.warning("Error accessing file %s: %s", file_path, exc)
        # Errors from botocore and aiohttp, for example TLS errors, have no `strerror`.
        # Their message can contain the storage endpoint URL, so only the log shows it.
        cause = exc.strerror or type(exc).__name__
        raise NotFoundError(f"Error accessing file {file_path}: {cause}") from exc


def _open_video_file(file_path: str) -> _VideoFile:
    fs, fs_path = fsspec.core.url_to_fs(file_path)
    if isinstance(fs, LocalFileSystem):
        return _VideoFile(fs_path=fs_path, size=fs.size(fs_path), reader=None)
    reader = _open_cloud_reader(fs=fs, fs_path=fs_path)
    return _VideoFile(fs_path=fs_path, size=reader.size, reader=reader)


def _open_cloud_reader(fs: fsspec.AbstractFileSystem, fs_path: str) -> AbstractBufferedFile:
    """Open a cloud file for ranged reads without read-ahead.

    For S3, all reads of the returned file are from the same version of the object. A read
    fails if the object changed after this call.

    Raises:
        OSError: If the file cannot be opened, or the server does not support ranged reads.
    """
    # A listing from before the object changed has an old ETag, and each read then fails.
    fs.invalidate_cache(fs_path)
    # Do not pass `size`: s3fs then does not check that the object stays the same.
    reader = fs.open(fs_path, mode="rb", cache_type="none")
    if reader.size is None:
        # fsspec then returns an HTTP stream that cannot seek.
        reader.close()
        raise OSError(
            errno.EOPNOTSUPP,
            "The server does not support range requests or does not report the file size",
        )
    return reader


def _stream_cloud_file(
    reader: AbstractBufferedFile,
    file_size: int,
    media_type: str,
    range_header: str | None,
) -> StreamingResponse:
    if range_header is None:
        return StreamingResponse(
            _read_byte_range(reader=reader, start=0, end=file_size - 1),
            media_type=media_type,
            headers={
                "Accept-Ranges": "bytes",
                "Content-Length": str(file_size),
                "Cache-Control": CACHE_CONTROL,
            },
        )

    start, requested_end = _parse_range_header(range_header=range_header, file_size=file_size)
    end = (
        requested_end
        if requested_end is not None
        else _open_range_end(start=start, file_size=file_size)
    )
    return StreamingResponse(
        _read_byte_range(reader=reader, start=start, end=end),
        status_code=206,
        media_type=media_type,
        headers={
            "Accept-Ranges": "bytes",
            "Content-Range": f"bytes {start}-{end}/{file_size}",
            "Content-Length": str(end - start + 1),
            "Cache-Control": CACHE_CONTROL,
        },
    )


def _parse_range_header(range_header: str, file_size: int) -> tuple[int, int | None]:
    """Parse a single-range `Range` header.

    The errors are the same as those of Starlette's `FileResponse`, which serves the
    local files.

    Args:
        range_header: The Range header value, for example "bytes=0-1023", "bytes=500-"
            or "bytes=-500".
        file_size: The total size of the file in bytes.

    Returns:
        The first byte and the last byte of the range, both inclusive. The last byte is
        `None` for an open-ended range such as "bytes=500-". A last byte after the end of
        the file becomes the last byte of the file.

    Raises:
        ValueError: If the header is not a single byte range, or its last byte is before
            its first byte.
        RangeNotSatisfiableError: If the range starts at or after the end of the file.
    """
    unit, _, byte_range = range_header.partition("=")
    start_str, separator, end_str = byte_range.partition("-")
    if unit.strip().lower() != "bytes" or not separator:
        raise ValueError(f"The Range header '{range_header}' is not a byte range.")

    try:
        if start_str:
            start = int(start_str)
            end = int(end_str) if end_str else None
        else:
            # A suffix range "bytes=-500" asks for the last 500 bytes.
            start = max(0, file_size - int(end_str))
            end = file_size - 1
    except ValueError as exc:
        raise ValueError(f"The Range header '{range_header}' is not a byte range.") from exc

    if start >= file_size:
        raise RangeNotSatisfiableError(file_size=file_size)
    if end is None:
        return start, None
    if end < start:
        raise ValueError(f"The Range header '{range_header}' ends before its first byte.")
    return start, min(end, file_size - 1)


def _open_range_end(start: int, file_size: int) -> int:
    """Return the last byte to send for an open-ended range such as "bytes=500-".

    Browsers ask for "the rest of the file" and close the connection when they have
    enough. For a cloud file, every byte that we read is a read from the bucket.

    Args:
        start: The first byte of the range.
        file_size: The total size of the file in bytes.

    Returns:
        The last byte to send, inclusive. It is at least `start` and less than `file_size`.
    """
    return min(start + MAX_OPEN_RANGE_BYTES, file_size) - 1


async def _read_byte_range(
    reader: AbstractBufferedFile, start: int, end: int
) -> AsyncGenerator[bytes, None]:
    """Yield the bytes from `start` to `end`, both inclusive, one chunk at a time.

    Each chunk is one ranged read, so the file system does not read ahead of the
    response. Starlette stops the generator when the client disconnects.

    Args:
        reader: The open file. The generator closes it.
        start: The first byte to read.
        end: The last byte to read.

    Raises:
        OSError: If the S3 object changed after `reader` was opened, or a read returns a
            different number of bytes than requested.
        ValueError: If an HTTP server ignores the Range header of a read after byte 0.
    """
    loop = asyncio.get_running_loop()
    try:
        reader.seek(start)
        position = start
        while position <= end:
            expected_length = min(STREAM_CHUNK_BYTES, end + 1 - position)
            chunk = await loop.run_in_executor(_get_stream_executor(), reader.read, expected_length)
            if len(chunk) != expected_length:
                raise OSError(
                    f"Read {len(chunk)} bytes of '{reader.path}' at byte {position}, "
                    f"expected {expected_length}."
                )
            yield chunk
            position += expected_length
    finally:
        reader.close()


def _get_stream_executor() -> ThreadPoolExecutor:
    return executor.get_media_executor(
        thread_name_prefix="video_stream", max_workers=STREAM_WORKER_COUNT
    )


def _get_content_type(file_path: str) -> str:
    """Get the appropriate content type for a video file based on its extension."""
    ext = os.path.splitext(file_path)[1].lower()
    content_types = {
        ".mp4": "video/mp4",
        ".mov": "video/quicktime",
        ".avi": "video/x-msvideo",
        ".mkv": "video/x-matroska",
        ".webm": "video/webm",
        ".flv": "video/x-flv",
        ".wmv": "video/x-ms-wmv",
        ".mpeg": "video/mpeg",
        ".mpg": "video/mpeg",
        ".3gp": "video/3gpp",
        ".ts": "video/mp2t",
        ".m4v": "video/x-m4v",
    }
    return content_types.get(ext, "application/octet-stream")
