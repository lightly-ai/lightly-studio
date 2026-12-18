"""This module contains the FastAPI app configuration."""

from __future__ import annotations

import dataclasses
from collections.abc import AsyncGenerator, Awaitable, Callable, Mapping, Sequence
from contextlib import asynccontextmanager
from typing import Annotated

from brotli_asgi import BrotliMiddleware
from fastapi import APIRouter, Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.routing import APIRoute
from sqlmodel import Session

from lightly_studio.api.dependencies import action_context
from lightly_studio.api.dependencies.authorization import ActionBase
from lightly_studio.api.middleware import RequestTimingMiddleware
from lightly_studio.api.replaceable import Replaceable
from lightly_studio.api.routes import (
    healthz,
    images,
    mcap_sequences,
    recordings,
    video_frames_media,
    video_media,
    webapp,
)
from lightly_studio.api.routes.api import (
    analytics,
    annotation,
    annotation_label,
    assisted_labeling,
    capabilities,
    caption,
    classifier,
    collection,
    collection_tag,
    embeddings2d,
    evaluation,
    export,
    features,
    frame,
    group,
    image,
    image_embedding,
    mcap_sequence,
    metadata,
    operator,
    sample,
    sampling,
    settings,
    text_embedding,
    tracks,
    version,
    video,
)
from lightly_studio.api.routes.api.exceptions import (
    register_exception_handlers,
)
from lightly_studio.api.routes.api.v1.router import v1_router
from lightly_studio.database import db_manager
from lightly_studio.dataset.env import (
    LIGHTLY_STUDIO_DEBUG,
    LIGHTLY_STUDIO_REQUEST_TIMING_ENABLED,
    LIGHTLY_STUDIO_REQUEST_TIMING_ERROR_MS,
    LIGHTLY_STUDIO_REQUEST_TIMING_FAIL_ON_ERROR,
)
from lightly_studio.plugins.operator_registry import operator_registry
from lightly_studio.resolvers import named_filters as named_filters_module
from lightly_studio.resolvers.named_filters import NamedFilter

SessionDep = Annotated[Session, Depends(db_manager.session)]
# Each built-in route under `/api`, and each MCAP sequence route, gets these.
_API_DEPENDENCIES = [Depends(action_context.set_action_context)]
# The frontend dev server (`npm run dev`) calls the API from this origin.
DEV_FRONTEND_ORIGINS = ("http://localhost:5173", "http://127.0.0.1:5173")


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncGenerator[None, None]:
    """Lifespan context for initializing and cleaning up resources.

    Args:
        _: The FastAPI application instance.

    Yields:
        None when the application is ready.
    """
    try:
        operator_registry.discover_plugins()
        operator_registry.startup_all()
        yield
    finally:  # we need an explicit close for the db manager to make a final write to disk
        try:
            operator_registry.shutdown_all()
        finally:
            db_manager.close()


if LIGHTLY_STUDIO_DEBUG:
    import logging

    # TODO(Lukas, 12/2025): move this into setup_logging.py, drop `basicConfig()`. Also everything
    # seems to be on the INFO level. `logging.DEBUG` maybe doesn't make a difference.
    logging.basicConfig()
    logger = logging.getLogger("sqlalchemy.engine")
    logger.setLevel(logging.DEBUG)


