"""Base class for annotations with a bounding box that can be changed."""

from __future__ import annotations

import dataclasses

from lightly_studio.core.annotation.annotation import Annotation
from lightly_studio.models.annotation.object_detection import ObjectDetectionAnnotationView
from lightly_studio.models.annotation.segmentation import SegmentationAnnotationView
from lightly_studio.resolvers.annotation_resolver.update_bounding_box import BoundingBoxCoordinates
from lightly_studio.transport import active_transport


class BoundingBoxAnnotation(Annotation):
    """Annotation with a bounding box.

    Setting a coordinate updates the annotation through the active transport. The other
    coordinates do not change. The setter sends the four coordinates of this copy, so it
    overwrites the changes that were made after the read of the annotation.
    """

    _box: ObjectDetectionAnnotationView | SegmentationAnnotationView

    @property
    def x(self) -> int:
        """X coordinate (px) of the bounding box."""
        return int(self._box.x)

    @x.setter
    def x(self, value: int) -> None:
        self._update_box(x=value)

    @property
    def y(self) -> int:
        """Y coordinate (px) of the bounding box."""
        return int(self._box.y)

    @y.setter
    def y(self, value: int) -> None:
        self._update_box(y=value)

    @property
    def width(self) -> int:
        """Width (px) of the bounding box."""
        return int(self._box.width)

    @width.setter
    def width(self, value: int) -> None:
        self._update_box(width=value)

    @property
    def height(self) -> int:
        """Height (px) of the bounding box."""
        return int(self._box.height)

    @height.setter
    def height(self, value: int) -> None:
        self._update_box(height=value)

    def _update_box(self, **coordinates: int) -> None:
        bounding_box = BoundingBoxCoordinates(
            x=self.x, y=self.y, width=self.width, height=self.height
        )
        active_transport.get_transport().annotations.update_bounding_box(
            annotation_id=self.annotation_id,
            bounding_box=dataclasses.replace(bounding_box, **coordinates),
        )
        self._box = self._box.model_copy(update=coordinates)
