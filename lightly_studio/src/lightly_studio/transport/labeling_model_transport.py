"""Transport protocol for labeling models."""

from __future__ import annotations

from typing import Protocol
from uuid import UUID


class LabelingModelTransport(Protocol):
    """Saves the labeling servers of datasets."""

    def register_remote(self, dataset_id: UUID, url: str, api_key: str | None) -> None:
        """Connect to a labeling server and save it in the dataset under the ID of its model.

        The process that owns the database connects to the server, because it runs the model
        for the GUI.

        Args:
            dataset_id: The dataset that saves the server.
            url: The base URL of the server.
            api_key: The bearer token of the server, or None if the server needs none.

        Raises:
            NotFoundError: Locally, if the dataset does not exist.
            RemoteLabelingModelError: If the server cannot be reached or used, or its model ID
                is too long. Nothing is saved then. Over HTTP, every status 400 or 422 gives
                this error.
            httpx.HTTPStatusError: Over HTTP, for another error status, for example 404 for
                a dataset that does not exist.
            NotImplementedError: Over HTTP, if the LightlyStudio server does not have the route.
        """
