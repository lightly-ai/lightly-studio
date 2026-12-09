"""Get annotation labels by name and create the labels that do not exist."""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

from sqlmodel import Session

from lightly_studio.models.annotation_label import AnnotationLabelCreate, AnnotationLabelTable

from .create import create
from .get_by_label_name import get_by_label_name


def get_or_create_by_names(
    session: Session, dataset_id: UUID, label_names: Sequence[str]
) -> list[AnnotationLabelTable]:
    """Get annotation labels by name. Create the labels that do not exist.

    Args:
        session: The database session.
        dataset_id: The ID of the dataset of the labels.
        label_names: The names of the labels. A name can occur more than one time.

    Returns:
        One label for each distinct name, in the order of `label_names`.
    """
    return [
        _get_or_create(session=session, dataset_id=dataset_id, label_name=name)
        for name in dict.fromkeys(label_names)
    ]


def _get_or_create(session: Session, dataset_id: UUID, label_name: str) -> AnnotationLabelTable:
    label = get_by_label_name(session=session, dataset_id=dataset_id, label_name=label_name)
    if label is not None:
        return label
    return create(
        session=session,
        label=AnnotationLabelCreate(dataset_id=dataset_id, annotation_label_name=label_name),
    )
