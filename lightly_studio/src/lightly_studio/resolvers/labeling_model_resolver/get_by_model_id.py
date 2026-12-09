"""Retrieve the labeling model of a dataset with the model ID."""

from __future__ import annotations

from uuid import UUID

from sqlmodel import Session, select

from lightly_studio.models.labeling_model import LabelingModelTable


def get_by_model_id(session: Session, dataset_id: UUID, model_id: str) -> LabelingModelTable | None:
    """Retrieve the labeling model of a dataset with the model ID."""
    query = select(LabelingModelTable).where(
        LabelingModelTable.dataset_id == dataset_id, LabelingModelTable.model_id == model_id
    )
    return session.exec(query).one_or_none()
