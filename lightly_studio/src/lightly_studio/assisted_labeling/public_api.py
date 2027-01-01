"""Public API for labeling models."""

from __future__ import annotations

from typing import Any

from lightly_studio_serve.labeling import LabelingModel

from lightly_studio.analytics import tracking
from lightly_studio.assisted_labeling import labeling_model_registry
from lightly_studio.core.dataset import Dataset
from lightly_studio.transport import active_transport


def register_labeling_model(model: LabelingModel) -> None:
    """Register a model that labels images in the GUI.

    <span class="doc-badge doc-badge--beta">Beta</span>

    Call this before you start the GUI in the same process, for example with
    ``ls.start_gui()``. The registration is not saved in the dataset, so a later process
    must register the model again.

    After ``ls.connect()``, the function raises an error, because the server does not use the
    labeling models of this process. Use ``ls.register_remote_labeling_model()`` instead.

    Args:
        model: The model to register. A model with the same ``model_id`` is replaced.

    Raises:
        ValueError: If ``model_id`` is empty or longer than 200 characters.
        RuntimeError: If the Python client is connected to a remote server.
    """
    if active_transport.is_remote():
        raise RuntimeError(
            "Cannot register a labeling model while the Python client is connected to a remote "
            "server. The server does not use the labeling models of this process. Serve the "
            "model with `lightly_studio_serve.serve(labeling_model=...)` and connect it with "
            "`ls.register_remote_labeling_model()`."
        )
    labeling_model_registry.get_registry().register(model=model)


def register_remote_labeling_model(
    dataset: Dataset[Any], url: str, api_key: str | None = None
) -> None:
    """Label the images of a dataset with a model on a remote server.

    <span class="doc-badge doc-badge--beta">Beta</span>

    The dataset stores ``url`` and ``api_key`` in plain text. A later process, such as
    ``lightly-studio gui``, then shows the model in the GUI with no registration. A model
    that ``register_labeling_model`` registered in the process of the GUI with the same
    ``model_id`` is used instead of the server.

    Call the function again to change the URL or the key of a model.

    When ``ls.connect()`` uses the HTTP client, the LightlyStudio server connects to ``url``,
    not this process.

    Args:
        dataset: The dataset whose images the model labels.
        url: The base URL of a server that ``lightly_studio_serve.serve`` runs with a
            ``labeling_model``, or of another server that speaks the same protocol.
        api_key: The bearer token of the server, or None if the server needs none.

    Raises:
        RemoteLabelingModelError: If the server cannot be reached or used, or its model ID
            is longer than 200 characters. Nothing is stored then.
        NotImplementedError: If the LightlyStudio server of ``ls.connect()`` does not have
            this function.
    """
    active_transport.get_transport().labeling_models.register_remote(
        dataset_id=dataset.dataset_id, url=url, api_key=api_key
    )
    tracking.track(
        event=tracking.LABELING_MODEL_REGISTERED, properties={"source": "sdk", "remote": True}
    )
