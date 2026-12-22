"""Get the parent sample IDs of annotations."""

from __future__ import annotations

from collections.abc import Collection
from uuid import UUID

from sqlmodel import Session, col, select

from lightly_studio.models.annotation.annotation_base import AnnotationBaseTable
from lightly_studio.utils import batching


def get_parent_sample_ids(session: Session, annotation_ids: Collection[UUID]) -> set[UUID]:
    """Get the parent sample IDs of annotations.

    Args:
        session: The database session.
        annotation_ids: The IDs of the annotations. IDs that do not exist are ignored.

    Returns:
        The IDs of the samples that the annotations belong to.
    """
    parent_sample_ids: set[UUID] = set()
    for batch in batching.batched(items=set(annotation_ids)):
        parent_sample_ids.update(
            session.exec(
                select(AnnotationBaseTable.parent_sample_id)
                .where(col(AnnotationBaseTable.sample_id).in_(batch))
                .distinct()
            ).all()
        )
    return parent_sample_ids
