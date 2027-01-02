"""A local server that answers the download requests of gcsfs."""

from __future__ import annotations

import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib import parse


class FakeGcsServer(ThreadingHTTPServer):
    """Serves one object at every path and records the requests."""

    def __init__(self, content: bytes) -> None:
        super().__init__(("localhost", 0), _DownloadHandler)
        self.content = content
        self.generation = "1"
        self.is_generation_checked = True
        """If `False`, the server ignores the requested generation, as some S3 stores do."""
        self.byte_ranges: list[str] = []
        """The `Range` header of each request, in order."""
        self.dropped_after: int | None = None
        """The next download sends this number of bytes, and then waits for `drop_connection`."""
        self.drop_connection = threading.Event()
        """Set it to close the connection of the download that waits."""
        self.client_left = threading.Event()
        """Set when a client closes the connection before the end of a download."""
        self._drop_lock = threading.Lock()

    @property
    def endpoint_url(self) -> str:
        return f"http://localhost:{self.server_port}"

    def take_dropped_after(self) -> int | None:
        """Return `dropped_after` and reset it, so that only one download drops."""
        with self._drop_lock:
            dropped_after, self.dropped_after = self.dropped_after, None
        return dropped_after


class _DownloadHandler(BaseHTTPRequestHandler):
    server: FakeGcsServer

    def do_GET(self) -> None:
        if "Range" not in self.headers:
            # Not a download of a range, for example a request for the metadata of the file.
            self._send(status=404, headers={}, body=b"")
            return
        self.server.byte_ranges.append(self.headers["Range"])
        generations = parse.parse_qs(parse.urlsplit(self.path).query).get("generation", [])
        is_other_generation = generations not in ([], [self.server.generation])
        if self.server.is_generation_checked and is_other_generation:
            self._send(status=404, headers={}, body=b"")
            return
        file_size = len(self.server.content)
        match = re.fullmatch(r"bytes=(\d*)-(\d*)", self.headers["Range"])
        assert match is not None
        first, last = match.groups()
        start = int(first) if first else max(0, file_size - int(last))
        end = min(int(last), file_size - 1) if first and last else file_size - 1
        if start >= file_size:
            self._send(status=416, headers={}, body=b"")
            return
        headers = {
            "Content-Range": f"bytes {start}-{end}/{file_size}",
            "X-Goog-Generation": self.server.generation,
        }
        self._send(
            status=206,
            headers=headers,
            body=self.server.content[start : end + 1],
            dropped_after=self.server.take_dropped_after(),
        )

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        """Keep the test output free of request logs."""

    def _send(
        self, status: int, headers: dict[str, str], body: bytes, dropped_after: int | None = None
    ) -> None:
        self.send_response(status)
        for name, value in headers.items():
            self.send_header(name, value)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        try:
            self.wfile.write(body[:dropped_after])
            if dropped_after is not None:
                assert self.server.drop_connection.wait(timeout=10)
        except ConnectionError:
            self.server.client_left.set()
        self.close_connection = True
