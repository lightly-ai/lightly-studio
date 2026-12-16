"""v1 routes to create and read collections."""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

from fastapi import APIRouter, Depends
from sqlmodel import Session

from lightly_studio.api.dependencies import authorization
from lightly_studio.api.dependencies.authorization import Action
from lightly_studio.api.routes.api.status import HTTP_STATUS_CREATED
from lightly_studio.database.db_manager import SessionDep
from lightly_studio.errors import NotFoundError
from lightly_studio.models.collection import (
    ChildCollectionGetOrCreateRequest,
    CollectionCreate,
    CollectionTable,
    CollectionWithoutChildrenView,
    GroupComponentsCreateRequest,
)
from lightly_studio.resolvers import collection_resolver, sample_resolver

collections_router = APIRouter()


@collections_router.post(
    "/collections",
    status_code=HTTP_STATUS_CREATED,
    response_model=CollectionWithoutChildrenView,
    dependencies=[Depends(authorization.require(action=Action.COLLECTION_CREATE))],
)
def v1_create_collection(session: SessionDep, collection: CollectionCreate) -> CollectionTable:
    """Create a collection. A collection without a parent also creates a dataset.

    A name that exists under the same parent or a parent that does not exist gives status 400.
    """
    return collection_resolver.create(session=session, collection=collection)


@collections_router.post(
    "/collections/{collection_id}/children:getOrCreate",
    response_model=CollectionWithoutChildrenView,
    dependencies=[Depends(authorization.require(action=Action.COLLECTION_CREATE))],
)
def v1_get_or_create_child_collection(
    session: SessionDep, collection_id: UUID, request: ChildCollectionGetOrCreateRequest
) -> CollectionTable:
    """Get the child collection with a sample type, and create it if it does not exist.

    A parent that does not exist or a name of another sample type gives status 400.
    """
    child_id = collection_resolver.get_or_create_child_collection(
        session=session,
        collection_id=collection_id,
        sample_type=request.sample_type,
        name=request.name,
    )
    return get_collection(session=session, collection_id=child_id)


@collections_router.post(
    "/collections/{collection_id}/components",
    status_code=HTTP_STATUS_CREATED,
    response_model=dict[str, CollectionWithoutChildrenView],
    dependencies=[Depends(authorization.require(action=Action.COLLECTION_CREATE))],
)
def v1_create_group_components(
    session: SessionDep, collection_id: UUID, request: GroupComponentsCreateRequest
) -> dict[str, CollectionTable]:
    """Create the component collections of a group collection, by component name.

    A parent that does not exist or is not a group collection, a parent that has components,
    or a duplicate component name gives status 400.
    """
    return collection_resolver.create_group_components(
        session=session, parent_collection_id=collection_id, components=request.components
    )


@collections_router.get("/collections", response_model=list[CollectionWithoutChildrenView])
def v1_read_collections(
    session: SessionDep, parent_collection_id: UUID | None = None, name: str | None = None
) -> list[CollectionTable]:
    """Get the child collections of a parent. Without a parent, get the root collections."""
    return collection_resolver.get_all_by_parent(
        session=session, parent_collection_id=parent_collection_id, name=name
    )


@collections_router.get(
    "/collections/{collection_id}", response_model=CollectionWithoutChildrenView
)
def v1_read_collection(session: SessionDep, collection_id: UUID) -> CollectionTable:
    """Get a collection by ID."""
    return get_collection(session=session, collection_id=collection_id)


@collections_router.get(
    "/collections/{collection_id}/components",
    response_model=dict[str, CollectionWithoutChildrenView],
)
def v1_read_group_components(
    session: SessionDep, collection_id: UUID
) -> dict[str, CollectionTable]:
    """Get the component collections of a group collection by component name.

    A collection that does not exist gives status 404. A collection that is not a group
    collection gives status 400.
    """
    get_collection(session=session, collection_id=collection_id)
    return collection_resolver.get_group_components(
        session=session, parent_collection_id=collection_id
    )


def get_collection(session: Session, collection_id: UUID) -> CollectionTable:
    """Get a collection by ID.

    Raises:
        NotFoundError: If the collection does not exist.
    """
    collection = collection_resolver.get_by_id(session=session, collection_id=collection_id)
    if collection is None:
        raise NotFoundError(f"Collection with ID {collection_id} not found.")
    return collection


def validate_samples_in_collection(
    session: Session, collection_id: UUID, sample_ids: Sequence[UUID]
) -> None:
    """Make sure that all samples exist and are in the collection.

    Raises:
        ValueError: If a sample does not exist or is in a different collection.
    """
    unique_ids = list(dict.fromkeys(sample_ids))
    samples = sample_resolver.get_many_by_id(session=session, sample_ids=unique_ids)
    has_all_samples = len(samples) == len(unique_ids)
    if not has_all_samples or any(sample.collection_id != collection_id for sample in samples):
        raise ValueError(f"A sample does not exist or is not in collection {collection_id}.")
