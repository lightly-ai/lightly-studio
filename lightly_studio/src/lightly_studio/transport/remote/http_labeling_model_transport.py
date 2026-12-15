"""Labeling model transport that calls the v1 REST API."""

from __future__ import annotations

from uuid import UUID

import httpx

from lightly_studio.assisted_labeling.remote_labeling_model_runner import RemoteLabelingModelError
from lightly_studio.models.labeling_model import LabelingModelRegisterRemoteRequest
from lightly_studio.transport.remote import http_requests


class HttpLabelingModelTransport:
    """Implements `LabelingModelTransport` over HTTP."""

    def __init__(self, client: httpx.Client) -> None:
        """Create the transport with an HTTP client for the Studio backend."""
        self._client = client

    def register_remote(self, dataset_id: UUID, url: str, api_key: str | None) -> None:
        """Connect to a labeling server and save it in the dataset under the ID of its model.

        The Studio backend connects to the server, not this process.

        Raises:
            RemoteLabelingModelError: If the backend rejects the request with status 400 or
                422, for example for a server that it cannot reach or use, or a model ID that
                is too long. Nothing is saved then.
            httpx.HTTPStatusError: For another error status, for example 404 for a dataset
                that does not exist.
            NotImplementedError: If the backend does not have the route.
        """
        request = LabelingModelRegisterRemoteRequest(url=url, api_key=api_key)
        try:
            http_requests.post(
                client=self._client,
                path=f"/datasets/{dataset_id}/labeling_models:registerRemote",
                body=request.model_dump(mode="json"),
            )
        except ValueError as error:
            # The backend gives status 400 or 422 for each rejected request.
            raise RemoteLabelingModelError(str(error)) from error
