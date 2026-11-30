"""Save the server of a labeling model in its dataset."""

from __future__ import annotations

from sqlmodel import Session

from lightly_studio.models.labeling_model import LabelingModelCreate, LabelingModelTable
from lightly_studio.resolvers.labeling_model_resolver.get_by_model_id import get_by_model_id


def set_remote(session: Session, labeling_model: LabelingModelCreate) -> LabelingModelTable:
    """Save the server of a labeling model in its dataset.

    A model with the same ID in the dataset gets the new URL and API key.

    Args:
        session: The database session.
        labeling_model: The dataset, the model ID, the URL and the API key to save.

    Returns:
        The saved labeling model.
    """
    db_labeling_model = get_by_model_id(
        session=session, dataset_id=labeling_model.dataset_id, model_id=labeling_model.model_id
    )
    if db_labeling_model is None:
        db_labeling_model = LabelingModelTable.model_validate(labeling_model)
    else:
        db_labeling_model.url = labeling_model.url
        db_labeling_model.api_key = labeling_model.api_key
    session.add(db_labeling_model)
    session.commit()
    session.refresh(db_labeling_model)
    return db_labeling_model
