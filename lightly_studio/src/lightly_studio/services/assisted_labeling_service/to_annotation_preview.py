"""Conversion of provider predictions to annotation previews."""

from __future__ import annotations

import math
from collections.abc import Sequence

import numpy as np
from lightly_studio_serve.labeling import PredictedAnnotation
from numpy.typing import NDArray

from lightly_studio.assisted_labeling.provider import Prediction, ProviderError
from lightly_studio.core.annotation import annotation_create
from lightly_studio.models.assisted_labeling import (
    AnnotationPreview,
    AnnotationPreviewBox,
    ModelAnnotationPreview,
)


def to_sorted_annotation_previews(
    predictions: Sequence[Prediction], width: int, height: int
) -> list[AnnotationPreview]:
    """Returns the previews of the non-empty masks sorted by descending score.

    Predictions without a score come last.

    Args:
        predictions: Provider predictions with full-image masks.
        width: Image width in pixels.
        height: Image height in pixels.

    Raises:
        ProviderError: If a mask shape is not (height, width).
    """
    previews = [
        _to_annotation_preview(prediction=prediction, width=width, height=height)
        for prediction in predictions
    ]
    return sorted(
        (preview for preview in previews if preview is not None),
        key=lambda preview: (preview.score is None, -(preview.score or 0.0)),
    )


def encode_mask(mask: NDArray[np.bool_]) -> tuple[list[int], AnnotationPreviewBox] | None:
    """Returns the encoding and the box of a full-image mask, or None if the mask is empty.

    Args:
        mask: Mask of shape (H, W) and dtype `np.bool_`. H is the image height and W is
            the image width, in pixels.

    Returns:
        The row-wise run-length encoding of the mask, in the format of the annotation
        create endpoint, and the bounding box of the mask in pixels.
    """
    if not np.any(mask):
        return None
    segmentation_mask, (x, y, width, height) = annotation_create.segmentation_mask_and_bounding_box(
        binary_mask=mask.astype(np.int_)
    )
    return segmentation_mask, AnnotationPreviewBox(x=x, y=y, width=width, height=height)


def to_model_preview(
    prediction: PredictedAnnotation, width: int, height: int
) -> ModelAnnotationPreview | None:
    """Returns the preview of a valid prediction.

    Returns None if the mask is empty, or if the prediction has no mask and its box is
    fully outside the image. A mask defines the box, because the box of the model can
    differ from the mask.
    """
    if prediction.mask is None:
        if _is_outside_image(box=prediction.box, width=width, height=height):
            return None
        return ModelAnnotationPreview(
            class_name=prediction.class_name,
            bbox=_to_preview_box(box=prediction.box, width=width, height=height),
            segmentation_mask=None,
            score=prediction.score,
        )
    encoded_mask = encode_mask(mask=prediction.mask)
    if encoded_mask is None:
        return None
    segmentation_mask, bbox = encoded_mask
    return ModelAnnotationPreview(
        class_name=prediction.class_name,
        bbox=bbox,
        segmentation_mask=segmentation_mask,
        score=prediction.score,
    )


def _to_annotation_preview(
    prediction: Prediction, width: int, height: int
) -> AnnotationPreview | None:
    """Returns the preview of a full-image mask, or None if the mask is empty."""
    mask = prediction.mask
    if mask.shape != (height, width):
        raise ProviderError(
            f"The provider returned a mask of shape {mask.shape}, expected ({height}, {width})."
        )
    encoded_mask = encode_mask(mask=mask)
    if encoded_mask is None:
        return None
    segmentation_mask, bbox = encoded_mask
    return AnnotationPreview(bbox=bbox, segmentation_mask=segmentation_mask, score=prediction.score)


def _to_preview_box(
    box: tuple[float, float, float, float], width: int, height: int
) -> AnnotationPreviewBox:
    """Returns the integer box that contains the float box, clamped to the image.

    The box has at least one pixel in each direction.
    """
    x_min, y_min, x_max, y_max = box
    left = min(max(math.floor(x_min), 0), width - 1)
    top = min(max(math.floor(y_min), 0), height - 1)
    right = min(max(math.ceil(x_max), left + 1), width)
    bottom = min(max(math.ceil(y_max), top + 1), height)
    return AnnotationPreviewBox(x=left, y=top, width=right - left, height=bottom - top)


def _is_outside_image(box: tuple[float, float, float, float], width: int, height: int) -> bool:
    """Returns True if no part of the box is inside the image.

    A box that only touches an edge of the image is outside.

    Args:
        box: A finite box `(x_min, y_min, x_max, y_max)` in pixels with a positive size.
        width: Image width in pixels.
        height: Image height in pixels.
    """
    x_min, y_min, x_max, y_max = box
    return x_max <= 0 or y_max <= 0 or x_min >= width or y_min >= height
