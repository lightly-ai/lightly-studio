"""Registration of a labeling model on a remote server."""

from __future__ import annotations

from uuid import UUID

from sqlmodel import Session

from lightly_studio.assisted_labeling import remote_runner_cache
from lightly_studio.assisted_labeling.remote_labeling_model_runner import RemoteLabelingModelError
from lightly_studio.errors import NotFoundError
from lightly_studio.models.assisted_labeling import MAX_MODEL_ID_LENGTH
from lightly_studio.models.dataset import DatasetTable
from lightly_studio.models.labeling_model import LabelingModelCreate, LabelingModelTable
from lightly_studio.resolvers import labeling_model_resolver


def register_remote_labeling_model(
    session: Session, dataset_id: UUID, url: str, api_key: str | None
) -> LabelingModelTable:
    """Connect to a labeling server and save it in the dataset under the ID of its model.

    The process that calls this function connects to the server. It must be the process
    that later runs the model for the GUI.

    Args:
        session: The database session.
        dataset_id: The dataset that saves the server.
        url: The base URL of the server.
        api_key: The bearer token of the server, or None if the server needs none.

    Returns:
        The saved labeling model.

    Raises:
        NotFoundError: If the dataset does not exist.
        RemoteLabelingModelError: If the server cannot be reached or used, or its model ID
            is longer than `MAX_MODEL_ID_LENGTH`. Nothing is saved then.
    """
    if session.get(DatasetTable, dataset_id) is None:
        raise NotFoundError(f"Dataset with ID {dataset_id} not found.")
    runner = remote_runner_cache.connect(url=url, api_key=api_key)
    model_id = runner.model_id
    runner.close()
    # The GUI sends the ID back in a preview request, which allows only this length
    if len(model_id) > MAX_MODEL_ID_LENGTH:
        raise RemoteLabelingModelError(
            f"The labeling server serves a model ID with {len(model_id)} characters. "
            f"The maximum is {MAX_MODEL_ID_LENGTH}."
        )
    return labeling_model_resolver.set_remote(
        session=session,
        labeling_model=LabelingModelCreate(
            dataset_id=dataset_id, model_id=model_id, url=url, api_key=api_key
        ),
    )
