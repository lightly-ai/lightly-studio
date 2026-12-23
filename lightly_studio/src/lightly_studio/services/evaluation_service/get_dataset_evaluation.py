"""The evaluation of the dataset of a collection, to read its evaluation runs."""

from __future__ import annotations

from uuid import UUID

from sqlmodel import Session

from lightly_studio.evaluation.image_dataset_evaluate import ImageDatasetEvaluate


def get_dataset_evaluation(session: Session, collection_id: UUID) -> ImageDatasetEvaluate:
    """Get the evaluation of the dataset of a collection, without samples to evaluate.

    Use it to read the evaluation runs of the dataset.
    """
    return ImageDatasetEvaluate(session=session, collection_id=collection_id, sample_ids=())
