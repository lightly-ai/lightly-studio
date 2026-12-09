"""Tests for the version API route."""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pytest_mock import MockerFixture

from lightly_studio import api_compatibility
from lightly_studio.api.routes.api import version
from lightly_studio.api.routes.api.status import HTTP_STATUS_OK

API_VERSION = 7
MIN_CLIENT_VERSION = "1.2.0"


@pytest.fixture(autouse=True)
def _patch_api_compatibility(mocker: MockerFixture) -> None:
    mocker.patch.object(api_compatibility, "API_VERSION", API_VERSION)
    mocker.patch.object(api_compatibility, "MIN_CLIENT_VERSION", MIN_CLIENT_VERSION)


def test_get_version(test_client: TestClient, mocker: MockerFixture, tmp_path: Path) -> None:
    version_file = tmp_path / "version-info.json"
    version_file.write_text(
        json.dumps({"version": "1.2.3", "git_sha": "abc1234", "is_tagged_commit": True})
    )
    mocker.patch.object(version, "version_file", version_file)

    response = test_client.get("/api/version")

    assert response.status_code == HTTP_STATUS_OK
    assert response.json() == {
        "version": "1.2.3",
        "git_sha": "abc1234",
        "is_tagged_commit": True,
        "api_version": API_VERSION,
        "min_client_version": MIN_CLIENT_VERSION,
    }


def test_get_version_falls_back_to_not_available(
    test_client: TestClient, mocker: MockerFixture, tmp_path: Path
) -> None:
    mocker.patch.object(version, "version_file", tmp_path / "missing.json")

    response = test_client.get("/api/version")

    assert response.status_code == HTTP_STATUS_OK
    assert response.json() == {
        "version": "version not available",
        "git_sha": "version not available",
        "is_tagged_commit": False,
        "api_version": API_VERSION,
        "min_client_version": MIN_CLIENT_VERSION,
    }
