"""Who makes the current change, and through which entry point.

Each entry point sets the context once: the API per request, an operator per run. The context
holds the change log recorder too. A write gets the recorder from it, and the recorder reads the
actor and the source from it, so the write functions need no parameter for them. The SDK in
process sets no context, so its writes do not reach the change log. Its writes through the public
API get the context of the request.
"""

from __future__ import annotations

import contextlib
from collections.abc import Iterator
from contextvars import ContextVar
from dataclasses import dataclass, replace
from enum import Enum
from typing import TYPE_CHECKING
from uuid import UUID

if TYPE_CHECKING:
    # The recorder module reads the context, so import it only for type checks.
    from lightly_studio.change_log.recorder import ChangeRecorder


class ChangeSource(str, Enum):
    """The entry point through which a change comes.

    Attributes:
        UI: A request from the GUI, to any route outside the public API under `/api/v1/`.
        API: A request to the public API under `/api/v1/`.
        SDK: A request that the Python SDK sends to the public API, marked with the
            `X-Action-Source: sdk` header.
        OPERATOR: An operator run, for example SAM3, also when a user starts it from the GUI.
    """

    UI = "ui"
    API = "api"
    SDK = "sdk"
    OPERATOR = "operator"


@dataclass(frozen=True)
class ActionContext:
    """Who makes the current change, and who keeps it.

    Attributes:
        source: The entry point through which the change comes.
        actor_user_id: The id of the user. None for the local user.
        recorder: Keeps the changes of the action.
    """

    source: ChangeSource
    actor_user_id: UUID | None
    recorder: ChangeRecorder

    def with_source(self, source: ChangeSource) -> ActionContext:
        """Returns a copy of this context with another source. Keeps the actor and the recorder."""
        return replace(self, source=source)

    @contextlib.contextmanager
    def activate(self) -> Iterator[None]:
        """Sets this context in the block, and restores the previous context after it."""
        token = _current_context.set(self)
        try:
            yield
        finally:
            _current_context.reset(token)


# No default: a write path that forgets to set the context must fail, not save a wrong source.
_current_context: ContextVar[ActionContext] = ContextVar("change_log_action_context")


def current_action_context() -> ActionContext:
    """Returns the context of the current change.

    Raises:
        RuntimeError: If no entry point set the context.
    """
    try:
        return _current_context.get()
    except LookupError:
        raise RuntimeError(
            "No action context is set. Set it at the entry point of the change."
        ) from None


def set_action_context(context: ActionContext) -> None:
    """Sets the context for the rest of the current task or thread context."""
    _current_context.set(context)
