"""Check that a server and this client can work together over HTTP."""

from __future__ import annotations

from importlib import metadata

import httpx
from packaging.version import Version
from pydantic import BaseModel, ValidationError, field_validator

from lightly_studio import api_compatibility

_VERSION_PATH = "/api/version"


class _ServerVersion(BaseModel):
    api_version: int
    min_client_version: str

    @field_validator("min_client_version")
    @classmethod
    def _check_is_version(cls, value: str) -> str:
        # Raises `InvalidVersion`, a `ValueError`, that pydantic converts to a `ValidationError`.
        Version(value)
        return value


def check_server_compatibility(client: httpx.Client) -> None:
    """Check that the server accepts this client and that this client can use the server.

    Raises:
        ConnectionError: If the server is unreachable.
        PermissionError: If the server rejects the credentials.
        RuntimeError: If the client or the server is too old.
    """
    server_version = _get_server_version(client=client)
    _check_client_version(min_client_version=server_version.min_client_version)
    _check_server_api_version(api_version=server_version.api_version)


def _get_server_version(client: httpx.Client) -> _ServerVersion:
    try:
        response = client.get(_VERSION_PATH)
    except httpx.TransportError as error:
        raise ConnectionError(
            f"Could not reach LightlyStudio at {client.base_url}. "
            "Verify the URL and that the server is running."
        ) from error
    if response.status_code in (httpx.codes.UNAUTHORIZED, httpx.codes.FORBIDDEN):
        raise PermissionError("Authentication failed. The server rejects the credentials.")
    if response.has_redirect_location:
        # Not followed: a proxy can redirect a rejected token to its login page.
        raise RuntimeError(_redirect_message(client=client, response=response))
    if not response.is_success and response.status_code != httpx.codes.NOT_FOUND:
        raise RuntimeError(
            f"Unexpected response from LightlyStudio at {client.base_url} "
            f"({response.status_code}). Verify the URL and that the server is healthy."
        )
    try:
        return _ServerVersion.model_validate_json(response.content)
    except ValidationError:
        raise RuntimeError(
            f"The server at {client.base_url} does not report a valid API version. It is too "
            "old for this client or not a LightlyStudio server. Verify the URL or upgrade it."
        ) from None


def _redirect_message(client: httpx.Client, response: httpx.Response) -> str:
    url = response.request.url
    target = url.join(response.headers["Location"])
    message = f"LightlyStudio at {url} redirects to {target}."
    if "login" in target.path.lower():
        return f"{message} The server rejected the credentials."
    if (url.scheme, target.scheme) == ("http", "https") and target.copy_with(scheme="http") == url:
        https_url = str(client.base_url.copy_with(scheme="https")).rstrip("/")
        return f"{message} Use the https URL: {https_url}"
    return f"{message} Verify the URL."


def _check_client_version(min_client_version: str) -> None:
    client_version = metadata.version("lightly-studio")
    if Version(client_version) < Version(min_client_version):
        raise RuntimeError(
            f"This client has lightly-studio {client_version}, the server needs a newer "
            f"client. Upgrade lightly-studio to >= {min_client_version}."
        )


def _check_server_api_version(api_version: int) -> None:
    min_api_version = api_compatibility.MIN_SERVER_API_VERSION
    if api_version < min_api_version:
        raise RuntimeError(
            f"The LightlyStudio server is too old. This client needs API version >= "
            f"{min_api_version}, the server has API version {api_version}. Upgrade the server."
        )
