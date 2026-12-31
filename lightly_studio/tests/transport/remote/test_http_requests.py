from __future__ import annotations

import io
import json
import time
from collections.abc import Sequence

import httpx
import pytest
from fastapi.testclient import TestClient
from pytest_mock import MockerFixture, MockType

from lightly_studio.transport.remote import http_requests


class TestResponseBody:
    def test_readinto__across_chunks(self) -> None:
        response = httpx.Response(status_code=200, content=iter([b"abc", b"", b"defg"]))
        body = http_requests.ResponseBody(response=response)
        buffer = bytearray(2)

        sizes = [body.readinto(buffer) for _ in range(5)]

        assert sizes == [2, 1, 2, 2, 0]

    def test_readinto__buffered_reader(self) -> None:
        response = httpx.Response(status_code=200, content=iter([b"abc", b"defg"]))

        content = io.BufferedReader(http_requests.ResponseBody(response=response))

        assert content.read() == b"abcdefg"


def test_get() -> None:
    sent: list[httpx.Request] = []
    client = _client(status_code=200, body=["root"], sent=sent)
    params = {"name": "root", "parent_collection_id": None}

    body = http_requests.get(client=client, path="/collections", params=params)

    assert body == ["root"]
    assert str(sent[0].url) == "http://studio/api/v1/collections?name=root"


def test_get__not_found__returns_none() -> None:
    client = _client(status_code=404, body={"error": "Collection not found."})

    assert http_requests.get(client=client, path="/x") is None


@pytest.mark.parametrize("body", [{"detail": "Not Found"}, None, "error", b"Not Found"])
def test_get__unknown_route__raises(body: object) -> None:
    client = _client(status_code=404, body=body)

    with pytest.raises(
        NotImplementedError, match=r"^The LightlyStudio server does not support GET"
    ):
        http_requests.get(client=client, path="/x")


def test_get__web_page_for_unknown_route__raises() -> None:
    # The webapp of a server gives its page for each GET path that it does not know.
    page = httpx.Response(status_code=200, html="<!doctype html><html></html>")
    client = httpx.Client(
        transport=httpx.MockTransport(handler=lambda _: page), base_url="http://studio"
    )

    with pytest.raises(
        NotImplementedError,
        match=r"^The LightlyStudio server does not support GET /api/v1/x\. Upgrade the server\.$",
    ):
        http_requests.get(client=client, path="/x")


def test_post() -> None:
    sent: list[httpx.Request] = []
    client = _client(status_code=200, body={"tag_id": "1"}, sent=sent)

    body = http_requests.post(
        client=client, path="/tags", body={"name": "cat"}, timeout=httpx.Timeout(timeout=7.0)
    )

    assert body == {"tag_id": "1"}
    assert sent[0].url.path == "/api/v1/tags"
    assert json.loads(sent[0].content) == {"name": "cat"}
    assert sent[0].extensions["timeout"]["read"] == 7.0


def test_post__no_content__returns_none() -> None:
    client = _client(status_code=204, body=None)

    assert http_requests.post(client=client, path="/tags", body={}) is None


@pytest.mark.parametrize(
    ("status_code", "body", "message"),
    [
        (400, {"error": "bad cursor"}, "bad cursor"),
        (400, b"bad cursor", "bad cursor"),
        (422, {"detail": ["too long"]}, "too long"),
    ],
)
def test_post__rejected__raises(status_code: int, body: object, message: str) -> None:
    client = _client(status_code=status_code, body=body)

    with pytest.raises(ValueError, match=message):
        http_requests.post(client=client, path="/x", body={})


def test_post__not_implemented__raises() -> None:
    client = _client(
        status_code=httpx.codes.NOT_IMPLEMENTED, body={"error": "No confusion matrix."}
    )

    with pytest.raises(NotImplementedError, match=r"^No confusion matrix\.$"):
        http_requests.post(client=client, path="/x", body={})


