"""Check for file paths that clients send and that the media routes open."""

from __future__ import annotations

from collections.abc import Set
from pathlib import PurePosixPath

import fsspec

from lightly_studio.core.video import add_videos
from lightly_studio.dataset import fsspec_lister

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


def is_media_file(path: str, extensions: Set[str]) -> bool:
    """Return whether the path is a media file on the server or in a cloud bucket.

    These paths return False, because their end does not show which file the server opens:
    - A chained fsspec URL: fsspec opens the file before the `::`.
    - An HTTP URL: the HTTP server can ignore the end of the URL or redirect to a different URL.
    - A cloud URI with a version ID: the end of the URI is the version, not the file name.

    Args:
        path: A local path or a cloud URI.
        extensions: The lowercase extensions with the dot, for example `{".png"}`.
    """
    if _FSSPEC_CHAIN_SEPARATOR in path or _VERSION_QUERY in path.lower():
        return False
    if fsspec.utils.get_protocol(path) not in _ALLOWED_PROTOCOLS:
        return False
    return PurePosixPath(path).suffix.lower() in extensions
