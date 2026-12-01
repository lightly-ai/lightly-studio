from __future__ import annotations

import json

import httpx
import pytest
from pytest_mock import MockerFixture

from lightly_studio import api_compatibility
from lightly_studio.transport.remote import server_compatibility

COMPATIBLE_BODY = {"api_version": 3, "min_client_version": "1.5.0"}


@pytest.mark.parametrize("client_version", ["1.5.0", "1.6.0"])
def test_check_server_compatibility(mocker: MockerFixture, client_version: str) -> None:
    _patch_client_version(mocker=mocker, version=client_version)
    mocker.patch.object(api_compatibility, "MIN_SERVER_API_VERSION", 3)
    sent: list[httpx.Request] = []

    with _client(content=json.dumps(COMPATIBLE_BODY).encode(), sent=sent) as client:
        server_compatibility.check_server_compatibility(client=client)

    assert [request.url.path for request in sent] == ["/api/version"]


def test_check_server_compatibility__client_too_old(mocker: MockerFixture) -> None:
    _patch_client_version(mocker=mocker, version="1.4.0")
    mocker.patch.object(api_compatibility, "MIN_SERVER_API_VERSION", 3)

    with (
        _client(content=json.dumps(COMPATIBLE_BODY).encode()) as client,
        pytest.raises(RuntimeError, match=r"Upgrade lightly-studio to >= 1\.5\.0\."),
    ):
        server_compatibility.check_server_compatibility(client=client)


def test_check_server_compatibility__server_too_old(mocker: MockerFixture) -> None:
    _patch_client_version(mocker=mocker, version="1.5.0")
    mocker.patch.object(api_compatibility, "MIN_SERVER_API_VERSION", 3)
    body = {"api_version": 2, "min_client_version": "1.5.0"}

    with (
        _client(content=json.dumps(body).encode()) as client,
        pytest.raises(RuntimeError, match=r"needs API version >= 3, the server has API version 2"),
    ):
        server_compatibility.check_server_compatibility(client=client)


@pytest.mark.parametrize(
    "content",
    [
        json.dumps({"version": "1.4.0", "git_sha": "abc1234", "is_tagged_commit": True}).encode(),
        json.dumps({"api_version": 3, "min_client_version": "not a version"}).encode(),
        b"<!doctype html><html></html>",
    ],
)
def test_check_server_compatibility__invalid_server_version(content: bytes) -> None:
    with (
        _client(content=content) as client,
        pytest.raises(RuntimeError, match=r"does not report a valid API version"),
    ):
        server_compatibility.check_server_compatibility(client=client)


@pytest.mark.parametrize("status_code", [httpx.codes.UNAUTHORIZED, httpx.codes.FORBIDDEN])
def test_check_server_compatibility__credentials_rejected(status_code: int) -> None:
    with (
        _client(content=b"{}", status_code=status_code) as client,
        pytest.raises(PermissionError, match=r"rejects the credentials"),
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
    mocker.patch.object(
        server_compatibility, "metadata", mocker.Mock(**{"version.return_value": version})
    )


def _client(
    content: bytes, status_code: int = httpx.codes.OK, sent: list[httpx.Request] | None = None
) -> httpx.Client:
    def handler(request: httpx.Request) -> httpx.Response:
        if sent is not None:
            sent.append(request)
        return httpx.Response(status_code=status_code, content=content)

    return httpx.Client(transport=httpx.MockTransport(handler), base_url="http://studio")