@pytest.mark.parametrize(
    ("status_code", "body"),
    [(404, {"detail": "Not Found"}), (405, {"detail": "Method Not Allowed"})],
)
def test_post__unknown_route__raises(status_code: int, body: object) -> None:
    client = _client(status_code=status_code, body=body)

    with pytest.raises(
        NotImplementedError,
        match=r"^The LightlyStudio server does not support POST /api/v1/x\. Upgrade the server\.$",
    ):
        http_requests.post(client=client, path="/x", body={})


def test_post__unknown_route_of_app__raises(test_client: TestClient) -> None:
    with pytest.raises(NotImplementedError, match=r"Upgrade the server"):
        http_requests.post(client=test_client, path="/unknown-route", body={})


def test_post__resource_not_found__raises() -> None:
    client = _client(status_code=404, body={"error": "Collection not found."})

    with pytest.raises(httpx.HTTPStatusError):
        http_requests.post(client=client, path="/x", body={})


def test_post__server_error__raises() -> None:
    with pytest.raises(httpx.HTTPStatusError):
        http_requests.post(client=_client(status_code=500, body={}), path="/x", body={})


@pytest.mark.parametrize(
    ("status_code", "message"),
    [
        (401, r"^The server rejected the credentials\. The token may have expired"),
        (403, r"^Your role"),
    ],
)
def test_get__credentials_rejected__raises(status_code: int, message: str) -> None:
    client = _client(status_code=status_code, body={"detail": "Not authenticated"})

    with pytest.raises(PermissionError, match=message):
        http_requests.get(client=client, path="/x")


def test_stream__credentials_rejected__raises() -> None:
    client = _client(status_code=401, body={"detail": "Not authenticated"})

    with (
        pytest.raises(PermissionError, match=r"use an API key for long jobs"),
        http_requests.stream(client=client, path="/x"),
    ):
        pass


def test_stream__redirect__raises() -> None:
    client = _client(status_code=302, body=b"")

    with pytest.raises(httpx.HTTPStatusError), http_requests.stream(client=client, path="/x"):
        pass


def test_post__connect_error__retries(mock_sleep: MockType) -> None:
    sent: list[httpx.Request] = []
    client = _replay_client(
        outcomes=[httpx.ConnectError("refused"), httpx.Response(status_code=200, json={"a": 1})],
        sent=sent,
    )

    assert http_requests.post(client=client, path="/x", body={}) == {"a": 1}
    assert len(sent) == 2
    mock_sleep.assert_called_once_with(1.0)


def test_post__busy__gives_up(mock_sleep: MockType) -> None:
    sent: list[httpx.Request] = []
    outcomes = [httpx.Response(status_code=429) for _ in range(3)]
    client = _replay_client(outcomes=outcomes, sent=sent)

    with pytest.raises(httpx.HTTPStatusError):
        http_requests.post(client=client, path="/x", body={})
    assert len(sent) == 3
    assert mock_sleep.call_count == 2


@pytest.mark.parametrize(
    ("failure", "error"),
    [
        (httpx.Response(status_code=503), httpx.HTTPStatusError),
        (httpx.ReadTimeout("slow"), httpx.ReadTimeout),
    ],
)
def test_post__maybe_processed__no_retry(
    mock_sleep: MockType,
    failure: httpx.Response | httpx.TransportError,
    error: type[httpx.HTTPError],
) -> None:
    sent: list[httpx.Request] = []
    client = _replay_client(outcomes=[failure], sent=sent)

    with pytest.raises(error):
        http_requests.post(client=client, path="/x", body={})
    assert len(sent) == 1
    mock_sleep.assert_not_called()


def test_post_content() -> None:
    sent: list[httpx.Request] = []
    client = _client(status_code=204, body=None, sent=sent)

    http_requests.post_content(
        client=client,
        path="/collections/1/embeddings",
        content=b"\x00\x01",
        media_type="application/vnd.apache.arrow.stream",
        params={"embedding_dimension": 2},
    )

    assert str(sent[0].url) == "http://studio/api/v1/collections/1/embeddings?embedding_dimension=2"
    assert sent[0].headers["Content-Type"] == "application/vnd.apache.arrow.stream"
    assert sent[0].content == b"\x00\x01"


def test_post_content__rejected__raises() -> None:
    client = _client(status_code=400, body={"error": "bad stream"})

    with pytest.raises(ValueError, match="bad stream"):
        http_requests.post_content(
            client=client, path="/x", content=b"", media_type="application/x", params={}
        )


