"""Join annotation MCAP SceneUpdate cuboids to indexed ticks and persist them.

The annotation MCAP is not a recording. Cuboids join ticks by an exact match of
SceneEntity.timestamp to sample_sequence_link.timestamp_ns.
"""

from __future__ import annotations

import itertools
import logging
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING
from uuid import UUID

from lightly_studio.core.mcap import cuboid_attributes, scene_update
from lightly_studio.core.mcap.cuboid_attributes import ChangedValues, FrameCuboid
from lightly_studio.core.mcap.errors import McapAccessError, TopicNotFoundError
from lightly_studio.core.mcap.reader import McapFileReader
from lightly_studio.core.mcap.sequence import McapSequence, McapSequenceEntry
from lightly_studio.core.mcap.topic_kind import TopicKind
from lightly_studio.core.mcap.type_definitions import (
    RESERVED_FRAME_TAG_PREFIX,
    CuboidLabel,
    FrameTags,
    SceneUpdateLabels,
)
from lightly_studio.models.annotation.annotation_base import (
    AnnotationType,
    AnnotationWithAttributeValuesCreate,
)
from lightly_studio.models.annotation.cuboid_3d import Cuboid3DCreate
from lightly_studio.models.annotation.object_track import (
    MAX_FREE_OBJECT_TRACK_NUMBERS,
    ObjectTrackCreate,
)
from lightly_studio.models.attribute import AttributeValueCreate, AttributeWithOptions
from lightly_studio.transport import active_transport
from lightly_studio.utils import batching

if TYPE_CHECKING:
    from lightly_studio.core.mcap.mcap_dataset import McapDataset

logger = logging.getLogger(__name__)

DEFAULT_ANNOTATION_SOURCE = "ground_truth"
_DEBUG_TIMESTAMP_COUNT = 5


def read_scene_updates(annotation_mcap_uri: str, topic: str) -> list[tuple[int, SceneUpdateLabels]]:
    """Decode every SceneUpdate message in an annotation MCAP.

    Args:
        annotation_mcap_uri: The path or URI of the annotation MCAP.
        topic: The SceneUpdate topic in the annotation MCAP.

    Returns:
        `(log_time_ns, labels)` pairs, in file order.

    Raises:
        TopicNotFoundError: If the topic is not in the file. The message lists the
            SceneUpdate topics and the other topics the file has.
    """
    with McapFileReader(annotation_mcap_uri) as reader:
        _require_topic(reader=reader, topic=topic)
        return [
            (log_time_ns, scene_update.from_decoded_message(decoded_message))
            for log_time_ns, decoded_message in reader.iter_decoded_messages(topic)
        ]


def _require_topic(reader: McapFileReader, topic: str) -> None:
    """Check that the topic is in the file, and name the topics that are."""
    topics = reader.get_topics()
    if any(topic_info.name == topic for topic_info in topics):
        return
    scene_topics = sorted(t.name for t in topics if t.kind is TopicKind.SCENE_UPDATE)
    other_topics = sorted(t.name for t in topics if t.kind is not TopicKind.SCENE_UPDATE)
    raise TopicNotFoundError(
        f"Topic '{topic}' is not in annotation MCAP '{reader.path}'. "
        f"SceneUpdate topics in the file: {', '.join(scene_topics) or 'none'}. "
        f"Other topics: {', '.join(other_topics) or 'none'}."
    )


def ticks_by_timestamp(entries: list[McapSequenceEntry]) -> dict[int, UUID]:
    """Map unique sequence timestamps to group sample IDs. Drops ticks without a time."""
    ticks: dict[int, UUID] = {}
    for entry in entries:
        if entry.timestamp_ns is None:
            continue
        if entry.timestamp_ns in ticks:
            raise ValueError(f"Sequence has multiple ticks at timestamp {entry.timestamp_ns}.")
        ticks[entry.timestamp_ns] = entry.sample_id
    return ticks


