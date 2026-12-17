"""This module contains the API routes for managing collections."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Path, Query
from pydantic import BaseModel

from lightly_studio.api.dependencies import authorization
from lightly_studio.api.dependencies.authorization import Action
from lightly_studio.api.routes.api.status import (
    HTTP_STATUS_CONFLICT,
    HTTP_STATUS_CREATED,
    HTTP_STATUS_NOT_FOUND,
)
from lightly_studio.api.routes.api.validators import Paginated
from lightly_studio.database.db_manager import SessionDep
from lightly_studio.models.collection import (
    CollectionCreate,
    CollectionOverviewView,
    CollectionTable,
    CollectionView,
    CollectionViewWithCount,
)
from lightly_studio.resolvers import (
    collection_embedding_model_resolver,
    collection_resolver,
    dataset_resolver,
)

collection_router = APIRouter()


def get_and_validate_collection_id(
    session: SessionDep,
    collection_id: UUID,
) -> CollectionTable:
    """Get and validate the existence of a collection on a route."""
    collection = collection_resolver.get_by_id(session=session, collection_id=collection_id)
    if not collection:
        raise HTTPException(
            status_code=HTTP_STATUS_NOT_FOUND,
            detail=f"Collection with ID {collection_id} not found.",
        )
    return collection


@collection_router.get("/collections", response_model=list[CollectionView])
def read_collections(
    session: SessionDep,
    paginated: Annotated[Paginated, Query()],
) -> list[CollectionTable]:
    """Retrieve a list of collections from the database."""
    return collection_resolver.get_all(
        session=session, offset=paginated.offset, limit=paginated.limit
    )


@collection_router.get("/collections/{collection_id}/dataset", response_model=CollectionView)
def read_dataset(
    session: SessionDep,
    collection_id: Annotated[UUID, Path(title="Collection Id")],
) -> CollectionTable:
    """Retrieve the root collection for a given collection."""
    return collection_resolver.get_root_collection(session=session, collection_id=collection_id)


@collection_router.get(
    "/collections/{collection_id}/hierarchy", response_model=list[CollectionView]
)
def read_collection_hierarchy(
    session: SessionDep,
    collection_id: Annotated[UUID, Path(title="Root collection Id")],
) -> list[CollectionTable]:
    # TODO(lukas 03/2026): Take dataset_id as a parameter instead of collection_id
    """Retrieve the collection hierarchy from the database, starting with the root node."""
    collection = collection_resolver.get_by_id(session=session, collection_id=collection_id)
    if collection is None:
        raise HTTPException(status_code=HTTP_STATUS_NOT_FOUND, detail="Collection not found")
    return dataset_resolver.get_hierarchy(session=session, dataset_id=collection.dataset_id)


@collection_router.get("/collections/overview", response_model=list[CollectionOverviewView])
def read_collections_overview(session: SessionDep) -> list[CollectionOverviewView]:
    """Retrieve collections with metadata for dashboard display."""
    return collection_resolver.get_collections_overview(session=session)


@collection_router.get("/collections/{collection_id}", response_model=CollectionViewWithCount)
def read_collection(
    session: SessionDep,
    collection: Annotated[
        CollectionTable,
        Path(title="collection Id"),
        Depends(get_and_validate_collection_id),
    ],
) -> CollectionViewWithCount:
    """Retrieve a single collection from the database."""
    return collection_resolver.get_collection_details(session=session, collection=collection)


@collection_router.put(
    "/collections/{collection_id}",
    dependencies=[Depends(authorization.require(action=Action.COLLECTION_UPDATE))],
)
def update_collection(
    session: SessionDep,
    collection: Annotated[
        CollectionTable,
        Path(title="collection Id"),
        Depends(get_and_validate_collection_id),
    ],
    collection_input: CollectionCreate,
) -> CollectionTable:
    """Update an existing collection in the database."""
    return collection_resolver.update(
        session=session,
        collection_id=collection.collection_id,
        collection_input=collection_input,
    )


@collection_router.delete(
    "/collections/{collection_id}",
    dependencies=[Depends(authorization.require(action=Action.COLLECTION_DELETE))],
)
def delete_collection(
    session: SessionDep,
    collection: Annotated[
        CollectionTable,
        Path(title="collection Id"),
        Depends(get_and_validate_collection_id),
    ],
) -> dict[str, str]:
    """Delete a collection from the database."""
    collection_resolver.delete(session=session, collection_id=collection.collection_id)
    return {"status": "deleted"}


@collection_router.get("/collections/{collection_id}/has_embeddings")
def has_embeddings(
    session: SessionDep,
    collection: Annotated[
        CollectionTable,
        Path(title="collection Id"),
        Depends(get_and_validate_collection_id),
    ],
) -> bool:
    """Check if a collection has embeddings."""
    return collection_embedding_model_resolver.has_default_by_collection_id(
        session=session, collection_id=collection.collection_id
    )


class DeepCopyRequest(BaseModel):
    """Request model for deep copy endpoint."""

    copy_name: str


@collection_router.post(
    "/collections/{collection_id}/deep-copy",
    status_code=HTTP_STATUS_CREATED,
    dependencies=[Depends(authorization.require(action=Action.COLLECTION_CREATE))],
)
def deep_copy(
    session: SessionDep,
    collection: Annotated[
        CollectionTable,
        Path(title="Collection Id"),
        Depends(get_and_validate_collection_id),
    ],
    request: DeepCopyRequest,
) -> dict[str, str]:
    """Create a deep copy of a collection with all related data."""
    if collection.parent_collection_id is not None:
        raise ValueError("Only root collections can be deep copied.")
    existing = collection_resolver.get_by_name(
        # parent_collection_id=None searches for root collections
        session=session,
        name=request.copy_name,
        parent_collection_id=None,
    )
    if existing:
        raise HTTPException(
            status_code=HTTP_STATUS_CONFLICT,
            detail=f"A collection with name '{request.copy_name}' already exists.",
        )

    new_collection = dataset_resolver.deep_copy(
        session=session,
        dataset_id=collection.dataset_id,
        copy_name=request.copy_name,
    )

    return {"collection_id": str(new_collection.collection_id)}


@collection_router.delete(
    "/collections/{collection_id}/delete-dataset",
    dependencies=[Depends(authorization.require(action=Action.DATASET_DELETE))],
)
def delete_dataset(
    session: SessionDep,
    collection: Annotated[
        CollectionTable,
        Path(title="Collection Id"),
        Depends(get_and_validate_collection_id),
    ],
) -> dict[str, str]:
    """Delete a dataset and all related data."""
    if collection.parent_collection_id is not None:
        raise ValueError("Only root collections can be deleted.")
    dataset_resolver.delete_dataset(
        session=session,
        dataset_id=collection.dataset_id,
    )

    return {"status": "deleted"}
