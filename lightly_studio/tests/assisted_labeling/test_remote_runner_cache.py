from __future__ import annotations

import threading
import time
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from lightly_studio_serve import server
from pytest_mock import MockerFixture, MockType

from lightly_studio.assisted_labeling import remote_runner_cache
from lightly_studio.assisted_labeling.remote_labeling_model_runner import (
    RemoteLabelingModelError,
    RemoteLabelingModelRunner,
)
from lightly_studio.assisted_labeling.remote_runner_cache import (
    RemoteLabelingModelConfig,
    RemoteRunnerCache,
)
from lightly_studio.embed.remote import connection
from tests.assisted_labeling.helpers import StubLabelingModel

DATASET_ID = UUID(int=3)
URL = "https://labeling.test"
# A bound for each wait on a thread, so that a broken lock fails the test and does not hang it.
THREAD_TIMEOUT_SECONDS = 5.0
# The time that a blocked request gets to reach the lock of its configuration.
SECOND_REQUEST_WAIT_SECONDS = 0.2


class TestRemoteRunnerCache:
    def test_get__builds_once(self, mocker: MockerFixture) -> None:
        build_client = _serve(mocker=mocker, model_id="m")
        cache = RemoteRunnerCache()
        config = RemoteLabelingModelConfig(dataset_id=DATASET_ID, model_id="m", url=URL)

        first = cache.get(config=config)
        second = cache.get(config=config)

        assert first is second
        assert first.model_id == "m"
        assert build_client.call_count == 1

    def test_get__changed_config_builds_again(self, mocker: MockerFixture) -> None:
        build_client = _serve(mocker=mocker, model_id="m")
        cache = RemoteRunnerCache()

        first = cache.get(
            config=RemoteLabelingModelConfig(dataset_id=DATASET_ID, model_id="m", url=URL)
        )
        second = cache.get(
            config=RemoteLabelingModelConfig(
                dataset_id=DATASET_ID, model_id="m", url="https://other.test"
            )
        )

        assert first is not second
        assert build_client.call_count == 2

    def test_get__changed_config_closes_replaced_runner(self, mocker: MockerFixture) -> None:
        _serve(mocker=mocker, model_id="m")
        cache = RemoteRunnerCache()
        replaced = cache.get(
            config=RemoteLabelingModelConfig(dataset_id=DATASET_ID, model_id="m", url=URL)
        )
        close = mocker.spy(replaced, "close")

        cache.get(
            config=RemoteLabelingModelConfig(
                dataset_id=DATASET_ID, model_id="m", url="https://other.test"
            )
        )

        close.assert_called_once_with()

    def test_get__other_dataset_or_model_keeps_runner_open(self, mocker: MockerFixture) -> None:
        _serve(mocker=mocker, model_id="m")
        cache = RemoteRunnerCache()
        kept = cache.get(
            config=RemoteLabelingModelConfig(dataset_id=DATASET_ID, model_id="m", url=URL)
        )
        close = mocker.spy(kept, "close")

        cache.get(
            config=RemoteLabelingModelConfig(
                dataset_id=UUID(int=4), model_id="m", url="https://other.test"
            )
        )
        _serve(mocker=mocker, model_id="n")
        cache.get(
            config=RemoteLabelingModelConfig(
                dataset_id=DATASET_ID, model_id="n", url="https://other.test"
            )
        )

        close.assert_not_called()

    def test_get__failure_is_remembered_then_retried(self, mocker: MockerFixture) -> None:
        build_client = _serve(mocker=mocker, model_id="other")
        monotonic = mocker.patch.object(time, "monotonic", return_value=100.0)
        cache = RemoteRunnerCache()
        config = RemoteLabelingModelConfig(dataset_id=DATASET_ID, model_id="m", url=URL)

        with pytest.raises(RemoteLabelingModelError, match="serves the model 'other'"):
            cache.get(config=config)
        # 29 seconds later the failure is still remembered, so no server is called.
        monotonic.return_value = 129.0
        with pytest.raises(RemoteLabelingModelError, match="serves the model 'other'"):
            cache.get(config=config)
        assert build_client.call_count == 1

        # 30 seconds after the failure the server is tried again. It now serves "m".
        _serve(mocker=mocker, model_id="m")
        monotonic.return_value = 130.0
        assert cache.get(config=config).model_id == "m"

    def test_get__concurrent_requests_build_once(self, mocker: MockerFixture) -> None:
        _serve(mocker=mocker, model_id="m")
        build_started, release_build = threading.Event(), threading.Event()
        build_runner = _block_build_runner(
            mocker=mocker, build_started=build_started, release_build=release_build
        )
        cache = RemoteRunnerCache()
        config = RemoteLabelingModelConfig(dataset_id=DATASET_ID, model_id="m", url=URL)
        runners: list[RemoteLabelingModelRunner] = []
        first, second = (
            threading.Thread(target=lambda: runners.append(cache.get(config=config)))
            for _ in range(2)
        )

        try:
            first.start()
            assert build_started.wait(timeout=THREAD_TIMEOUT_SECONDS)
            second.start()
            # The second request must wait for the build of the first one.
            second.join(timeout=SECOND_REQUEST_WAIT_SECONDS)
            assert second.is_alive()
        finally:
            release_build.set()
            first.join(timeout=THREAD_TIMEOUT_SECONDS)
            second.join(timeout=THREAD_TIMEOUT_SECONDS)

        assert build_runner.call_count == 1
        assert runners[0] is runners[1]

    def test_get__slow_build_does_not_block_cached_server(self, mocker: MockerFixture) -> None:
        _serve(mocker=mocker, model_id="m")
        cache = RemoteRunnerCache()
        cached_config = RemoteLabelingModelConfig(
            dataset_id=DATASET_ID, model_id="m", url="https://cached.test"
        )
        cached_runner = cache.get(config=cached_config)
        build_started, release_build = threading.Event(), threading.Event()
        _block_build_runner(mocker=mocker, build_started=build_started, release_build=release_build)
        slow_config = RemoteLabelingModelConfig(dataset_id=DATASET_ID, model_id="m", url=URL)
        builder = threading.Thread(target=lambda: cache.get(config=slow_config))
        read_runners: list[RemoteLabelingModelRunner] = []
        reader = threading.Thread(
            target=lambda: read_runners.append(cache.get(config=cached_config))
        )

        try:
            builder.start()
            assert build_started.wait(timeout=THREAD_TIMEOUT_SECONDS)
            reader.start()
            reader.join(timeout=THREAD_TIMEOUT_SECONDS)
            assert read_runners == [cached_runner]
        finally:
            release_build.set()
            builder.join(timeout=THREAD_TIMEOUT_SECONDS)


