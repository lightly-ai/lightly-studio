"""Decoding of segmentation annotations into binary masks, shared by the segmentation metrics."""

from __future__ import annotations

import numpy as np
from labelformat.model.binary_mask_segmentation import BinaryMaskSegmentation
from labelformat.model.bounding_box import BoundingBox
from numpy.typing import NDArray

from lightly_studio.models.annotation.annotation_base import AnnotationBaseTable


def decode_binary_mask(
    annotation: AnnotationBaseTable,
    width: int,
    height: int,
) -> NDArray[np.bool_] | None:
    """Decode a segmentation annotation into a binary mask covering the whole image.

    Args:
        annotation: The annotation to decode.
        width: Image width in pixels.
        height: Image height in pixels.

    Returns:
        Binary mask of shape (height, width), or None if the
        annotation has no segmentation mask.

    Raises:
        ValueError: If the annotation's RLE does not cover the image.
    """
    details = annotation.segmentation_details
    if details is None or details.segmentation_mask is None:
        return None
    binary_mask = BinaryMaskSegmentation.from_rle(
        rle_row_wise=details.segmentation_mask,
        width=width,
        height=height,
        bounding_box=BoundingBox(
            xmin=details.x,
            ymin=details.y,
            xmax=details.x + details.width,
            ymax=details.y + details.height,
        ),
    ).get_binary_mask()
    return binary_mask.astype(np.bool_)
