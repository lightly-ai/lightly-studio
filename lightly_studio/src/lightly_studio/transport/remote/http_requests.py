"""Requests to the v1 REST API of the Studio backend.

A request that does not reach the server, or that gets a 429, is sent again for a capped
number of attempts and after a capped wait. The server did not process such a request, so this
is also safe for a POST. A GET is also sent again after a 503. The server can send a 503 after
it processed the request, so a POST is not sent again after a 503.
"""

from __future__ import annotations

import contextlib
import io
import time
from collections.abc import Iterator, Mapping
from typing import Any

import httpx
from typing_extensions import Buffer  # collections.abc.Buffer needs Python 3.12.

API_PREFIX = "/api/v1"

# How many times the client sends one request.
_MAX_ATTEMPTS = 3

# The longest wait between two attempts, whatever `Retry-After` asks.
_MAX_RETRY_WAIT_SECONDS = 30.0

# The wait after a connection error, or after a 429 or a 503 without a number in `Retry-After`.
_DEFAULT_RETRY_WAIT_SECONDS = 1.0

_RETRY_STATUSES = frozenset({httpx.codes.TOO_MANY_REQUESTS})
_GET_RETRY_STATUSES = _RETRY_STATUSES | {httpx.codes.SERVICE_UNAVAILABLE}

# Errors that occur before the request reaches the server.
_NOT_SENT_ERRORS = (httpx.ConnectError, httpx.ConnectTimeout)


class ResponseBody(io.RawIOBase):
    """A raw readable file of the body of a streamed response.

    Wrap it in `io.BufferedReader`, because pyarrow needs reads that fill the buffer.
    """

    def __init__(self, response: httpx.Response) -> None:
        """Create the file. The response must not be read yet."""
        self._chunks = (memoryview(chunk) for chunk in response.iter_bytes() if chunk)
        self._pending = memoryview(b"")

    def readable(self) -> bool:
        """Return True: the file is readable."""
        return True

    def readinto(self, buffer: Buffer) -> int:
        """Read the next bytes of the body into `buffer`. Return 0 at the end of the body."""
        if not self._pending:
            self._pending = next(self._chunks, memoryview(b""))
        target = memoryview(buffer).cast("B")
        size = min(len(target), len(self._pending))
        target[:size] = self._pending[:size]
        self._pending = self._pending[size:]
        return size


def get(client: httpx.Client, path: str, params: Mapping[str, Any] | None = None) -> Any:
    """Send a GET request to a v1 path and return the JSON body.

    Return None if the backend reports that the resource does not exist. The `path` has no
    query string, give the query in `params`.

    Raises:
        ValueError: If the server rejects the request with status 400 or 422.
        PermissionError: If the server rejects the credentials (401) or the role (403).
        NotImplementedError: If the server does not support the request, with status 501, or
            with status 404, 405 or a web page for an unknown route.
    """
    query = {key: value for key, value in (params or {}).items() if value is not None}
    request = client.build_request(method="GET", url=API_PREFIX + path, params=query)
    response = _send(client=client, request=request)
    response.read()
    if _is_resource_not_found(response=response):
        return None
    _check_status(response=response)
    return response.json()


def post(client: httpx.Client, path: str, body: Any, timeout: httpx.Timeout | None = None) -> Any:
    """Send a POST request to a v1 path and return the JSON body, or None if it is empty.

    The `timeout` replaces the timeout of the client. None uses the timeout of the client.

    Raises:
        ValueError: If the server rejects the request with status 400 or 422.
        PermissionError: If the server rejects the credentials (401) or the role (403).
        NotImplementedError: If the server does not support the request, with status 501, or
            with status 404 or 405 for an unknown route.
    """
    timeout_or_default = httpx.USE_CLIENT_DEFAULT if timeout is None else timeout
    request = client.build_request(
        method="POST", url=API_PREFIX + path, json=body, timeout=timeout_or_default
    )
    response = _send(client=client, request=request)
    response.read()
    _check_status(response=response)
    return None if response.status_code == httpx.codes.NO_CONTENT else response.json()


def post_content(
    client: httpx.Client, path: str, content: bytes, media_type: str, params: Mapping[str, Any]
) -> None:
    """Send a POST request with a binary body to a v1 path. The response has no body.

    Raises:
        ValueError: If the server rejects the request with status 400 or 422.
        PermissionError: If the server rejects the credentials (401) or the role (403).
        NotImplementedError: If the server does not support the request, with status 501, or
            with status 404 or 405 for an unknown route.
    """
    request = client.build_request(
        method="POST",
        url=API_PREFIX + path,
        params=params,
        content=content,
        headers={"Content-Type": media_type},
    )
    response = _send(client=client, request=request)
    response.read()
    _check_status(response=response)


