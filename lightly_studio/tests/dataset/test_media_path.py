from __future__ import annotations

import pytest

from lightly_studio.dataset import media_path


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("/data", True),
        ("/data/*.png", True),
        ("file:///data", True),
        ("local:///data", True),
        ("s3://bucket/data", True),
        ("http://host/a.png", False),
        ("https://host/a.png", False),
        ("ftp://host/a.png", False),
        ("simplecache::http://host/a.png", False),
        ("/data::http://host/a.png", False),
        ("s3://bucket/secret.txt?versionId=a.png", False),
    ],
)
def test_is_on_server_or_in_cloud(path: str, expected: bool) -> None:
    assert media_path.is_on_server_or_in_cloud(path=path) == expected


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("/data/a.png", True),
        ("/data/a.PNG", True),
        ("file:///data/a.png", True),
        ("local:///data/a.png", True),
        ("s3://bucket/a.png", True),
        ("s3://bucket/a#1.png", True),
        ("oss://bucket/a.png", True),
        ("oci://bucket@namespace/a.png", True),
        ("/data/secret.txt", False),
        ("/data/secret", False),
        # fsspec opens `/data/secret` for both paths.
        ("/data/secret::a.png", False),
        ("file:///data/secret::file:///a.png", False),
        # An HTTP server can send any file for these URLs.
        ("http://host/secret#a.png", False),
        ("https://host/a.png", False),
        ("webhdfs://host:80/a.png", False),
        # s3fs and adlfs open `secret.txt` for these paths.
        ("s3://bucket/secret.txt?versionId=a.png", False),
        ("abfs://container/secret.txt?versionid=a.png", False),
    ],
)
def test_is_media_file(path: str, expected: bool) -> None:
    assert media_path.is_media_file(path=path, extensions={".png"}) == expected
