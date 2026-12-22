from __future__ import annotations

import contextlib
import time
from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from pytest_mock import MockerFixture
from sqlmodel import Session

from lightly_studio.api.app import app
from lightly_studio.database import db_manager
from lightly_studio.jobs import job_runner
from lightly_studio.jobs.in_process_job_runner import InProcessJobRunner
from lightly_studio.transport.remote.http_ingestion_transport import HttpIngestionTransport


@pytest.fixture
def transport(
    test_client: TestClient, db_session: Session, mocker: MockerFixture
) -> Generator[HttpIngestionTransport, None, None]:
    """The transport for the app in this process. The jobs run in a new runner."""
    runner = InProcessJobRunner()
    app.dependency_overrides[job_runner.get_job_runner] = lambda: runner
    # DuckDB has one connection, so the jobs use the test session.
    mocker.patch.object(db_manager, "session", return_value=contextlib.nullcontext(db_session))
    mocker.patch.object(time, "sleep")
    yield HttpIngestionTransport(client=test_client)
    runner.shutdown()
    app.dependency_overrides.pop(job_runner.get_job_runner, None)
