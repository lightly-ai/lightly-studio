"""Interface for Sample objects."""

from __future__ import annotations

from abc import ABC
from collections.abc import Iterable, Mapping
from contextlib import AbstractContextManager
from typing import Any, ClassVar, cast
from uuid import UUID

from sqlalchemy.orm import object_session
from sqlmodel import Session

from lightly_studio.core import sample_writes
from lightly_studio.core.annotation import CreateAnnotation
from lightly_studio.core.sample_writes import WriteBatch
from lightly_studio.models.annotation.annotation_base import AnnotationType, AnnotationView
from lightly_studio.models.caption import CaptionCreate
from lightly_studio.models.collection import SampleType
from lightly_studio.models.sample import SampleTable
from lightly_studio.transport import active_transport

from .annotation import Annotation
from .annotation.classification import ClassificationAnnotation
from .annotation.object_detection import ObjectDetectionAnnotation
from .annotation.polygon import PolygonAnnotation
from .annotation.segmentation_mask import SegmentationMaskAnnotation

_ANNOTATION_CLASSES: dict[AnnotationType, type[Annotation]] = {
    AnnotationType.OBJECT_DETECTION: ObjectDetectionAnnotation,
    AnnotationType.SEGMENTATION_MASK: SegmentationMaskAnnotation,
    AnnotationType.POLYGON: PolygonAnnotation,
    AnnotationType.CLASSIFICATION: ClassificationAnnotation,
}


