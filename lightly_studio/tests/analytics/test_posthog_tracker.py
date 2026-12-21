import logging
import sys
import threading
from collections.abc import Generator
from importlib import metadata
from uuid import UUID

import pytest
from pytest_mock import MockerFixture

from lightly_studio.analytics import cohort, install_id, posthog_tracker
from lightly_studio.analytics.cohort import UserCohort
from lightly_studio.analytics.posthog_tracker import PostHogTracker

INSTALL_ID = UUID("0199f1a2-b775-76b8-9b09-c2fd260c67c1")
POSTHOG_HOST = "https://eu.i.posthog.com"
_BASE_PROPERTIES = ("lightly_studio_version", "python_version", "os")


class RecordingHandler(logging.Handler):
    """Stands in for the handler that would write to the user's terminal."""

    def __init__(self) -> None:
        super().__init__()
        self.records: list[logging.LogRecord] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.records.append(record)


@pytest.fixture(autouse=True)
def restore_logger_state() -> Generator[None, None, None]:
    """Keep the logger changes these tests make out of the rest of the suite."""
    loggers = [logging.getLogger(name) for name in posthog_tracker._NOISY_LOGGERS]
    saved = [(logger, logger.level, logger.propagate, list(logger.handlers)) for logger in loggers]
    yield
    for logger, level, propagate, handlers in saved:
        logger.setLevel(level)
        logger.propagate = propagate
        logger.handlers = handlers


def test_init(mocker: MockerFixture) -> None:
    mocker.patch.object(install_id, "get_install_id", return_value=INSTALL_ID)
    client = mocker.patch.object(posthog_tracker, "Posthog")

    PostHogTracker(project_api_key="phc_test", host=POSTHOG_HOST)

    client.assert_called_once_with(
        project_api_key="phc_test",
        host=POSTHOG_HOST,
        max_retries=posthog_tracker.MAX_RETRIES,
        timeout=posthog_tracker.REQUEST_TIMEOUT_SECONDS,
        enable_exception_autocapture=False,
    )


def test_init__silences_delivery_logging(mocker: MockerFixture) -> None:
    """An unreachable analytics endpoint must not print anything to the user's terminal."""
    mocker.patch.object(install_id, "get_install_id", return_value=INSTALL_ID)
    mocker.patch.object(posthog_tracker, "Posthog")
    terminal = RecordingHandler()
    logging.getLogger().addHandler(terminal)

    try:
        PostHogTracker(project_api_key="phc_test", host=POSTHOG_HOST)
        logging.getLogger("posthog").error("could not deliver the batch")
        logging.getLogger("backoff").info("backing off send_request")
    finally:
        logging.getLogger().removeHandler(terminal)

    assert terminal.records == []


def test_init__leaves_a_handler_the_caller_attached_working(mocker: MockerFixture) -> None:
    """Silencing must not destroy the records for an app that wired these loggers up itself."""
    mocker.patch.object(install_id, "get_install_id", return_value=INSTALL_ID)
    mocker.patch.object(posthog_tracker, "Posthog")
    own = RecordingHandler()
    logging.getLogger("backoff").addHandler(own)

    PostHogTracker(project_api_key="phc_test", host=POSTHOG_HOST)
    logging.getLogger("backoff").error("giving up on send_request")

    assert len(own.records) == 1


def test_init__does_not_replace_threading_excepthook(mocker: MockerFixture) -> None:
    mocker.patch.object(install_id, "get_install_id", return_value=INSTALL_ID)
    original = threading.excepthook
    tracker = None
    try:
        tracker = PostHogTracker(project_api_key="phc_test", host=POSTHOG_HOST)
        assert threading.excepthook is original
    finally:
        threading.excepthook = original
        if tracker is not None:
            tracker.shutdown()


def test_init__does_not_replace_sys_excepthook(mocker: MockerFixture) -> None:
    mocker.patch.object(install_id, "get_install_id", return_value=INSTALL_ID)
    original = sys.excepthook
    tracker = None
    try:
        tracker = PostHogTracker(project_api_key="phc_test", host=POSTHOG_HOST)
        assert sys.excepthook is original
    finally:
        sys.excepthook = original
        if tracker is not None:
            tracker.shutdown()


def test_identify(mocker: MockerFixture) -> None:
    mocker.patch.object(install_id, "get_install_id", return_value=INSTALL_ID)
    mocker.patch.object(posthog_tracker, "_common_properties", return_value={"os": "Linux"})
    client = mocker.patch.object(posthog_tracker, "Posthog").return_value

    tracker = PostHogTracker(project_api_key="phc_test", host=POSTHOG_HOST)
    tracker.identify(email="user@example.com")

    client.alias.assert_called_once_with(
        previous_id=str(INSTALL_ID), distinct_id="user@example.com"
    )