@dataclass
class MatchResult:
    """Cuboids and tags matched to groups, plus join counts."""

    cuboids_by_group: dict[UUID, list[CuboidLabel]] = field(
        default_factory=lambda: defaultdict(list)
    )
    tags_by_group: dict[UUID, FrameTags] = field(default_factory=dict)
    empty_count: int = 0
    matched_count: int = 0
    unmatched_count: int = 0


def match_labels(
    messages: list[tuple[int, SceneUpdateLabels]], ticks: dict[int, UUID]
) -> MatchResult:
    """Join SceneUpdate payloads to ticks by exact entity timestamp.

    An empty scene has no entity timestamp, so it is counted but not joined.
    """
    matched = MatchResult()
    for _, labels in messages:
        _match_one_message(labels=labels, ticks=ticks, matched=matched)
    matched.cuboids_by_group = dict(matched.cuboids_by_group)
    return matched


def log_match_summary(
    annotation_mcap_uri: str,
    matched: MatchResult,
    ticks: Mapping[int, UUID],
    messages: Sequence[tuple[int, SceneUpdateLabels]],
) -> None:
    """Log join counts and warn when most entities miss their ticks."""
    labeled_groups = set(matched.cuboids_by_group) | set(matched.tags_by_group)
    ticks_without_entities = len(ticks) - len(labeled_groups)
    logger.info(
        "Annotation MCAP '%s': %d matched, %d unmatched, %d empty messages, "
        "%d ticks without entities.",
        annotation_mcap_uri,
        matched.matched_count,
        matched.unmatched_count,
        matched.empty_count,
        ticks_without_entities,
    )
    if matched.matched_count == 0 and matched.unmatched_count == 0:
        logger.warning(
            "Annotation MCAP '%s' has no cuboids or frame tags in its %d messages (%d empty).",
            annotation_mcap_uri,
            len(messages),
            matched.empty_count,
        )
    if matched.unmatched_count > 0 and matched.unmatched_count >= matched.matched_count:
        _log_clock_mismatch(
            annotation_mcap_uri=annotation_mcap_uri, matched=matched, ticks=ticks, messages=messages
        )


def write_sequence_labels(  # noqa: PLR0913
    dataset: McapDataset,
    sequence: McapSequence,
    annotation_mcap_uri: str,
    messages: list[tuple[int, SceneUpdateLabels]],
    annotation_source: str = DEFAULT_ANNOTATION_SOURCE,
    overwrite: bool = False,
) -> int:
    """Match annotation MCAP messages to ticks and persist cuboids, object tracks and tags.

    Frame tags are added as sample tags to the tick groups in the group collection. An
    attribute value is stored only where it changes along a track.

    Args:
        dataset: The dataset that holds the sequence.
        sequence: The sequence to store the labels on.
        annotation_mcap_uri: The path or URI of the annotation MCAP, used in log messages.
        messages: `(log_time_ns, labels)` pairs from the annotation MCAP.
        annotation_source: Name of the annotation source that stores the cuboids.
        overwrite: Delete the annotations of `annotation_source` on the sequence before
            the new cuboids are stored. Object tracks without annotations after the delete
            are also deleted. Frame tags are kept.

    Returns:
        The number of stored attribute values.

    Raises:
        ValueError: If `overwrite` is set and no label matches a tick of the sequence, or
            if the dataset does not have an attribute or option of a cuboid. The existing
            annotations are kept.
    """
    entries = sequence.get_samples()
    ticks = ticks_by_timestamp(entries=entries)
    matched = match_labels(messages=messages, ticks=ticks)
    log_match_summary(
        annotation_mcap_uri=annotation_mcap_uri, matched=matched, ticks=ticks, messages=messages
    )
    if overwrite and matched.matched_count == 0:
        raise ValueError(
            f"No label of annotation MCAP '{annotation_mcap_uri}' matches a tick of the "
            f"sequence. The annotations of annotation source '{annotation_source}' are kept."
        )
    attributes = _get_checked_attributes(dataset_id=dataset.dataset_id, messages=messages)
    untracked_ids = _assign_untracked_track_ids(matched=matched)
    group_cuboids = [
        (group_id, cuboid)
        for group_id, cuboids in matched.cuboids_by_group.items()
        for cuboid in cuboids
    ]
    changed_values = _select_changed_values(
        group_cuboids=group_cuboids, entries=entries, attributes=attributes
    )
    parent_by_source = _parent_by_source_track(matched=matched)
    # The tags come before the annotations. If they fail, the existing annotations are kept, and
    # the next call does not skip the sequence as already labeled.
    _add_frame_tags(
        collection_id=dataset.group_dataset.collection_id,
        tags_by_group=matched.tags_by_group,
    )
    if overwrite:
        # The delete comes before the track allocation, so new tracks reuse freed numbers.
        _delete_sequence_annotations(
            group_collection_id=dataset.group_dataset.collection_id,
            annotation_source=annotation_source,
            group_ids=[entry.sample_id for entry in entries],
        )
    track_ids = _allocate_tracks(
        dataset_id=dataset.dataset_id,
        parent_by_source=parent_by_source,
        untracked_ids=untracked_ids,
    )
    annotations = _annotation_creates(
        dataset_id=dataset.dataset_id,
        group_cuboids=group_cuboids,
        track_ids=track_ids,
        values_by_cuboid=changed_values.values_by_cuboid,
    )
    if annotations:
        # The values need no `attribute_service.validate_values`. `_get_checked_attributes` checks
        # that the dataset has them, and the reader rejects a cuboid with an attribute twice.
        active_transport.get_transport().annotations.create(
            parent_collection_id=dataset.group_dataset.collection_id,
            annotations=annotations,
            collection_name=annotation_source,
            covered_sample_ids=[],
        )
    stored_count = sum(len(values) for values in changed_values.values_by_cuboid)
    if attributes:
        _log_attribute_values(
            annotation_mcap_uri=annotation_mcap_uri,
            stored_count=stored_count,
            missing_count=changed_values.missing_count,
        )
    return stored_count


