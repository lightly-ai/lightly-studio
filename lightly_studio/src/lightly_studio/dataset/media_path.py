"""Checks for file paths that clients send and that the server opens."""

from __future__ import annotations

from collections.abc import Set
from pathlib import PurePosixPath

import fsspec

from lightly_studio.core.video import add_videos
from lightly_studio.dataset import fsspec_lister, remote_storage

# `.ts` is not in the set, because it is also the extension of TypeScript source files.
VIDEO_EXTENSIONS = add_videos.VIDEO_EXTENSIONS | {".mpeg", ".mpg", ".3gp", ".m4v"}

_FSSPEC_CHAIN_SEPARATOR = "::"
# s3fs writes `versionId` and adlfs writes `versionid`.
_VERSION_QUERY = "?versionid="
# The URLs of other protocols, for example `webhdfs`, can name a host that the client selects.
_ALLOWED_PROTOCOLS = {
    "file",
    "local",
    *fsspec_lister.CLOUD_PROTOCOLS,
    "s3a",
    "oci",
    "oss",
    "tos",
}


def is_on_server_or_in_cloud(path: str) -> bool:
    """Return whether the path is on the server or in a cloud bucket.

    These paths return False, because they do not show which file the server opens:
    - A chained fsspec URL: fsspec opens the file before the `::`.
    - An HTTP URL: the HTTP server can ignore the end of the URL or redirect to a different URL.
    - A cloud URI with a version ID: the end of the URI is the version, not the file name.

    Args:
        path: A local path, a glob pattern or a cloud URI. It does not have to exist.
    """
    if _FSSPEC_CHAIN_SEPARATOR in path or _VERSION_QUERY in path.lower():
        return False
    return fsspec.utils.get_protocol(path) in _ALLOWED_PROTOCOLS


def is_in_cloud(path: str) -> bool:
    """Return whether the path is in a cloud bucket. See `is_on_server_or_in_cloud`."""
    return is_on_server_or_in_cloud(path=path) and remote_storage.is_remote(path=path)


def is_media_file(path: str, extensions: Set[str]) -> bool:
    """Return whether the path is a media file on the server or in a cloud bucket.

    Args:
        path: A local path or a cloud URI.
        extensions: The lowercase extensions with the dot, for example `{".png"}`.
    """
    return is_on_server_or_in_cloud(path=path) and PurePosixPath(path).suffix.lower() in extensions
