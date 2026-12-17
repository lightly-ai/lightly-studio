"""Interface for classification annotations."""

from lightly_studio.core.annotation.annotation import Annotation
from lightly_studio.models.annotation.annotation_base import AnnotationType, AnnotationView


class ClassificationAnnotation(Annotation):
    """Class for classification annotations."""

    def __init__(self, view: AnnotationView) -> None:
        """Initialize the Annotation.

        Args:
            view: The annotation data.
        """
        if view.annotation_type != AnnotationType.CLASSIFICATION:
            raise ValueError("Expected annotation type: classification")

        super().__init__(view=view)
