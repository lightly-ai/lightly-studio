"""Sets the change log action context for each API request."""

from __future__ import annotations

from fastapi import Request
from fastapi.routing import APIRoute

from lightly_studio.api.dependencies.identity import Identity, IdentityDep
from lightly_studio.change_log import action_context
from lightly_studio.change_log.action_context import ActionContext, ChangeSource
from lightly_studio.plugins.operator_registry import operator_registry

_SOURCE_HEADER = "X-Action-Source"
_PUBLIC_API_PREFIX = "/api/v1/"


async def set_action_context(request: Request, identity: IdentityDep) -> None:
    """Sets who sends the request, and through which entry point.

    The function is async on purpose. FastAPI runs a sync dependency in a copy of the request
    context, so a context variable that it sets is lost before the endpoint runs.

    The source is `api` for the public API under `/api/v1/`, and `ui` for the other routes. An
    SDK client of the public API marks its requests as `sdk` with the `X-Action-Source: sdk`
    header. The client sets the header, so the server cannot check it.
    """
    _set_context(request=request, identity=identity, source=_get_source(request=request))


async def set_operator_action_context(request: Request, identity: IdentityDep) -> None:
    """Replaces the context of `set_action_context` with one for an operator run.

    The new context has the source `operator` and the display name of the operator. Use it on a
    route that runs the operator of its path parameter `operator_id`. The endpoint must not set
    the context itself: the first query of the request starts the database transaction, and a
    listener on the transaction can read the context at that moment.
    """
    operator = operator_registry.get_by_id(operator_id=request.path_params["operator_id"])
    _set_context(
        request=request,
        identity=identity,
        source=ChangeSource.OPERATOR,
        operator_name=operator.name if operator else None,
    )


def _set_context(
    request: Request, identity: Identity, source: ChangeSource, operator_name: str | None = None
) -> None:
    route: APIRoute = request.scope["route"]
    action_context.set_action_context(
        context=ActionContext(
            source=source,
            actor_user_id=identity.user_id,
            name=route.name,
            operator_name=operator_name,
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
