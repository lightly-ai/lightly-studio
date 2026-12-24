from __future__ import annotations

import json

import httpx
import pytest
from pytest_mock import MockerFixture

from lightly_studio import api_compatibility
from lightly_studio.transport.remote import server_compatibility


@pytest.mark.parametrize("client_version", ["1.5.0", "1.6.0"])
def test_check_server_compatibility(mocker: MockerFixture, client_version: str) -> None:
    _patch_client_version(mocker=mocker, version=client_version)
    mocker.patch.object(api_compatibility, "MIN_SERVER_API_VERSION", 3)

    with _client(body={"api_version": 3, "min_client_version": "1.5.0"}) as client:
        server_compatibility.check_server_compatibility(client=client)


@pytest.mark.parametrize(
    ("client_version", "api_version", "message"),
    [
        ("1.4.0", 3, r"Upgrade lightly-studio to >= 1\.5\.0\."),
        ("1.5.0", 2, r"needs API version >= 3, the server has API version 2"),
    ],
)
def test_check_server_compatibility__too_old(
    mocker: MockerFixture, client_version: str, api_version: int, message: str
) -> None:
    _patch_client_version(mocker=mocker, version=client_version)
    mocker.patch.object(api_compatibility, "MIN_SERVER_API_VERSION", 3)
    body = {"api_version": api_version, "min_client_version": "1.5.0"}

    with _client(body=body) as client, pytest.raises(RuntimeError, match=message):
        server_compatibility.check_server_compatibility(client=client)


def test_check_server_compatibility__server_1_6_0() -> None:
    body = {"api_version": 1, "min_client_version": "1.5.0"}

    with (
        _client(body=body) as client,
        pytest.raises(RuntimeError, match=r"server is too old.*the server has API version 1\."),
    ):
        server_compatibility.check_server_compatibility(client=client)


@pytest.mark.parametrize(
    ("body", "status_code"),
    [
        ({"version": "1.4.0", "git_sha": "abc1234", "is_tagged_commit": True}, httpx.codes.OK),
        ({"api_version": 3, "min_client_version": "not a version"}, httpx.codes.OK),
        (b"<!doctype html><html></html>", httpx.codes.OK),
        ({"detail": "Not Found"}, httpx.codes.NOT_FOUND),
    ],
)
def test_check_server_compatibility__invalid_server_version(body: object, status_code: int) -> None:
    with (
        _client(body=body, status_code=status_code) as client,
        pytest.raises(RuntimeError, match=r"does not report a valid API version"),
    ):
        server_compatibility.check_server_compatibility(client=client)


@pytest.mark.parametrize("status_code", [httpx.codes.UNAUTHORIZED, httpx.codes.FORBIDDEN])
def test_check_server_compatibility__credentials_rejected(status_code: int) -> None:
    with (
        _client(body={}, status_code=status_code) as client,
        pytest.raises(PermissionError, match=r"rejects the credentials"),
    ):
        server_compatibility.check_server_compatibility(client=client)


@pytest.mark.parametrize(
    "status_code", [httpx.codes.FOUND, httpx.codes.INTERNAL_SERVER_ERROR, httpx.codes.BAD_GATEWAY]
)
def test_check_server_compatibility__unexpected_status(status_code: int) -> None:
    with (
        _client(body={}, status_code=status_code) as client,
        pytest.raises(RuntimeError, match=rf"Unexpected response .* \({status_code}\)"),
    ):
        server_compatibility.check_server_compatibility(client=client)


@pytest.mark.parametrize(
    ("location", "message"),
    [
        (
            "https://studio/api/version",
            r"redirects to https://studio/api/version\. Use the https URL: https://studio$",
        ),
        ("/oauth2/login?rd=/api/version", r"/oauth2/login.*The server rejected the credentials\.$"),
        ("http://other/api/version", r"redirects to http://other/api/version\. Verify the URL\.$"),
        (
            "http://studio/api/version",
            r"redirects to http://studio/api/version\. Verify the URL\.$",
        ),
    ],
)
def test_check_server_compatibility__redirect(location: str, message: str) -> None:
    with (
        _client(body={}, status_code=httpx.codes.FOUND, headers={"Location": location}) as client,
        pytest.raises(RuntimeError, match=message),
    ):
        server_compatibility.check_server_compatibility(client=client)


def test_check_server_compatibility__redirect_to_https__keeps_base_path() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        location = str(request.url.copy_with(scheme="https"))
        return httpx.Response(
            status_code=httpx.codes.MOVED_PERMANENTLY, headers={"Location": location}
        )

    with (
        httpx.Client(
            transport=httpx.MockTransport(handler), base_url="http://host/studio"
        ) as client,
        pytest.raises(RuntimeError, match=r"Use the https URL: https://host/studio$"),
    ):
        server_compatibility.check_server_compatibility(client=client)


def test_check_server_compatibility__unreachable() -> None:
    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("Connection refused", request=request)

    with (
        httpx.Client(transport=httpx.MockTransport(refuse), base_url="http://studio") as client,
        pytest.raises(ConnectionError, match=r"Could not reach LightlyStudio at http://studio"),
    ):
        server_compatibility.check_server_compatibility(client=client)


def _patch_client_version(mocker: MockerFixture, version: str) -> None:
    mock_metadata = mocker.Mock(**{"version.return_value": version})
    mocker.patch.object(server_compatibility, "metadata", mock_metadata)


def _client(
    body: object, status_code: int = httpx.codes.OK, headers: dict[str, str] | None = None
) -> httpx.Client:
    content = body if isinstance(body, bytes) else json.dumps(body).encode()

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path != "/api/version":
            return httpx.Response(status_code=httpx.codes.NOT_FOUND)
        return httpx.Response(status_code=status_code, content=content, headers=headers)

    return httpx.Client(transport=httpx.MockTransport(handler), base_url="http://studio")
