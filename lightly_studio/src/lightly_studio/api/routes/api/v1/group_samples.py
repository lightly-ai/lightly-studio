"""v1 route to add group samples to a group collection."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends

from lightly_studio.api.dependencies import authorization
from lightly_studio.api.dependencies.authorization import Action
from lightly_studio.api.routes.api.status import HTTP_STATUS_CREATED
from lightly_studio.database.db_manager import SessionDep
from lightly_studio.dataset import media_path
from lightly_studio.models.group_requests import (
    ComponentSample,
    GroupSamplesAddRequest,
    GroupSamplesAddResponse,
    ImageComponentSample,
    VideoComponentSample,
)
from lightly_studio.transport.local.local_ingestion_transport import LocalIngestionTransport

group_samples_router = APIRouter()


@group_samples_router.post(
    "/collections/{collection_id}/group_samples:add",
    status_code=HTTP_STATUS_CREATED,
    response_model=GroupSamplesAddResponse,
    dependencies=[Depends(authorization.require(action=Action.SAMPLE_CREATE))],
)
def v1_add_group_samples(
    session: SessionDep, collection_id: UUID, request: GroupSamplesAddRequest
) -> GroupSamplesAddResponse:
    """Add group samples and their component samples to a group collection.

    The files are not uploaded, so the paths of images and videos must be on the server or in a
    cloud bucket. Other paths, an unknown component name, a sample type that is not the sample
    type of its component, or image or video files that are all missing or broken give status 400.
    """
    for group in request.groups:
        for name, component in group.items():
            _check_path(name=name, component=component)
    groups = [
        {name: component.sample for name, component in group.items()} for group in request.groups
    ]
    group_sample_ids = LocalIngestionTransport(session=session).add_group_samples(
        collection_id=collection_id, groups=groups
    )
    return GroupSamplesAddResponse(group_sample_ids=group_sample_ids)


def _check_path(name: str, component: ComponentSample) -> None:
    # The logs and the analytics get the errors. A path can contain credentials.
    if isinstance(component, ImageComponentSample) and not media_path.is_on_server_or_in_cloud(
        path=component.sample.path
    ):
        raise ValueError(
            f"The file of component '{name}' is not on the server or in a cloud bucket."
        )
    # FFmpeg also decodes some text files, so the extension must be one of a video.
    if isinstance(component, VideoComponentSample) and not media_path.is_media_file(
        path=component.sample.path, extensions=media_path.VIDEO_EXTENSIONS
    ):
        raise ValueError(
            f"The file of component '{name}' is not a video on the server or in a cloud bucket."
        )
