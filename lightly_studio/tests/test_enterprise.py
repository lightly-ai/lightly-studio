"""Tests for the enterprise remote connection module."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

import fsspec
import httpx
import pytest
import requests
from adlfs import AzureBlobFileSystem  # type: ignore[import-untyped]
from gcsfs import GCSFileSystem  # type: ignore[import-untyped]
from pytest_mock import MockerFixture, MockType

from lightly_studio import ca_bundle, enterprise
from lightly_studio.analytics import tracking
from lightly_studio.database import db_manager
from lightly_studio.dataset import env
from lightly_studio.transport import active_transport
from lightly_studio.transport.remote import server_compatibility
from lightly_studio.transport.remote.http_transport import HttpTransport
from tests import helpers_tls


@pytest.fixture(autouse=True)
def _patch_env_vars(mocker: MockerFixture) -> None:
    """Clear enterprise env vars so tests are not affected by local config."""
    mocker.patch.dict(os.environ, {}, clear=True)
    mocker.patch.object(enterprise, "LIGHTLY_STUDIO_API_URL", None)
    mocker.patch.object(enterprise, "LIGHTLY_STUDIO_TOKEN", None)
    mocker.patch.object(enterprise, "LIGHTLY_STUDIO_API_KEY", None)


@pytest.fixture
def patch_db_connect(mocker: MockerFixture) -> MockType:
    return mocker.patch.object(db_manager, "connect_without_migrations")


def test_connect__success(mocker: MockerFixture, patch_db_connect: MockType) -> None:
    mock_response = mocker.MagicMock()
    mock_response.status_code = 200
    mock_response.ok = True
    mock_response.json.return_value = {
        "engine_url": "postgresql://lightly:secret@10.0.0.5:5433/lightly_studio"
    }
    mock_get = mocker.patch.object(requests, "get", return_value=mock_response)

    enterprise.connect(api_url="http://10.0.0.5:8100", token="token")

    mock_get.assert_called_once_with(
        url="http://10.0.0.5:8100/auth/api/v1/enterprise-connect",
        headers={"Authorization": "Bearer token"},
        timeout=10,
    )
    patch_db_connect.assert_called_once_with(
        db_url="postgresql://lightly:secret@10.0.0.5:5433/lightly_studio"
    )


@pytest.mark.parametrize(
    ("credentials", "bearer"), [({"api_key": "ls_key"}, "ls_key"), ({"token": "jwt"}, "jwt")]
)
def test_connect__http_client(
    mocker: MockerFixture, patch_db_connect: MockType, credentials: dict[str, str], bearer: str
) -> None:
    mocker.patch.object(env, "LIGHTLY_STUDIO_HTTP_CLIENT", True)
    mocker.patch.object(active_transport._active, "transport", None)
    mocker.patch.object(db_manager._client_mode, "remote", False)
    mock_client = mocker.patch.object(httpx, "Client")
    mock_check = mocker.patch.object(server_compatibility, "check_server_compatibility")
    mock_post = mocker.patch.object(requests, "post")
    mock_get = mocker.patch.object(requests, "get")

    enterprise.connect(api_url="http://10.0.0.5:8100/", **credentials)

    assert isinstance(active_transport.get_transport(), HttpTransport)
    mock_client.assert_called_once_with(
        base_url="http://10.0.0.5:8100",
        headers={"X-Action-Source": "sdk", "Authorization": f"Bearer {bearer}"},
        timeout=httpx.Timeout(timeout=60.0, connect=10.0),
    )
    mock_check.assert_called_once_with(client=mock_client.return_value)
    mock_post.assert_not_called()
    mock_get.assert_not_called()
    patch_db_connect.assert_not_called()


def test_connect__http_client_incompatible_server(mocker: MockerFixture) -> None:
    mocker.patch.object(env, "LIGHTLY_STUDIO_HTTP_CLIENT", True)
    mocker.patch.object(active_transport._active, "transport", None)
    mock_client = mocker.patch.object(httpx, "Client")
    check_error = RuntimeError("Upgrade the server.")
    mocker.patch.object(server_compatibility, "check_server_compatibility", side_effect=check_error)

    with pytest.raises(RuntimeError, match=r"Upgrade the server\."):
        enterprise.connect(api_url="http://10.0.0.5:8100", api_key="ls_key")

    assert active_transport._active.transport is None
    mock_client.return_value.close.assert_called_once_with()


def test_connect__success_api_key(mocker: MockerFixture, patch_db_connect: MockType) -> None:
    mock_response = mocker.MagicMock()
    mock_response.status_code = 200
    mock_response.ok = True
    mock_response.json.return_value = {
        "engine_url": "postgresql://lightly:secret@10.0.0.5:5433/lightly_studio"
    }
    mock_post = mocker.patch.object(requests, "post", return_value=mock_response)

    enterprise.connect(api_url="http://10.0.0.5:8100", api_key="ls_testkey")

    mock_post.assert_called_once_with(
        url="http://10.0.0.5:8100/auth/api/v1/api-key-login",
        json={"api_key": "ls_testkey"},
        timeout=10,
    )
    patch_db_connect.assert_called_once_with(
        db_url="postgresql://lightly:secret@10.0.0.5:5433/lightly_studio"
    )


def test_connect__success_api_key_env_var(
    mocker: MockerFixture,
    patch_db_connect: MockType,  # noqa: ARG001
) -> None:
    mocker.patch.object(enterprise, "LIGHTLY_STUDIO_API_URL", "http://10.0.0.5:8100")
    mocker.patch.object(enterprise, "LIGHTLY_STUDIO_API_KEY", "ls_envkey")

    mock_response = mocker.MagicMock()
    mock_response.status_code = 200
    mock_response.ok = True
    mock_response.json.return_value = {
        "engine_url": "postgresql://lightly:secret@10.0.0.5:5433/lightly_studio"
    }
    mock_post = mocker.patch.object(requests, "post", return_value=mock_response)

    enterprise.connect()

    mock_post.assert_called_once_with(
        url="http://10.0.0.5:8100/auth/api/v1/api-key-login",
        json={"api_key": "ls_envkey"},
        timeout=10,
    )


def test_connect__success_env_vars(
    mocker: MockerFixture,
    patch_db_connect: None,  # noqa: ARG001
) -> None:
    mocker.patch.object(enterprise, "LIGHTLY_STUDIO_API_URL", "http://10.0.0.5:8100")
    mocker.patch.object(enterprise, "LIGHTLY_STUDIO_TOKEN", "token")

    mock_response = mocker.MagicMock()
    mock_response.status_code = 200
    mock_response.ok = True
    mock_response.json.return_value = {
        "engine_url": "postgresql://lightly:secret@10.0.0.5:5433/lightly_studio"
    }
    mock_get = mocker.patch.object(requests, "get", return_value=mock_response)

    enterprise.connect()

    mock_get.assert_called_once_with(
        url="http://10.0.0.5:8100/auth/api/v1/enterprise-connect",
        headers={"Authorization": "Bearer token"},
        timeout=10,
    )


def test_connect__strips_trailing_slash(
    mocker: MockerFixture,
    patch_db_connect: MockType,  # noqa: ARG001
) -> None:
    mock_response = mocker.MagicMock()
    mock_response.status_code = 200
    mock_response.ok = True
    mock_response.json.return_value = {
        "engine_url": "postgresql://lightly:secret@10.0.0.5:5433/lightly_studio"
    }
    mock_get = mocker.patch.object(requests, "get", return_value=mock_response)

    enterprise.connect(api_url="http://10.0.0.5:8100/", token="tok")

    mock_get.assert_called_once_with(
        url="http://10.0.0.5:8100/auth/api/v1/enterprise-connect",
        headers={"Authorization": "Bearer tok"},
        timeout=10,
    )


def test_connect__explicit_params_over_env(
    mocker: MockerFixture,
    patch_db_connect: None,  # noqa: ARG001
) -> None:
    """Test that explicit parameters take precedence over env vars."""
    mocker.patch.object(enterprise, "LIGHTLY_STUDIO_API_URL", "http://10.0.0.5:8100")
    mocker.patch.object(enterprise, "LIGHTLY_STUDIO_TOKEN", "token")

    mock_response = mocker.MagicMock()
    mock_response.status_code = 200
    mock_response.ok = True
    mock_response.json.return_value = {
        "engine_url": "postgresql://lightly:secret@10.0.0.5:5433/lightly_studio"
    }
    mock_get = mocker.patch.object(requests, "get", return_value=mock_response)

    enterprise.connect(api_url="http://10.0.0.6:8100", token="explicit-token")

    mock_get.assert_called_once_with(
        url="http://10.0.0.6:8100/auth/api/v1/enterprise-connect",
        headers={"Authorization": "Bearer explicit-token"},
        timeout=10,
    )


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


def test_connect__token_expired_401(mocker: MockerFixture, patch_db_connect: MockType) -> None:
    mock_response = mocker.MagicMock()
    mock_response.status_code = 401
    mocker.patch.object(requests, "get", return_value=mock_response)

    with pytest.raises(PermissionError, match="token may have expired"):
        enterprise.connect(api_url="http://host:8100", token="expired-token")

    patch_db_connect.assert_not_called()


def test_connect__api_key_invalid_401(mocker: MockerFixture, patch_db_connect: MockType) -> None:
    mock_response = mocker.MagicMock()
    mock_response.status_code = 401
    mocker.patch.object(requests, "post", return_value=mock_response)

    with pytest.raises(PermissionError, match="invalid or expired API key"):
        enterprise.connect(api_url="http://host:8100", api_key="ls_invalid")

    patch_db_connect.assert_not_called()


def test_connect__not_admin_403(mocker: MockerFixture, patch_db_connect: MockType) -> None:
    mock_response = mocker.MagicMock()
    mock_response.status_code = 403
    mocker.patch.object(requests, "get", return_value=mock_response)

    with pytest.raises(PermissionError, match="admin role required"):
        enterprise.connect(api_url="http://host:8100", token="editor-token")

    patch_db_connect.assert_not_called()


def test_connect__server_not_configured_503(
    mocker: MockerFixture, patch_db_connect: MockType
) -> None:
    mock_response = mocker.MagicMock()
    mock_response.status_code = 503
    mocker.patch.object(requests, "get", return_value=mock_response)

    with pytest.raises(RuntimeError, match="not configured for remote connections"):
        enterprise.connect(api_url="http://host:8100", token="tok")

    patch_db_connect.assert_not_called()


def test_connect__ssl_error(mocker: MockerFixture, patch_db_connect: MockType) -> None:
    mocker.patch.object(
        requests, "get", side_effect=requests.exceptions.SSLError("certificate verify failed")
    )

    with pytest.raises(ConnectionError, match="SSL error connecting to"):
        enterprise.connect(api_url="https://host:8100", token="tok")

    patch_db_connect.assert_not_called()


def test_connect__connection_error(
    mocker: MockerFixture,
    patch_db_connect: MockType,
    caplog: pytest.LogCaptureFixture,
) -> None:
    request_error = requests.ConnectionError("refused")
    mocker.patch.object(requests, "get", side_effect=request_error)

    with pytest.raises(ConnectionError, match="Could not reach LightlyStudio") as exc_info:
        enterprise.connect(api_url="http://unreachable:8100", token="tok")

    assert exc_info.value.__cause__ is request_error
    assert "Failed to connect to LightlyStudio enterprise instance." in caplog.messages
    patch_db_connect.assert_not_called()


def test_send_connect_request__missing_credentials_raises() -> None:
    with pytest.raises(ValueError, match="Either token or api_key is required"):
        enterprise._send_connect_request(
            api_url="http://host:8100",
            token=None,
            api_key=None,
        )


def test_connect__sets_aws_env_vars(
    mocker: MockerFixture,
    patch_db_connect: MockType,  # noqa: ARG001
) -> None:
    access_key_id = "AKIAIOSFODNN7EXAMPLE"
    secret_access_key = "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY"

    mock_response = mocker.MagicMock()
    mock_response.status_code = 200
    mock_response.ok = True
    mock_response.json.return_value = {
        "engine_url": "postgresql://lightly:secret@10.0.0.5:5433/lightly_studio",
        "cloud_credentials": {
            "AWS_ACCESS_KEY_ID": access_key_id,
            "AWS_SECRET_ACCESS_KEY": secret_access_key,
        },
    }
    mocker.patch.object(requests, "get", return_value=mock_response)

    enterprise.connect(api_url="http://10.0.0.5:8100", token="token")

    assert os.environ["AWS_ACCESS_KEY_ID"] == access_key_id
    assert os.environ["AWS_SECRET_ACCESS_KEY"] == secret_access_key


def test_connect__writes_ca_bundle(
    mocker: MockerFixture,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    patch_db_connect: MockType,  # noqa: ARG001
) -> None:
    mocker.patch.object(ca_bundle, "_written_files", [])
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    ca_pem = helpers_tls.create_ca(common_name="Test Root CA").certificate_pem()
    mock_response = mocker.MagicMock()
    mock_response.status_code = 200
    mock_response.ok = True
    mock_response.json.return_value = {
        "engine_url": "postgresql://lightly:secret@10.0.0.5:5433/lightly_studio",
        "cloud_credentials": {"AWS_ACCESS_KEY_ID": "key", "AWS_CA_BUNDLE_PEM": ca_pem},
    }
    mocker.patch.object(requests, "get", return_value=mock_response)

    enterprise.connect(api_url="http://10.0.0.5:8100", token="token")

    assert "AWS_CA_BUNDLE_PEM" not in os.environ
    assert Path(os.environ["AWS_CA_BUNDLE"]).read_text().endswith(ca_pem)
    ca_bundle.delete_ca_bundles(keep=None)


def test_connect__applies_gcs_runtime_config(
    mocker: MockerFixture,
    patch_db_connect: MockType,  # noqa: ARG001
) -> None:
    mocker.patch.dict(fsspec.config.conf, {}, clear=True)
    clear_cache = mocker.spy(GCSFileSystem, "clear_instance_cache")
    storage_options = {"project": "test-project", "token": "anon"}
    serialized_options = json.dumps(storage_options)
    mock_response = mocker.MagicMock()
    mock_response.status_code = 200
    mock_response.ok = True
    mock_response.json.return_value = {
        "engine_url": "postgresql://lightly:secret@10.0.0.5:5433/lightly_studio",
        "cloud_credentials": {"FSSPEC_GCS": serialized_options},
    }
    mocker.patch.object(requests, "get", return_value=mock_response)

    enterprise.connect(api_url="http://10.0.0.5:8100", token="token")

    assert os.environ["FSSPEC_GCS"] == serialized_options
    assert fsspec.config.conf["gcs"] == storage_options
    clear_cache.assert_called_once_with()


def test_connect__applies_azure_runtime_config(
    mocker: MockerFixture,
    patch_db_connect: MockType,  # noqa: ARG001
) -> None:
    mocker.patch.dict(fsspec.config.conf, {}, clear=True)
    clear_cache = mocker.spy(AzureBlobFileSystem, "clear_instance_cache")
    storage_options = {"account_name": "test-account", "account_key": "test-key"}
    serialized_options = json.dumps(storage_options)
    mock_response = mocker.MagicMock()
    mock_response.status_code = 200
    mock_response.ok = True
    mock_response.json.return_value = {
        "engine_url": "postgresql://lightly:secret@10.0.0.5:5433/lightly_studio",
        "cloud_credentials": {"FSSPEC_ABFS": serialized_options},
    }
    mocker.patch.object(requests, "get", return_value=mock_response)

    enterprise.connect(api_url="http://10.0.0.5:8100", token="token")

    assert os.environ["FSSPEC_ABFS"] == serialized_options
    assert fsspec.config.conf["abfs"] == storage_options
    clear_cache.assert_called_once_with()


def test_connect__aws_missing_skips_env(
    mocker: MockerFixture,
    patch_db_connect: MockType,  # noqa: ARG001
) -> None:
    mock_response = mocker.MagicMock()
    mock_response.status_code = 200
    mock_response.ok = True
    mock_response.json.return_value = {
        "engine_url": "postgresql://lightly:secret@10.0.0.5:5433/lightly_studio",
    }
    mocker.patch.object(requests, "get", return_value=mock_response)

    enterprise.connect(api_url="http://10.0.0.5:8100", token="token")

    assert "AWS_ACCESS_KEY_ID" not in os.environ
    assert "AWS_SECRET_ACCESS_KEY" not in os.environ


def test_connect__identifies_and_tracks_with_token(
    mocker: MockerFixture,
    patch_db_connect: MockType,  # noqa: ARG001
) -> None:
    mock_response = mocker.MagicMock()
    mock_response.status_code = 200
    mock_response.ok = True
    mock_response.json.return_value = {
        "engine_url": "postgresql://lightly:secret@10.0.0.5:5433/lightly_studio",
        "user_email": "user@example.com",
    }
    mocker.patch.object(requests, "get", return_value=mock_response)
    mock_identify = mocker.patch.object(tracking, "identify")
    mock_track = mocker.patch.object(tracking, "track")

    enterprise.connect(api_url="http://10.0.0.5:8100", token="token")

    mock_identify.assert_called_once_with(email="user@example.com")
    assert mock_track.call_args_list == [
        mocker.call(
            event=tracking.ENTERPRISE_CONNECTION_ATTEMPTED,
            properties={"auth_method": "token", "has_cloud_credentials": False},
        ),
        mocker.call(
            event=tracking.ENTERPRISE_CONNECTION_ESTABLISHED,
            properties={"auth_method": "token", "has_cloud_credentials": False},
        ),
    ]


def test_connect__identifies_and_tracks_with_api_key(
    mocker: MockerFixture,
    patch_db_connect: MockType,  # noqa: ARG001
) -> None:
    mock_response = mocker.MagicMock()
    mock_response.status_code = 200
    mock_response.ok = True
    mock_response.json.return_value = {
        "engine_url": "postgresql://lightly:secret@10.0.0.5:5433/lightly_studio",
        "user_email": "user@example.com",
        "cloud_credentials": {"AWS_ACCESS_KEY_ID": "AKID", "AWS_SECRET_ACCESS_KEY": "secret"},
    }
    mocker.patch.object(requests, "post", return_value=mock_response)
    mock_identify = mocker.patch.object(tracking, "identify")
    mock_track = mocker.patch.object(tracking, "track")

    enterprise.connect(api_url="http://10.0.0.5:8100", api_key="ls_testkey")

    mock_identify.assert_called_once_with(email="user@example.com")
    assert mock_track.call_args_list == [
        mocker.call(
            event=tracking.ENTERPRISE_CONNECTION_ATTEMPTED,
            properties={"auth_method": "api_key", "has_cloud_credentials": True},
        ),
        mocker.call(
            event=tracking.ENTERPRISE_CONNECTION_ESTABLISHED,
            properties={"auth_method": "api_key", "has_cloud_credentials": True},
        ),
    ]


def test_connect__tracks_attempted_but_not_established_when_db_connect_fails(
    mocker: MockerFixture,
) -> None:
    mock_response = mocker.MagicMock()
    mock_response.status_code = 200
    mock_response.ok = True
    mock_response.json.return_value = {
        "engine_url": "postgresql://lightly:secret@10.0.0.5:5433/lightly_studio",
        "user_email": "user@example.com",
    }
    mocker.patch.object(requests, "get", return_value=mock_response)
    mocker.patch.object(
        db_manager,
        "connect_without_migrations",
        side_effect=ConnectionError("PostgreSQL unavailable"),
    )
    mock_identify = mocker.patch.object(tracking, "identify")
    mock_track = mocker.patch.object(tracking, "track")

    with pytest.raises(ConnectionError, match="PostgreSQL unavailable"):
        enterprise.connect(api_url="http://10.0.0.5:8100", token="token")

    mock_identify.assert_called_once_with(email="user@example.com")
    mock_track.assert_called_once_with(
        event=tracking.ENTERPRISE_CONNECTION_ATTEMPTED,
        properties={"auth_method": "token", "has_cloud_credentials": False},
    )


def test_connect__skips_tracking_without_email(
    mocker: MockerFixture,
    patch_db_connect: MockType,  # noqa: ARG001
) -> None:
    mock_response = mocker.MagicMock()
    mock_response.status_code = 200
    mock_response.ok = True
    mock_response.json.return_value = {
        "engine_url": "postgresql://lightly:secret@10.0.0.5:5433/lightly_studio",
    }
    mocker.patch.object(requests, "get", return_value=mock_response)
    mock_identify = mocker.patch.object(tracking, "identify")
    mock_track = mocker.patch.object(tracking, "track")

    enterprise.connect(api_url="http://10.0.0.5:8100", token="token")

    mock_identify.assert_not_called()
    mock_track.assert_not_called()
