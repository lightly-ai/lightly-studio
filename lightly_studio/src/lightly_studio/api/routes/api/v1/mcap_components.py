"""v1 routes to create the component collections of an MCAP dataset."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends

from lightly_studio.api.dependencies import authorization
from lightly_studio.api.dependencies.authorization import Action
from lightly_studio.api.routes.api.status import HTTP_STATUS_NO_CONTENT
from lightly_studio.database.db_manager import SessionDep
from lightly_studio.models.mcap_group_component_definition import McapComponentsCreateRequest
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
