"""Writes of single samples, collected and sent to the transport as bulk calls."""

from __future__ import annotations

import contextlib
import itertools
import logging
from collections import defaultdict
from collections.abc import Iterator, Mapping, Sequence
from contextvars import ContextVar
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any
from uuid import UUID

# A runtime import of these modules here makes an import cycle.
if TYPE_CHECKING:
    from lightly_studio.core.annotation.annotation_create import CreateAnnotation
    from lightly_studio.models.caption import CaptionCreate
    from lightly_studio.models.collection import SampleType
    from lightly_studio.transport.studio_transport import StudioTransport

logger = logging.getLogger(__name__)

SINGLE_WRITES_BEFORE_WARNING = 50


class WriteBatch:
    """Collects writes and sends them as bulk calls.

    For each tag and sample, the last add or remove wins. The metadata and the fields of a
    sample are merged.
    Annotations of one collection and annotation source are added with one call.
    """

    def __init__(self) -> None:
        """Create an empty batch."""
        # Tag and caption writes are grouped by sample ID, so that a setter can discard them fast.
        self._tags: defaultdict[UUID, dict[tuple[UUID, str], bool]] = defaultdict(dict)
        self._metadata: dict[UUID, dict[str, Any]] = {}
        self._fields: defaultdict[SampleType, dict[UUID, dict[str, Any]]] = defaultdict(dict)
        self._captions: defaultdict[UUID, dict[UUID, list[CaptionCreate]]] = defaultdict(dict)
        # Dicts with None values keep the order and drop duplicate IDs.
        self._caption_ids_to_delete: dict[UUID, None] = {}
        self._annotations: defaultdict[
            tuple[UUID, str | None], list[tuple[UUID, CreateAnnotation]]
        ] = defaultdict(list)
        self._annotation_ids_to_delete: dict[UUID, None] = {}

    def add_tag(self, collection_id: UUID, tag_name: str, sample_id: UUID) -> None:
        """Add a tag to a sample. Create the tag if it does not exist."""
        self._tags[sample_id][(collection_id, tag_name)] = True

    def remove_tag(self, collection_id: UUID, tag_name: str, sample_id: UUID) -> None:
        """Remove a tag from a sample."""
        self._tags[sample_id][(collection_id, tag_name)] = False

    def update_metadata(self, sample_id: UUID, metadata: Mapping[str, Any]) -> None:
        """Merge new metadata into the metadata of a sample."""
        self._metadata.setdefault(sample_id, {}).update(metadata)

    def update_fields(
        self, sample_type: SampleType, sample_id: UUID, fields: Mapping[str, Any]
    ) -> None:
        """Merge new field values into the fields of a sample, for example its width."""
        self._fields[sample_type].setdefault(sample_id, {}).update(fields)

    def add_captions(self, collection_id: UUID, captions: Sequence[CaptionCreate]) -> None:
        """Add captions to samples of a collection."""
        for caption in captions:
            self._captions[collection_id].setdefault(caption.parent_sample_id, []).append(caption)

    def delete_captions(self, caption_ids: Sequence[UUID]) -> None:
        """Delete captions by ID."""
        self._caption_ids_to_delete.update(dict.fromkeys(caption_ids))

    def add_annotations(
        self,
        collection_id: UUID,
        sample_id: UUID,
        annotations: Sequence[CreateAnnotation],
        annotation_source: str | None,
    ) -> None:
        """Add annotations to a sample of a collection. None uses the default annotation source."""
        if annotations:
            self._annotations[(collection_id, annotation_source)].extend(
                (sample_id, annotation) for annotation in annotations
            )

    def delete_annotations(self, annotation_ids: Sequence[UUID]) -> None:
        """Delete annotations by ID."""
        self._annotation_ids_to_delete.update(dict.fromkeys(annotation_ids))

    def discard_tags(self, sample_id: UUID) -> None:
        """Remove the collected tag writes of a sample."""
        self._tags.pop(sample_id, None)

    def discard_captions(self, sample_id: UUID) -> None:
        """Remove the collected captions of a sample."""
        for captions_by_sample in self._captions.values():
            captions_by_sample.pop(sample_id, None)

    def send(self, transport: StudioTransport) -> None:
        """Send the collected writes with one bulk call for each kind of write and group."""
        self._send_tags(transport=transport)
        if self._metadata:
            transport.metadata.update(sample_metadata=list(self._metadata.items()))
        if self._caption_ids_to_delete:
            transport.captions.delete(caption_ids=list(self._caption_ids_to_delete))
        for collection_id, captions_by_sample in self._captions.items():
            captions = list(itertools.chain.from_iterable(captions_by_sample.values()))
            if captions:
                transport.captions.add(parent_collection_id=collection_id, captions=captions)
        if self._annotation_ids_to_delete:
            transport.annotations.delete(annotation_ids=list(self._annotation_ids_to_delete))
        self._send_annotations(transport=transport)
        # The HTTP transport cannot set fields yet, so the other writes go first.
        for sample_type, sample_fields in self._fields.items():
            transport.samples.update_fields(
                sample_type=sample_type, sample_fields=list(sample_fields.items())
            )

    def _send_tags(self, transport: StudioTransport) -> None:
        sample_ids_by_change: defaultdict[tuple[UUID, str, bool], list[UUID]] = defaultdict(list)
        for sample_id, tag_writes in self._tags.items():
            for (collection_id, tag_name), is_added in tag_writes.items():
                sample_ids_by_change[(collection_id, tag_name, is_added)].append(sample_id)
        for (collection_id, tag_name, is_added), sample_ids in sample_ids_by_change.items():
            if is_added:
                transport.tags.add_to_samples(
                    collection_id=collection_id, tag_name=tag_name, sample_ids=sample_ids
                )
            else:
                transport.tags.remove_from_samples(
                    collection_id=collection_id, tag_name=tag_name, sample_ids=sample_ids
                )

    def _send_annotations(self, transport: StudioTransport) -> None:
        for (collection_id, annotation_source), new_annotations in self._annotations.items():
            collection = transport.collections.get_by_id(collection_id=collection_id)
            if collection is None:
                raise RuntimeError("Collection linked to sample not present")
            labels = transport.annotations.get_or_create_labels(
                dataset_id=collection.dataset_id,
                label_names=[annotation.class_name for _, annotation in new_annotations],
            )
            label_ids = {label.annotation_label_name: label.annotation_label_id for label in labels}
            transport.annotations.create(
                parent_collection_id=collection_id,
                annotations=[
                    annotation.to_annotation_create(
                        annotation_label_id=label_ids[annotation.class_name],
                        parent_sample_id=sample_id,
                    )
                    for sample_id, annotation in new_annotations
                ],
                collection_name=annotation_source,
                covered_sample_ids=[],
            )


