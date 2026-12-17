from __future__ import annotations

import asyncio
import threading
import uuid
from pathlib import Path
from uuid import UUID

import pytest
from pytest_mock import MockerFixture

from lightly_studio.core.video import preview, preview_cache
from lightly_studio.dataset import env

VIDEO_PATH = "video.mp4"
# A broken cache then fails the test. Without a timeout, the test does not stop.
WORKER_TIMEOUT_SECONDS = 5
SHORT_WAIT_SECONDS = 0.01


@pytest.fixture(autouse=True)
def cache_dir(tmp_path: Path, mocker: MockerFixture) -> Path:
    cache_dir = tmp_path / "previews"
    mocker.patch.object(env, "LIGHTLY_STUDIO_VIDEO_PREVIEW_CACHE_DIR", cache_dir)
    return cache_dir


def test_get_or_create_preview__requests_share_one_job(
    cache_dir: Path, mocker: MockerFixture
) -> None:
    release_worker = threading.Event()

    def generate_preview(video_path: str, output_path: Path) -> None:
        release_worker.wait(timeout=WORKER_TIMEOUT_SECONDS)
        _write_clip(video_path=video_path, output_path=output_path)

    mock_generate = mocker.patch.object(preview, "generate_preview", side_effect=generate_preview)
    sample_id = uuid.uuid4()

    async def request_three_times() -> list[Path | None]:
        requests = [_start_request(sample_id=sample_id) for _ in range(3)]
        try:
            # Each request runs until it waits for the job, which cannot finish yet.
            await asyncio.sleep(0)
            assert list(cache_dir.glob("*.mp4")) == []
        finally:
            release_worker.set()
        return await asyncio.gather(*requests)

    preview_paths = asyncio.run(request_three_times())

    assert preview_paths == list(cache_dir.glob("*.mp4")) * 3
    assert mock_generate.call_count == 1


def test_get_or_create_preview__too_many_pending_jobs(mocker: MockerFixture) -> None:
    mocker.patch.object(preview_cache, "MAX_PENDING_JOBS", 1)
    release_worker = threading.Event()

    def generate_preview(video_path: str, output_path: Path) -> None:
        release_worker.wait(timeout=WORKER_TIMEOUT_SECONDS)
        _write_clip(video_path=video_path, output_path=output_path)

    mocker.patch.object(preview, "generate_preview", side_effect=generate_preview)
    rejected_sample_id = uuid.uuid4()

    async def request_during_and_after_other_job() -> tuple[Path | None, Path | None]:
        other_request = _start_request(sample_id=uuid.uuid4())
        try:
            await asyncio.sleep(0)
            path_during_job = await _start_request(sample_id=rejected_sample_id)
        finally:
            release_worker.set()
        await other_request
        return path_during_job, await _start_request(sample_id=rejected_sample_id)

    path_during_job, path_after_job = asyncio.run(request_during_and_after_other_job())

    assert path_during_job is None
    assert path_after_job is not None


def test_get_or_create_preview__wait_ends_before_job(mocker: MockerFixture) -> None:
    mocker.patch.object(preview_cache, "MAX_WAIT_SECONDS", SHORT_WAIT_SECONDS)
    release_worker = threading.Event()

    def generate_preview(video_path: str, output_path: Path) -> None:
        release_worker.wait(timeout=WORKER_TIMEOUT_SECONDS)
        _write_clip(video_path=video_path, output_path=output_path)

    mock_generate = mocker.patch.object(preview, "generate_preview", side_effect=generate_preview)
    sample_id = uuid.uuid4()

    async def request_during_and_after_job() -> tuple[Path | None, Path | None]:
        path_during_job = await _start_request(sample_id=sample_id)
        release_worker.set()
        mocker.patch.object(preview_cache, "MAX_WAIT_SECONDS", WORKER_TIMEOUT_SECONDS)
        return path_during_job, await _start_request(sample_id=sample_id)

    path_during_job, path_after_job = asyncio.run(request_during_and_after_job())

    assert path_during_job is None
    assert path_after_job is not None
    assert path_after_job.exists()
    assert mock_generate.call_count == 1


def test_get_or_create_preview__job_fails_after_wait_ends(mocker: MockerFixture) -> None:
    mocker.patch.object(preview_cache, "MAX_WAIT_SECONDS", SHORT_WAIT_SECONDS)
    release_worker = threading.Event()

    def generate_preview(video_path: str, output_path: Path) -> None:
        release_worker.wait(timeout=WORKER_TIMEOUT_SECONDS)
        raise OSError(f"Storage is not available: cannot write {output_path} from {video_path}")

    mock_generate = mocker.patch.object(preview, "generate_preview", side_effect=generate_preview)
    sample_id = uuid.uuid4()

    async def request_three_times() -> list[Path | None]:
        path_during_job = await _start_request(sample_id=sample_id)
        release_worker.set()
        mocker.patch.object(preview_cache, "MAX_WAIT_SECONDS", WORKER_TIMEOUT_SECONDS)
        path_of_failed_job = await _start_request(sample_id=sample_id)
        return [path_during_job, path_of_failed_job, await _start_request(sample_id=sample_id)]

    preview_paths = asyncio.run(request_three_times())

    assert preview_paths == [None, None, None]
    # The third request is in the retry delay, so it does not start a new job.
    assert mock_generate.call_count == 1


@pytest.mark.parametrize(
    ("retry_delay_seconds", "expected_call_count"),
    [(60, 1), (0, 2)],
)
def test_get_or_create_preview__retries_after_delay(
    mocker: MockerFixture, retry_delay_seconds: int, expected_call_count: int
) -> None:
    mocker.patch.object(preview_cache, "RETRY_DELAY_SECONDS", retry_delay_seconds)
    mock_generate = mocker.patch.object(
        preview, "generate_preview", side_effect=OSError("Storage is not available")
    )
    sample_id = uuid.uuid4()

    async def request_two_times() -> tuple[Path | None, Path | None]:
        first_path = await _start_request(sample_id=sample_id)
        mock_generate.side_effect = _write_clip
        return first_path, await _start_request(sample_id=sample_id)

    first_path, second_path = asyncio.run(request_two_times())

    assert first_path is None
    assert (second_path is not None and second_path.exists()) == (expected_call_count == 2)
    assert mock_generate.call_count == expected_call_count


def _start_request(sample_id: UUID) -> asyncio.Task[Path | None]:
    return asyncio.create_task(
        preview_cache.get_or_create_preview(sample_id=sample_id, video_path=VIDEO_PATH)
    )


def _write_clip(video_path: str, output_path: Path) -> None:
    assert video_path == VIDEO_PATH
    output_path.write_bytes(b"clip")
