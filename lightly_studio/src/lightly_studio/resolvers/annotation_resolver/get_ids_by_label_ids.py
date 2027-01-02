"""Get the IDs of the annotations with given labels."""

from __future__ import annotations

from collections.abc import Collection
from uuid import UUID

from sqlmodel import Session, col, select

from lightly_studio.models.annotation.annotation_base import AnnotationBaseTable
from lightly_studio.utils import batching


def get_ids_by_label_ids(session: Session, annotation_label_ids: Collection[UUID]) -> list[UUID]:
    """Get the IDs of the annotations with the given labels, in no order.

    Args:
        session: Database session.
        annotation_label_ids: IDs of the annotation labels.

    Returns:
        The IDs of the annotations. Empty if `annotation_label_ids` is empty.
    """
    annotation_ids: list[UUID] = []
    for batch in batching.batched(items=set(annotation_label_ids)):
        annotation_ids.extend(
            session.exec(
                select(AnnotationBaseTable.sample_id).where(
                    col(AnnotationBaseTable.annotation_label_id).in_(batch)
                )
            ).all()
        )
    return annotation_ids