class Sample(ABC):
    """Interface to a dataset sample.

    It is usually returned by a query to the dataset.
    ```python
    for sample in dataset:
        ...
    ```

    Access sample's metadata via the `metadata` property, which
    provides a dictionary-like interface to get and set metadata key-value pairs.
    ```python
    some_value = sample.metadata["some_key"]
    sample.metadata["another_key"] = "new_value"
    ```

    Access sample's tags via the `tags` property.
    ```python
    sample.tags = ["tag1", "tag2"]  # Replace all tags
    print(f"Current tags: {sample.tags}")
    sample.add_tag("tag_3")
    sample.remove_tag("tag_1")
    ```
    """

    sample_type: ClassVar[SampleType]
    """The type of the sample."""

    _sample_table: SampleTable

    @property
    def sample_id(self) -> UUID:
        """Sample ID."""
        return self._sample_table.sample_id

    def __init__(self, sample_table: SampleTable) -> None:
        """Initialize the Sample.

        Args:
            sample_table: The SampleTable SQLAlchemy model instance.
        """
        self._sample_table = sample_table
        self._metadata = SampleMetadata(self)

    @property
    def sample_table(self) -> SampleTable:
        """Returns the SampleTable associated with this Sample."""
        # TODO(lukas 12/2025): This should be later removed, as it exposes private implementation.
        # Remove this once we add a `annotations` property and `embeddings` property.
        return self._sample_table

    def get_object_session(self) -> Session:
        """Get the database session for this sample.

        Returns:
            The SQLModel session.

        Raises:
            RuntimeError: If no active session is found.
        """
        session = object_session(self._sample_table)
        if session is None:
            raise RuntimeError("No active session found for the sample")
        # Cast from SQLAlchemy Session to SQLModel Session for mypy.
        return cast(Session, session)

    def add_tag(self, name: str) -> None:
        """Add a tag to this sample.

        If the tag doesn't exist, it will be created first. In remote mode, each call outside a
        `with dataset.batch():` block sends one request. In a loop, use the block or a bulk
        method.

        Args:
            name: The name of the tag to add.
        """
        with open_write_batch() as write_batch:
            write_batch.add_tag(
                collection_id=self.collection_id, tag_name=name, sample_id=self.sample_id
            )

    def remove_tag(self, name: str) -> None:
        """Remove a tag from this sample.

        In remote mode, each call outside a `with dataset.batch():` block sends one
        request. In a loop, use the block or a bulk method.

        Args:
            name: The name of the tag to remove.
        """
        with open_write_batch() as write_batch:
            write_batch.remove_tag(
                collection_id=self.collection_id, tag_name=name, sample_id=self.sample_id
            )

    @property
    def tags(self) -> set[str]:
        """Get the tag names associated with this sample.

        In remote mode, setting the tags outside a `with dataset.batch():` block sends one
        request for each added or removed tag. In a loop, use the block or a bulk method.

        Returns:
            A set of tag names as strings.
        """
        tag_names = active_transport.get_transport().tags.get_names_by_sample_ids(
            sample_ids=[self.sample_id]
        )
        return set(tag_names.get(self.sample_id, []))

    @tags.setter
    def tags(self, tags: Iterable[str]) -> None:
        """Set the tags for this sample, replacing any existing tags.

        Args:
            tags: Iterable of tag names to associate with this sample.
        """
        with open_write_batch() as write_batch:
            # The diff below replaces the collected tag writes of this sample.
            write_batch.discard_tags(sample_id=self.sample_id)
            # Get current tag names
            current_tags = self.tags
            new_tags = set(tags)

            # Remove tags that are no longer needed
            tags_to_remove = current_tags - new_tags
            for tag_name in tags_to_remove:
                self.remove_tag(tag_name)

            # Add new tags
            tags_to_add = new_tags - current_tags
            for tag_name in tags_to_add:
                self.add_tag(tag_name)

    @property
    def metadata(self) -> SampleMetadata:
        """Get dictionary-like access to sample metadata.

        Returns:
            A dictionary-like object for accessing metadata.
        """
        return self._metadata

    @property
    def collection_id(self) -> UUID:
        """Get the collection ID this sample belongs to.

        Returns:
            The UUID of the collection.
        """
        return self.sample_table.collection_id

    def add_caption(self, text: str) -> None:
        """Add a caption to this sample.

        In remote mode, each call outside a `with dataset.batch():` block sends one
        request. In a loop, use the block or a bulk method.

        Args:
            text: The text of the caption to add.
        """
        self.add_captions(captions=[text])

    def add_captions(self, captions: Iterable[str]) -> None:
        """Add captions to this sample.

        In remote mode, each call outside a `with dataset.batch():` block sends one
        request. In a loop, use the block or a bulk method.

        Args:
            captions: The texts of the captions to add.
        """
        caption_creates = [
            CaptionCreate(parent_sample_id=self.sample_id, text=caption) for caption in captions
        ]
        if not caption_creates:
            return

        with open_write_batch() as write_batch:
            write_batch.add_captions(collection_id=self.collection_id, captions=caption_creates)

    @property
    def captions(self) -> list[str]:
        """Returns the text of all captions.

        In remote mode, setting the captions outside a `with dataset.batch():` block sends
        its own requests. In a loop, use the block or a bulk method.
        """
        captions = active_transport.get_transport().captions.get(parent_sample_ids=[self.sample_id])
        return [caption.text for caption in captions]

    @captions.setter
    def captions(self, captions: Iterable[str]) -> None:
        """Set the captions for this sample, replacing any existing captions.

        Args:
            captions: Iterable of caption texts to associate with this sample.
        """
        existing_captions = active_transport.get_transport().captions.get(
            parent_sample_ids=[self.sample_id]
        )
        with open_write_batch() as write_batch:
            write_batch.discard_captions(sample_id=self.sample_id)
            write_batch.delete_captions(
                caption_ids=[caption.sample_id for caption in existing_captions]
            )
            self.add_captions(captions=captions)

    @property
    def annotations(self) -> list[Annotation]:
        """Returns all annotations.

        Each read sends one request and returns new annotation objects.
        """
        views = active_transport.get_transport().annotations.get_by_sample_ids(
            sample_ids=[self.sample_id]
        )
        return [_annotation_from_view(view=view) for view in views]

    def add_annotation(
        self, annotation: CreateAnnotation, annotation_source: str | None = None
    ) -> None:
        """Add an annotation to this sample.

        Outside a `with dataset.batch():` block, each call sends its own requests. In a loop,
        use the block or a bulk method.

        Args:
            annotation: The annotation to add.
            annotation_source: Name of the annotation source to add the annotation to.
                Reusing the same source name appends to that source. If `None`, a
                default source is used.
        """
        self.add_annotations(annotations=[annotation], annotation_source=annotation_source)

    def add_annotations(
        self, annotations: Iterable[CreateAnnotation], annotation_source: str | None = None
    ) -> None:
        """Add annotations to this sample.

        Outside a `with dataset.batch():` block, each call sends its own requests. In a loop,
        use the block or a bulk method.

        Args:
            annotations: The annotations to add.
            annotation_source: Name of the annotation source to add the annotations to.
                Reusing the same source name appends to that source. If `None`, a
                default source is used.
        """
        with open_write_batch() as write_batch:
            write_batch.add_annotations(
                collection_id=self.collection_id,
                sample_id=self.sample_id,
                annotations=list(annotations),
                annotation_source=annotation_source,
            )

    def delete_annotation(self, annotation: Annotation) -> None:
        """Delete an annotation from this sample.

        Outside a `with dataset.batch():` block, each call sends one request. In a loop,
        use the block or a bulk method.

        Args:
            annotation: The annotation to delete.
        """
        with open_write_batch() as write_batch:
            write_batch.delete_annotations(annotation_ids=[annotation.annotation_id])


