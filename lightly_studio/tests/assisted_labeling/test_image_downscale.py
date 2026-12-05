from __future__ import annotations

import io

import numpy as np
from PIL import ExifTags, Image

from lightly_studio.assisted_labeling import image_downscale, image_orientation


def test_downscale_for_upload__small_image() -> None:
    encoded = _jpeg_bytes(width=1344, height=1008, exif_orientation=1)

    upload = image_downscale.downscale_for_upload(
        encoded=encoded, width=1344, height=1008, orientation=image_orientation.UPRIGHT
    )

    assert upload == image_downscale.UploadImage(encoded=encoded, height=1008, width=1344)


def test_downscale_for_upload__large_image() -> None:
    upload = image_downscale.downscale_for_upload(
        encoded=_jpeg_bytes(width=4032, height=3024, exif_orientation=1),
        width=4032,
        height=3024,
        orientation=image_orientation.UPRIGHT,
    )

    assert (upload.height, upload.width) == (1008, 1344)
    with Image.open(io.BytesIO(upload.encoded)) as image:
        assert image.format == "JPEG"
        assert image.size == (1344, 1008)


def test_downscale_for_upload__turns_the_image_upright() -> None:
    # Orientation 6 turns the stored 2016 x 1512 image clockwise into an upright 1512 x 2016 one.
    upload = image_downscale.downscale_for_upload(
        encoded=_jpeg_bytes(width=2016, height=1512, exif_orientation=6),
        width=2016,
        height=1512,
        orientation=image_orientation._ORIENTATIONS[6],
    )

    assert (upload.height, upload.width) == (1344, 1008)
    with Image.open(io.BytesIO(upload.encoded)) as image:
        assert image.size == (1008, 1344)
        assert ExifTags.Base.Orientation not in image.getexif()


def test_downscale_for_upload__same_bytes_each_time() -> None:
    encoded = _jpeg_bytes(width=2016, height=1512, exif_orientation=1)

    uploads = [
        image_downscale.downscale_for_upload(
            encoded=encoded, width=2016, height=1512, orientation=image_orientation.UPRIGHT
        )
        for _ in range(2)
    ]

    assert uploads[0].encoded == uploads[1].encoded


def test_downscale_for_upload__png() -> None:
    buffer = io.BytesIO()
    Image.new(mode="RGBA", size=(2016, 1512)).save(buffer, format="PNG")

    upload = image_downscale.downscale_for_upload(
        encoded=buffer.getvalue(), width=2016, height=1512, orientation=image_orientation.UPRIGHT
    )

    with Image.open(io.BytesIO(upload.encoded)) as image:
        assert image.format == "JPEG"
        assert image.size == (1344, 1008)


def test_upscale_mask() -> None:
    mask = np.array([[True, False], [False, False]])

    scaled = image_downscale.upscale_mask(mask=mask, height=4, width=4)

    assert scaled.dtype == np.bool_
    assert scaled.tolist() == [
        [True, True, False, False],
        [True, True, False, False],
        [False, False, False, False],
        [False, False, False, False],
    ]


def test_upscale_mask__same_size() -> None:
    mask = np.array([[True, False]])

    assert image_downscale.upscale_mask(mask=mask, height=1, width=2) is mask


def _jpeg_bytes(width: int, height: int, exif_orientation: int) -> bytes:
    exif = Image.Exif()
    exif[ExifTags.Base.Orientation] = exif_orientation
    buffer = io.BytesIO()
    Image.new(mode="RGB", size=(width, height)).save(buffer, format="JPEG", exif=exif)
    return buffer.getvalue()
