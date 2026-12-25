"""The actions a user may do.

`get_policy` is a replaceable dependency, a field of `api.replaceable.Replaceable`. The default
allows every action for the local user. A deployment with several users replaces it.
"""

from __future__ import annotations

from collections.abc import Callable, Collection
from enum import Enum
from typing import Annotated, Protocol

from fastapi import Depends, FastAPI
from fastapi.dependencies.models import Dependant
from fastapi.routing import APIRoute
from typing_extensions import override  # typing.override needs Python 3.12.

from lightly_studio.api.dependencies.identity import Identity, IdentityDep
from lightly_studio.errors import ForbiddenError


class ActionBase(str, Enum):
    """An action that a policy can allow or deny.

    `Action` holds the actions of this package. Another deployment can define more in its own enum.
    """


class Action(ActionBase):
    """An action a user can do. The value is the name the API returns.

    Each route that changes data, or that costs much compute, names one action. Most routes
    that only read data name no action and are in `api.open_routes.OPEN_ROUTES`.
    """

    ANNOTATION_WRITE = "annotation.write"
    ANNOTATION_LABEL_WRITE = "annotation_label.write"
    CAPTION_WRITE = "caption.write"
    CLASSIFIER_READ = "classifier.read"
    CLASSIFIER_WRITE = "classifier.write"
    COLLECTION_CREATE = "collection.create"
    COLLECTION_DELETE = "collection.delete"
    COLLECTION_UPDATE = "collection.update"
    DATASET_DELETE = "dataset.delete"
    EMBEDDING_COMPUTE = "embedding.compute"
    """Runs a model or a projection on request, which costs much compute."""
    EMBEDDING_WRITE = "embedding.write"
    EVALUATION_WRITE = "evaluation.write"
    EXPORT_CREATE = "export.create"
    """Prepares an export on the server for a download."""
    EXPORT_WRITE = "export.write"
    METADATA_WRITE = "metadata.write"
    OPERATOR_RUN = "operator.run"
    SAMPLE_CREATE = "sample.create"
    SAMPLE_UPDATE = "sample.update"
    """Can change file paths. Give it only to trusted roles."""
    SAMPLING_RUN = "sampling.run"
    SETTINGS_WRITE = "settings.write"
    TAG_MANAGE = "tag.manage"
    """Renames or deletes a tag, which changes it for all its samples."""
    TAG_WRITE = "tag.write"


class Policy(Protocol):
    """Decides which actions a user may do."""

    def allows(self, identity: Identity, action: ActionBase) -> bool:
        """Returns True if `identity` may do `action`."""


class AllowAll(Policy):
    """The policy for one local user: every action is allowed."""

    @override
    def allows(self, identity: Identity, action: ActionBase) -> bool:
        """Returns True for every identity and action."""
        return True


def get_policy() -> Policy:
    """Returns the policy of this deployment."""
    return AllowAll()


PolicyDep = Annotated[Policy, Depends(get_policy)]


def require(action: ActionBase) -> Callable[[Identity, Policy], None]:
    """Returns a dependency that rejects a user who may not do `action`.

    The dependency has the attribute `action`, so that a test can find the routes of an action.
    Usage: `@router.delete(..., dependencies=[Depends(require(action=Action.DATASET_DELETE))])`.
    """

    def _check_action(identity: IdentityDep, policy: PolicyDep) -> None:
        if not policy.allows(identity=identity, action=action):
            raise ForbiddenError(f"The action '{action.value}' is not allowed.")

    # mypy rejects `_check_action.action = action`: a callable type has no attribute `action`.
    vars(_check_action)["action"] = action
    return _check_action


def routes_without_action(app: FastAPI, open_routes: Collection[tuple[str, str]]) -> set[str]:
    """Returns the routes of `app` that have no `require` dependency and are not open.

    A test calls it to make sure that each route that changes data names its action.

    Args:
        app: The app to check.
        open_routes: The `(method, path)` pairs of the routes that any user may call.

    Returns:
        Each route as `"<method> <path>"`.
    """
    missing: set[str] = set()
    for route in app.routes:
        if not isinstance(route, APIRoute) or _has_action(dependant=route.dependant):
            continue
        for method in route.methods:
            if (method, route.path) not in open_routes:
                missing.add(f"{method} {route.path}")
    return missing


def _has_action(dependant: Dependant) -> bool:
    """Returns True if `dependant` or one of its dependencies is a check of `require`."""
    for sub_dependant in dependant.dependencies:
        if _is_action_check(call=sub_dependant.call) or _has_action(dependant=sub_dependant):
            return True
    return False


def _is_action_check(call: Callable[..., object] | None) -> bool:
    # A check that `require` creates has the qualified name "require.<locals>._check_action".
    return getattr(call, "__module__", None) == __name__ and getattr(
        call, "__qualname__", ""
    ).startswith(f"{require.__name__}.<locals>.")
