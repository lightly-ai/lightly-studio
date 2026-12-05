"""Smaller uploads for a model server that resizes every image to a fixed size.

The SAM 3 server resizes every image to 1008 x 1008 pixels. An image with a longer short side
only costs upload time, so the provider sends it with a 1008 pixel short side and scales the
masks back up.
"""

from __future__ import annotations

import io
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray
from PIL import Image

from lightly_studio.assisted_labeling import image_orientation
from lightly_studio.assisted_labeling.image_orientation import Orientation

MAX_SHORT_SIDE = 1008
JPEG_QUALITY = 90
# The threshold that turns a smoothed 0 to 255 mask back into a binary mask.
_MASK_THRESHOLD = 128


@dataclass(frozen=True)
class UploadImage:
    """The encoded image to send, with the size that the server decodes it to.

    Attributes:
        encoded: The encoded image file content.
        height: Height of the upright image in pixels.
        width: Width of the upright image in pixels.
    """

    encoded: bytes
    height: int
    width: int


def downscale_for_upload(
    encoded: bytes, width: int, height: int, orientation: Orientation
) -> UploadImage:
    """Returns the image with a short side of at most `MAX_SHORT_SIDE` pixels.

    A smaller image stays as it is. A larger one becomes an upright JPEG without EXIF data,
    so the server decodes it as it is sent. The same input gives the same bytes, so the
    response cache of the server still answers repeated requests on one image.

    Args:
        encoded: The encoded image file content.
        width: Width of the stored image in pixels.
        height: Height of the stored image in pixels.
        orientation: The EXIF orientation of the image.
    """
    upright_height, upright_width = image_orientation.orient_size(
        width=width, height=height, orientation=orientation
    )
    short_side = min(width, height)
    if short_side <= MAX_SHORT_SIDE:
        return UploadImage(encoded=encoded, height=upright_height, width=upright_width)
    scale = MAX_SHORT_SIDE / short_side
    stored_size = (round(width * scale), round(height * scale))
    with Image.open(io.BytesIO(encoded)) as image:
        # Decodes a JPEG at a fraction of its size, which is much faster than a full decode.
        image.draft(mode="RGB", size=stored_size)
        resized = image.convert(mode="RGB").resize(size=stored_size)
    upright = image_orientation.orient_image(image=resized, orientation=orientation)
    buffer = io.BytesIO()
    upright.save(buffer, format="JPEG", quality=JPEG_QUALITY)
    return UploadImage(encoded=buffer.getvalue(), height=upright.height, width=upright.width)


def upscale_mask(mask: NDArray[np.bool_], height: int, width: int) -> NDArray[np.bool_]:
    """Returns the mask scaled to (height, width), with smooth edges."""
    if mask.shape == (height, width):
        return mask
    scaled = Image.fromarray(mask.astype(np.uint8) * 255).resize(
        size=(width, height), resample=Image.Resampling.BILINEAR
    )
    return np.asarray(scaled) >= _MASK_THRESHOLD
