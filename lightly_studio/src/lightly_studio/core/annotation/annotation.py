"""Interface for annotations."""

from uuid import UUID

from lightly_studio.models.annotation.annotation_base import AnnotationView
from lightly_studio.transport import active_transport


class Annotation:
    """Class for annotation.

    It holds a copy of the annotation data. A setter sends the change through the transport
    and then updates the copy.
    """

    def __init__(self, view: AnnotationView) -> None:
        """Initialize the Annotation.

        Args:
            view: The annotation data.
        """
        self._view = view

    @property
    def annotation_id(self) -> UUID:
        """Annotation ID."""
        return self._view.sample_id

    @property
    def confidence(self) -> float | None:
        """Annotation confidence."""
        return self._view.confidence

    @property
    def class_name(self) -> str:
        """Annotation class name."""
        return self._view.annotation_label.annotation_label_name

    @property
    def annotation_source(self) -> str:
        """Name of the annotation source this annotation belongs to.

        Each read sends one request.
        """
        collection = active_transport.get_transport().collections.get_by_id(
            collection_id=self._view.annotation_collection_id
        )
        if collection is None:
            raise RuntimeError("The annotation source of the annotation does not exist.")
        return collection.name