def _get_checked_attributes(
    dataset_id: UUID, messages: Sequence[tuple[int, SceneUpdateLabels]]
) -> list[AttributeWithOptions]:
    """Get the attributes of the dataset if it has the values of all cuboids, matched or not.

    Returns:
        The attributes of the dataset. Empty if no cuboid has an attribute value.

    Raises:
        ValueError: If the dataset does not have an attribute or option, or if the
            transport cannot get the attributes.
    """
    # A file repeats the same few values on most cuboids. The dict keeps the file order.
    values = list(
        dict.fromkeys(
            value
            for _, labels in messages
            for cuboid in labels.cuboids
            for value in cuboid.attributes
        )
    )
    if not values:
        return []
    try:
        attributes = active_transport.get_transport().attributes.get_all(dataset_id=dataset_id)
    except NotImplementedError as error:
        # A `ValueError` skips only this file. Files without attribute values are still added.
        raise ValueError(str(error)) from error
    cuboid_attributes.check_values(values=values, attributes=attributes)
    return attributes


def _select_changed_values(
    group_cuboids: Sequence[tuple[UUID, CuboidLabel]],
    entries: Sequence[McapSequenceEntry],
    attributes: Sequence[AttributeWithOptions],
) -> ChangedValues:
    """Select the attribute values to store, in the order of `group_cuboids`."""
    # Inheritance follows the sequence number. Its order can differ from the timestamps.
    seq_numbers = {entry.sample_id: entry.seq_number for entry in entries}
    return cuboid_attributes.select_changed_values(
        frame_cuboids=[
            FrameCuboid(
                seq_number=seq_numbers[group_id],
                track_id=_require_track_id(cuboid=cuboid),
                attributes=cuboid.attributes,
            )
            for group_id, cuboid in group_cuboids
        ],
        attributes=attributes,
    )


def _log_attribute_values(annotation_mcap_uri: str, stored_count: int, missing_count: int) -> None:
    """Log the number of stored values and warn about missing values."""
    logger.info(
        "Annotation MCAP '%s': %d attribute values stored.", annotation_mcap_uri, stored_count
    )
    if missing_count > 0:
        logger.warning(
            "Annotation MCAP '%s': %d attribute values are missing on later cuboids of their "
            "track. These cuboids get the value of the earlier cuboid.",
            annotation_mcap_uri,
            missing_count,
        )