@contextlib.contextmanager
def stream(
    client: httpx.Client, path: str, timeout: httpx.Timeout | None = None
) -> Iterator[httpx.Response]:
    """Send a GET request to a v1 path and give the response before the client reads the body.

    The `timeout` replaces the timeout of the client. None uses the timeout of the client.

    Raises:
        ValueError: If the server rejects the request with status 400 or 422.
        PermissionError: If the server rejects the credentials (401) or the role (403).
        NotImplementedError: If the server does not support the request, with status 501, or
            with status 404 or 405 for an unknown route.
    """
    timeout_or_default = httpx.USE_CLIENT_DEFAULT if timeout is None else timeout
    request = client.build_request(method="GET", url=API_PREFIX + path, timeout=timeout_or_default)
    with _stream(client=client, request=request) as response:
        yield response


@contextlib.contextmanager
def post_stream(client: httpx.Client, path: str, body: Any) -> Iterator[httpx.Response]:
    """Send a POST request to a v1 path and give the response before the client reads the body.

    Raises:
        ValueError: If the server rejects the request with status 400 or 422.
        PermissionError: If the server rejects the credentials (401) or the role (403).
        NotImplementedError: If the server does not support the request, with status 501, or
            with status 404 or 405 for an unknown route.
    """
    request = client.build_request(method="POST", url=API_PREFIX + path, json=body)
    with _stream(client=client, request=request) as response:
        yield response


@contextlib.contextmanager
def _stream(client: httpx.Client, request: httpx.Request) -> Iterator[httpx.Response]:
    response = _send(client=client, request=request)
    try:
        if response.is_redirect:
            # Not followed. Raise before the body is read: the read may have no timeout.
            response.raise_for_status()
        if not response.is_success:
            # The error message is in the body.
            response.read()
            _check_status(response=response)
        yield response
    finally:
        response.close()


def _send(client: httpx.Client, request: httpx.Request) -> httpx.Response:
    """Send a request. The caller reads or closes the response."""
    retry_statuses = _GET_RETRY_STATUSES if request.method == "GET" else _RETRY_STATUSES
    for _ in range(_MAX_ATTEMPTS - 1):
        try:
            response = client.send(request=request, stream=True)
        except _NOT_SENT_ERRORS:
            time.sleep(_DEFAULT_RETRY_WAIT_SECONDS)
            continue
        if response.status_code not in retry_statuses:
            return response
        response.close()
        time.sleep(_retry_wait_seconds(response=response))
    return client.send(request=request, stream=True)


def _check_status(response: httpx.Response) -> None:
    if response.status_code == httpx.codes.UNAUTHORIZED:
        raise PermissionError(
            "The server rejected the credentials. The token may have expired: get a new one, "
            "or use an API key for long jobs."
        )
    if response.status_code == httpx.codes.FORBIDDEN:
        raise PermissionError("Your role does not allow this action.")
    if response.status_code in (httpx.codes.BAD_REQUEST, httpx.codes.UNPROCESSABLE_ENTITY):
        raise ValueError(_error_message(response=response))
    if response.status_code == httpx.codes.NOT_IMPLEMENTED:
        raise NotImplementedError(_error_message(response=response))
    if _is_unknown_route(response=response):
        raise NotImplementedError(
            f"The LightlyStudio server does not support {response.request.method} "
            f"{response.request.url.path}. Upgrade the server."
        )
    response.raise_for_status()


def _is_unknown_route(response: httpx.Response) -> bool:
    # The catch-all GET route of the webapp gives a 405 for other methods on an unknown path.
    if response.status_code == httpx.codes.METHOD_NOT_ALLOWED:
        return True
    if _is_web_page(response=response):
        return True
    is_not_found = response.status_code == httpx.codes.NOT_FOUND
    return is_not_found and not _is_resource_not_found(response=response)


def _is_web_page(response: httpx.Response) -> bool:
    # The catch-all GET route of the webapp gives its page with a 200 for an unknown path.
    content_type = response.headers.get("Content-Type", "")
    return response.is_success and content_type.startswith("text/html")


def _is_resource_not_found(response: httpx.Response) -> bool:
    # The 404 of an unknown route has no `error` key, the `NotFoundError` handler adds it.
    if response.status_code != httpx.codes.NOT_FOUND:
        return False
    try:
        body = response.json()
    except ValueError:
        return False
    return isinstance(body, dict) and "error" in body


def _error_message(response: httpx.Response) -> str:
    try:
        body = response.json()
    except ValueError:
        return response.text
    if isinstance(body, dict):
        return str(body.get("error") or body.get("detail") or body)
    return str(body)


def _retry_wait_seconds(response: httpx.Response) -> float:
    """Read the wait in seconds from `Retry-After`. An HTTP date gives the default wait."""
    try:
        seconds = float(int(response.headers.get("Retry-After", "")))
    except (ValueError, OverflowError):
        return _DEFAULT_RETRY_WAIT_SECONDS
    # Zero asks for an immediate retry. The default wait prevents that.
    if seconds <= 0:
        return _DEFAULT_RETRY_WAIT_SECONDS
    return min(seconds, _MAX_RETRY_WAIT_SECONDS)