def test_build_runner(mocker: MockerFixture) -> None:
    _serve(mocker=mocker, model_id="m")
    close = mocker.spy(RemoteLabelingModelRunner, "close")

    runner = remote_runner_cache.build_runner(
        config=RemoteLabelingModelConfig(dataset_id=DATASET_ID, model_id="m", url=URL)
    )

    assert runner.model_id == "m"
    close.assert_not_called()


def test_build_runner__other_model_closes_runner(mocker: MockerFixture) -> None:
    _serve(mocker=mocker, model_id="other")
    close = mocker.spy(RemoteLabelingModelRunner, "close")

    with pytest.raises(RemoteLabelingModelError) as error_info:
        remote_runner_cache.build_runner(
            config=RemoteLabelingModelConfig(dataset_id=DATASET_ID, model_id="m", url=URL)
        )

    assert str(error_info.value) == (
        "The labeling server serves the model 'other'. The dataset saved 'm'. "
        "Register the server again."
    )
    close.assert_called_once()


@pytest.mark.parametrize("url", ["https://user:secret@labeling.test:bad", "http://[::1"])
def test_connect__url_does_not_parse(url: str) -> None:
    with pytest.raises(RemoteLabelingModelError, match="does not parse") as error_info:
        remote_runner_cache.connect(url=url, api_key=None)

    # The URL can hold a password.
    assert url not in str(error_info.value)


def test_connect__url_is_refused() -> None:
    with pytest.raises(RemoteLabelingModelError, match="is refused"):
        remote_runner_cache.connect(url="not a url", api_key=None)


def _block_build_runner(
    mocker: MockerFixture, build_started: threading.Event, release_build: threading.Event
) -> MockType:
    """Make each build wait for ``release_build``, and set ``build_started`` first."""
    build_runner = remote_runner_cache.build_runner

    def blocked_build_runner(config: RemoteLabelingModelConfig) -> RemoteLabelingModelRunner:
        build_started.set()
        release_build.wait(timeout=THREAD_TIMEOUT_SECONDS)
        return build_runner(config=config)

    return mocker.patch.object(
        remote_runner_cache, "build_runner", side_effect=blocked_build_runner
    )


def _serve(mocker: MockerFixture, model_id: str) -> MockType:
    """Serve a labeling model with the ID to every client that opens."""
    return mocker.patch.object(
        connection,
        "build_client",
        side_effect=lambda url: TestClient(
            server.create_app(labeling_model=StubLabelingModel(model_id=model_id)),
            base_url=url,
            follow_redirects=False,
        ),
    )
