"""Check for file paths that clients send and that the media routes open."""

from __future__ import annotations

from collections.abc import Set
from pathlib import PurePosixPath

_FSSPEC_CHAIN_SEPARATOR = "::"


def has_extension(path: str, extensions: Set[str]) -> bool:
    """Return whether the file that fsspec opens for the path has one of the extensions.

    A chained fsspec URL returns False: fsspec opens the file before the `::`, so the end of the
    path does not show the extension of that file.

    Args:
        path: A local path or a cloud URI.
        extensions: The lowercase extensions with the dot, for example `{".png"}`.
    """
    if _FSSPEC_CHAIN_SEPARATOR in path:
        return False
    return PurePosixPath(path).suffix.lower() in extensions
