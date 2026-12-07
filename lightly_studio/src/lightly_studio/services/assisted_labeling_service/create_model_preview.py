"""Previews of the annotations that a labeling model predicts."""

from __future__ import annotations

from lightly_studio.assisted_labeling import predicted_annotation_checks
from lightly_studio.assisted_labeling.labeling_model_runner import LabelingModelRunner
from lightly_studio.assisted_labeling.provider import ProviderImage
from lightly_studio.models.assisted_labeling import (
    MAX_MODEL_PREVIEWS,
    ModelAnnotationPreview,
    ModelAnnotationResponse,
)
from lightly_studio.services.assisted_labeling_service import to_annotation_preview


def create_model_preview(
    runner: LabelingModelRunner,
    image: ProviderImage,
    threshold: float,
) -> ModelAnnotationResponse:
    """Returns the previews of the predicted annotations sorted by score. Saves nothing.

    Drops the predictions with a score below `threshold`, with an empty mask, or with a
    box that is fully outside the image.
    Returns at most `MAX_MODEL_PREVIEWS` previews.

    Args:
        runner: The runner of the labeling model.
        image: The image to label.
        threshold: Minimum confidence score of a preview, from 0 to 1.

    Raises:
        NotFoundError: If the image file cannot be read.
        ProviderError: If the model fails, or if one prediction is not valid. A
            prediction below `threshold` that is not valid fails the request too.
    """
    predictions = runner.predict(image=image, threshold=threshold)
    predicted_annotation_checks.check_predictions(
        predictions=predictions,
        task=runner.task,
        class_names=runner.class_names,
        width=image.width,
        height=image.height,
    )
    # A model can ignore the threshold
    candidates = [prediction for prediction in predictions if prediction.score >= threshold]
    candidates.sort(key=lambda prediction: -prediction.score)
    previews: list[ModelAnnotationPreview] = []
    for prediction in candidates:
        # The conversion of a mask is slow, so the loop converts only the returned previews
        if len(previews) == MAX_MODEL_PREVIEWS:
            break
        preview = to_annotation_preview.to_model_preview(
            prediction=prediction, width=image.width, height=image.height
        )
        if preview is not None:
            previews.append(preview)
    return ModelAnnotationResponse(predictions=previews)
