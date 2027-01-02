"""v1 route to save a labeling server in a dataset."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends

from lightly_studio.api.dependencies import authorization
from lightly_studio.api.dependencies.authorization import Action
from lightly_studio.api.routes.api.status import HTTP_STATUS_NO_CONTENT
from lightly_studio.database.db_manager import SessionDep
from lightly_studio.models.labeling_model import LabelingModelRegisterRemoteRequest
from lightly_studio.services import assisted_labeling_service

labeling_models_router = APIRouter()


@labeling_models_router.post(
    "/datasets/{dataset_id}/labeling_models:registerRemote",
    status_code=HTTP_STATUS_NO_CONTENT,
    dependencies=[Depends(authorization.require(action=Action.SETTINGS_WRITE))],
)
def v1_register_remote_labeling_model(
    session: SessionDep, dataset_id: UUID, request: LabelingModelRegisterRemoteRequest
) -> None:
    """Connect to a labeling server and save it in the dataset under the ID of its model.

    LightlyStudio connects to the URL, because the GUI runs the model from here. A dataset that
    does not exist gives status 404. A labeling server that cannot be reached or used gives
    status 400. Nothing is saved then.
    """
    assisted_labeling_service.register_remote_labeling_model(
        session=session, dataset_id=dataset_id, url=request.url, api_key=request.api_key
    )
