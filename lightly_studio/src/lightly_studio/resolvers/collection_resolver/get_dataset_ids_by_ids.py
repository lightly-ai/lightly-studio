"""Implementation of get dataset IDs by collection IDs resolver function."""

from __future__ import annotations

from collections.abc import Iterable
from uuid import UUID

from sqlmodel import Session, col, select

from lightly_studio.database import db_array
from lightly_studio.models.collection import CollectionTable


def get_dataset_ids_by_ids(session: Session, collection_ids: Iterable[UUID]) -> set[UUID]:
    """Get the IDs of the datasets that contain the given collections.

    Args:
        session: The database session.
        collection_ids: The collection IDs to look up.

    Returns:
        The dataset IDs. Missing collections are ignored.
    """
    ids = set(collection_ids)
    if not ids:
        return set()
    return set(
        session.exec(
            select(CollectionTable.dataset_id)
            .where(db_array.in_array(column=col(CollectionTable.collection_id), values=list(ids)))
            .distinct()
        ).all()
    )
