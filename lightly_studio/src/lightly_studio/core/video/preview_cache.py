"""Disk cache of the preview clips of videos."""

from __future__ import annotations

import asyncio
import contextlib
import functools
import hashlib
import logging
import os
import re
import threading
import time
from collections.abc import Sequence
from pathlib import Path
from uuid import UUID

from lightly_studio.core.video import preview
from lightly_studio.dataset import env
from lightly_studio.utils import executor

logger = logging.getLogger(__name__)

# Each job decodes and encodes video on the CPU.
WORKER_COUNT = 2
# A client can leave before its job starts. The limit keeps the wait behind such jobs short.
MAX_PENDING_JOBS = 8
# A failure can be temporary, for example when the video storage is not available.
RETRY_DELAY_SECONDS = 60
# A request that waits longer gets the original video. The job continues for a later request.
MAX_WAIT_SECONDS = 2
# A clip takes seconds to make. An older temporary file is from a process that stopped.
STALE_TEMP_FILE_SECONDS = 3600
_BYTES_PER_MB = 2**20
# The cleanup deletes only the files of the cache. The directory can contain other files.
# The names come from `_get_preview_path` and `preview.generate_preview`.
_UUID_REGEX = r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
_CLIP_NAME_REGEX = rf"{_UUID_REGEX}-[0-9a-f]{{16}}\.mp4"
_CLIP_NAME_PATTERN = re.compile(_CLIP_NAME_REGEX)
_TEMP_FILE_NAME_PATTERN = re.compile(rf"\.{_CLIP_NAME_REGEX}\.[0-9a-f]{{32}}\.tmp")

_jobs: dict[Path, asyncio.Future[None]] = {}
_retry_times: dict[Path, float] = {}
# The workers must not delete the same files at the same time.
_cleanup_lock = threading.Lock()


async def get_or_create_preview(sample_id: UUID, video_path: str) -> Path | None:
    """Return the path of the cached preview clip, and make the clip first if necessary.

    Requests for the same clip that arrive while it is made wait for the same job. A
    request that stops waiting does not stop the job.

    Args:
        sample_id: The ID of the video sample.
        video_path: Local or cloud path of the video. A new path gets a new clip.

    Returns:
        The path of the clip. `None` if the clip cannot be made, if it failed less than
        `RETRY_DELAY_SECONDS` ago, if too many other clips are pending, if it is not
        ready after `MAX_WAIT_SECONDS`, or if the cleanup of another job deleted it.
    """
    preview_path = _get_preview_path(sample_id=sample_id, video_path=video_path)
    with contextlib.suppress(FileNotFoundError):
        _mark_as_used(clip=preview_path)
        return preview_path
    job = _jobs.get(preview_path)
    if job is None:
        is_retry_too_early = time.monotonic() < _retry_times.get(preview_path, 0.0)
        if is_retry_too_early or len(_jobs) >= MAX_PENDING_JOBS:
            return None
        job = _start_job(video_path=video_path, preview_path=preview_path)
    # Unlike `asyncio.wait_for`, `asyncio.wait` does not cancel the job.
    done, _ = await asyncio.wait({job}, timeout=MAX_WAIT_SECONDS)
    # The cleanup of another job can delete the clip when the limit is smaller than two clips.
    is_clip_ready = job in done and job.exception() is None and preview_path.is_file()
    return preview_path if is_clip_ready else None


def _get_preview_path(sample_id: UUID, video_path: str) -> Path:
    path_digest = hashlib.sha256(video_path.encode()).hexdigest()[:16]
    return env.LIGHTLY_STUDIO_VIDEO_PREVIEW_CACHE_DIR / f"{sample_id}-{path_digest}.mp4"


def _mark_as_used(clip: Path) -> None:
    """Set the access time of the clip. The cleanup deletes the least recently used clips first.

    The modification time stays. The ETag of the response comes from it, and a changed ETag
    makes the `If-Range` requests of the browser download the full clip.

    Raises:
        FileNotFoundError: If the clip does not exist.
    """
    modified_ns = clip.stat().st_mtime_ns
    # On Windows, a clip that another response serves cannot be changed. It can still be served.
    with contextlib.suppress(OSError):
        os.utime(clip, ns=(time.time_ns(), modified_ns))


