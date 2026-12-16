"""Video serving endpoints with HTTP Range support for local and cloud files."""

from __future__ import annotations

import asyncio
import errno
import logging
import os
from collections.abc import AsyncGenerator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO
from uuid import UUID

import fsspec
from fastapi import APIRouter, Header
from fastapi.responses import FileResponse, Response, StreamingResponse
from fsspec.implementations.local import LocalFileSystem

from lightly_studio.core.video import preview
from lightly_studio.database import db_manager
from lightly_studio.dataset import env
from lightly_studio.errors import (
    MediaFileAccessError,
    NotFoundError,
    RangeNotSatisfiableError,
)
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
# Each preview job decodes and encodes video on the CPU.
PREVIEW_WORKER_COUNT = 2

_preview_jobs: dict[UUID, asyncio.Future[None]] = {}
_failed_preview_sample_ids: set[UUID] = set()


@dataclass(frozen=True)
class _LocalFile:
    fs_path: str


@dataclass(frozen=True)
class _CloudFile:
    fs_path: str
    size: int
    reader: BinaryIO
    supports_ranges: bool
    """If `False`, `reader` can only read the file once from start to end."""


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
        NotFoundError: If the sample does not exist.
        MediaFileAccessError: If the file cannot be read.
        ValueError: If the Range header of a cloud file is malformed.
        RangeNotSatisfiableError: If the range of a cloud file starts at or after its end.
    """
    file_path = _get_video_file_path(sample_id=sample_id)
    return await _serve_video_file(file_path=file_path, range_header=range_header)


@app_router.get("/{sample_id}/preview")
async def serve_video_preview_by_sample_id(
    sample_id: UUID,
    range_header: str | None = Header(None, alias="range"),
) -> Response:
    """Serve a low-resolution preview clip of a video, for hover playback in the grid.

    The first request for a video makes the clip and keeps it in the preview cache
    directory. Later requests read the clip from there. If the clip cannot be made, for
    example because the codec is not supported or a storage read fails, the original video
    is served.

    Args:
        sample_id: The ID of the video sample.
        range_header: The HTTP Range header value. Used only for the original video.

    Raises:
        NotFoundError: If the sample does not exist.
        MediaFileAccessError: If no clip can be made and the original video cannot be read.
        ValueError: If the Range header for an original cloud video is malformed.
        RangeNotSatisfiableError: If the range of an original cloud video starts at or after
            its end.
    """
    file_path = _get_video_file_path(sample_id=str(sample_id))
    if sample_id in _failed_preview_sample_ids:
        return await _serve_video_file(file_path=file_path, range_header=range_header)
    try:
        preview_path = await _get_or_create_preview(sample_id=sample_id, video_path=file_path)
    # Each file system has its own error types, and none of them may reach error tracking.
    except Exception as exc:
        logger.warning("Cannot create a preview of %s: %s", file_path, exc)
        _failed_preview_sample_ids.add(sample_id)
        return await _serve_video_file(file_path=file_path, range_header=range_header)
    return FileResponse(
        path=preview_path, media_type="video/mp4", headers={"Cache-Control": CACHE_CONTROL}
    )


async def _serve_video_file(file_path: str, range_header: str | None) -> Response:
    video_file = await _resolve_video_file(file_path=file_path)
    media_type = _get_content_type(file_path=file_path)

    if isinstance(video_file, _LocalFile):
        return FileResponse(
            path=video_file.fs_path,
            media_type=media_type,
            headers={"Cache-Control": CACHE_CONTROL},
        )
    return _stream_cloud_file(
        cloud_file=video_file, media_type=media_type, range_header=range_header
    )


async def _get_or_create_preview(sample_id: UUID, video_path: str) -> Path:
    """Return the path of the cached preview clip, and make the clip first if necessary.

    Requests for the same video that arrive while its clip is made wait for the same job.
    """
    preview_path = env.LIGHTLY_STUDIO_VIDEO_PREVIEW_CACHE_DIR / f"{sample_id}.mp4"
    if preview_path.exists():
        return preview_path
    job = _preview_jobs.get(sample_id)
    if job is None:
        job = asyncio.get_running_loop().run_in_executor(
            executor.get_media_executor(
                thread_name_prefix="video_preview", max_workers=PREVIEW_WORKER_COUNT
            ),
            _create_preview,
            video_path,
            preview_path,
        )
        _preview_jobs[sample_id] = job
        job.add_done_callback(lambda _: _preview_jobs.pop(sample_id, None))
    # A request that is cancelled, for example when the mouse leaves the tile, must not
    # cancel the job of the other requests.
    await asyncio.shield(job)
    return preview_path


def _create_preview(video_path: str, preview_path: Path) -> None:
    preview_path.parent.mkdir(parents=True, exist_ok=True)
    preview.generate_preview(video_path=video_path, output_path=preview_path)


def _get_video_file_path(sample_id: str) -> str:
    # Avoid SessionDep here: FastAPI runs its sync-generator dependency on
    # Starlette's threadpool, exhausting threadpool slots under load. Manage
    # the session inline and close it before any file I/O.
    with db_manager.session() as sess:
        sample_record = sess.get(video.VideoTable, sample_id)
        if not sample_record:
            raise NotFoundError(f"Video sample not found: {sample_id}")
        return sample_record.file_path_abs


async def _resolve_video_file(file_path: str) -> _LocalFile | _CloudFile:
    try:
        return await asyncio.get_running_loop().run_in_executor(
            _get_stream_executor(), _open_video_file, file_path
        )
    except FileNotFoundError as exc:
        raise MediaFileAccessError(f"File not found: {file_path}") from exc
    except OSError as exc:
        logger.warning("Error accessing file %s: %s", file_path, exc)
        # Errors from botocore and aiohttp, for example TLS errors, have no `strerror`.
        # Their message can contain the storage endpoint URL, so only the log shows it.
        cause = exc.strerror or type(exc).__name__
        raise MediaFileAccessError(f"Error accessing file {file_path}: {cause}") from exc


def _open_video_file(file_path: str) -> _LocalFile | _CloudFile:
    fs, fs_path = fsspec.core.url_to_fs(file_path)
    if isinstance(fs, LocalFileSystem):
        # Raises an error if the file does not exist.
        fs.info(fs_path)
        return _LocalFile(fs_path=fs_path)
    if "http" in fs.protocol:
        return _open_http_file(fs=fs, fs_path=fs_path)
    return _open_cloud_file(fs=fs, fs_path=fs_path)


def _open_cloud_file(fs: fsspec.AbstractFileSystem, fs_path: str) -> _CloudFile:
    """Open a cloud file for ranged reads without read-ahead.

    For S3, all reads of the returned file are from the same version of the object. A read
    fails if the object changed after this call.

    Raises:
        OSError: If the file cannot be opened or its size is not known.
    """
    if "s3" in fs.protocol:
        # A listing from before the object changed has an old ETag, and each read then fails.
        fs.invalidate_cache(fs_path)
    # Do not pass `size`: s3fs then does not check that the object stays the same.
    reader = fs.open(fs_path, mode="rb", cache_type="none")
    return _CloudFile(
        fs_path=fs_path,
        size=_get_file_size(fs=fs, fs_path=fs_path, reader=reader),
        reader=reader,
        supports_ranges=True,
    )


def _open_http_file(fs: fsspec.AbstractFileSystem, fs_path: str) -> _CloudFile:
    """Open a file on an HTTP server, which possibly does not support ranged reads.

    Raises:
        OSError: If the file cannot be opened or its size is not known.
    """
    # `aiohttp` is an optional dependency. It is installed if fsspec can make an HTTP file system.
    import aiohttp  # noqa: PLC0415

    try:
        cloud_file = _open_cloud_file(fs=fs, fs_path=fs_path)
        if _supports_ranges(reader=cloud_file.reader):
            return cloud_file
        cloud_file.reader.close()
        return _CloudFile(
            fs_path=fs_path,
            size=cloud_file.size,
            # fsspec opens a sequential stream for block size 0.
            reader=fs.open(fs_path, mode="rb", block_size=0),
            supports_ranges=False,
        )
    except aiohttp.ClientError as exc:
        raise OSError(str(exc)) from exc


def _get_file_size(fs: fsspec.AbstractFileSystem, fs_path: str, reader: BinaryIO) -> int:
    # Prefer the size of the open file. `fs.size` can be from another version of the object.
    size: int | None = getattr(reader, "size", None)
    if size is None:
        size = fs.size(fs_path)
    if size is None:
        reader.close()
        raise OSError(errno.EOPNOTSUPP, "The storage does not report the file size")
    return size


def _supports_ranges(reader: BinaryIO) -> bool:
    """Check with a read after byte 0, because not all HTTP servers declare their support."""
    try:
        reader.seek(1)
        reader.read(1)
    except ValueError:
        return False
    return True


def _stream_cloud_file(
    cloud_file: _CloudFile, media_type: str, range_header: str | None
) -> StreamingResponse:
    # RFC 9110 lets a server ignore the Range header. Browsers do not ask for many ranges.
    is_multi_range = range_header is not None and "," in range_header
    if range_header is None or is_multi_range or not cloud_file.supports_ranges:
        return StreamingResponse(
            _read_byte_range(cloud_file=cloud_file, start=0, end=cloud_file.size - 1),
            media_type=media_type,
            headers={
                "Accept-Ranges": "bytes" if cloud_file.supports_ranges else "none",
                "Content-Length": str(cloud_file.size),
                "Cache-Control": CACHE_CONTROL,
            },
        )

    try:
        start, requested_end = _parse_range_header(
            range_header=range_header, file_size=cloud_file.size
        )
    except (ValueError, RangeNotSatisfiableError):
        cloud_file.reader.close()
        raise
    end = (
        requested_end
        if requested_end is not None
        else _open_range_end(start=start, file_size=cloud_file.size)
    )
    return StreamingResponse(
        _read_byte_range(cloud_file=cloud_file, start=start, end=end),
        status_code=206,
        media_type=media_type,
        headers={
            "Accept-Ranges": "bytes",
            "Content-Range": f"bytes {start}-{end}/{cloud_file.size}",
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
    cloud_file: _CloudFile, start: int, end: int
) -> AsyncGenerator[bytes, None]:
    """Yield the bytes from `start` to `end`, both inclusive, one chunk at a time.

    Each chunk is one read, so the file system does not read ahead of the response.
    Starlette stops the generator when the client disconnects.

    Args:
        cloud_file: The open file. The generator closes its reader.
        start: The first byte to read. It must be 0 if the file does not support ranges.
        end: The last byte to read.

    Raises:
        OSError: If a read fails, for example because the S3 object changed after
            `cloud_file` was opened.
    """
    loop = asyncio.get_running_loop()
    try:
        cloud_file.reader.seek(start)
        position = start
        while position <= end:
            max_length = min(STREAM_CHUNK_BYTES, end + 1 - position)
            chunk = await loop.run_in_executor(
                _get_stream_executor(), _read_chunk, cloud_file, position, max_length
            )
            yield chunk
            position += len(chunk)
    finally:
        cloud_file.reader.close()


def _read_chunk(cloud_file: _CloudFile, position: int, max_length: int) -> bytes:
    """Read the next chunk, which has 1 to `max_length` bytes.

    Raises:
        OSError: If the read fails. The log has the reason. The error does not, because error
            tracking reports it and the reason can contain the file path or a storage URL.
    """
    try:
        chunk = cloud_file.reader.read(max_length)
        if not 0 < len(chunk) <= max_length:
            raise OSError(f"Read {len(chunk)} bytes, expected 1 to {max_length}.")
    # Each file system has its own error types, and none of them may reach error tracking.
    except Exception as exc:
        logger.warning("Error reading file %s at byte %d: %s", cloud_file.fs_path, position, exc)
        raise OSError("A read from the video storage failed.") from None
    return chunk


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