def _delete_sequence_annotations(
    group_collection_id: UUID,
    annotation_source: str,
    group_ids: Sequence[UUID],
) -> None:
    """Delete the annotations of an annotation source on the groups of a sequence.

    Also deletes the object tracks of the deleted annotations that have no annotations left.
    """
    transport = active_transport.get_transport()
    annotation_collection = transport.collections.get_by_name(
        name=annotation_source, parent_collection_id=group_collection_id
    )
    if annotation_collection is None:
        return
    annotations = transport.annotations.get_by_sample_ids_and_collection(
        sample_ids=group_ids, annotation_collection_id=annotation_collection.collection_id
    )
    object_track_ids = {
        annotation.object_track_id
        for annotation in annotations
        if annotation.object_track_id is not None
    }
    transport.annotations.delete(
        annotation_ids=[annotation.sample_id for annotation in annotations]
    )
    deleted_track_count = transport.annotations.delete_empty_object_tracks(
        object_track_ids=list(object_track_ids)
    )
    logger.info(
        "Deleted %d annotations, with all their attribute values, and %d object tracks of "
        "annotation source '%s' to overwrite them.",
        len(annotations),
        deleted_track_count,
        annotation_source,
    )


def _match_one_message(
    labels: SceneUpdateLabels,
    ticks: dict[int, UUID],
    matched: MatchResult,
) -> None:
    """Join one SceneUpdate to ticks."""
    frame_tags = _importable_frame_tags(frame_tags=labels.frame_tags)
    if not labels.cuboids and frame_tags is None:
        matched.empty_count += 1
        return
    for cuboid in labels.cuboids:
        group_id = ticks.get(cuboid.timestamp_ns)
        if group_id is None:
            matched.unmatched_count += 1
            continue
        matched.cuboids_by_group[group_id].append(cuboid)
        matched.matched_count += 1
    if frame_tags is not None:
        group_id = ticks.get(frame_tags.timestamp_ns)
        if group_id is None:
            matched.unmatched_count += 1
        else:
            if group_id in matched.tags_by_group:
                raise McapAccessError("Multiple frame tag entities match the same group.")
            matched.tags_by_group[group_id] = frame_tags
            matched.matched_count += 1


def _importable_frame_tags(frame_tags: FrameTags | None) -> FrameTags | None:
    """Returns the frame tags without the tags that have the reserved prefix.

    Returns `None` if all tags of the frame are reserved. An export writes these tags
    for its readers, so they are not labels and do not count as a match.
    """
    if frame_tags is None:
        return None
    tags = tuple(tag for tag in frame_tags.tags if not tag.startswith(RESERVED_FRAME_TAG_PREFIX))
    has_only_reserved_tags = not tags and bool(frame_tags.tags)
    if has_only_reserved_tags:
        return None
    return replace(frame_tags, tags=tags)


def _log_clock_mismatch(
    annotation_mcap_uri: str,
    matched: MatchResult,
    ticks: Mapping[int, UUID],
    messages: Sequence[tuple[int, SceneUpdateLabels]],
) -> None:
    """Log the tick and entity clocks so a mismatch can be compared by hand."""
    tick_times = sorted(ticks)
    entity_times = _entity_timestamps(messages=messages)
    logger.warning(
        "Clock mismatch for annotation MCAP '%s': SceneEntity.timestamp must equal "
        "sample_sequence_link.timestamp_ns (%d matched, %d unmatched). "
        "Tick range [%s, %s], entity range [%s, %s], first ticks %s, "
        "first entity timestamps %s, first message log times %s.",
        annotation_mcap_uri,
        matched.matched_count,
        matched.unmatched_count,
        tick_times[0] if tick_times else None,
        tick_times[-1] if tick_times else None,
        min(entity_times) if entity_times else None,
        max(entity_times) if entity_times else None,
        tick_times[:_DEBUG_TIMESTAMP_COUNT],
        entity_times[:_DEBUG_TIMESTAMP_COUNT],
        [log_time_ns for log_time_ns, _ in messages[:_DEBUG_TIMESTAMP_COUNT]],
    )


