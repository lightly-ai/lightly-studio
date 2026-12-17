"""Finds the labeling models that the GUI can run.

A model that is registered in this process wins over a server that the dataset saves
under the same model ID. This is the same order as for embedders.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from dataclasses import dataclass
from enum import Enum

from lightly_studio_serve.labeling import LabelingModel

from lightly_studio.assisted_labeling import labeling_model_registry, remote_runner_cache
from lightly_studio.assisted_labeling.labeling_model_runner import (
    LabelingModelRunner,
    LocalLabelingModelRunner,
)
from lightly_studio.assisted_labeling.provider import ProviderUnavailableError
from lightly_studio.assisted_labeling.remote_labeling_model_runner import RemoteLabelingModelError
from lightly_studio.assisted_labeling.remote_runner_cache import RemoteLabelingModelConfig
from lightly_studio.errors import NotFoundError

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class RunnerSnapshot:
    """The labeling models that can run now, and if more models are still loading.

    Both fields come from one read of `ready` for each registered model. A model that
    becomes ready during the request is then either in `runners` or counted in
    `has_loading_models`.

    Attributes:
        runners: A runner for each model that can run now. The registered models come
            first, in registration order. The saved servers follow.
        has_loading_models: True if a registered model is not ready yet, or a saved
            server cannot be connected now. The cache tries that server again later.
    """

    runners: list[LabelingModelRunner]
    has_loading_models: bool


class _NotRunnable(Enum):
    LOADING = "loading"
    FAILED = "failed"


def get_runner_snapshot(
    saved_models: Sequence[RemoteLabelingModelConfig] = (),
) -> RunnerSnapshot:
    """Return the runners of the models that can run now, and if a model is still loading.

    A registered model with a property that raises an error is left out and logged, so that
    the other models stay available. Such a model is not loading. A saved server that cannot
    be connected is left out, with a warning in the log, and counts as loading.

    Args:
        saved_models: The labeling servers that the dataset saves.
    """
    registry = labeling_model_registry.get_registry()
    results = [_create_runner_if_ready(model=model) for model in registry.list_models()]
    runners = [result for result in results if not isinstance(result, _NotRunnable)]
    has_unavailable_saved_models = False
    for config in saved_models:
        # A registered model that cannot run still wins in `get_runner`.
        if registry.get(model_id=config.model_id) is not None:
            continue
        try:
            runners.append(remote_runner_cache.get_cache().get(config=config))
        except RemoteLabelingModelError as error:
            logger.warning(
                "Labeling model %r on %s is not available: %s", config.model_id, config.url, error
            )
            has_unavailable_saved_models = True
    return RunnerSnapshot(
        runners=runners,
        has_loading_models=_NotRunnable.LOADING in results or has_unavailable_saved_models,
    )


def get_runner(
    model_id: str, saved_models: Sequence[RemoteLabelingModelConfig] = ()
) -> LabelingModelRunner:
    """Return the runner of the labeling model with the ID.

    Args:
        model_id: The ID of the labeling model.
        saved_models: The labeling servers that the dataset saves.

    Raises:
        NotFoundError: If no labeling model has the ID.
        ProviderUnavailableError: If the server of the model cannot be connected. API
            callers see the message, so the URL and the reason go to the log.
    """
    model = labeling_model_registry.get_registry().get(model_id=model_id)
    if model is not None:
        return LocalLabelingModelRunner(model=model)
    for config in saved_models:
        if config.model_id != model_id:
            continue
        try:
            return remote_runner_cache.get_cache().get(config=config)
        except RemoteLabelingModelError as error:
            logger.warning(
                "Labeling model %r on %s is not available: %s", model_id, config.url, error
            )
            raise ProviderUnavailableError(
                f"The server of the labeling model {model_id!r} is not available. "
                "The log of LightlyStudio gives the reason."
            ) from error
    raise NotFoundError(f"No labeling model with ID {model_id!r} is registered.")


def _create_runner_if_ready(model: LabelingModel) -> LabelingModelRunner | _NotRunnable:
    """Return a runner for the model, or the reason that the model cannot run now.

    The properties of a model are user code and can raise any error.
    """
    try:
        if not model.ready:
            return _NotRunnable.LOADING
        return LocalLabelingModelRunner(model=model)
    except Exception:
        # The class name, because `model_id` is user code and can raise too
        logger.exception("Leaving out the labeling model of type %s.", type(model).__name__)
        return _NotRunnable.FAILED
