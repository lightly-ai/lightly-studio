"""Configuration for concurrent remote storage reads."""

from __future__ import annotations

import threading
from collections.abc import Iterable

import fsspec

from lightly_studio.dataset import env

_LOCAL_PROTOCOLS = frozenset(("file", "local"))
_S3_PROTOCOLS = frozenset(("s3", "s3a"))
# A paused video keeps its connection. GCS file systems have the same limit, from aiohttp.
_STREAM_POOL_SIZE = 100
# Requests and ingestion change the global fsspec config from different threads.
_CONFIG_LOCK = threading.Lock()


def is_remote(path: str) -> bool:
    """Return whether the path lives on remote storage rather than a local filesystem."""
    return fsspec.utils.get_protocol(path) not in _LOCAL_PROTOCOLS


def image_probe_workers(paths: Iterable[str]) -> int:
    """Return the configured worker count when any path is remote, otherwise one."""
    if any(is_remote(path) for path in paths):
        return env.LIGHTLY_STUDIO_REMOTE_IMAGE_PROBE_WORKERS
    return 1


def configure_connections(paths: Iterable[str]) -> None:
    """Configure connection capacity for the supplied remote storage paths."""
    _raise_s3_pool_size(paths=paths, min_pool_size=env.LIGHTLY_STUDIO_REMOTE_IMAGE_PROBE_WORKERS)


def configure_stream_connections(path: str) -> None:
    """Configure connection capacity for many open downloads from the storage of the path."""
    _raise_s3_pool_size(paths=[path], min_pool_size=_STREAM_POOL_SIZE)


def _raise_s3_pool_size(paths: Iterable[str], min_pool_size: int) -> None:
    """Set the pool size of new S3 clients to at least the given size if any path is in S3."""
    if not any(fsspec.utils.get_protocol(path) in _S3_PROTOCOLS for path in paths):
        return
    with _CONFIG_LOCK:
        # fsspec applies the "s3a" entry after the "s3" entry, so its config_kwargs win.
        has_s3a_kwargs = "config_kwargs" in fsspec.config.conf.get("s3a", {})
        protocol_config = fsspec.config.conf.setdefault("s3a" if has_s3a_kwargs else "s3", {})
        config_kwargs = dict(protocol_config.get("config_kwargs") or {})
        if int(config_kwargs.get("max_pool_connections", 0)) >= min_pool_size:
            return
        config_kwargs["max_pool_connections"] = min_pool_size
        protocol_config["config_kwargs"] = config_kwargs
