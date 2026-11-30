"""Writes of single samples, collected and sent to the transport as bulk calls."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from contextvars import ContextVar
from typing import TYPE_CHECKING, Any
from uuid import UUID

# A runtime import of these modules here makes an import cycle.
if TYPE_CHECKING:
    from lightly_studio.models.caption import CaptionCreate
    from lightly_studio.transport.studio_transport import StudioTransport


class WriteBatch:
    """Collects writes and sends them as bulk calls.

    For each tag and sample, the last add or remove wins. The metadata of a sample is merged.
    """

    def __init__(self) -> None:
        """Create an empty batch."""
        self._tags: dict[tuple[UUID, str, UUID], bool] = {}
        self._metadata: dict[UUID, dict[str, Any]] = {}
        self._captions: defaultdict[UUID, list[CaptionCreate]] = defaultdict(list)
        # Dicts with None values keep the order and drop duplicate IDs.
        self._caption_ids_to_delete: dict[UUID, None] = {}

    def add_tag(self, collection_id: UUID, tag_name: str, sample_id: UUID) -> None:
        """Add a tag to a sample. Create the tag if it does not exist."""
        self._tags[(collection_id, tag_name, sample_id)] = True

    def remove_tag(self, collection_id: UUID, tag_name: str, sample_id: UUID) -> None:
        """Remove a tag from a sample."""
        self._tags[(collection_id, tag_name, sample_id)] = False

    def update_metadata(self, sample_id: UUID, metadata: Mapping[str, Any]) -> None:
        """Merge new metadata into the metadata of a sample."""
        self._metadata.setdefault(sample_id, {}).update(metadata)

    def add_captions(self, collection_id: UUID, captions: Sequence[CaptionCreate]) -> None:
        """Add captions to samples of a collection."""
        if captions:
            self._captions[collection_id].extend(captions)

    def delete_captions(self, caption_ids: Sequence[UUID]) -> None:
        """Delete captions by ID."""
        self._caption_ids_to_delete.update(dict.fromkeys(caption_ids))

    def discard_tags(self, sample_id: UUID) -> None:
        """Remove the collected tag writes of a sample."""
        self._tags = {key: is_added for key, is_added in self._tags.items() if key[2] != sample_id}

    def discard_captions(self, sample_id: UUID) -> None:
        """Remove the collected captions of a sample."""
        for captions in self._captions.values():
            captions[:] = [caption for caption in captions if caption.parent_sample_id != sample_id]

    def send(self, transport: StudioTransport) -> None:
        """Send the collected writes with one bulk call for each kind of write and group."""
        self._send_tags(transport=transport)
        if self._metadata:
            transport.metadata.update(sample_metadata=list(self._metadata.items()))
        if self._caption_ids_to_delete:
            transport.captions.delete(caption_ids=list(self._caption_ids_to_delete))
        for collection_id, captions in self._captions.items():
            transport.captions.add(parent_collection_id=collection_id, captions=captions)

    def _send_tags(self, transport: StudioTransport) -> None:
        sample_ids_by_change: defaultdict[tuple[UUID, str, bool], list[UUID]] = defaultdict(list)
        for (collection_id, tag_name, sample_id), is_added in self._tags.items():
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


_active_batch: ContextVar[WriteBatch | None] = ContextVar("_active_batch", default=None)


@contextmanager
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
