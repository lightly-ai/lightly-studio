from __future__ import annotations

import aiohttp
import pytest

from lightly_studio.dataset import http_errors


def test_http_errors_as_os_errors() -> None:
    with (
        pytest.raises(OSError, match=r"^The server closed the connection$"),
        http_errors.http_errors_as_os_errors(),
    ):
        raise aiohttp.ClientError("The server closed the connection")


def test_http_errors_as_os_errors__other_error() -> None:
    with pytest.raises(ValueError, match=r"^No frame$"), http_errors.http_errors_as_os_errors():
        raise ValueError("No frame")
