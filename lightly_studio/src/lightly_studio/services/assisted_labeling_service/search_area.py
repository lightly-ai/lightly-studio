"""Crop an assisted labeling search and place its masks in full-image coordinates."""

from __future__ import annotations

import io
import uuid

import numpy as np
from PIL import Image, ImageOps

from lightly_studio.assisted_labeling.provider import (
    BoxPrompt,
    Prediction,
    ProviderError,
    ProviderImage,
    ProviderNotCalledError,
)


def crop(image: ProviderImage, area: BoxPrompt) -> ProviderImage:
    """Returns the selected pixels as a lazily encoded PNG."""
    bounds = (area.x_min, area.y_min, area.x_max, area.y_max)

    def read_crop() -> bytes:
        try:
            with Image.open(io.BytesIO(image.read_bytes())) as source:
                oriented = ImageOps.exif_transpose(source)
                if oriented.size != (image.width, image.height):
                    raise ProviderNotCalledError(
                        "Image dimensions do not match the labeling canvas."
                    )
                with io.BytesIO() as buffer:
                    oriented.crop(bounds).convert("RGB").save(buffer, format="PNG")
                    return buffer.getvalue()
        except OSError as exc:
            raise ProviderNotCalledError("Could not read the selected search area.") from exc

    return ProviderImage(
        sample_id=image.sample_id,
        cache_id=uuid.uuid5(image.sample_id, str(bounds)),
        width=area.x_max - area.x_min,
        height=area.y_max - area.y_min,
        file_name="search-area.png",
        read_bytes=read_crop,
    )


def restore(prediction: Prediction, area: BoxPrompt, image: ProviderImage) -> Prediction:
    """Places a cropped (H, W) mask at its original offset in the full image."""
    if prediction.mask.shape != (area.y_max - area.y_min, area.x_max - area.x_min):
        raise ProviderError("The provider returned a mask with an unexpected search area size.")
    mask = np.zeros((image.height, image.width), dtype=np.bool_)
    mask[area.y_min : area.y_max, area.x_min : area.x_max] = prediction.mask
    return Prediction(mask=mask, score=prediction.score)
