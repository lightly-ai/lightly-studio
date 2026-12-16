"""Function to get or create a unique child collection with a given sample type."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlmodel import Session

from lightly_studio.models.collection import CollectionCreate, CollectionTable, SampleType
from lightly_studio.resolvers import collection_resolver


def get_or_create_child_collection(
    session: Session, collection_id: UUID, sample_type: SampleType, name: str | None = None
) -> UUID:
    """Checks if a unique child with the given sample type exists for the given collection.

    If it exists, returns its ID. If not, creates it and then returns its ID.
    If a concurrent request creates the child first, returns the ID of that child.
    If multiple such collections exist, raises an error.

    The returned child is a direct child of the given collection.

    Args:
        session: The database session.
        collection_id: The uuid of the collection to attach to.
        sample_type: The sample type of the child collection to get or create.
        name: Optional name of the child collection. If None, a default name is set.

    Returns:
        The uuid of the child collection.

    Raises:
        ValueError: If multiple child collections with the given sample type exist, or if the
            child with the name has a different sample type.
    """
    collection = collection_resolver.get_by_id(session=session, collection_id=collection_id)
    if collection is None:
        raise ValueError(f"Collection with id {collection_id} not found.")

    child_collection_name = name or sample_type.value.lower()
    existing_child = collection_resolver.get_table_by_name(
        session=session,
        name=child_collection_name,
        parent_collection_id=collection_id,
    )
    if existing_child is not None:
        _raise_if_other_sample_type(child=existing_child, sample_type=sample_type)
        return existing_child.collection_id

    try:
        child_collection = collection_resolver.create(
            session=session,
            collection=CollectionCreate(
                name=child_collection_name,
                sample_type=sample_type,
                parent_collection_id=collection_id,
            ),
        )
    except (IntegrityError, ValueError):
        # A concurrent request can create the child after the lookup above.
        concurrent_child = collection_resolver.get_table_by_name(
            session=session,
            name=child_collection_name,
            parent_collection_id=collection_id,
        )
        if concurrent_child is None:
            raise
        _raise_if_other_sample_type(child=concurrent_child, sample_type=sample_type)
        return concurrent_child.collection_id
    return child_collection.collection_id


def _raise_if_other_sample_type(child: CollectionTable, sample_type: SampleType) -> None:
    if child.sample_type == sample_type:
        return
    subject = "Annotation source" if sample_type == SampleType.ANNOTATION else "Collection"
    raise ValueError(
        f"{subject} '{child.name}' cannot be used, because the name belongs to"
        f" {child.sample_type.value} samples."
    )