class SampleMetadata:
    """Dictionary-like interface for sample metadata."""

    def __init__(self, sample: Sample) -> None:
        """Initialize SampleMetadata.

        Args:
            sample: The Sample instance this metadata belongs to.
        """
        self._sample = sample

    def __getitem__(self, key: str) -> Any:
        """Get a metadata value by key.

        Args:
            key: The metadata key to access.

        Returns:
            The metadata value for the given key, or None if the key doesn't exist.
        """
        sample_id = self._sample.sample_id
        metadata = active_transport.get_transport().metadata.get(sample_ids=[sample_id])
        return metadata.get(sample_id, {}).get(key)

    def __setitem__(self, key: str, value: Any) -> None:
        """Set a metadata key-value pair.

        In remote mode, each call outside a `with dataset.batch():` block sends one
        request. In a loop, use the block or a bulk method.

        Args:
            key: The metadata key.
            value: The metadata value.
        """
        with open_write_batch() as write_batch:
            write_batch.update_metadata(sample_id=self._sample.sample_id, metadata={key: value})

    def update(
        self,
        other: Mapping[str, Any] | None = None,
        **kwargs: Any,
    ) -> None:
        """Update the metadata with key-value pairs, overwriting existing keys.

        It behaves similarly to `dict.update()`.
        ```python
        sample.metadata.update({"key1": "val1", "key2": 2})
        sample.metadata.update(key3="val3", key4=4)
        ```

        In remote mode, each call outside a `with dataset.batch():` block sends one
        request. In a loop, use the block or a bulk method.

        Args:
            other: An optional mapping of key-value pairs.
            **kwargs: Key-value pairs to update.
        """
        # Dictionary from positional or named arguments.
        new_metadata = dict(other or {}, **kwargs)
        if not new_metadata:
            return

        with open_write_batch() as write_batch:
            write_batch.update_metadata(sample_id=self._sample.sample_id, metadata=new_metadata)


def open_write_batch() -> AbstractContextManager[WriteBatch]:
    """Join the active write batch, or start one that sends the writes when the block ends.

    In remote mode, a write outside a `with dataset.batch():` block is counted.
    """
    if active_transport.is_remote():
        sample_writes.count_single_write()
    return sample_writes.batch(transport=active_transport.get_transport())


def _annotation_from_view(view: AnnotationView) -> Annotation:
    # TODO(lukas, 01/2026): Implement more annotation types
    annotation_class = _ANNOTATION_CLASSES.get(view.annotation_type, Annotation)
    return annotation_class(view=view)
