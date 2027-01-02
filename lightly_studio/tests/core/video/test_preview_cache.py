from __future__ import annotations

import asyncio
import functools
import os
import threading
import time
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
# Two clips fit in the cache, three do not.
MAX_CACHE_MB = 1
CLIP_BYTES = 400 * 1024
# A temporary file of an encode that stopped two hours ago
STALE_TEMP_FILE_AGE_SECONDS = 2 * 3600


@pytest.fixture(autouse=True)
def cache_dir(tmp_path: Path, mocker: MockerFixture) -> Path:
    cache_dir = tmp_path / "previews"
    mocker.patch.object(env, "LIGHTLY_STUDIO_VIDEO_PREVIEW_CACHE_DIR", cache_dir)
    return cache_dir


def test_get_or_create_preview__requests_share_one_job(
    cache_dir: Path, mocker: MockerFixture
) -> None:
    release_worker = threading.Event()

    mock_generate = mocker.patch.object(
        preview,
        "generate_preview",
        side_effect=functools.partial(_write_clip_when_released, release_worker=release_worker),
    )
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

    mocker.patch.object(
        preview,
        "generate_preview",
        side_effect=functools.partial(_write_clip_when_released, release_worker=release_worker),
    )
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

    mock_generate = mocker.patch.object(
        preview,
        "generate_preview",
        side_effect=functools.partial(_write_clip_when_released, release_worker=release_worker),
    )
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
    mocker.patch.object(preview_cache, "RETRY_DELAY_SECONDS", 60)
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


def test_get_or_create_preview__removes_least_recently_used_clips(
    cache_dir: Path, mocker: MockerFixture
) -> None:
    mocker.patch.object(env, "LIGHTLY_STUDIO_VIDEO_PREVIEW_CACHE_MAX_MB", MAX_CACHE_MB)
    mocker.patch.object(preview, "generate_preview", side_effect=_write_clip)
    first_id, second_id, third_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    first_path = _get_preview(sample_id=first_id)
    second_path = _get_preview(sample_id=second_id)
    assert first_path is not None
    assert second_path is not None
    os.utime(first_path, (1000, 1000))
    os.utime(second_path, (2000, 2000))

    # The first clip is used again, so the second clip is the least recently used.
    assert _get_preview(sample_id=first_id) == first_path
    third_path = _get_preview(sample_id=third_id)

    assert third_path is not None
    assert sorted(cache_dir.glob("*.mp4")) == sorted([first_path, third_path])


def test_get_or_create_preview__cache_hit_keeps_modification_time(mocker: MockerFixture) -> None:
    mocker.patch.object(preview, "generate_preview", side_effect=_write_clip)
    sample_id = uuid.uuid4()
    path = _get_preview(sample_id=sample_id)
    assert path is not None
    os.utime(path, (1000, 1000))

    assert _get_preview(sample_id=sample_id) == path

    # The ETag of the response comes from the modification time.
    assert path.stat().st_mtime == 1000
    assert path.stat().st_atime > 1000


def test_get_or_create_preview__serves_clip_when_marking_fails(mocker: MockerFixture) -> None:
    mock_generate = mocker.patch.object(preview, "generate_preview", side_effect=_write_clip)
    sample_id = uuid.uuid4()
    path = _get_preview(sample_id=sample_id)
    mocker.patch.object(os, "utime", side_effect=PermissionError("The clip is open."))

    assert _get_preview(sample_id=sample_id) == path
    mock_generate.assert_called_once()


def test_get_or_create_preview__removes_stale_temp_files(
    cache_dir: Path, mocker: MockerFixture
) -> None:
    mocker.patch.object(preview, "generate_preview", side_effect=_write_clip)
    cache_dir.mkdir()
    stale_temp_path = _temp_file_path(cache_dir=cache_dir)
    running_temp_path = _temp_file_path(cache_dir=cache_dir)
    stale_temp_path.write_bytes(b"")
    running_temp_path.write_bytes(b"")
    stale_time = time.time() - STALE_TEMP_FILE_AGE_SECONDS
    os.utime(stale_temp_path, (stale_time, stale_time))

    _get_preview(sample_id=uuid.uuid4())

    assert not stale_temp_path.exists()
    assert running_temp_path.exists()


def test_get_or_create_preview__keeps_files_of_other_programs(
    cache_dir: Path, mocker: MockerFixture
) -> None:
    mocker.patch.object(env, "LIGHTLY_STUDIO_VIDEO_PREVIEW_CACHE_MAX_MB", 0)
    mocker.patch.object(preview, "generate_preview", side_effect=_write_clip)
    cache_dir.mkdir()
    other_video_path = cache_dir / "holiday.mp4"
    # 36 hexadecimal characters, but not a UUID
    other_clip_like_path = cache_dir / "0123456789abcdef0123456789abcdef0123-0123456789abcdef.mp4"
    other_temp_path = cache_dir / "notes.tmp"
    other_video_path.write_bytes(bytes(CLIP_BYTES))
    other_clip_like_path.write_bytes(bytes(CLIP_BYTES))
    other_temp_path.write_bytes(b"")
    stale_time = time.time() - STALE_TEMP_FILE_AGE_SECONDS
    os.utime(other_temp_path, (stale_time, stale_time))

    _get_preview(sample_id=uuid.uuid4())

    assert other_video_path.exists()
    assert other_clip_like_path.exists()
    assert other_temp_path.exists()