def test_stream() -> None:
    sent: list[httpx.Request] = []
    client = _client(status_code=200, body=b"a,b", sent=sent)

    timeout = httpx.Timeout(timeout=7.0)
    with http_requests.stream(client=client, path="/exports/1", timeout=timeout) as response:
        assert response.read() == b"a,b"
    assert sent[0].url.path == "/api/v1/exports/1"
    assert sent[0].extensions["timeout"]["read"] == 7.0


def test_stream__rejected__raises() -> None:
    client = _client(status_code=400, body={"error": "bad format"})

    with (
        pytest.raises(ValueError, match="bad format"),
        http_requests.stream(client=client, path="/x"),
    ):
        pass


@pytest.mark.parametrize(
    ("failure", "wait_seconds"),
    [
        (httpx.Response(status_code=503, headers={"Retry-After": "2"}), 2.0),
        (httpx.ConnectError("refused"), 1.0),
    ],
)
def test_stream__retries(
    mock_sleep: MockType, failure: httpx.Response | httpx.TransportError, wait_seconds: float
) -> None:
    sent: list[httpx.Request] = []
    outcomes = [failure, httpx.Response(status_code=200, content=b"a")]
    client = _replay_client(outcomes=outcomes, sent=sent)

    with http_requests.stream(client=client, path="/exports/1") as response:
        assert response.read() == b"a"
    assert len(sent) == 2
    mock_sleep.assert_called_once_with(wait_seconds)


def test_post_stream() -> None:
    sent: list[httpx.Request] = []
    client = _client(status_code=200, body=b"\x00\x01", sent=sent)

    with http_requests.post_stream(
        client=client, path="/collections/1/embeddings:query", body={"limit": 2}
    ) as response:
        assert response.read() == b"\x00\x01"
    assert sent[0].method == "POST"
    assert sent[0].url.path == "/api/v1/collections/1/embeddings:query"
    assert json.loads(sent[0].content) == {"limit": 2}


def test_post_stream__rejected__raises() -> None:
    client = _client(status_code=400, body={"error": "bad model"})

    with (
        pytest.raises(ValueError, match="bad model"),
        http_requests.post_stream(client=client, path="/x", body={}),
    ):
        pass


@pytest.mark.parametrize(
    ("retry_after", "wait_seconds"),
    [
        (None, 1.0),
        ("2", 2.0),
        ("0", 1.0),
        ("3600", 30.0),
        ("soon", 1.0),
        ("Fri, 01 Jan 2100 00:00:00 GMT", 1.0),
        ("9" * 400, 1.0),
    ],
)
def test_retry_wait_seconds(retry_after: str | None, wait_seconds: float) -> None:
    headers = {} if retry_after is None else {"Retry-After": retry_after}
    response = httpx.Response(status_code=503, headers=headers)

    assert http_requests._retry_wait_seconds(response=response) == wait_seconds


@pytest.fixture
def mock_sleep(mocker: MockerFixture) -> MockType:
    return mocker.patch.object(time, "sleep")


def _replay_client(
    outcomes: Sequence[httpx.Response | httpx.TransportError],
    sent: list[httpx.Request] | None = None,
) -> httpx.Client:
    """Get a client that gives the outcomes in sequence, one for each request."""
    remaining = iter(outcomes)

    def handler(request: httpx.Request) -> httpx.Response:
        if sent is not None:
            sent.append(request)
        outcome = next(remaining)
        if isinstance(outcome, httpx.TransportError):
            raise outcome
        return outcome

    return httpx.Client(transport=httpx.MockTransport(handler), base_url="http://studio")


def _client(
    status_code: int, body: object, sent: list[httpx.Request] | None = None
) -> httpx.Client:
    def handler(request: httpx.Request) -> httpx.Response:
        if sent is not None:
            sent.append(request)
        content = body if isinstance(body, bytes) else json.dumps(body)
        return httpx.Response(status_code=status_code, content=content)

    return httpx.Client(transport=httpx.MockTransport(handler), base_url="http://studio")
