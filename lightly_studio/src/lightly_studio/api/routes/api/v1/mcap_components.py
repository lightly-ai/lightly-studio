"""v1 routes to create, read, and update the MCAP components of a group collection."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends

from lightly_studio.api.dependencies import authorization
from lightly_studio.api.dependencies.authorization import Action
from lightly_studio.api.routes.api.status import HTTP_STATUS_NO_CONTENT
from lightly_studio.api.routes.api.v1 import collections
from lightly_studio.database.db_manager import SessionDep
from lightly_studio.models.collection import SampleType
from lightly_studio.models.mcap_group_component_definition import (
    McapComponentsCreateRequest,
    McapComponentView,
    McapDefinitionUpdateRequest,
)
from lightly_studio.resolvers import mcap_group_component_definition_resolver

mcap_components_router = APIRouter()


@mcap_components_router.post(
    "/collections/{collection_id}/mcap_components",
    status_code=HTTP_STATUS_NO_CONTENT,
    dependencies=[Depends(authorization.require(action=Action.COLLECTION_CREATE))],
)
def v1_create_mcap_components(
    session: SessionDep, collection_id: UUID, request: McapComponentsCreateRequest
) -> None:
    """Create the MCAP component collections of a group collection, with their MCAP definitions.

    A parent that does not exist or is not a group collection, a parent that has components,
    or a duplicate component name gives status 400.
    """
    mcap_group_component_definition_resolver.create_components(
        session=session, group_collection_id=collection_id, components=request.components
    )


@mcap_components_router.get(
    "/collections/{collection_id}/mcap_components", response_model=list[McapComponentView]
)
def v1_read_mcap_components(session: SessionDep, collection_id: UUID) -> list[McapComponentView]:
    """Get the MCAP components of a group collection, in group component order.

    A collection that does not exist gives status 404. A collection that is not a group
    collection gives status 400. A component without an MCAP definition is left out.
    """
    collection = collections.get_collection(session=session, collection_id=collection_id)
    if collection.sample_type != SampleType.GROUP:
        raise ValueError("Can only get group components for collections of type GROUP.")
    return mcap_group_component_definition_resolver.get_components_by_group_collection_id(
        session=session, group_collection_id=collection_id
    )


@mcap_components_router.post(
    "/collections/{collection_id}:updateMcapDefinition",
    status_code=HTTP_STATUS_NO_CONTENT,
    dependencies=[Depends(authorization.require(action=Action.COLLECTION_UPDATE))],
)
def v1_update_mcap_definition(
    session: SessionDep, collection_id: UUID, request: McapDefinitionUpdateRequest
) -> None:
    """Fill the channel and the frame of an MCAP component collection, first write wins.

    A value that is already set does not change. A collection without an MCAP definition gives
    status 400.
    """
    mcap_group_component_definition_resolver.update(
        session=session,
        collection_id=collection_id,
        channel_id=request.channel_id,
        frame_id=request.frame_id,
    )
