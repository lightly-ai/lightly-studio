from __future__ import annotations

from importlib import metadata

import httpx
import pytest
from pytest_mock import MockerFixture

from lightly_studio import api_compatibility
from lightly_studio.transport.remote import server_compatibility


@pytest.mark.parametrize("client_version", ["1.5.0", "1.6.0", "1.5.0.dev3+g1234abc"])
def test_check_server_compatibility(mocker: MockerFixture, client_version: str) -> None:
    mocker.patch.object(metadata, "version", return_value=client_version)
    mocker.patch.object(api_compatibility, "MIN_SERVER_API_VERSION", 3)
    sent: list[httpx.Request] = []
    client = _client(body={"api_version": 3, "min_client_version": "1.5.0"}, sent=sent)

    server_compatibility.check_server_compatibility(client=client)

    assert [request.url.path for request in sent] == ["/api/version"]


def test_check_server_compatibility__client_too_old(mocker: MockerFixture) -> None:
    mocker.patch.object(metadata, "version", return_value="1.4.0")
    mocker.patch.object(api_compatibility, "MIN_SERVER_API_VERSION", 3)
    client = _client(body={"api_version": 3, "min_client_version": "1.5.0"})

    with pytest.raises(RuntimeError, match=r"Upgrade lightly-studio to >= 1\.5\.0\."):
        server_compatibility.check_server_compatibility(client=client)


def test_check_server_compatibility__server_too_old(mocker: MockerFixture) -> None:
    mocker.patch.object(metadata, "version", return_value="1.5.0")
    mocker.patch.object(api_compatibility, "MIN_SERVER_API_VERSION", 3)
    client = _client(body={"api_version": 2, "min_client_version": "1.5.0"})

    with pytest.raises(RuntimeError, match=r"needs API version >= 3, the server has API version 2"):
        server_compatibility.check_server_compatibility(client=client)


def test_check_server_compatibility__versions_missing() -> None:
    client = _client(body={"version": "1.4.0", "git_sha": "abc1234", "is_tagged_commit": True})

    with pytest.raises(RuntimeError, match=r"does not report its API version"):
        server_compatibility.check_server_compatibility(client=client)


def _client(body: object, sent: list[httpx.Request] | None = None) -> httpx.Client:
    def handler(request: httpx.Request) -> httpx.Response:
        if sent is not None:
            sent.append(request)
        return httpx.Response(status_code=httpx.codes.OK, json=body)

    return httpx.Client(transport=httpx.MockTransport(handler), base_url="http://studio")
