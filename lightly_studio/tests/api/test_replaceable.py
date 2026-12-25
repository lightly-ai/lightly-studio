from __future__ import annotations

import dataclasses
import sys
from collections.abc import Callable
from typing import Annotated, Any

from fastapi import APIRouter, Depends, FastAPI
from fastapi.dependencies.models import Dependant
from fastapi.routing import APIRoute, APIWebSocketRoute

from lightly_studio.api import app as app_module
from lightly_studio.api.dependencies import (
    annotation_listener,
    authorization,
    export,
    identity,
    sample_write_check,
)
from lightly_studio.api.dependencies.authorization import Action
from lightly_studio.api.dependencies.identity import Identity, IdentityDep, Role
from lightly_studio.api.replaceable import NOT_REPLACEABLE, Replaceable
from lightly_studio.errors import ForbiddenError
from lightly_studio.jobs import job_runner

_DEPENDENCIES_PACKAGE = "lightly_studio.api.dependencies."


class TestReplaceable:
    def test_init(self) -> None:
        replace = Replaceable()

        assert replace.get_identity is identity.get_identity
        assert replace.get_policy is authorization.get_policy
        assert replace.get_scene_update_frame_marker is export.get_scene_update_frame_marker
        assert replace.get_sample_write_check is sample_write_check.get_sample_write_check

    def test_init__replacement(self) -> None:
        replace = Replaceable(get_identity=_get_user)

        assert replace.get_identity is _get_user
        assert replace.get_policy is authorization.get_policy
        assert replace.get_scene_update_frame_marker is export.get_scene_update_frame_marker
        assert replace.get_sample_write_check is sample_write_check.get_sample_write_check

    def test_fields(self) -> None:
        defaults = {field.name: field.default for field in dataclasses.fields(Replaceable)}

        assert defaults == {
            "get_identity": identity.get_identity,
            "get_policy": authorization.get_policy,
            "get_job_runner": job_runner.get_job_runner,
            "get_annotation_listener": annotation_listener.get_annotation_listener,
            "get_scene_update_frame_marker": export.get_scene_update_frame_marker,
            "get_sample_write_check": sample_write_check.get_sample_write_check,
        }


def test_not_replaceable() -> None:
    # Each function of the dependencies package in a route is replaceable or listed.
    app = app_module.create_app()

    assert _unlisted_dependencies(app=app) == set()


def test_not_replaceable__require_is_listed() -> None:
    router = APIRouter()

    @router.delete(
        "/thing", dependencies=[Depends(authorization.require(action=Action.DATASET_DELETE))]
    )
    def delete_thing() -> None:
        pass

    app = app_module.create_app(routers=[router])

    assert _unlisted_dependencies(app=app) == set()


def test_not_replaceable__unlisted_function() -> None:
    router = APIRouter()

    @router.get("/thing")
    def get_thing(user: Annotated[Identity, Depends(_get_user)]) -> None:
        pass

    app = app_module.create_app(routers=[router])

    assert _unlisted_dependencies(app=app, package=__name__) == {f"{__name__}._get_user"}


def test_not_replaceable__unlisted_factory() -> None:
    router = APIRouter()

    @router.get("/thing", dependencies=[Depends(_require_email())])
    def get_thing() -> None:
        pass

    app = app_module.create_app(routers=[router])

    assert _unlisted_dependencies(app=app, package=__name__) == {f"{__name__}._require_email"}


def _get_user() -> Identity:
    return Identity(email="ada@example.com", role=Role.LABELER, user_id=None)


def _require_email() -> Callable[[IdentityDep], None]:
    """Returns a dependency that rejects users without an email."""

    def check_email(user: IdentityDep) -> None:
        if user.email is None:
            raise ForbiddenError("Requires an email.")

    return check_email


def _unlisted_dependencies(app: FastAPI, package: str = _DEPENDENCIES_PACKAGE) -> set[str]:
    """Returns the functions of `package` in `app` that are not listed.

    A function is listed if it is a field default of `Replaceable` or in `NOT_REPLACEABLE`.
    """
    defaults = Replaceable()
    listed = {getattr(defaults, field.name) for field in dataclasses.fields(Replaceable)}
    listed |= set(NOT_REPLACEABLE)
    used: set[Callable[..., Any]] = set()
    for route in app.routes:
        if isinstance(route, (APIRoute, APIWebSocketRoute)):
            used |= _package_functions(dependant=route.dependant, package=package)
    return {f"{function.__module__}.{function.__qualname__}" for function in used - listed}


def _package_functions(dependant: Dependant, package: str) -> set[Callable[..., Any]]:
    """Returns the functions of `package` that `dependant` uses, also indirectly.

    A closure counts as the function that creates it, for example `authorization.require`.
    """
    functions: set[Callable[..., Any]] = set()
    for sub_dependant in dependant.dependencies:
        call = sub_dependant.call
        module_name = getattr(call, "__module__", "")
        if call is not None and module_name.startswith(package):
            # A closure has the qualified name "<factory>.<locals>.<name>".
            name = call.__qualname__.split(".<locals>.")[0]
            functions.add(getattr(sys.modules[module_name], name))
        functions |= _package_functions(dependant=sub_dependant, package=package)
    return functions
