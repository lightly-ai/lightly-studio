"""The dependencies that a caller of `create_app` may replace."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from lightly_studio.api.dependencies import (
    action_context,
    annotation_listener,
    authorization,
    export,
    identity,
    sample_write_check,
)
from lightly_studio.api.dependencies.annotation_listener import AnnotationListener
from lightly_studio.api.dependencies.authorization import Policy
from lightly_studio.api.dependencies.identity import Identity
from lightly_studio.api.dependencies.sample_write_check import (
    SampleWriteCheck,
    SampleWriteGuard,
)
from lightly_studio.export.frame_marker import FrameMarker
from lightly_studio.jobs import job_runner
from lightly_studio.jobs.job_runner import JobRunner


@dataclass(frozen=True)
class Replaceable:
    """Each dependency that a caller of `create_app` may replace, with its default.

    A field is one dependency. Its default is the function that routes use in
    `Depends(...)`. A deployment passes a replacement for each dependency that it changes:
    `create_app(replace=Replaceable(get_identity=...))`. FastAPI then calls the replacement
    instead of the default, and resolves the `Depends(...)` parameters of the replacement.

    Attributes:
        get_identity: Returns the user that sends a request. The default returns the local
            user. A deployment behind an auth proxy replaces it.
        get_policy: Returns the policy that decides which actions a user may do. The default
            allows every action.
        get_job_runner: Returns the runner of background jobs. The default runs the jobs in
            the Studio process.
        get_annotation_listener: Hears about the writes of the annotation routes, the routes
            that check `Action.ANNOTATION_WRITE`. Other writes that change annotations do not
            call it. The default does nothing.
        get_scene_update_frame_marker: Returns the frame marker of the SceneUpdate export. The
            default returns None: no extra frame tags or records.
        get_sample_write_check: Returns the check that limits the samples whose annotations,
            captions and tags a user may change. The default returns None: every sample.
    """

    get_identity: Callable[..., Identity] = identity.get_identity
    get_policy: Callable[..., Policy] = authorization.get_policy
    get_job_runner: Callable[..., JobRunner] = job_runner.get_job_runner
    get_annotation_listener: Callable[..., AnnotationListener] = (
        annotation_listener.get_annotation_listener
    )
    get_scene_update_frame_marker: Callable[..., FrameMarker | None] = (
        export.get_scene_update_frame_marker
    )
    get_sample_write_check: Callable[..., SampleWriteCheck | None] = (
        sample_write_check.get_sample_write_check
    )


# The functions of `api.dependencies` that routes may use and that are not replaceable. A
# function that creates a new dependency for each route stands for each dependency it creates.
# A test checks that each such function in a route is a field of `Replaceable` or in this list.
NOT_REPLACEABLE: tuple[Callable[..., object], ...] = (
    # Creates the check of one action. The check uses `get_identity` and `get_policy`, which
    # are replaceable.
    authorization.require,
    # Set the user of the action context from `get_identity`, which is replaceable.
    action_context.set_action_context,
    action_context.set_operator_action_context,
    # Calls the check from `get_sample_write_check`, which is replaceable.
    SampleWriteGuard,
)
