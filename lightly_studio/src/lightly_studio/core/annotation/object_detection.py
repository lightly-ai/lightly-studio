"""Interface for object detection annotations."""

from lightly_studio.core.annotation.bounding_box_annotation import BoundingBoxAnnotation
from lightly_studio.models.annotation.annotation_base import AnnotationType, AnnotationView


class ObjectDetectionAnnotation(BoundingBoxAnnotation):
    """Class for object detection annotations.

    The properties of the annotation are accessible as attributes of this class.

    ```python
    print(f"Annotation x/y coordinates: ({annotation.x},{annotation.y})")
    print(f"Annotation width and height: {annotation.width}x{annotation.height}"
    ```
    """

    def __init__(self, view: AnnotationView) -> None:
        """Initialize the Annotation.

        Args:
            view: The annotation data with the object detection details.
        """
        if (
            view.annotation_type != AnnotationType.OBJECT_DETECTION
            or view.object_detection_details is None
        ):
            raise ValueError("Expected annotation type: object detection")

        super().__init__(view=view)
        self._box = view.object_detection_details
