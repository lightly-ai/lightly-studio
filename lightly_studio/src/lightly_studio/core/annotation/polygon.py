"""Interface for polygon annotations."""

from __future__ import annotations

import dataclasses

from lightly_studio.core.annotation.annotation import Annotation
from lightly_studio.models.annotation import polygon
from lightly_studio.models.annotation.annotation_base import AnnotationType, AnnotationView
from lightly_studio.models.annotation.polygon import Polygons
from lightly_studio.transport import active_transport


class PolygonAnnotation(Annotation):
    """Class for polygon annotations.

    The properties of the annotation are accessible as attributes of this class.

    ```python
    print(f"Annotation bounding box: ({annotation.x},{annotation.y})")
    print(f"Annotation width and height: {annotation.width}x{annotation.height}")
    print(f"Annotation polygon parts: {annotation.polygons}")
    ```

    The bounding box is derived from the vertices, so it is read-only. Setting `polygons`
    recomputes it.
    """

    def __init__(self, view: AnnotationView) -> None:
        """Initialize the Annotation.

        Args:
            view: The annotation data with the polygon details.
        """
        if view.annotation_type != AnnotationType.POLYGON or view.polygon_details is None:
            raise ValueError("Expected annotation type: polygon")

        super().__init__(view=view)
        self._details = view.polygon_details

    @property
    def x(self) -> int:
        """X coordinate (px) of the polygon bounding box."""
        return self._details.x

    @property
    def y(self) -> int:
        """Y coordinate (px) of the polygon bounding box."""
        return self._details.y

    @property
    def width(self) -> int:
        """Width (px) of the polygon bounding box."""
        return self._details.width

    @property
    def height(self) -> int:
        """Height (px) of the polygon bounding box."""
        return self._details.height

    @property
    def polygons(self) -> Polygons:
        """Parts of the polygon, each a list of (x, y) vertices in pixels."""
        return [[(x, y) for x, y in part] for part in self._details.polygons]

    @polygons.setter
    def polygons(self, value: Polygons) -> None:
        active_transport.get_transport().annotations.update_polygons(
            annotation_id=self.annotation_id, polygons=value
        )
        validated = polygon.validate_polygons(polygons=value)
        self._details = self._details.model_copy(update=dataclasses.asdict(validated))
