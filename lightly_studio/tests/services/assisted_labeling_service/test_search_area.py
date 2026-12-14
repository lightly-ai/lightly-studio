from __future__ import annotations

import numpy as np

from lightly_studio.assisted_labeling.provider import BoxPrompt, Prediction
from lightly_studio.services.assisted_labeling_service import search_area

# The right half of a 4x2 image
_AREA = BoxPrompt(x_min=2, y_min=0, x_max=4, y_max=2)


def test_filter_predictions() -> None:
    inside = _prediction(columns=[3])
    outside = _prediction(columns=[0])

    assert search_area.filter_predictions(predictions=[outside, inside], area=_AREA) == [inside]


def test_filter_predictions__keeps_a_mostly_inside_mask_unclipped() -> None:
    # 2 of 3 columns are inside the area
    mostly_inside = _prediction(columns=[1, 2, 3])

    (kept,) = search_area.filter_predictions(predictions=[mostly_inside], area=_AREA)

    assert kept is mostly_inside
    assert kept.mask[:, 1].all()


def test_filter_predictions__drops_a_mostly_outside_mask() -> None:
    # 1 of 3 columns is inside the area
    mostly_outside = _prediction(columns=[0, 1, 2])

    assert search_area.filter_predictions(predictions=[mostly_outside], area=_AREA) == []


def test_filter_predictions__keeps_a_half_inside_mask() -> None:
    half_inside = _prediction(columns=[1, 2])

    assert search_area.filter_predictions(predictions=[half_inside], area=_AREA) == [half_inside]


def test_filter_predictions__drops_an_empty_mask() -> None:
    empty = _prediction(columns=[])

    assert search_area.filter_predictions(predictions=[empty], area=_AREA) == []


def _prediction(columns: list[int]) -> Prediction:
    # Full-height columns of a 4x2 image.
    mask = np.zeros((2, 4), dtype=np.bool_)
    mask[:, columns] = True
    return Prediction(mask=mask, score=0.9)
