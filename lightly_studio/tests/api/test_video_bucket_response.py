from __future__ import annotations

import pytest

from lightly_studio.api.routes import video_bucket_response


@pytest.mark.parametrize(
    ("range_header", "expected"),
    [
        ("bytes=0-", "bytes=0-7"),
        ("bytes=20-", "bytes=20-27"),
        ("bytes=2-30", "bytes=2-30"),
        ("bytes=4-4", "bytes=4-4"),
        ("bytes=-5", "bytes=-5"),
        ("bytes=9-4", None),
        ("bytes=", None),
        ("bytes=-", None),
        ("bytes=a-b", None),
        ("lines=1-2", None),
    ],
)
def test_limit_open_range(range_header: str, expected: str | None) -> None:
    byte_range = video_bucket_response._limit_open_range(range_header=range_header, max_bytes=8)

    assert byte_range == expected