def _entity_timestamps(messages: Sequence[tuple[int, SceneUpdateLabels]]) -> list[int]:
    """Collect SceneEntity timestamps from cuboids and frame tags."""
    timestamps: list[int] = []
    for _, labels in messages:
        timestamps.extend(cuboid.timestamp_ns for cuboid in labels.cuboids)
        if labels.frame_tags is not None:
            timestamps.append(labels.frame_tags.timestamp_ns)
    return timestamps


def _assign_untracked_track_ids(matched: MatchResult) -> set[int]:
    """Give each untracked cuboid its own track id that no other cuboid uses.

    The new ids are greater than all track ids and parent track ids of the matched cuboids.

    Returns:
        The new track ids.
    """
    cuboids = [
        cuboid for group_cuboids in matched.cuboids_by_group.values() for cuboid in group_cuboids
    ]
    used_ids = {cuboid.track_id for cuboid in cuboids if cuboid.track_id is not None} | {
        cuboid.parent_track_id for cuboid in cuboids if cuboid.parent_track_id is not None
    }
    first_new_id = max(used_ids, default=0) + 1
    new_ids = itertools.count(start=first_new_id)
    for group_id, group_cuboids in matched.cuboids_by_group.items():
        matched.cuboids_by_group[group_id] = [
            replace(cuboid, track_id=next(new_ids)) if cuboid.track_id is None else cuboid
            for cuboid in group_cuboids
        ]
    end_id = next(new_ids)
    return set(range(first_new_id, end_id))


def _allocate_tracks(
    dataset_id: UUID,
    parent_by_source: Mapping[int, int | None],
    untracked_ids: set[int],
) -> dict[int, UUID]:
    """Create a dataset-unique track for each source_track_id and link it to its parent track.

    Roots are created before children, so the parent foreign key resolves. The tracks of
    `untracked_ids` get no source_track_id, because the source has no track for them.
    """
    if not parent_by_source:
        return {}

    roots = [source_id for source_id, parent_id in parent_by_source.items() if parent_id is None]
    children = [
        (source_id, parent_id)
        for source_id, parent_id in parent_by_source.items()
        if parent_id is not None
    ]
    track_ids = _create_source_tracks(
        dataset_id=dataset_id,
        links=[(source_id, None) for source_id in roots],
        untracked_ids=untracked_ids,
    )
    if children:
        track_ids.update(
            _create_source_tracks(
                dataset_id=dataset_id,
                links=[(source_id, track_ids[parent_id]) for source_id, parent_id in children],
                untracked_ids=untracked_ids,
            )
        )
    return track_ids


def _parent_by_source_track(matched: MatchResult) -> dict[int, int | None]:
    """Map each source_track_id, including parent-only ids, to its parent source_track_id.

    Parent tracks must be root tracks.

    Raises:
        ValueError: If a track has more than one parent, or a parent track has a parent.
    """
    parent_by_source: dict[int, int | None] = {}
    for cuboids in matched.cuboids_by_group.values():
        for cuboid in cuboids:
            track_id = _require_track_id(cuboid=cuboid)
            parent_id = parent_by_source.setdefault(track_id, cuboid.parent_track_id)
            if parent_id != cuboid.parent_track_id:
                raise ValueError(f"Track {track_id} has more than one parent track id.")
    for parent_id in list(parent_by_source.values()):
        if parent_id is not None:
            parent_by_source.setdefault(parent_id, None)
    if any(parent_by_source[p] is not None for p in parent_by_source.values() if p is not None):
        raise ValueError("A parent track must not have a parent track itself.")
    return parent_by_source


def _require_track_id(cuboid: CuboidLabel) -> int:
    """Return the track id of a cuboid that `_assign_untracked_track_ids` has processed."""
    if cuboid.track_id is None:
        raise ValueError("Cuboid has no track id. Assign the untracked track ids first.")
    return cuboid.track_id


