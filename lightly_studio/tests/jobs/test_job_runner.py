from __future__ import annotations

from lightly_studio.jobs import job_runner
from lightly_studio.jobs.in_process_job_runner import InProcessJobRunner


def test_get_job_runner() -> None:
    runner = job_runner.get_job_runner()

    assert isinstance(runner, InProcessJobRunner)
    assert job_runner.get_job_runner() is runner
