from __future__ import annotations

import pytest

from lightly_studio.dataset import media_path


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("/data/a.png", True),
        ("/data/a.PNG", True),
        ("file:///data/a.png", True),
        ("s3://bucket/a.png", True),
        ("/data/secret.txt", False),
        ("/data/secret", False),
        # fsspec opens `/data/secret` for both paths.
        ("/data/secret::a.png", False),
        ("file:///data/secret::file:///a.png", False),
        # An HTTP server can send any file for these URLs.
        ("http://host/secret#a.png", False),
        ("https://host/a.png", False),
    ],
)
def test_is_media_file(path: str, expected: bool) -> None:
    assert media_path.is_media_file(path=path, extensions={".png"}) == expected
