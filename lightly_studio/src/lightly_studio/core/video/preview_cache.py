"""Disk cache of the preview clips of videos."""

from __future__ import annotations

import asyncio
import contextlib
import functools
import hashlib
import logging
import os
import threading
import time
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
        `RETRY_DELAY_SECONDS` ago, if too many other clips are pending, or if it is not
        ready after `MAX_WAIT_SECONDS`.
    """
    preview_path = _get_preview_path(sample_id=sample_id, video_path=video_path)
    # The cleanup deletes the least recently used clips first.
    with contextlib.suppress(FileNotFoundError):
        os.utime(preview_path)
        return preview_path
    job = _jobs.get(preview_path)
    if job is None:
        is_retry_too_early = time.monotonic() < _retry_times.get(preview_path, 0.0)
        if is_retry_too_early or len(_jobs) >= MAX_PENDING_JOBS:
            return None
        job = _start_job(video_path=video_path, preview_path=preview_path)
    # Unlike `asyncio.wait_for`, `asyncio.wait` does not cancel the job.
    done, _ = await asyncio.wait({job}, timeout=MAX_WAIT_SECONDS)
    is_clip_ready = job in done and job.exception() is None
    return preview_path if is_clip_ready else None


def _get_preview_path(sample_id: UUID, video_path: str) -> Path:
    path_digest = hashlib.sha256(video_path.encode()).hexdigest()[:16]
    return env.LIGHTLY_STUDIO_VIDEO_PREVIEW_CACHE_DIR / f"{sample_id}-{path_digest}.mp4"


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
    with _cleanup_lock:
        _remove_old_files(cache_dir=preview_path.parent)


def _remove_old_files(cache_dir: Path) -> None:
    """Delete stale temporary files, then the least recently used clips above the limit."""
    entries = _stat_files(cache_dir=cache_dir)
    temp_files = [(path, stat) for path, stat in entries if path.endswith(".tmp")]
    clips = [(path, stat) for path, stat in entries if path.endswith(".mp4")]
    _remove_stale_temp_files(temp_files=temp_files)
    _remove_least_recently_used(
        clips=clips, max_bytes=env.LIGHTLY_STUDIO_VIDEO_PREVIEW_CACHE_MAX_MB * _BYTES_PER_MB
    )


def _stat_files(cache_dir: Path) -> list[tuple[str, os.stat_result]]:
    entries = []
    for entry in os.scandir(cache_dir):
        # The other worker can rename or delete its temporary file during the scan.
        with contextlib.suppress(FileNotFoundError):
            entries.append((entry.path, entry.stat()))
    return entries


def _remove_stale_temp_files(temp_files: list[tuple[str, os.stat_result]]) -> None:
    stale_before = time.time() - STALE_TEMP_FILE_SECONDS
    for path, stat in temp_files:
        if stat.st_mtime < stale_before:
            _remove_file(path=path)


def _remove_least_recently_used(clips: list[tuple[str, os.stat_result]], max_bytes: int) -> None:
    total_bytes = sum(stat.st_size for _, stat in clips)
    for path, stat in sorted(clips, key=lambda clip: clip[1].st_mtime):
        if total_bytes <= max_bytes:
            return
        _remove_file(path=path)
        total_bytes -= stat.st_size


def _remove_file(path: str) -> None:
    # On Windows, a clip that is served cannot be deleted. A later cleanup tries again.
    with contextlib.suppress(OSError):
        Path(path).unlink(missing_ok=True)