def test_get_or_create_preview__keeps_new_clip_above_limit(
    cache_dir: Path, mocker: MockerFixture
) -> None:
    mocker.patch.object(env, "LIGHTLY_STUDIO_VIDEO_PREVIEW_CACHE_MAX_MB", 0)
    mocker.patch.object(preview, "generate_preview", side_effect=_write_clip)

    _get_preview(sample_id=uuid.uuid4())
    new_path = _get_preview(sample_id=uuid.uuid4())

    assert new_path is not None
    assert list(cache_dir.glob("*.mp4")) == [new_path]


def test_get_or_create_preview__continues_after_failed_removal(
    cache_dir: Path, mocker: MockerFixture
) -> None:
    mocker.patch.object(env, "LIGHTLY_STUDIO_VIDEO_PREVIEW_CACHE_MAX_MB", MAX_CACHE_MB)
    mocker.patch.object(preview, "generate_preview", side_effect=_write_clip)
    first_path = _get_preview(sample_id=uuid.uuid4())
    second_path = _get_preview(sample_id=uuid.uuid4())
    assert first_path is not None
    assert second_path is not None
    os.utime(first_path, (1000, 1000))
    os.utime(second_path, (2000, 2000))
    unlink = Path.unlink

    def unlink_except_first_clip(path: Path, missing_ok: bool = False) -> None:
        if path == first_path:
            raise PermissionError("The clip is open in another process.")
        unlink(path, missing_ok=missing_ok)

    mocker.patch.object(Path, "unlink", autospec=True, side_effect=unlink_except_first_clip)

    third_path = _get_preview(sample_id=uuid.uuid4())

    assert third_path is not None
    assert sorted(cache_dir.glob("*.mp4")) == sorted([first_path, third_path])


def test_get_or_create_preview__ignores_unreadable_files_of_other_programs(
    cache_dir: Path, mocker: MockerFixture
) -> None:
    mocker.patch.object(env, "LIGHTLY_STUDIO_VIDEO_PREVIEW_CACHE_MAX_MB", 0)
    mocker.patch.object(preview, "generate_preview", side_effect=_write_clip)
    cache_dir.mkdir()
    # The stat of a symlink to itself raises an error.
    (cache_dir / "notes").symlink_to("notes")

    old_path = _get_preview(sample_id=uuid.uuid4())
    new_path = _get_preview(sample_id=uuid.uuid4())

    assert old_path is not None
    assert new_path is not None
    assert list(cache_dir.glob("*.mp4")) == [new_path]


def test_get_or_create_preview__ignores_unreadable_clips(
    cache_dir: Path, mocker: MockerFixture
) -> None:
    mocker.patch.object(env, "LIGHTLY_STUDIO_VIDEO_PREVIEW_CACHE_MAX_MB", 0)
    mocker.patch.object(preview, "generate_preview", side_effect=_write_clip)
    cache_dir.mkdir()
    # The stat of a symlink to itself raises an error.
    unreadable_clip_name = f"{uuid.uuid4()}-{'0' * 16}.mp4"
    (cache_dir / unreadable_clip_name).symlink_to(unreadable_clip_name)

    old_path = _get_preview(sample_id=uuid.uuid4())
    new_path = _get_preview(sample_id=uuid.uuid4())

    assert old_path is not None
    assert new_path is not None
    assert not old_path.exists()
    assert new_path.exists()


def test_get_or_create_preview__keeps_clip_when_cleanup_fails(mocker: MockerFixture) -> None:
    mocker.patch.object(preview, "generate_preview", side_effect=_write_clip)
    mocker.patch.object(os, "scandir", side_effect=PermissionError("No access to the cache."))

    path = _get_preview(sample_id=uuid.uuid4())

    assert path is not None
    assert path.exists()


def test_get_or_create_preview__clip_removed_by_other_cleanup(mocker: MockerFixture) -> None:
    mocker.patch.object(preview, "generate_preview", side_effect=_write_clip)

    def remove_new_clip(new_clip: Path, **_: object) -> None:
        new_clip.unlink()

    mocker.patch.object(preview_cache, "_remove_old_files", side_effect=remove_new_clip)

    assert _get_preview(sample_id=uuid.uuid4()) is None


def _get_preview(sample_id: UUID) -> Path | None:
    return asyncio.run(
        preview_cache.get_or_create_preview(sample_id=sample_id, video_path=VIDEO_PATH)
    )


def _start_request(sample_id: UUID) -> asyncio.Task[Path | None]:
    return asyncio.create_task(
        preview_cache.get_or_create_preview(sample_id=sample_id, video_path=VIDEO_PATH)
    )


def _temp_file_path(cache_dir: Path) -> Path:
    clip_name = f"{uuid.uuid4()}-{'0' * 16}.mp4"
    return cache_dir / f".{clip_name}.{uuid.uuid4().hex}.tmp"


def _write_clip(video_path: str, output_path: Path) -> None:
    assert video_path == VIDEO_PATH
    output_path.write_bytes(bytes(CLIP_BYTES))


def _write_clip_when_released(
    release_worker: threading.Event, video_path: str, output_path: Path
) -> None:
    release_worker.wait(timeout=WORKER_TIMEOUT_SECONDS)
    _write_clip(video_path=video_path, output_path=output_path)