def create_app(
    routers: Sequence[APIRouter] = (),
    replace: Replaceable | None = None,
    actions: Sequence[type[ActionBase]] = (),
    named_filters: Mapping[str, NamedFilter] | None = None,
    allowed_origins: Sequence[str] = DEV_FRONTEND_ORIGINS,
) -> FastAPI:
    """Create the FastAPI app.

    Args:
        routers: Extra routers. They are served under `/api`, before the webapp catch-all.
            They get no action context, because it needs a user and another service
            can call them without one. A route that changes annotations must add
            `Depends(set_action_context)` from `api.dependencies.action_context`. The source of
            its changes is `ui`, unless its path starts with `/api/v1/`.
        replace: The replaceable dependencies. Each field that is not its default replaces
            the default in every route of this app. `None` keeps all defaults.
        actions: Extra action enums, for example of another deployment. `GET /api/capabilities`
            lists their allowed members after the ones of `Action`.
        named_filters: The filters that `SampleFilter.named_filters` can use, by name. All routes
            of this app get them, also the ones of the extra routers. Code that runs outside a
            request uses `named_filters.activate` instead. `None` registers no filter.
        allowed_origins: The other origins that browsers let call this app and read the
            answers. The app's own origin always works. The default is the frontend dev server.
    """
    app = FastAPI(
        lifespan=lifespan,
        dependencies=[Depends(_create_named_filters_dependency(filters=named_filters or {}))],
    )
    if replace is not None:
        _set_replacements(app=app, replace=replace)
    if allowed_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=list(allowed_origins),
            allow_credentials=False,
            allow_methods=["*"],
            allow_headers=["*"],
        )

    app.add_middleware(
        BrotliMiddleware,
        minimum_size=1024,
        # Exclude already-compressed media from compression (images, videos, video frames)
        excluded_handlers=[
            r"/images/sample/",
            r"/videos/media/",
            r"/frames/media/",
            # Float32 vectors do not compress well.
            r"/embeddings:query",
        ],
    )

    if LIGHTLY_STUDIO_REQUEST_TIMING_ENABLED:
        app.add_middleware(
            RequestTimingMiddleware,
            error_threshold_ms=LIGHTLY_STUDIO_REQUEST_TIMING_ERROR_MS,
            fail_on_error=LIGHTLY_STUDIO_REQUEST_TIMING_FAIL_ON_ERROR,
        )

    register_exception_handlers(app)

    # api routes
    app.include_router(_create_api_router(actions=actions))

    # sample serving
    app.include_router(images.app_router, prefix="/images")
    app.include_router(video_frames_media.frames_router)
    app.include_router(video_media.app_router)
    app.include_router(mcap_sequences.mcap_sequences_router, dependencies=_API_DEPENDENCIES)
    app.include_router(recordings.recordings_router)

    # health status check
    app.include_router(healthz.health_router)

    # The extra routers keep their own operation IDs.
    use_route_names_as_operation_ids(app)
    for router in routers:
        app.include_router(router, prefix="/api", tags=["api"])

    # webapp routes, the catch-all router stays last
    app.include_router(webapp.app_router)
    return app


def use_route_names_as_operation_ids(app: FastAPI) -> None:
    """Use API function name for operation IDs.

    Call it after the built-in routes are added and before the extra routers.
    """
    for route in app.routes:
        if isinstance(route, APIRoute):
            route.operation_id = route.name  # in this case, 'read_items'


def _set_replacements(app: FastAPI, replace: Replaceable) -> None:
    """Make FastAPI call each replacement instead of its default."""
    for field in dataclasses.fields(Replaceable):
        default = getattr(Replaceable, field.name)
        replacement = getattr(replace, field.name)
        if replacement is not default:
            app.dependency_overrides[default] = replacement


def _create_named_filters_dependency(
    filters: Mapping[str, NamedFilter],
) -> Callable[[], Awaitable[None]]:
    """Create the dependency that sets the named filters for each request."""

    # FastAPI runs a sync dependency in a copy of the context, where the filters would be lost.
    async def _set_named_filters() -> None:
        named_filters_module.set_active(filters=filters)

    return _set_named_filters


def _create_api_router(actions: Sequence[type[ActionBase]]) -> APIRouter:
    """Create a new `/api` router. A new router per call keeps apps independent."""
    api_router = APIRouter(
        prefix="/api",
        tags=["api"],
        dependencies=_API_DEPENDENCIES,
    )
    api_router.include_router(collection.collection_router)
    api_router.include_router(collection_tag.tag_router)
    api_router.include_router(export.export_router)
    api_router.include_router(image.image_router)
    api_router.include_router(sample.sample_router)
    api_router.include_router(annotation_label.annotations_label_router)
    api_router.include_router(annotation.annotations_router)
    api_router.include_router(caption.captions_router)
    api_router.include_router(text_embedding.text_embedding_router)
    api_router.include_router(image_embedding.image_embedding_router)
    api_router.include_router(settings.settings_router)
    api_router.include_router(classifier.classifier_router)
    api_router.include_router(embeddings2d.embeddings2d_router)
    api_router.include_router(features.features_router)
    api_router.include_router(capabilities.create_capabilities_router(actions=actions))
    api_router.include_router(analytics.analytics_router)
    api_router.include_router(assisted_labeling.assisted_labeling_router)
    api_router.include_router(evaluation.evaluation_router)
    api_router.include_router(metadata.metadata_router)
    api_router.include_router(sampling.sampling_router)
    api_router.include_router(operator.operator_router)
    api_router.include_router(frame.frame_router)
    api_router.include_router(video.video_router)
    api_router.include_router(group.group_router)
    api_router.include_router(mcap_sequence.mcap_sequence_router)
    api_router.include_router(tracks.tracks_router)
    api_router.include_router(version.version_router)
    api_router.include_router(v1_router)
    return api_router


app = create_app()
