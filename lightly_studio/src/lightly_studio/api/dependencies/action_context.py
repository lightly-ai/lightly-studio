"""Sets the change log action context for each API request."""

from __future__ import annotations

from fastapi import Request

from lightly_studio.api.dependencies.identity import IdentityDep
from lightly_studio.change_log import action_context
from lightly_studio.change_log.action_context import ActionContext
from lightly_studio.models.change_log import ChangeSource

_SOURCE_HEADER = "X-Action-Source"
_PUBLIC_API_PREFIX = "/api/v1/"


async def set_action_context(request: Request, identity: IdentityDep) -> None:
    """Sets who sends the request, so the change log can save it with each change.

    The function is async on purpose. FastAPI runs a sync dependency in a copy of the request
    context, so a context variable that it sets is lost before the endpoint runs.

    The source is `api` for the public API under `/api/v1/`, and `ui` for the other routes. A
    client can only change it to `sdk`, with the `X-Action-Source` header.
    """
    action_context.set_action_context(
        context=ActionContext(
            source=_get_source(request=request),
            actor_user_id=identity.user_id,
            actor_email=identity.email,
            actor_role=identity.role.value,
        )
    )


def _get_source(request: Request) -> ChangeSource:
    if request.headers.get(_SOURCE_HEADER) == ChangeSource.SDK.value:
        return ChangeSource.SDK
    if request.url.path.startswith(_PUBLIC_API_PREFIX):
        return ChangeSource.API
    return ChangeSource.UI
