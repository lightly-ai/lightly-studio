"""Decoding of segmentation annotations into binary masks, shared by the segmentation metrics."""

from __future__ import annotations

import numpy as np
from labelformat.model.binary_mask_segmentation import BinaryMaskSegmentation
from labelformat.model.bounding_box import BoundingBox
from numpy.typing import NDArray

from lightly_studio.models.annotation.annotation_base import AnnotationBaseTable
from lightly_studio.models.image import ImageTable


def decode_binary_mask(
    annotation: AnnotationBaseTable,
    image: ImageTable,
) -> NDArray[np.bool_] | None:
    """Decode a segmentation annotation into a binary mask covering the whole image.

    Args:
        annotation: The annotation to decode.
        image: The image the annotation belongs to.

    Returns:
        Binary mask of shape (H, W), the image height and width, or None if the
        annotation has no segmentation mask.

    Raises:
        ValueError: If the decoded mask does not match the image dimensions.
    """
    details = annotation.segmentation_details
    if details is None or details.segmentation_mask is None:
        return None
    binary_mask = BinaryMaskSegmentation.from_rle(
        rle_row_wise=details.segmentation_mask,
        width=image.width,
        height=image.height,
        bounding_box=BoundingBox(
            xmin=details.x,
            ymin=details.y,
            xmax=details.x + details.width,
            ymax=details.y + details.height,
        ),
    ).get_binary_mask()
    if binary_mask.shape != (image.height, image.width):
        raise ValueError(
            f"Segmentation mask for annotation {annotation.sample_id} has shape "
            f"{binary_mask.shape}, expected {(image.height, image.width)}."
        )
    return binary_mask.astype(np.bool_)
