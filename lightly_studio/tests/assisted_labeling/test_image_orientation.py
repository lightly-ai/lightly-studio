from __future__ import annotations

import io

import numpy as np
import pytest
from PIL import ExifTags, Image, ImageOps

from lightly_studio.assisted_labeling import image_orientation
from lightly_studio.assisted_labeling.image_orientation import Orientation

# A stored image of 3 x 2 pixels with one marked pixel, not on a symmetry axis.
WIDTH = 3
HEIGHT = 2
MARKED_X = 2
MARKED_Y = 0
EXIF_ORIENTATIONS = range(1, 9)


@pytest.mark.parametrize("tag", [3, 6])
def test_read_orientation(tag: int) -> None:
    orientation = image_orientation.read_orientation(data=_jpeg_bytes(tag=tag))

    assert orientation == image_orientation._ORIENTATIONS[tag]


def test_read_orientation__no_tag() -> None:
    buffer = io.BytesIO()
    Image.new(mode="RGB", size=(WIDTH, HEIGHT)).save(buffer, format="PNG")

    assert image_orientation.read_orientation(data=buffer.getvalue()) == image_orientation.UPRIGHT


@pytest.mark.parametrize("tag", EXIF_ORIENTATIONS)
def test_orient_point(tag: int) -> None:
    upright = _upright_marked_mask(tag=tag)
    [[upright_y, upright_x]] = np.argwhere(upright).tolist()
    upright_height, upright_width = upright.shape

    x, y = image_orientation.orient_point(
        x=(MARKED_X + 0.5) / WIDTH,
        y=(MARKED_Y + 0.5) / HEIGHT,
        orientation=image_orientation._ORIENTATIONS[tag],
    )

    assert x * upright_width == pytest.approx(upright_x + 0.5)
    assert y * upright_height == pytest.approx(upright_y + 0.5)


def test_orient_box() -> None:
    orientation = Orientation(transpose=True, flip_x=True, flip_y=False)

    box = image_orientation.orient_box(
        x_min=0.1, y_min=0.2, x_max=0.5, y_max=0.6, orientation=orientation
    )

    assert box == pytest.approx([0.4, 0.1, 0.8, 0.5])


@pytest.mark.parametrize("tag", EXIF_ORIENTATIONS)
def test_orient_size(tag: int) -> None:
    size = image_orientation.orient_size(
        width=WIDTH, height=HEIGHT, orientation=image_orientation._ORIENTATIONS[tag]
    )

    assert size == _upright_marked_mask(tag=tag).shape


@pytest.mark.parametrize("tag", EXIF_ORIENTATIONS)
def test_orient_image(tag: int) -> None:
    stored = Image.fromarray(_stored_marked_mask().astype(np.uint8) * 255)

    upright = image_orientation.orient_image(
        image=stored, orientation=image_orientation._ORIENTATIONS[tag]
    )

    assert (np.asarray(upright) > 0).tolist() == _upright_marked_mask(tag=tag).tolist()


@pytest.mark.parametrize("tag", EXIF_ORIENTATIONS)
def test_restore_mask(tag: int) -> None:
    mask = image_orientation.restore_mask(
        mask=_upright_marked_mask(tag=tag), orientation=image_orientation._ORIENTATIONS[tag]
    )

    assert mask.tolist() == _stored_marked_mask().tolist()


def _stored_marked_mask() -> np.ndarray:
    mask = np.zeros((HEIGHT, WIDTH), dtype=np.bool_)
    mask[MARKED_Y, MARKED_X] = True
    return mask


def _upright_marked_mask(tag: int) -> np.ndarray:
    """The marked mask as Pillow turns it upright by the EXIF orientation."""
    image = Image.fromarray(_stored_marked_mask().astype(np.uint8) * 255)
    image.getexif()[ExifTags.Base.Orientation] = tag
    return np.asarray(ImageOps.exif_transpose(image)) > 0


def _jpeg_bytes(tag: int) -> bytes:
    exif = Image.Exif()
    exif[ExifTags.Base.Orientation] = tag
    buffer = io.BytesIO()
    Image.new(mode="RGB", size=(WIDTH, HEIGHT)).save(buffer, format="JPEG", exif=exif)
    return buffer.getvalue()
