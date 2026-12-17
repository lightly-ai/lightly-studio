"""Disk cache of the preview clips of videos."""

from __future__ import annotations

import asyncio
import hashlib
import logging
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

_jobs: dict[Path, asyncio.Future[None]] = {}
_retry_times: dict[Path, float] = {}


async def get_or_create_preview(sample_id: UUID, video_path: str) -> Path | None:
    """Return the path of the cached preview clip, and make the clip first if necessary.

    Requests for the same clip that arrive while it is made wait for the same job.

    Args:
        sample_id: The ID of the video sample.
        video_path: Local or cloud path of the video. A new path gets a new clip.

    Returns:
        The path of the clip. `None` if the clip cannot be made, if it failed less than
        `RETRY_DELAY_SECONDS` ago, or if too many other clips are pending.
    """
    preview_path = _get_preview_path(sample_id=sample_id, video_path=video_path)
    if preview_path.exists():
        return preview_path
    job = _jobs.get(preview_path)
    if job is None:
        is_retry_too_early = time.monotonic() < _retry_times.get(preview_path, 0.0)
        if is_retry_too_early or len(_jobs) >= MAX_PENDING_JOBS:
            return None
        job = _start_job(video_path=video_path, preview_path=preview_path)
    try:
        # A request that is cancelled must not cancel the job of the other requests.
        await asyncio.shield(job)
    # Each file system has its own error types, and none of them may reach error tracking.
    except Exception as exc:
        logger.warning("Cannot create a preview of %s: %s", video_path, exc)
        _retry_times[preview_path] = time.monotonic() + RETRY_DELAY_SECONDS
        return None
    return preview_path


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
    job.add_done_callback(lambda _: _jobs.pop(preview_path, None))
    return job


def _create_preview(video_path: str, preview_path: Path) -> None:
    preview_path.parent.mkdir(parents=True, exist_ok=True)
    preview.generate_preview(video_path=video_path, output_path=preview_path)
