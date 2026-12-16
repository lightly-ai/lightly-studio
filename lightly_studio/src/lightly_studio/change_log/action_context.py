"""Who makes the current change, through which entry point, and as part of which action.

The API sets the context once per request, so the write functions need no actor parameter. A
job of the in-process job runner keeps the context of the request that submits it. The SDK in
process sets no context. Its writes through the public API get the context of the request.

LightlyStudio sets this context but does not read it.
"""

from __future__ import annotations

from contextvars import ContextVar
from dataclasses import dataclass, field
from enum import Enum
from uuid import UUID, uuid4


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
    """Who makes the current change, and as part of which action.

    Attributes:
        source: The entry point through which the change comes.
        actor_user_id: The id of the user. None for the local user, and for a request without the
            user id header.
        name: The name of the route, for example `update_annotations`.
        action_id: The id of the action. All changes of one request have the same id, also when
            the request commits more than once.
        operator_name: The display name of the operator that the request runs, for example `SAM3`.
            None if the request runs no operator, or an unknown one.
    """

    source: ChangeSource
    actor_user_id: UUID | None
    name: str
    action_id: UUID = field(default_factory=uuid4)
    operator_name: str | None = None


_current_context: ContextVar[ActionContext | None] = ContextVar(
    "change_log_action_context", default=None
)


def current_action_context() -> ActionContext | None:
    """Returns the context of the current change, or None if no entry point set it."""
    return _current_context.get()


def set_action_context(context: ActionContext) -> None:
    """Sets the context for the rest of the current task or thread context."""
    _current_context.set(context)
