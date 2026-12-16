from __future__ import annotations

import pytest

from lightly_studio.dataset import media_path


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("/data/a.png", True),
        ("/data/a.PNG", True),
        ("s3://bucket/a.png", True),
        ("/data/secret.txt", False),
        ("/data/secret", False),
        # fsspec opens `/data/secret` for both paths.
        ("/data/secret::a.png", False),
        ("file:///data/secret::file:///a.png", False),
    ],
)
def test_has_extension(path: str, expected: bool) -> None:
    assert media_path.has_extension(path=path, extensions={".png"}) == expected