@dataclass
class _SingleWriteCount:
    """The number of sample writes that are sent outside a batch."""

    value: int = 0


_active_batch: ContextVar[WriteBatch | None] = ContextVar("_active_batch", default=None)
_single_write_count = _SingleWriteCount()


@contextlib.contextmanager
def batch(transport: StudioTransport) -> Iterator[WriteBatch]:
    """Collect the sample writes in the block and send them as bulk calls when the block ends.

    If the block raises an exception, the collected writes are not sent. A nested block
    joins the outer block and gets its batch.

    Args:
        transport: The transport that gets the bulk calls.
    """
    active_batch = _active_batch.get()
    if active_batch is not None:
        yield active_batch
        return
    write_batch = WriteBatch()
    token = _active_batch.set(write_batch)
    try:
        yield write_batch
    finally:
        _active_batch.reset(token)
    write_batch.send(transport=transport)


def is_batch_active() -> bool:
    """Return True in a `batch` block."""
    return _active_batch.get() is not None


def count_single_write() -> None:
    """Count a sample write that is sent at once, outside a batch.

    The write number `SINGLE_WRITES_BEFORE_WARNING` logs one warning. A write in a batch is
    not counted.
    `reset_single_write_count` starts a new count.
    """
    if is_batch_active():
        return
    _single_write_count.value += 1
    if _single_write_count.value == SINGLE_WRITES_BEFORE_WARNING:
        logger.warning(
            "%d sample writes sent one request each. To send fewer requests, put the "
            "writes in a `with dataset.batch():` block, or use a bulk method such as "
            "`dataset.query().add_tag()` or `dataset.update_metadata()`.",
            SINGLE_WRITES_BEFORE_WARNING,
        )


def reset_single_write_count() -> None:
    """Set the count of sample writes outside a batch to zero."""
    _single_write_count.value = 0
