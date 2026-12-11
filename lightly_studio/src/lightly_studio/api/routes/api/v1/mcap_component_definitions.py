"""v1 routes to create the MCAP definitions of the component collections of an MCAP dataset."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends

from lightly_studio.api.dependencies import authorization
from lightly_studio.api.dependencies.authorization import Action
from lightly_studio.api.routes.api.status import HTTP_STATUS_NO_CONTENT
from lightly_studio.database.db_manager import SessionDep
from lightly_studio.models.mcap_group_component_definition import (
    McapGroupComponentDefinitionBase,
)
from lightly_studio.resolvers import mcap_group_component_definition_resolver

mcap_component_definitions_router = APIRouter()


@mcap_component_definitions_router.post(
    "/collections/{collection_id}/mcap_component_definition",
    status_code=HTTP_STATUS_NO_CONTENT,
    dependencies=[Depends(authorization.require(action=Action.COLLECTION_CREATE))],
)
def v1_create_mcap_component_definition(
    session: SessionDep, collection_id: UUID, definition: McapGroupComponentDefinitionBase
) -> None:
    """Create the MCAP definition of a component collection.

    A collection that is not a component of a group collection or is not of type MCAP gives
    status 400.
    """
    mcap_group_component_definition_resolver.create(
        session=session,
        collection_id=collection_id,
        mcap_data_type=definition.mcap_data_type,
        channel_id=definition.channel_id,
        frame_id=definition.frame_id,
    )