def _start_job(video_path: str, preview_path: Path) -> asyncio.Future[None]:
    job = asyncio.get_running_loop().run_in_executor(
        executor.get_media_executor(thread_name_prefix="video_preview", max_workers=WORKER_COUNT),
        _create_preview,
        video_path,
        preview_path,
    )
    _jobs[preview_path] = job
    # The callback runs also when no request waits for the job any more.
    job.add_done_callback(
        functools.partial(_end_job, video_path=video_path, preview_path=preview_path)
    )
    return job


def _end_job(job: asyncio.Future[None], video_path: str, preview_path: Path) -> None:
    _jobs.pop(preview_path, None)
    # Each file system has its own error types, and none of them may reach error tracking.
    error = job.exception()
    if error is not None:
        logger.warning("Cannot create a preview of %s: %s", video_path, error)
        _retry_times[preview_path] = time.monotonic() + RETRY_DELAY_SECONDS


def _create_preview(video_path: str, preview_path: Path) -> None:
    preview_path.parent.mkdir(parents=True, exist_ok=True)
    preview.generate_preview(video_path=video_path, output_path=preview_path)
    # The clip is ready, so a failed cleanup must not fail the job. A later job tries again.
    try:
        with _cleanup_lock:
            _remove_old_files(cache_dir=preview_path.parent, new_clip=preview_path)
    except OSError as error:
        logger.warning("Cannot clean up the preview cache %s: %s", preview_path.parent, error)


def _remove_old_files(cache_dir: Path, new_clip: Path) -> None:
    """Delete stale temporary files, then the least recently used clips above the limit.

    The new clip stays, so the cache can be larger than the limit by that clip.
    """
    entries = _stat_files(cache_dir=cache_dir)
    temp_files = [
        (entry.path, stat)
        for entry, stat in entries
        if _TEMP_FILE_NAME_PATTERN.fullmatch(entry.name)
    ]
    clips = [
        (entry.path, stat) for entry, stat in entries if _CLIP_NAME_PATTERN.fullmatch(entry.name)
    ]
    _remove_stale_temp_files(temp_files=temp_files)
    _remove_least_recently_used(
        clips=clips,
        max_bytes=env.LIGHTLY_STUDIO_VIDEO_PREVIEW_CACHE_MAX_MB * _BYTES_PER_MB,
        new_clip=str(new_clip),
    )


def _stat_files(cache_dir: Path) -> list[tuple[os.DirEntry[str], os.stat_result]]:
    entries = []
    for entry in os.scandir(cache_dir):
        # The stat of a file of another program can fail, for example on a symlink loop.
        if not _is_cache_file(name=entry.name):
            continue
        # The other worker can rename or delete its temporary file during the scan. One entry
        # that cannot be read, for example a symlink loop, must not stop the cleanup.
        with contextlib.suppress(OSError):
            entries.append((entry, entry.stat()))
    return entries


def _remove_stale_temp_files(temp_files: Sequence[tuple[str, os.stat_result]]) -> None:
    stale_before = time.time() - STALE_TEMP_FILE_SECONDS
    for path, stat in temp_files:
        if stat.st_mtime < stale_before:
            _remove_file(path=path)


def _remove_least_recently_used(
    clips: Sequence[tuple[str, os.stat_result]], max_bytes: int, new_clip: str
) -> None:
    total_bytes = sum(stat.st_size for _, stat in clips)
    for path, stat in sorted(clips, key=lambda clip: clip[1].st_atime):
        if total_bytes <= max_bytes:
            return
        # The request that waits for the new clip serves it next.
        if path == new_clip:
            continue
        if _remove_file(path=path):
            total_bytes -= stat.st_size


def _remove_file(path: str) -> bool:
    """Delete the file. Return `False` if the file is still there."""
    try:
        Path(path).unlink(missing_ok=True)
    except OSError:
        # On Windows, a clip that is served cannot be deleted. A later cleanup tries again.
        return False
    return True


def _is_cache_file(name: str) -> bool:
    is_clip = _CLIP_NAME_PATTERN.fullmatch(name) is not None
    is_temp_file = _TEMP_FILE_NAME_PATTERN.fullmatch(name) is not None
    return is_clip or is_temp_file
