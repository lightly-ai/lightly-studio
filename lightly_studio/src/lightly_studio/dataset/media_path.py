"""Check for file paths that clients send and that the media routes open."""

from __future__ import annotations

from collections.abc import Set
from pathlib import PurePosixPath

from fsspec import utils as fsspec_utils

from lightly_studio.dataset import fsspec_lister

_FSSPEC_CHAIN_SEPARATOR = "::"
_ALLOWED_PROTOCOLS = {fsspec_lister.DEFAULT_PROTOCOL, *fsspec_lister.CLOUD_PROTOCOLS}


def is_media_file(path: str, extensions: Set[str]) -> bool:
    """Return whether the path is a media file on the server or in a cloud bucket.

    These paths return False, because their end does not show which file the server opens:
    - A chained fsspec URL: fsspec opens the file before the `::`.
    - An HTTP URL: the HTTP server can ignore the end of the URL or redirect to a different URL.

    Args:
        path: A local path or a cloud URI.
        extensions: The lowercase extensions with the dot, for example `{".png"}`.
    """
    if _FSSPEC_CHAIN_SEPARATOR in path:
        return False
    if fsspec_utils.get_protocol(path) not in _ALLOWED_PROTOCOLS:
        return False
    return PurePosixPath(path).suffix.lower() in extensions
