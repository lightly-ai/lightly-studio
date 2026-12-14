"""Keep the assisted labeling results that lie in a search area."""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np
from numpy.typing import NDArray

from lightly_studio.assisted_labeling.provider import BoxPrompt, Prediction

# A result belongs to the search area when at least this fraction of its mask is inside it
MIN_INSIDE_FRACTION = 0.5


def filter_predictions(predictions: Sequence[Prediction], area: BoxPrompt) -> list[Prediction]:
    """Returns the predictions whose masks lie mostly inside the area.

    The masks stay unchanged, also the parts outside the area.

    Args:
        predictions: Predictions with full-image masks.
        area: The search area in pixel coordinates.
    """
    return [prediction for prediction in predictions if _is_inside(mask=prediction.mask, area=area)]


def _is_inside(mask: NDArray[np.bool_], area: BoxPrompt) -> bool:
    mask_pixels = int(np.count_nonzero(mask))
    if mask_pixels == 0:
        return False
    inside_pixels = int(np.count_nonzero(mask[area.y_min : area.y_max, area.x_min : area.x_max]))
    return inside_pixels >= MIN_INSIDE_FRACTION * mask_pixels
