"""Tests for the paths that the ingestion jobs reject before they open a session.

The errors have no path, because a path can contain credentials.
"""

from __future__ import annotations

from uuid import UUID

import pytest

from lightly_studio.jobs import ingestion_jobs
from lightly_studio.jobs.job_function import JobFunction, JobInput

COLLECTION_ID = str(UUID(int=1))


@pytest.mark.parametrize(
    ("job", "job_input"),
    [
        (ingestion_jobs.add_images_from_path, {"path": "http://host/a.png?signature=secret"}),
        (ingestion_jobs.add_videos_from_path, {"path": "http://host/a.mp4?signature=secret"}),
        (
            ingestion_jobs.add_mcaps_from_path,
            {
                "path": "http://host/a.mcap?signature=secret",
                "sync_component": "front",
                "components": [],
                "sync_rule": {"kind": "latest_at_or_before", "max_diff_ns": None},
            },
        ),
    ],
)
def test_from_path__http_url(job: JobFunction, job_input: JobInput) -> None:
    with pytest.raises(ValueError, match=r"^The path is not on the server or in a cloud bucket\.$"):
        job({"collection_id": COLLECTION_ID, **job_input}, _no_progress)


def test_add_videos_from_path__not_a_video_extension() -> None:
    # FFmpeg decodes a `.txt` file as a video.
    job_input: JobInput = {
        "collection_id": COLLECTION_ID,
        "path": "/data",
        "allowed_extensions": [".MP4", ".txt"],
    }

    with pytest.raises(ValueError, match=r"^Not a video file extension: '\.txt'$"):
        ingestion_jobs.add_videos_from_path(job_input=job_input, _report_progress=_no_progress)


# FFmpeg decodes a `.txt` file as a video.
@pytest.mark.parametrize("path", ["/secret.txt", "http://host/b.mp4"])
def test_add_videos__not_a_video(path: str) -> None:
    job_input: JobInput = {
        "collection_id": COLLECTION_ID,
        "paths": ["/a.mp4", path],
        "embed_frames": False,
    }

    with pytest.raises(
        ValueError,
        match=r"^The file at index 1 is not a video on the server or in a cloud bucket\.$",
    ):
        ingestion_jobs.add_videos(job_input=job_input, _report_progress=_no_progress)


def _no_progress(current: int, total: int) -> None:
    pass