def _create_source_tracks(
    dataset_id: UUID,
    links: Sequence[tuple[int, UUID | None]],
    untracked_ids: set[int],
) -> dict[int, UUID]:
    """Insert tracks and map each source_track_id to its object_track_id.

    The tracks get the lowest free object_track_numbers, in the order of `links`. The
    tracks of `untracked_ids` are stored without a source_track_id.
    """
    annotations = active_transport.get_transport().annotations
    track_ids: dict[int, UUID] = {}
    for batch in batching.batched(items=links, batch_size=MAX_FREE_OBJECT_TRACK_NUMBERS):
        # The tracks of a batch must exist before the next request for free numbers.
        numbers = annotations.get_free_object_track_numbers(dataset_id=dataset_id, count=len(batch))
        created_ids = annotations.create_object_tracks(
            tracks=[
                ObjectTrackCreate(
                    object_track_number=number,
                    dataset_id=dataset_id,
                    source_track_id=None if source_id in untracked_ids else source_id,
                    parent_object_track_id=parent_object_track_id,
                )
                for number, (source_id, parent_object_track_id) in zip(numbers, batch)
            ],
        )
        track_ids.update(
            (source_id, track_id) for (source_id, _), track_id in zip(batch, created_ids)
        )
    return track_ids


def _annotation_creates(
    dataset_id: UUID,
    group_cuboids: Sequence[tuple[UUID, CuboidLabel]],
    track_ids: dict[int, UUID],
    values_by_cuboid: Sequence[list[AttributeValueCreate]],
) -> list[AnnotationWithAttributeValuesCreate]:
    """Build the create rows for `group_cuboids`. The values are in the same order."""
    label_ids = _label_ids_for_cuboids(
        dataset_id=dataset_id, cuboids=[cuboid for _, cuboid in group_cuboids]
    )
    return [
        AnnotationWithAttributeValuesCreate(
            annotation_label_id=label_ids[cuboid.class_name],
            annotation_type=AnnotationType.CUBOID_3D,
            parent_sample_id=group_id,
            object_track_id=track_ids[_require_track_id(cuboid=cuboid)],
            cuboid_3d=_cuboid_create(cuboid=cuboid),
            attribute_values=attribute_values,
        )
        for (group_id, cuboid), attribute_values in zip(
            group_cuboids, values_by_cuboid, strict=True
        )
    ]


def _add_frame_tags(collection_id: UUID, tags_by_group: Mapping[UUID, FrameTags]) -> None:
    """Get or create a sample tag for each frame tag name and add its groups to it."""
    group_ids_by_tag_name: dict[str, list[UUID]] = defaultdict(list)
    for group_id, frame_tags in tags_by_group.items():
        for tag_name in frame_tags.tags:
            group_ids_by_tag_name[tag_name].append(group_id)
    tags = active_transport.get_transport().tags
    for tag_name, group_ids in group_ids_by_tag_name.items():
        tags.add_to_samples(collection_id=collection_id, tag_name=tag_name, sample_ids=group_ids)


def _cuboid_create(cuboid: CuboidLabel) -> Cuboid3DCreate:
    """Map a decoded cuboid onto the persist model."""
    return Cuboid3DCreate(
        frame_id=cuboid.frame_id,
        px=cuboid.position[0],
        py=cuboid.position[1],
        pz=cuboid.position[2],
        qx=cuboid.rotation[0],
        qy=cuboid.rotation[1],
        qz=cuboid.rotation[2],
        qw=cuboid.rotation[3],
        sx=cuboid.size[0],
        sy=cuboid.size[1],
        sz=cuboid.size[2],
        interpolated=cuboid.interpolated,
    )


def _label_ids_for_cuboids(dataset_id: UUID, cuboids: Sequence[CuboidLabel]) -> dict[str, UUID]:
    """Get or create annotation classes for the cuboid class names."""
    class_names = {cuboid.class_name for cuboid in cuboids}
    if not class_names:
        return {}
    labels = active_transport.get_transport().annotations.get_or_create_labels(
        dataset_id=dataset_id, label_names=list(class_names)
    )
    return {label.annotation_label_name: label.annotation_label_id for label in labels}
