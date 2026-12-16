"""Decoding of segmentation annotations into binary masks, shared by the segmentation metrics."""

from __future__ import annotations

import numpy as np
from labelformat import mask_utils
from labelformat.model.binary_mask_segmentation import BinaryMaskSegmentation
from labelformat.model.bounding_box import BoundingBox
from labelformat.model.multipolygon import MultiPolygon
from numpy.typing import NDArray

from lightly_studio.models.annotation.annotation_base import AnnotationBaseTable


def decode_binary_mask(
    annotation: AnnotationBaseTable,
    width: int,
    height: int,
) -> NDArray[np.bool_] | None:
    """Decode a segmentation or polygon annotation into a binary mask covering the whole image.

    Args:
        annotation: The annotation to decode.
        width: Image width in pixels.
        height: Image height in pixels.

    Returns:
        Binary mask of shape (height, width), or None if the annotation has neither a
        segmentation mask nor polygon details. A polygon outside the image gives an empty mask.

    Raises:
        ValueError: If the annotation's RLE does not cover the image, or a polygon part has
            fewer than 3 vertices or a vertex that is not finite or larger than 1e9 in absolute
            value.
    """
    segmentation = annotation.segmentation_details
    if segmentation is not None and segmentation.segmentation_mask is not None:
        binary_mask = BinaryMaskSegmentation.from_rle(
            rle_row_wise=segmentation.segmentation_mask,
            width=width,
            height=height,
            bounding_box=BoundingBox(
                xmin=segmentation.x,
                ymin=segmentation.y,
                xmax=segmentation.x + segmentation.width,
                ymax=segmentation.y + segmentation.height,
            ),
        ).get_binary_mask()
        return binary_mask.astype(np.bool_)
    polygon = annotation.polygon_details
    if polygon is not None:
        return mask_utils.multipolygon_to_mask(
            multipolygon=MultiPolygon(
                polygons=[[(x, y) for x, y in part] for part in polygon.polygons]
            ),
            width=width,
            height=height,
        )
    return None
