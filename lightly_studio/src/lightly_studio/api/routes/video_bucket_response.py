"""Responses that stream a video from S3 or GCS with one request to the bucket."""

from __future__ import annotations

import asyncio
import logging
import re

import fsspec
from fastapi.responses import StreamingResponse
from starlette.types import Receive, Scope, Send

from lightly_studio.api.routes.api.status import HTTP_STATUS_OK, HTTP_STATUS_PARTIAL_CONTENT
from lightly_studio.dataset import bucket_stream, remote_storage

logger = logging.getLogger(__name__)

_SINGLE_RANGE_PATTERN = re.compile(r"bytes=(\d*)-(\d*)", flags=re.ASCII)


class _BucketStreamResponse(StreamingResponse):
    """Sends a download, and closes it also if the client leaves.

    Starlette does not close the body generator when a send fails, and does not start it if the
    client leaves before it receives the headers.
    """

    def __init__(
        self,
        stream: bucket_stream.BucketStream,
        status_code: int,
        media_type: str,
        headers: dict[str, str],
    ) -> None:
        self._body = bucket_stream.read_stream(stream=stream)
        super().__init__(
            self._body, status_code=status_code, media_type=media_type, headers=headers
        )
        self._stream = stream

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        try:
            await super().__call__(scope=scope, receive=receive, send=send)
        finally:
            # Closes the current download, which can be a resumed one.
            await self._body.aclose()
            # Closes the first download if the body never started.
            bucket_stream.close_stream(stream=self._stream)


async def create_response(
    file_path: str,
    media_type: str,
    range_header: str | None,
    max_open_range_bytes: int,
    cache_control: str,
) -> StreamingResponse | None:
    """Create a response with the range that the browser asks for.

    Args:
        file_path: The path or URI of the video.
        media_type: The content type of the video.
        range_header: The HTTP Range header value. Without it, and for many ranges, the response
            is the full file.
        max_open_range_bytes: The maximum size of the response to a range such as "bytes=500-".
        cache_control: The Cache-Control header of the response.

    Returns:
        The response, or `None` if the storage is not S3 or GCS, the range is not valid, or the
        bucket refuses the request. The caller can then open the file to get the exact error.
    """
    is_full_file = range_header is None or "," in range_header
    byte_range = (
        "bytes=0-"
        if range_header is None or is_full_file
        else _limit_open_range(range_header=range_header, max_bytes=max_open_range_bytes)
    )
    if byte_range is None:
        return None
    stream = await _open_stream(file_path=file_path, byte_range=byte_range)
    if stream is None:
        return None

    headers = {
        "Accept-Ranges": "bytes",
        "Content-Length": str(stream.end - stream.start + 1),
        "Cache-Control": cache_control,
    }
    if not is_full_file:
        headers["Content-Range"] = f"bytes {stream.start}-{stream.end}/{stream.file_size}"
    return _BucketStreamResponse(
        stream=stream,
        status_code=HTTP_STATUS_OK if is_full_file else HTTP_STATUS_PARTIAL_CONTENT,
        media_type=media_type,
        headers=headers,
    )


def _limit_open_range(range_header: str, max_bytes: int) -> str | None:
    """Add a last byte to a range such as "bytes=500-". Return `None` if the range is not valid."""
    match = _SINGLE_RANGE_PATTERN.fullmatch(range_header.strip())
    if match is None:
        return None
    first, last = match.groups()
    if first and not last:
        return f"bytes={first}-{int(first) + max_bytes - 1}"
    is_reversed = first and int(last) < int(first)
    if not last or is_reversed:
        return None
    return f"bytes={first}-{last}"


async def _open_stream(file_path: str, byte_range: str) -> bucket_stream.BucketStream | None:
    if not remote_storage.is_remote(path=file_path):
        return None
    # Without this, a few paused videos block all other reads from S3.
    remote_storage.configure_stream_connections(path=file_path)
    try:
        fs, fs_path = await asyncio.to_thread(fsspec.core.url_to_fs, file_path)
        if not bucket_stream.supports_streaming(fs=fs):
            return None
        return await bucket_stream.open_stream(fs=fs, fs_path=fs_path, byte_range=byte_range)
    except OSError as exc:
        logger.debug("Cannot stream %s from the bucket: %s", file_path, exc)
        return None
