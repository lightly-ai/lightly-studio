"""The API route that lists the actions the current user may do."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any, Union

from fastapi import APIRouter
from pydantic import BaseModel, create_model

from lightly_studio.api.dependencies.authorization import Action, ActionBase, PolicyDep
from lightly_studio.api.dependencies.identity import IdentityDep


def create_capabilities_router(actions: Sequence[type[ActionBase]] = ()) -> APIRouter:
    """Create the router of `GET /capabilities`.

    Args:
        actions: Extra action enums. The route lists their allowed members after the
            ones of `Action`, and its response model is typed with them.
    """
    enums: list[type[ActionBase]] = [Action, *actions]
    actions_type: Any = list[Union[tuple(enums)]]  # type: ignore[misc]  # noqa: UP007
    capabilities_view = create_model(
        "CapabilitiesView",
        __doc__="The actions the current user may do.",
        actions=(actions_type, ...),
    )
    router = APIRouter()

    @router.get("/capabilities", response_model=capabilities_view)
    def get_capabilities(identity: IdentityDep, policy: PolicyDep) -> BaseModel:
        """Get the actions the current user may do."""
        return capabilities_view(
            actions=[
                action
                for enum in enums
                for action in enum
                if policy.allows(identity=identity, action=action)
            ]
        )

    return router
