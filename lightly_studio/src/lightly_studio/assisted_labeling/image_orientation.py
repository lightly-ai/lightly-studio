"""EXIF orientation of an image file, for a model that decodes the image upright.

LightlyStudio stores the size of the image file as it is, without its EXIF orientation. A
model that applies the orientation sees a turned or flipped image. These functions map
prompts into the upright image and masks back.
"""

from __future__ import annotations

import io
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray
from PIL import ExifTags, Image


@dataclass(frozen=True)
class Orientation:
    """How the upright image comes from the stored image: transpose first, then flip.

    Attributes:
        transpose: True if the upright image swaps rows and columns.
        flip_x: True if the upright image then flips left and right.
        flip_y: True if the upright image then flips top and bottom.
    """

    transpose: bool
    flip_x: bool
    flip_y: bool


UPRIGHT = Orientation(transpose=False, flip_x=False, flip_y=False)

# The values of the EXIF orientation tag.
_ORIENTATIONS = {
    1: UPRIGHT,
    2: Orientation(transpose=False, flip_x=True, flip_y=False),
    3: Orientation(transpose=False, flip_x=True, flip_y=True),
    4: Orientation(transpose=False, flip_x=False, flip_y=True),
    5: Orientation(transpose=True, flip_x=False, flip_y=False),
    6: Orientation(transpose=True, flip_x=True, flip_y=False),
    7: Orientation(transpose=True, flip_x=True, flip_y=True),
    8: Orientation(transpose=True, flip_x=False, flip_y=True),
}


def read_orientation(data: bytes) -> Orientation:
    """Returns the EXIF orientation of the encoded image. Reads the header only."""
    with Image.open(io.BytesIO(data)) as image:
        tag = image.getexif().get(ExifTags.Base.Orientation, 1)
    # A tag outside 1 to 8 is invalid, and decoders ignore it.
    return _ORIENTATIONS.get(tag, UPRIGHT)


def orient_point(x: float, y: float, orientation: Orientation) -> list[float]:
    """Returns the normalized point of the stored image as a point of the upright image."""
    if orientation.transpose:
        x, y = y, x
    if orientation.flip_x:
        x = 1 - x
    if orientation.flip_y:
        y = 1 - y
    return [x, y]


def orient_box(
    x_min: float, y_min: float, x_max: float, y_max: float, orientation: Orientation
) -> list[float]:
    """Returns the normalized box of the stored image as (x_min, y_min, x_max, y_max) upright."""
    x_a, y_a = orient_point(x=x_min, y=y_min, orientation=orientation)
    x_b, y_b = orient_point(x=x_max, y=y_max, orientation=orientation)
    return [min(x_a, x_b), min(y_a, y_b), max(x_a, x_b), max(y_a, y_b)]


def orient_size(width: int, height: int, orientation: Orientation) -> tuple[int, int]:
    """Returns the (height, width) of the upright image."""
    if orientation.transpose:
        return width, height
    return height, width


def orient_image(image: Image.Image, orientation: Orientation) -> Image.Image:
    """Returns the stored image as the upright image."""
    if orientation.transpose:
        image = image.transpose(method=Image.Transpose.TRANSPOSE)
    if orientation.flip_x:
        image = image.transpose(method=Image.Transpose.FLIP_LEFT_RIGHT)
    if orientation.flip_y:
        image = image.transpose(method=Image.Transpose.FLIP_TOP_BOTTOM)
    return image


def restore_mask(mask: NDArray[np.bool_], orientation: Orientation) -> NDArray[np.bool_]:
    """Returns the mask of the upright image as a mask of the stored image."""
    if orientation.flip_y:
        mask = mask[::-1, :]
    if orientation.flip_x:
        mask = mask[:, ::-1]
    if orientation.transpose:
        mask = mask.T
    return np.ascontiguousarray(mask)
