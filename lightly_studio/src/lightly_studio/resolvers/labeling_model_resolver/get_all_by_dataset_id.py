"""Retrieve all labeling models of a dataset."""

from __future__ import annotations

from uuid import UUID

from sqlmodel import Session, col, select

from lightly_studio.models.labeling_model import LabelingModelTable


def get_all_by_dataset_id(session: Session, dataset_id: UUID) -> list[LabelingModelTable]:
    """Retrieve all labeling models of a dataset, ordered by model ID."""
    query = (
        select(LabelingModelTable)
        .where(LabelingModelTable.dataset_id == dataset_id)
        .order_by(col(LabelingModelTable.model_id))
    )
    return list(session.exec(query).all())
