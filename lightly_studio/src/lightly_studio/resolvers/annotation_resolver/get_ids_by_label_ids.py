"""Get the IDs of the annotations with given labels."""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

from sqlmodel import Session, col, select

from lightly_studio.database import db_array
from lightly_studio.models.annotation.annotation_base import AnnotationBaseTable


def get_ids_by_label_ids(session: Session, annotation_label_ids: Sequence[UUID]) -> list[UUID]:
    """Get the IDs of the annotations with the given labels, in no order.

    Args:
        session: Database session.
        annotation_label_ids: IDs of the annotation labels.

    Returns:
        The IDs of the annotations. Empty if `annotation_label_ids` is empty.
    """
    if not annotation_label_ids:
        return []
    query = select(AnnotationBaseTable.sample_id).where(
        db_array.in_array(
            column=col(AnnotationBaseTable.annotation_label_id), values=annotation_label_ids
        )
    )
    return list(session.exec(query).all())
