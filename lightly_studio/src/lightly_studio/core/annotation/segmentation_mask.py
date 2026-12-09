"""Interface for segmentation mask annotations."""

from __future__ import annotations

from collections.abc import Sequence

from lightly_studio.core.annotation.bounding_box_annotation import BoundingBoxAnnotation
from lightly_studio.models.annotation.annotation_base import AnnotationType, AnnotationView
from lightly_studio.models.annotation.segmentation import SegmentationAnnotationView
from lightly_studio.transport import active_transport


class SegmentationMaskAnnotation(BoundingBoxAnnotation):
    """Class for segmentation mask annotations.

    The properties of the annotation are accessible as attributes of this class.

    ```python
    print(f"Annotation x/y coordinates: ({annotation.x},{annotation.y})")
    print(f"Annotation width and height: {annotation.width}x{annotation.height}"
    print(f"Annotation segmentation mask: {annotation.segmentation_mask}"
    ```

    """

    _box: SegmentationAnnotationView

    def __init__(self, view: AnnotationView) -> None:
        """Initialize the Annotation.

        Args:
            view: The annotation data with the segmentation details.
        """
        if (
            view.annotation_type != AnnotationType.SEGMENTATION_MASK
            or view.segmentation_details is None
        ):
            raise ValueError("Expected annotation type: segmentation mask")

        super().__init__(view=view)
        self._box = view.segmentation_details

    @property
    def segmentation_mask(self) -> list[int] | None:
        """Segmentation mask given as a run-length encoding."""
        return self._box.segmentation_mask

    @segmentation_mask.setter
    def segmentation_mask(self, value: Sequence[int]) -> None:
        active_transport.get_transport().annotations.update_segmentation_mask(
            annotation_id=self.annotation_id, segmentation_mask=value
        )
        self._box = self._box.model_copy(update={"segmentation_mask": list(value)})
