"""The dependencies that a caller of `create_app` may replace."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from lightly_studio.api.dependencies import action_context, authorization, identity, recorder
from lightly_studio.api.dependencies.authorization import Policy
from lightly_studio.api.dependencies.identity import Identity
from lightly_studio.change_log.recorder import ChangeRecorder
from lightly_studio.jobs import job_runner
from lightly_studio.jobs.job_runner import JobRunner


@dataclass(frozen=True)
class Replaceable:
    """Each dependency that a caller of `create_app` may replace, with its default.

    Each field is one dependency. Its default is the function that routes
    use in `Depends(...)`. A deployment passes a replacement for each dependency that it
    changes: `create_app(replace=Replaceable(get_identity=...))`. FastAPI then calls the
    replacement instead of the default, and resolves the `Depends(...)` parameters of the
    replacement.

    Attributes:
        get_identity: Returns the user that sends a request. The default returns the local
            user. A deployment behind an auth proxy replaces it.
        get_policy: Returns the policy that decides which actions a user may do. The default
            allows every action.
        get_job_runner: Returns the runner of background jobs. The default runs the jobs in
            the Studio process.
        get_recorder: Returns the recorder that keeps the changes of a request. Each built-in
            route puts it in its action context, where writes get it. A job that the request
            starts keeps it after the response, so it must not hold the session of the request.
            The default keeps no changes.
    """

    get_identity: Callable[..., Identity] = identity.get_identity
    get_policy: Callable[..., Policy] = authorization.get_policy
    get_job_runner: Callable[..., JobRunner] = job_runner.get_job_runner
    get_recorder: Callable[..., ChangeRecorder] = recorder.get_recorder


# The functions of `api.dependencies` that routes may use and that are not replaceable. A
# function that creates a new dependency for each route stands for each dependency it creates.
# A test checks that each such function in a route is a field of `Replaceable` or in this list.
NOT_REPLACEABLE: tuple[Callable[..., object], ...] = (
    # Creates the check of one action. The check uses `get_identity` and `get_policy`, which
    # are replaceable.
    authorization.require,
    # Sets the change log context from `get_identity` and `get_recorder`, which are replaceable.
    action_context.set_action_context,
)
