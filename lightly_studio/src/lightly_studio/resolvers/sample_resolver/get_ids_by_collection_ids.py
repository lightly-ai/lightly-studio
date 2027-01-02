"""Get the IDs of the samples of collections."""

from __future__ import annotations

from collections.abc import Collection
from uuid import UUID

from sqlmodel import Session, col, select

from lightly_studio.models.sample import SampleTable
from lightly_studio.utils import batching


def get_ids_by_collection_ids(session: Session, collection_ids: Collection[UUID]) -> list[UUID]:
    """Get the IDs of all samples of the collections, in no order.

    Args:
        session: Database session.
        collection_ids: The IDs of the collections.

    Returns:
        The IDs of the samples. Empty if `collection_ids` is empty.
    """
    sample_ids: list[UUID] = []
    for batch in batching.batched(items=set(collection_ids)):
        sample_ids.extend(
            session.exec(
                select(SampleTable.sample_id).where(col(SampleTable.collection_id).in_(batch))
            ).all()
        )
    return sample_ids