def test_identify__switches_distinct_id_for_subsequent_events(mocker: MockerFixture) -> None:
    mocker.patch.object(install_id, "get_install_id", return_value=INSTALL_ID)
    mocker.patch.object(posthog_tracker, "_common_properties", return_value={"os": "Linux"})
    client = mocker.patch.object(posthog_tracker, "Posthog").return_value

    tracker = PostHogTracker(project_api_key="phc_test", host=POSTHOG_HOST)
    tracker.identify(email="user@example.com")
    tracker.track(event="enterprise_connected", properties={"auth_method": "token"})

    client.capture.assert_called_once_with(
        event="enterprise_connected",
        distinct_id="user@example.com",
        properties={"os": "Linux", "auth_method": "token"},
    )


def test_track(mocker: MockerFixture) -> None:
    mocker.patch.object(install_id, "get_install_id", return_value=INSTALL_ID)
    mocker.patch.object(posthog_tracker, "_common_properties", return_value={"os": "Linux"})
    client = mocker.patch.object(posthog_tracker, "Posthog").return_value

    PostHogTracker(project_api_key="phc_test", host=POSTHOG_HOST).track(
        event="app_launched", properties={"launch_source": "quickstart"}
    )

    client.capture.assert_called_once_with(
        event="app_launched",
        distinct_id=str(INSTALL_ID),
        properties={"os": "Linux", "launch_source": "quickstart"},
    )


def test_track_exception(mocker: MockerFixture) -> None:
    """Only the type and the frames inside the package are sent, no message and no full paths."""
    mocker.patch.object(install_id, "get_install_id", return_value=INSTALL_ID)
    mocker.patch.object(posthog_tracker, "_common_properties", return_value={"os": "Linux"})
    client = mocker.patch.object(posthog_tracker, "Posthog").return_value
    # A function that seems to come from a file inside the package.
    namespace: dict[str, object] = {"__name__": "lightly_studio.fake_module"}
    exec(
        compile(
            "def fail(message):\n    raise ValueError(message)\n",
            str(posthog_tracker._PACKAGE_DIR / "fake_module.py"),
            "exec",
        ),
        namespace,
    )
    fail = namespace["fail"]
    assert callable(fail)
    try:
        fail("/home/user/secret/image.png not found")
    except ValueError as exc:
        caught = exc

    PostHogTracker(project_api_key="phc_test", host=POSTHOG_HOST).track_exception(exc=caught)

    client.capture_exception.assert_not_called()
    client.capture.assert_called_once_with(
        event="$exception",
        distinct_id=str(INSTALL_ID),
        properties={
            "os": "Linux",
            "$exception_type": "ValueError",
            "$exception_list": [
                {
                    "type": "ValueError",
                    "value": "",
                    "mechanism": {"type": "generic", "handled": True},
                    "stacktrace": {
                        "type": "raw",
                        "frames": [
                            {
                                "platform": "python",
                                "module": "lightly_studio.fake_module",
                                "filename": "lightly_studio/fake_module.py",
                                "function": "fail",
                                "lineno": 2,
                                "in_app": True,
                            }
                        ],
                    },
                }
            ],
        },
    )
    sent = str(client.capture.call_args)
    assert "secret" not in sent
    assert __file__ not in sent


def test_shutdown(mocker: MockerFixture) -> None:
    mocker.patch.object(install_id, "get_install_id", return_value=INSTALL_ID)
    client = mocker.patch.object(posthog_tracker, "Posthog").return_value

    PostHogTracker(project_api_key="phc_test", host=POSTHOG_HOST).shutdown()

    client.shutdown.assert_called_once_with()


def test_common_properties(mocker: MockerFixture) -> None:
    """The cohort goes on the person too, which is what the internal user filter selects on."""
    mocker.patch.object(cohort, "get_cohort", return_value=UserCohort.CI)

    properties = posthog_tracker._common_properties()

    assert set(properties) == {*_BASE_PROPERTIES, "user_cohort", "$set"}
    assert all(properties.values())
    assert properties["user_cohort"] == "ci"
    assert properties["$set"] == {"user_cohort": "ci"}


def test_version__without_the_package_installed(mocker: MockerFixture) -> None:
    """Running straight from a checkout must still report, that being the source_build cohort."""
    mocker.patch.object(metadata, "version", side_effect=metadata.PackageNotFoundError)

    assert posthog_tracker._version() == posthog_tracker.UNKNOWN_VERSION
