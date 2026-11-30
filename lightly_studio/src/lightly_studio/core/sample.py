"""Interface for Sample objects."""

from __future__ import annotations

from abc import ABC
from collections.abc import Iterable, Mapping
from contextlib import AbstractContextManager
from typing import Any, ClassVar
from uuid import UUID

from sqlmodel import Session

from lightly_studio.core import deprecated_sample_access, sample_writes
from lightly_studio.core.annotation import CreateAnnotation
from lightly_studio.core.page_annotations import PageAnnotations
from lightly_studio.core.sample_writes import WriteBatch
from lightly_studio.metadata import complex_metadata
from lightly_studio.models.annotation.annotation_base import AnnotationType, AnnotationView
from lightly_studio.models.caption import CaptionCreate, CaptionView
from lightly_studio.models.collection import SampleType
from lightly_studio.models.sample import SampleTable
from lightly_studio.models.sample_query import MetadataRecord, SampleRecord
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

    The sample holds a local copy of its data. The first read of the tags, the metadata or the
    captions loads them with one request, if the sample did not get them when it was created.
    Later reads use the local copy. A change from another sample object or from a bulk method
    does not update the local copy. In a `with dataset.batch():` block, a read does not see
    the writes of the block. A write in the block removes the local copy, and the sample does
    not keep the data that a read in the block loads. In a loop over the images, videos or video
    frames of a dataset query, the first read of the annotations on any sample of a page loads
    the annotations of the page. The first read on each other sample of the page uses these
    annotations, and does not see a change after the load.
    """

    sample_type: ClassVar[SampleType]
    """The type of the sample."""

    def __init__(
        self, record: SampleRecord, page_annotations: PageAnnotations | None = None
    ) -> None:
        """Initialize the Sample.

        Args:
            record: The sample data. Data that the record does not include is loaded on demand.
            page_annotations: The annotations of the page of samples that this sample is in.
                None loads the annotations of this sample only.
        """
        self._record = record
        self._tags = None if record.tags is None else set(record.tags)
        self._captions = record.captions
        self._annotations = record.annotations
        self._page_annotations = page_annotations
        self._metadata = SampleMetadata(
            sample=self,
            values=None if record.metadata is None else _metadata_values(record=record.metadata),
        )

    @property
    def sample_id(self) -> UUID:
        """Sample ID."""
        return self._record.sample_id

    @property
    def sample_table(self) -> SampleTable:
        """Deprecated: the database row of the sample. Not supported in remote mode."""
        return deprecated_sample_access.get_sample_table(sample_id=self.sample_id)

    def get_object_session(self) -> Session:
        """Deprecated: the database session of the Python API. Not supported in remote mode."""
        return deprecated_sample_access.get_session()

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
        if sample_writes.is_batch_active():
            self._tags = None
        elif self._tags is not None:
            self._tags.add(name)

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
        if sample_writes.is_batch_active():
            self._tags = None
        elif self._tags is not None:
            self._tags.discard(name)

    @property
    def tags(self) -> set[str]:
        """Get the tag names associated with this sample.

        In remote mode, setting the tags outside a `with dataset.batch():` block sends one
        request for each added or removed tag. In a loop, use the block or a bulk method.

        Returns:
            A set of tag names as strings.
        """
        if self._tags is not None:
            return set(self._tags)
        tag_names = active_transport.get_transport().tags.get_names_by_sample_ids(
            sample_ids=[self.sample_id]
        )
        loaded_tags = set(tag_names.get(self.sample_id, []))
        if not sample_writes.is_batch_active():
            self._tags = set(loaded_tags)
        return loaded_tags

    @tags.setter
    def tags(self, tags: Iterable[str]) -> None:
        """Set the tags for this sample, replacing any existing tags.

        Args:
            tags: Iterable of tag names to associate with this sample.
        """
        # The diff must use the stored tags, not a local copy that can be old.
        self._tags = None
        current_tags = self.tags
        new_tags = set(tags)
        with open_write_batch() as write_batch:
            # The diff below replaces the collected tag writes of this sample.
            write_batch.discard_tags(sample_id=self.sample_id)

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
        return self._record.collection_id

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
        self._captions = None

    @property
    def captions(self) -> list[str]:
        """Returns the text of all captions.

        In remote mode, setting the captions outside a `with dataset.batch():` block sends
        its own requests. In a loop, use the block or a bulk method.
        """
        return [caption.text for caption in self._get_captions()]

    @captions.setter
    def captions(self, captions: Iterable[str]) -> None:
        """Set the captions for this sample, replacing any existing captions.

        Args:
            captions: Iterable of caption texts to associate with this sample.
        """
        # The delete must use the stored captions, not a local copy that can be old.
        self._captions = None
        existing_captions = self._get_captions()
        with open_write_batch() as write_batch:
            write_batch.discard_captions(sample_id=self.sample_id)
            write_batch.delete_captions(
                caption_ids=[caption.sample_id for caption in existing_captions]
            )
            self.add_captions(captions=captions)
        self._captions = None

    @property
    def annotations(self) -> list[Annotation]:
        """Returns all annotations.

        Each read returns new annotation objects. The first read uses the annotations that the
        sample got when it was created, if any. In a loop over the images, videos or video frames
        of a dataset query, the first read uses the annotations that one request loaded for the
        page of samples. Each other read sends one request.
        """
        return [_annotation_from_view(view=view) for view in self._take_annotation_views()]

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
        self._annotations = None
        self._page_annotations = None

    def delete_annotation(self, annotation: Annotation) -> None:
        """Delete an annotation from this sample.

        Outside a `with dataset.batch():` block, each call sends one request. In a loop,
        use the block or a bulk method.

        Args:
            annotation: The annotation to delete.
        """
        with open_write_batch() as write_batch:
            write_batch.delete_annotations(annotation_ids=[annotation.annotation_id])
        self._annotations = None
        self._page_annotations = None

    def _set_field(self, name: str, value: Any) -> None:
        """Set a field of the record through the transport and in the local copy.

        In a `with dataset.batch():` block, the value is sent when the block ends.
        """
        with open_write_batch() as write_batch:
            write_batch.update_fields(
                sample_type=self.sample_type, sample_id=self.sample_id, fields={name: value}
            )
        setattr(self._record, name, value)

    def _take_annotation_views(self) -> list[AnnotationView]:
        # An annotation setter changes only its own copy, so the views are used once.
        views, self._annotations = self._annotations, None
        page_annotations, self._page_annotations = self._page_annotations, None
        if views is None and page_annotations is not None:
            views = page_annotations.take(sample_id=self.sample_id)
        if views is None:
            views = active_transport.get_transport().annotations.get_by_sample_ids(
                sample_ids=[self.sample_id]
            )
        return views

    def _get_captions(self) -> list[CaptionView]:
        if self._captions is not None:
            return self._captions
        captions = active_transport.get_transport().captions.get(parent_sample_ids=[self.sample_id])
        if not sample_writes.is_batch_active():
            self._captions = captions
        return captions


class SampleMetadata:
    """Dictionary-like interface for sample metadata.

    The first read loads the metadata with one request, if it was not given. Later reads use
    the local copy. A read returns the value in the local copy, not a copy of it: a change to a
    returned list or dict changes only the local copy.
    """

    def __init__(self, sample: Sample, values: Mapping[str, Any] | None = None) -> None:
        """Initialize SampleMetadata.

        Args:
            sample: The Sample instance this metadata belongs to.
            values: The metadata values. None loads them on the first read.
        """
        self._sample = sample
        self._values = None if values is None else dict(values)

    def __getitem__(self, key: str) -> Any:
        """Get a metadata value by key.

        Args:
            key: The metadata key to access.

        Returns:
            The metadata value for the given key, or None if the key doesn't exist.
        """
        if self._values is not None:
            return self._values.get(key)
        sample_id = self._sample.sample_id
        metadata = active_transport.get_transport().metadata.get(sample_ids=[sample_id])
        values = metadata.get(sample_id, {})
        if not sample_writes.is_batch_active():
            self._values = values
        return values.get(key)

    def __setitem__(self, key: str, value: Any) -> None:
        """Set a metadata key-value pair.

        In remote mode, each call outside a `with dataset.batch():` block sends one
        request. In a loop, use the block or a bulk method.

        Args:
            key: The metadata key.
            value: The metadata value.
        """
        self.update(other={key: value})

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
        if sample_writes.is_batch_active():
            self._values = None
        elif self._values is not None:
            self._values.update(new_metadata)


def record_from_sample_table(sample_table: SampleTable) -> SampleRecord:
    """Build the record of a sample from its database row, without the related data."""
    return SampleRecord.model_validate(
        sample_table.model_dump(include={"sample_id", "collection_id", "created_at", "updated_at"})
    )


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


def _metadata_values(record: MetadataRecord) -> dict[str, Any]:
    """Get the metadata values, with objects for the values of a complex type."""
    return {
        key: complex_metadata.deserialize_complex_metadata(
            value=value, expected_type=record.metadata_schema.get(key, "")
        )
        for key, value in record.data.items()
    }
