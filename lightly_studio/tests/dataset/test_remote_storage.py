from __future__ import annotations

from typing import Any

import fsspec
import pytest
from pytest_mock import MockerFixture

from lightly_studio.dataset import env, remote_storage


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("/videos/a.mp4", False),
        ("file:///videos/a.mp4", False),
        ("local:///videos/a.mp4", False),
        ("s3://bucket/a.mp4", True),
        ("gs://bucket/a.mp4", True),
    ],
)
def test_is_remote(path: str, expected: bool) -> None:
    assert remote_storage.is_remote(path=path) is expected


def test_image_probe_workers(mocker: MockerFixture) -> None:
    mocker.patch.object(env, "LIGHTLY_STUDIO_REMOTE_IMAGE_PROBE_WORKERS", 7)

    assert remote_storage.image_probe_workers(paths=["/images/a.png", "s3://bucket/b.png"]) == 7
    assert remote_storage.image_probe_workers(paths=["/images/a.png", "file:///b.png"]) == 1


@pytest.mark.parametrize(
    ("initial_config", "expected_pool_size"),
    [
        ({}, 7),
        ({"s3": {"config_kwargs": {"max_pool_connections": 3}}}, 7),
        # An existing pool larger than our worker count must not be shrunk.
        ({"s3": {"config_kwargs": {"max_pool_connections": 64}}}, 64),
    ],
)
def test_configure_connections(
    initial_config: dict[str, dict[str, dict[str, int]]],
    expected_pool_size: int,
    mocker: MockerFixture,
) -> None:
    mocker.patch.object(env, "LIGHTLY_STUDIO_REMOTE_IMAGE_PROBE_WORKERS", 7)
    # fsspec.config.conf is global process state, patch.dict restores it after the test.
    mocker.patch.dict(fsspec.config.conf, initial_config, clear=True)

    remote_storage.configure_connections(paths=["s3://bucket/image.png"])

    assert fsspec.config.conf["s3"]["config_kwargs"]["max_pool_connections"] == expected_pool_size


@pytest.mark.parametrize(
    ("initial_config", "expected_config"),
    [
        ({}, {"s3": {"config_kwargs": {"max_pool_connections": 100}}}),
        # An existing larger pool must not be shrunk.
        (
            {"s3": {"config_kwargs": {"max_pool_connections": 200}}},
            {"s3": {"config_kwargs": {"max_pool_connections": 200}}},
        ),
        # fsspec applies the "s3a" config_kwargs instead of the "s3" ones.
        (
            {"s3": {"anon": True}, "s3a": {"config_kwargs": {"connect_timeout": 5}}},
            {
                "s3": {"anon": True},
                "s3a": {"config_kwargs": {"connect_timeout": 5, "max_pool_connections": 100}},
            },
        ),
    ],
)
@pytest.mark.parametrize("path", ["s3://bucket/video.mp4", "s3a://bucket/video.mp4"])
def test_configure_stream_connections(
    initial_config: dict[str, dict[str, Any]],
    expected_config: dict[str, dict[str, Any]],
    path: str,
    mocker: MockerFixture,
) -> None:
    mocker.patch.dict(fsspec.config.conf, initial_config, clear=True)

    remote_storage.configure_stream_connections(path=path)

    assert fsspec.config.conf == expected_config


def test_configure_stream_connections__not_s3(mocker: MockerFixture) -> None:
    mocker.patch.dict(fsspec.config.conf, {}, clear=True)

    remote_storage.configure_stream_connections(path="/videos/video.mp4")

    assert fsspec.config.conf == {}
