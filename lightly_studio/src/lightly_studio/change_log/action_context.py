"""Who makes the current change, and through which entry point.

Each entry point sets the context once: the API per request, an operator per run, the SDK per
connection. The change log reads it when it saves an action, so the write functions need no
actor parameter.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from uuid import UUID

from lightly_studio.models.change_log import ChangeSource


@dataclass(frozen=True)
class ActionContext:
    """Who makes the current change.

    Attributes:
        source: The entry point through which the change comes.
        actor_user_id: The id of the user. None for the local user.
        actor_email: The email of the user. None for the local user.
        actor_role: The role of the user.
    """

    source: ChangeSource
    actor_user_id: UUID | None = None
    actor_email: str | None = None
    actor_role: str | None = None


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


@contextmanager
def use_action_context(context: ActionContext) -> Iterator[None]:
    """Sets the context in the block, and restores the previous context after it."""
    token = _current_context.set(context)
    try:
        yield
    finally:
        _current_context.reset(token)
