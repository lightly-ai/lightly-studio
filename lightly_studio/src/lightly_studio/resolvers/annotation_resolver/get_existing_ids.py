"""Get the IDs of the annotations that exist."""

from __future__ import annotations

from collections.abc import Collection
from uuid import UUID

from sqlmodel import Session, col, select

from lightly_studio.models.annotation.annotation_base import AnnotationBaseTable
from lightly_studio.utils import batching


def get_existing_ids(session: Session, annotation_ids: Collection[UUID]) -> set[UUID]:
    """Get the IDs of the annotations that exist.

    Args:
        session: Database session.
        annotation_ids: The IDs to check.

    Returns:
        The IDs in `annotation_ids` that belong to an annotation.
    """
    existing_ids: set[UUID] = set()
    for batch in batching.batched(items=set(annotation_ids)):
        existing_ids.update(
            session.exec(
                select(AnnotationBaseTable.sample_id).where(
                    col(AnnotationBaseTable.sample_id).in_(batch)
                )
            ).all()
        )
    return existing_ids
