"""Tests for the enterprise remote connection module."""

from __future__ import annotations

import os

import httpx
import pytest
from pytest_mock import MockerFixture

from lightly_studio import enterprise
from lightly_studio.database import db_manager
from lightly_studio.transport import active_transport
from lightly_studio.transport.remote import server_compatibility
from lightly_studio.transport.remote.http_transport import HttpTransport


@pytest.fixture(autouse=True)
def _patch_env_vars(mocker: MockerFixture) -> None:
    """Clear enterprise env vars so tests are not affected by local config."""
    mocker.patch.dict(os.environ, {}, clear=True)
    mocker.patch.object(enterprise, "LIGHTLY_STUDIO_API_URL", None)
    mocker.patch.object(enterprise, "LIGHTLY_STUDIO_TOKEN", None)
    mocker.patch.object(enterprise, "LIGHTLY_STUDIO_API_KEY", None)


@pytest.mark.parametrize(
    ("credentials", "bearer"), [({"api_key": "ls_key"}, "ls_key"), ({"token": "jwt"}, "jwt")]
)
def test_connect(mocker: MockerFixture, credentials: dict[str, str], bearer: str) -> None:
    mocker.patch.object(active_transport._active, "transport", None)
    mocker.patch.object(db_manager._client_mode, "remote", False)
    mock_client = mocker.patch.object(httpx, "Client")
    mock_check = mocker.patch.object(server_compatibility, "check_server_compatibility")
    mock_db_connect = mocker.patch.object(db_manager, "connect_without_migrations")

    enterprise.connect(api_url="http://10.0.0.5:8100/", **credentials)

    assert isinstance(active_transport.get_transport(), HttpTransport)
    mock_client.assert_called_once_with(
        base_url="http://10.0.0.5:8100",
        headers={"X-Action-Source": "sdk", "Authorization": f"Bearer {bearer}"},
        timeout=httpx.Timeout(timeout=60.0, connect=10.0),
    )
    mock_check.assert_called_once_with(client=mock_client.return_value)
    mock_db_connect.assert_not_called()


def test_connect__incompatible_server(mocker: MockerFixture) -> None:
    mocker.patch.object(active_transport._active, "transport", None)
    mock_client = mocker.patch.object(httpx, "Client")
    check_error = RuntimeError("Upgrade the server.")
    mocker.patch.object(server_compatibility, "check_server_compatibility", side_effect=check_error)

    with pytest.raises(RuntimeError, match=r"Upgrade the server\."):
        enterprise.connect(api_url="http://10.0.0.5:8100", api_key="ls_key")

    assert active_transport._active.transport is None
    mock_client.return_value.close.assert_called_once_with()


def test_connect__explicit_api_key_and_env_token_raises(mocker: MockerFixture) -> None:
    mocker.patch.object(enterprise, "LIGHTLY_STUDIO_TOKEN", "env-token")

    with pytest.raises(ValueError, match="Exactly one of token or api_key must be provided"):
        enterprise.connect(api_url="http://10.0.0.5:8100", api_key="ls_explicit")


def test_connect__explicit_token_and_env_api_key_raises(mocker: MockerFixture) -> None:
    mocker.patch.object(enterprise, "LIGHTLY_STUDIO_API_KEY", "ls_env")

    with pytest.raises(ValueError, match="Exactly one of token or api_key must be provided"):
        enterprise.connect(api_url="http://10.0.0.5:8100", token="explicit-token")


def test_connect__missing_api_url_raises() -> None:
    with pytest.raises(ValueError, match="api_url is required"):
        enterprise.connect(api_url=None, token="some-token")


def test_connect__missing_token_and_api_key_raises() -> None:
    with pytest.raises(ValueError, match="Exactly one of token or api_key must be provided"):
        enterprise.connect(api_url="http://host:8100", token=None, api_key=None)


def test_connect__both_token_and_api_key_raises() -> None:
    with pytest.raises(ValueError, match="Exactly one of token or api_key must be provided"):
        enterprise.connect(api_url="http://host:8100", token="token", api_key="ls_key")


def test_connect__env_vars(mocker: MockerFixture) -> None:
    mocker.patch.object(enterprise, "LIGHTLY_STUDIO_API_URL", "https://studio.example.com")
    mocker.patch.object(enterprise, "LIGHTLY_STUDIO_API_KEY", "ls_env")
    mocker.patch.object(active_transport._active, "transport", None)
    mocker.patch.object(db_manager._client_mode, "remote", False)
    mock_client = mocker.patch.object(httpx, "Client")
    mocker.patch.object(server_compatibility, "check_server_compatibility")

    enterprise.connect()

    mock_client.assert_called_once_with(
        base_url="https://studio.example.com",
        headers={"X-Action-Source": "sdk", "Authorization": "Bearer ls_env"},
        timeout=httpx.Timeout(timeout=60.0, connect=10.0),
    )
