"""Check that a server and this client can work together over HTTP."""

from __future__ import annotations

from importlib import metadata

import httpx
from packaging.version import Version
from pydantic import BaseModel, ValidationError

from lightly_studio import api_compatibility

_VERSION_PATH = "/api/version"


class _ServerVersion(BaseModel):
    api_version: int
    min_client_version: str


def check_server_compatibility(client: httpx.Client) -> None:
    """Check that the server accepts this client and that this client can use the server.

    Raises:
        RuntimeError: If the client or the server is too old.
    """
    server_version = _get_server_version(client=client)
    _check_client_version(min_client_version=server_version.min_client_version)
    _check_server_api_version(api_version=server_version.api_version)


def _get_server_version(client: httpx.Client) -> _ServerVersion:
    response = client.get(_VERSION_PATH)
    response.raise_for_status()
    try:
        return _ServerVersion.model_validate(response.json())
    except ValidationError:
        # A server older than this check does not report the versions.
        raise RuntimeError(
            "The LightlyStudio server is too old for this client. "
            "The server does not report its API version. Upgrade the server."
        ) from None


def _check_client_version(min_client_version: str) -> None:
    client_version = metadata.version("lightly-studio")
    # A development or pre-release build counts as its release.
    client_release = Version(Version(client_version).base_version)
    if client_release < Version(min_client_version):
        raise RuntimeError(
            f"The LightlyStudio server needs lightly-studio >= {min_client_version}. "
            f"This client has version {client_version}. "
            f"Upgrade lightly-studio to >= {min_client_version}."
        )


def _check_server_api_version(api_version: int) -> None:
    min_api_version = api_compatibility.MIN_SERVER_API_VERSION
    if api_version < min_api_version:
        raise RuntimeError(
            "The LightlyStudio server is too old for this client. "
            f"The client needs API version >= {min_api_version}, "
            f"the server has API version {api_version}. Upgrade the server."
        )
