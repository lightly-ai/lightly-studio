"""Anonymous usage tracking.

Call sites use `track` and `identify` — nothing else. Which backend receives the events is an
implementation detail of this module, so replacing or dropping PostHog does not touch any caller.
"""

from __future__ import annotations

import atexit
import logging
import threading
from collections.abc import Mapping
from enum import Enum

from lightly_studio.analytics import cohort, posthog_project
from lightly_studio.analytics.posthog_tracker import PostHogTracker
from lightly_studio.analytics.tracker import Tracker
from lightly_studio.dataset.env import (
    LIGHTLY_STUDIO_ANALYTICS_ENABLED,
    LIGHTLY_STUDIO_POSTHOG_HOST,
)

logger = logging.getLogger(__name__)

APP_LAUNCHED = "app_launched"
EMBEDDINGS_ADDED = "embeddings_added"
ENTERPRISE_CONNECTION_ATTEMPTED = "enterprise_connection_attempted"
ENTERPRISE_CONNECTION_ESTABLISHED = "enterprise_connection_established"
EXPORT_TRIGGERED = "export_triggered"
LABELING_MODEL_REGISTERED = "labeling_model_registered"
REMOTE_EMBEDDER_REGISTERED = "remote_embedder_registered"
SAMPLES_INGESTED = "samples_ingested"


class NoOpTracker(Tracker):
    """Tracker that drops everything, used when tracking is off."""

    def identify(self, email: str) -> None:
        """Discard the identification."""

    def track(self, event: str, properties: Mapping[str, object]) -> None:
        """Discard the event."""

    def track_exception(self, exc: BaseException) -> None:
        """Discard the exception."""

    def shutdown(self) -> None:
        """Do nothing."""


class LaunchSource(str, Enum):
    """The entry point that started the app."""

    QUICKSTART = "quickstart"
    QUICKSTART_ENTERPRISE = "quickstart_enterprise"
    GUI = "gui"


def identify(email: str) -> None:
    """Link the current anonymous installation to a known user.

    Never raises. Tracking is best effort and must not be able to break the caller.

    Args:
        email: User email from the enterprise auth service.
    """
    try:
        _get_tracker().identify(email=email)
    except Exception:
        logger.debug("Could not identify the user.", exc_info=True)


def track(event: str, properties: Mapping[str, object]) -> None:
    """Report a usage event.

    Never raises. Tracking is best effort and must not be able to break the caller.

    Args:
        event: Event name, e.g. `APP_LAUNCHED`.
        properties: Metadata to attach to the event.
    """
    try:
        _get_tracker().track(event=event, properties=properties)
    except Exception:
        logger.debug(f"Could not report the '{event}' event.", exc_info=True)


def track_exception(exc: BaseException) -> None:
    """Report the type of an exception and where it happened in LightlyStudio.

    Never raises. Tracking is best effort and must not be able to break the caller.

    Args:
        exc: The exception to report.
    """
    try:
        _get_tracker().track_exception(exc=exc)
    except Exception:
        logger.debug("Could not report exception.", exc_info=True)


def shutdown() -> None:
    """Deliver pending events and release the tracker. Never raises."""
    global _tracker  # noqa: PLW0603
    # Only the swap is locked. Flushing can block on the network, and a caller reporting an event
    # meanwhile should not wait on it.
    with _tracker_lock:
        tracker = _tracker
        _tracker = None

    if tracker is None:
        return

    try:
        tracker.shutdown()
    except Exception:
        logger.debug("Could not shut down the tracker.", exc_info=True)


_tracker: Tracker | None = None
_tracker_lock = threading.Lock()


def _get_tracker() -> Tracker:
    """Get the process-wide tracker, building it on first use."""
    global _tracker  # noqa: PLW0603
    # Held for the whole check-and-build: two callers racing here would each get a tracker, and
    # the loser's events would sit in an instance nothing ever flushes.
    with _tracker_lock:
        if _tracker is None:
            _tracker = _create_tracker()
        return _tracker


def _create_tracker() -> Tracker:
    """Build the tracker matching the current configuration."""
    if not LIGHTLY_STUDIO_ANALYTICS_ENABLED:
        return NoOpTracker()

    try:
        project_api_key = posthog_project.get_project_key(cohort.get_cohort())
        tracker = PostHogTracker(project_api_key=project_api_key, host=LIGHTLY_STUDIO_POSTHOG_HOST)
        # PostHog delivers from a background thread and registers no exit hook of its own, so a
        # short-lived process would drop the event without this.
        atexit.register(shutdown)
        return tracker
    except Exception:
        logger.warning(
            "Could not initialize the analytics tracker. Tracking is disabled.", exc_info=True
        )
        return NoOpTracker()


# The tracker initializes eagerly so all events fired before start_gui() reach PostHog.
# When analytics is off (e.g. in the test suite), no PostHogTracker is built at import time.
if LIGHTLY_STUDIO_ANALYTICS_ENABLED:
    _get_tracker()
