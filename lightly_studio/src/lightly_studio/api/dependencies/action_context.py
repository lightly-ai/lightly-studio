"""Sets the change log action context for each API request."""

from __future__ import annotations

from fastapi import Request

from lightly_studio.api.dependencies.identity import IdentityDep
from lightly_studio.api.dependencies.recorder import RecorderDep
from lightly_studio.change_log import action_context
from lightly_studio.change_log.action_context import ActionContext, ChangeSource

_SOURCE_HEADER = "X-Action-Source"
_PUBLIC_API_PREFIX = "/api/v1/"


async def set_action_context(
    request: Request, identity: IdentityDep, recorder: RecorderDep
) -> None:
    """Sets who sends the request and the recorder that keeps its changes.

    The function is async on purpose. FastAPI runs a sync dependency in a copy of the request
    context, so a context variable that it sets is lost before the endpoint runs.

    The source is `api` for the public API under `/api/v1/`, and `ui` for the other routes. An
    SDK client of the public API marks its requests as `sdk` with the `X-Action-Source: sdk`
    header. The client sets the header, so the server cannot check it.
    """
    action_context.set_action_context(
        context=ActionContext(
            source=_get_source(request=request),
            actor_user_id=identity.user_id,
            recorder=recorder,
        )
    )


def _get_source(request: Request) -> ChangeSource:
    # Behind a proxy, the URL path starts with the root path of the app, for example `/studio`.
    path = request.url.path.removeprefix(request.scope.get("root_path", ""))
    if not path.startswith(_PUBLIC_API_PREFIX):
        return ChangeSource.UI
    if request.headers.get(_SOURCE_HEADER, "").lower() == ChangeSource.SDK.value:
        return ChangeSource.SDK
    return ChangeSource.API
