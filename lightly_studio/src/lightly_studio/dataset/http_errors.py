"""Conversion of the errors of HTTP file systems."""

from __future__ import annotations

from collections.abc import Generator
from contextlib import contextmanager


@contextmanager
def http_errors_as_os_errors() -> Generator[None, None, None]:
    """Raise the HTTP errors of fsspec as `OSError`, as the other file systems do.

    An HTTP error contains the URL of the file. The callers handle an `OSError`, but error
    tracking reports an error that they do not handle.

    Raises:
        OSError: If an HTTP request fails.
    """
    # `aiohttp` is an optional dependency. It is installed if fsspec can make an HTTP file system.
    try:
        import aiohttp  # noqa: PLC0415
    except ImportError:
        yield
        return

    try:
        yield
    except aiohttp.ClientError as exc:
        raise OSError(str(exc)) from exc
