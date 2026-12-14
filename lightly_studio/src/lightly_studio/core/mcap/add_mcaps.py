"""Functions to index MCAP recordings into a dataset in the database.

One recording becomes one sequence of groups: every message of the sync component is
a tick, and the other components are paired against it. A component that cannot be
paired to a tick is left out of that group.

The writes are batched, so a recording costs a handful of commits rather than a few per
tick.
"""

from __future__ import annotations

import logging
from collections.abc import Iterable, Mapping, Sequence
from typing import NamedTuple
from uuid import UUID

from mcap.exceptions import McapError
from sqlmodel import Session

from lightly_studio.core.file_outcome_report import (
    AlreadyPresentInputFileError,
    BrokenInputFileError,
    FileOutcomeReport,
    MissingInputFileError,
)
from lightly_studio.core.mcap import dataset_schema, matching, recording_rows, reference_frames
from lightly_studio.core.mcap.component_spec import McapComponentSpec
from lightly_studio.core.mcap.create_mcap import CreateMcap
from lightly_studio.core.mcap.create_sensor_calibration import CreateSensorCalibration
from lightly_studio.core.mcap.errors import McapAccessError, TopicNotFoundError
from lightly_studio.core.mcap.matching import MatchFunction
from lightly_studio.core.mcap.reader import (
    DYNAMIC_TRANSFORM_TOPIC,
    STATIC_TRANSFORM_TOPIC,
    McapFileReader,
)
from lightly_studio.core.mcap.type_definitions import (
    CameraIntrinsics,
    FrameLocator,
    StaticTransform,
)
from lightly_studio.models.collection import SampleType
from lightly_studio.models.mcap import McapCreate
from lightly_studio.models.recording import RecordingFormat
from lightly_studio.models.sequence import SampleSequenceLinkCreate
from lightly_studio.resolvers import (
    collection_resolver,
    dynamic_transform_resolver,
    group_resolver,
    mcap_group_component_definition_resolver,
    mcap_group_sequence_resolver,
    mcap_resolver,
    recording_resolver,
    sensor_calibration_resolver,
    sequence_resolver,
    static_transform_resolver,
)

logger = logging.getLogger(__name__)

MCAP_EXTENSION = ".mcap"
MCAP_EXTENSIONS = {MCAP_EXTENSION}
"""The file extensions an MCAP recording is discovered by."""

DEFAULT_MAX_PAIRING_DIFF_NS = 50_000_000
"""The largest time difference that still pairs a component with a sync tick by default."""

DEFAULT_SYNC_RULE = matching.latest_at_or_before(max_diff_ns=DEFAULT_MAX_PAIRING_DIFF_NS)
"""Pairs a component with its latest message at most 50 ms before the sync tick."""


def index_recordings(  # noqa: PLR0913
    session: Session,
    collection_id: UUID,
    mcap_paths: Iterable[str],
    sync_component: str,
    components: Sequence[McapComponentSpec],
    sync_rule: MatchFunction = DEFAULT_SYNC_RULE,
    reference_frame_ids: Sequence[str] | None = None,
) -> list[UUID]:
    """Index several recordings into a dataset, one sequence each.

    A recording whose URI is already in the dataset, or whose file name matches an
    indexed recording, is skipped. The same path twice in `mcap_paths` is skipped too.
    The same file name is skipped after one copy is indexed, so one file on two object
    storage paths is indexed once. A copy that cannot be read does not keep the file
    name. A recording that cannot be indexed, e.g. because the file is missing, is not
    an MCAP file or lacks a topic of a component, is logged with the reason and the
    others are still indexed.

    Args:
        session: The database session.
        collection_id: The ID of the root collection of the dataset.
        mcap_paths: The paths or URIs of the `.mcap` files.
        sync_component: The name of the component whose messages are the ticks.
        components: The specs the recordings are read through. They must be the
            components the dataset was created with. Topics are not stored, so they are
            passed on every call.
        sync_rule: Selects the message of each component that pairs with a tick.
        reference_frame_ids: The coordinate frames shown in the viewer, in menu order.
            The first is the default. Each id is the frame string from the bag, for
            example `map` or `CABIN`. When omitted, no frames are stored and the
            viewer keeps each point cloud in its sensor frame.

    Returns:
        The sample ID of the sequence of every recording that was indexed, in the order
        the recordings were read in. A recording that failed or was already present has
        no entry.

    Raises:
        ValueError: If `components` names other components than the dataset has, if
            `sync_component` is not one of them, or if a reference frame id is empty
            or repeated. `index_recording` checks the reference frame ids, so they
            are checked only when a recording is indexed.
        AllInputFilesFailedError: If at least one recording was attempted and every
            attempted recording failed.
    """
    target = _get_target(session=session, collection_id=collection_id)
    dataset_schema.check_components_match(
        session=session,
        group_collection_id=target.group_collection_id,
        components=components,
        dataset_name=target.name,
    )
    report = FileOutcomeReport()
    sequence_sample_ids: list[UUID] = []
    seen_or_existing_uris = _existing_uris(session=session, dataset_id=target.dataset_id)
    seen_or_existing_file_names = {_file_name(uri) for uri in seen_or_existing_uris}
    for mcap_path in mcap_paths:
        with report.track(mcap_path):
            _require_new_recording(
                mcap_path=mcap_path,
                seen_uris=seen_or_existing_uris,
                seen_file_names=seen_or_existing_file_names,
            )
            try:
                sequence_sample_ids.append(
                    index_recording(
                        session=session,
                        collection_id=collection_id,
                        mcap_path=mcap_path,
                        sync_component=sync_component,
                        components=components,
                        sync_rule=sync_rule,
                        reference_frame_ids=reference_frame_ids,
                    )
                )
            except FileNotFoundError as exc:
                logger.error("Cannot index '%s': the file does not exist.", mcap_path)
                raise MissingInputFileError() from exc
            except (McapAccessError, McapError) as exc:
                # The report only counts the failure, so the reason is logged here.
                logger.error("Cannot index '%s': %s", mcap_path, exc)
                raise BrokenInputFileError() from exc
            seen_or_existing_file_names.add(_file_name(mcap_path))
    report.raise_if_all_failed()
    report.log_summary()
    return sequence_sample_ids


def index_recording(  # noqa: PLR0913
    session: Session,
    collection_id: UUID,
    mcap_path: str,
    sync_component: str,
    components: Sequence[McapComponentSpec],
    sync_rule: MatchFunction = DEFAULT_SYNC_RULE,
    reference_frame_ids: Sequence[str] | None = None,
) -> UUID:
    """Index one recording into a dataset.

    Sequence timestamps are the capture time of the sync component.

    Args:
        session: The database session.
        collection_id: The ID of the root collection of the dataset.
        mcap_path: The path or URI of the `.mcap` file.
        sync_component: The name of the component whose messages are the ticks.
        components: The specs the recording is read through. They must be the components
            the dataset was created with. Topics are not stored, so they are passed on
            every call.
        sync_rule: Selects the message of each component that pairs with a tick.
        reference_frame_ids: The coordinate frames shown in the viewer, in menu order.
            The first is the default. Each id is the frame string from the bag, for
            example `map` or `CABIN`. When omitted, no frames are stored and the
            viewer keeps each point cloud in its sensor frame.

    Returns:
        The sample ID of the sequence that holds the groups of the recording.

    Raises:
        ValueError: If `components` names other components than the dataset has, if
            `sync_component` is not one of them, or if a reference frame id is empty
            or repeated.
        McapAccessError: If the recording cannot be read, if it has no topic of a
            component, if the sync component has no usable message, or if a reference
            frame is not in the recording. A component that never pairs is left out of
            every tick, with a warning.
        mcap.exceptions.McapError: If the file is not an MCAP file.
        FileNotFoundError: If the file does not exist.
    """
    reference_frames.check_reference_frame_ids(frame_ids=reference_frame_ids)
    target = _get_target(session=session, collection_id=collection_id)
    dataset_schema.check_components_match(
        session=session,
        group_collection_id=target.group_collection_id,
        components=components,
        dataset_name=target.name,
    )
    sync_object = _get_sync_component(components=components, sync_component=sync_component)
    component_collection_ids = _component_collection_ids(
        session=session, group_collection_id=target.group_collection_id
    )

    loaded = _read_recording(
        mcap_path=mcap_path,
        components=components,
        sync_component=sync_object,
        sync_rule=sync_rule,
        reference_frame_ids=reference_frame_ids,
    )
    # Resolved before anything is written, so an unknown frame leaves no rows behind.
    frame_ids = _reference_frame_ids(loaded=loaded, reference_frame_ids=reference_frame_ids)
    rows = _tick_rows(components=components, locators=loaded.locators)
    if not loaded.locators[sync_object.name]:
        raise McapAccessError(
            f"No usable message on topic '{sync_object.topic}' of the sync component "
            f"'{sync_object.name}' in '{mcap_path}'. A message needs a decodable payload "
            "and a header stamp."
        )
    _warn_unpaired_components(
        mcap_path=mcap_path,
        components=components,
        sync_component=sync_object,
        locators=loaded.locators,
    )
    logger.info("Indexing %d ticks of '%s'.", len(rows), mcap_path)

    recording_id = recording_resolver.create(
        session=session, dataset_id=target.dataset_id, uri=mcap_path, format_=RecordingFormat.MCAP
    )
    _add_calibrations(
        session=session,
        recording_id=recording_id,
        components=components,
        component_collection_ids=component_collection_ids,
        loaded=loaded,
    )
    _add_static_transforms(
        session=session, recording_id=recording_id, static_transforms=loaded.static_transforms
    )
    _add_dynamic_transforms(
        session=session, recording_id=recording_id, dynamic_transforms=loaded.dynamic_transforms
    )
    recording_resolver.set_reference_frame_ids(
        session=session, recording_id=recording_id, frame_ids=frame_ids
    )
    _fill_mcap_definitions(
        session=session,
        components=components,
        component_collection_ids=component_collection_ids,
        loaded=loaded,
    )

    sequence_sample_id = mcap_group_sequence_resolver.create(
        session=session, collection_id=collection_id, recording_id=recording_id
    )
    group_sample_ids = _write_groups(
        session=session,
        group_collection_id=target.group_collection_id,
        components=components,
        component_collection_ids=component_collection_ids,
        rows=rows,
    )
    sequence_resolver.add_samples(
        session=session,
        sequence_sample_id=sequence_sample_id,
        links=[
            SampleSequenceLinkCreate(
                sample_id=group_sample_id,
                seq_number=seq_number,
                timestamp_ns=row[sync_object.name].capture_timestamp_ns,
            )
            for seq_number, (group_sample_id, row) in enumerate(zip(group_sample_ids, rows))
        ],
    )
    return sequence_sample_id


class _Target(NamedTuple):
    """The dataset that recordings are indexed into."""

    name: str
    dataset_id: UUID
    group_collection_id: UUID


class _LoadedRecording(NamedTuple):
    """Locators paired to the sync component, plus camera intrinsics and transforms.

    `channel_ids` comes from the file summary, so a component still has a channel even
    when pairing finds no tick for it.
    """

    locators: dict[str, list[FrameLocator | None]]
    intrinsics: dict[str, CameraIntrinsics]
    channel_ids: dict[str, int]
    static_transforms: list[StaticTransform]
    dynamic_transforms: list[StaticTransform]
    dynamic_edges: list[tuple[str, str]]


def _get_sync_component(
    components: Sequence[McapComponentSpec], sync_component: str
) -> McapComponentSpec:
    """Return the component whose messages are the ticks of the sequence.

    Raises:
        ValueError: If no component has that name.
    """
    for component in components:
        if component.name == sync_component:
            return component
    known_names = ", ".join(component.name for component in components)
    raise ValueError(
        f"sync_component '{sync_component}' is not a component of the dataset. "
        f"Known components: {known_names}."
    )


def _read_recording(
    mcap_path: str,
    components: Sequence[McapComponentSpec],
    sync_component: McapComponentSpec,
    sync_rule: MatchFunction,
    reference_frame_ids: Sequence[str] | None,
) -> _LoadedRecording:
    """Pair every component to the sync_component, and read intrinsics and transforms.

    Pairing uses capture timestamps only. The topics, including `/tf_static` and `/tf`,
    are read in a single pass, because a chunk holds the messages of every topic in a
    time span and reading them one at a time fetches the shared chunks again for each
    of them.
    """
    with McapFileReader(mcap_path) as reader:
        _check_topics_present(reader=reader, components=components)
        reader.load_data_for_topics(
            _topics_to_load(components=components),
            static_transform_topic=STATIC_TRANSFORM_TOPIC,
            dynamic_transform_topic=DYNAMIC_TRANSFORM_TOPIC,
        )
        sync_locators = reader.get_frame_locators(sync_component.topic)

        locators: dict[str, list[FrameLocator | None]] = {sync_component.name: list(sync_locators)}
        for component in components:
            if component.name == sync_component.name:
                continue
            locators[component.name] = _pair_to_sync(
                reader=reader,
                topic=component.topic,
                sync_locators=sync_locators,
                sync_rule=sync_rule,
            )

        intrinsics = {
            component.name: reader.get_intrinsic(topic=component.camera_info_topic)
            for component in components
            if component.camera_info_topic is not None
        }
        channel_ids = _channel_ids_by_component(reader=reader, components=components)
        static_transforms = _named_transforms(
            transforms=reader.get_static_transforms(), mcap_path=mcap_path, kind="static"
        )
        dynamic_transforms = _named_transforms(
            transforms=reader.get_dynamic_transforms(), mcap_path=mcap_path, kind="dynamic"
        )
        dynamic_edges = _dynamic_edges(
            dynamic_transforms=dynamic_transforms,
            static_transforms=static_transforms,
            reference_frame_ids=reference_frame_ids,
        )
    return _LoadedRecording(
        locators=locators,
        intrinsics=intrinsics,
        channel_ids=channel_ids,
        static_transforms=static_transforms,
        dynamic_transforms=dynamic_transforms,
        dynamic_edges=dynamic_edges,
    )


def _check_topics_present(reader: McapFileReader, components: Sequence[McapComponentSpec]) -> None:
    """Check that the file has the topics of every component.

    Raises:
        TopicNotFoundError: If topics are missing. The error names all of them, and the
            topics the file has.
    """
    available = {topic_info.name for topic_info in reader.get_topics()}
    missing: list[str] = []
    for component in components:
        if component.topic not in available:
            missing.append(f"'{component.topic}' (component '{component.name}')")
        if component.camera_info_topic is not None and component.camera_info_topic not in available:
            missing.append(
                f"'{component.camera_info_topic}' (camera info of component '{component.name}')"
            )
    if missing:
        raise TopicNotFoundError(
            f"MCAP file '{reader.path}' has no topic {', '.join(missing)}. "
            f"Topics in the file: {', '.join(sorted(available)) or 'none'}."
        )


def _warn_unpaired_components(
    mcap_path: str,
    components: Sequence[McapComponentSpec],
    sync_component: McapComponentSpec,
    locators: Mapping[str, Sequence[FrameLocator | None]],
) -> None:
    """Warn when a component pairs with no tick. Those ticks are still indexed."""
    unpaired = [
        component.name
        for component in components
        if component.name != sync_component.name
        and locators[component.name]
        and all(locator is None for locator in locators[component.name])
    ]
    if not unpaired:
        return
    logger.warning(
        "No message of component(s) %s in '%s' pairs with a message of the sync component "
        "'%s'. Ticks are indexed without that sensor. Check that the topics have messages and "
        "that their capture clocks agree. Use a looser `sync_rule` only if the component "
        "publishes less often than the rule allows.",
        ", ".join(repr(name) for name in unpaired),
        mcap_path,
        sync_component.name,
    )


def _pair_to_sync(
    reader: McapFileReader,
    topic: str,
    sync_locators: Sequence[FrameLocator],
    sync_rule: MatchFunction,
) -> list[FrameLocator | None]:
    """Pair a topic to the sync component by capture time.

    `sync_rule` selects the message of the topic for each tick. Log time is not a
    fallback, because log order does not follow capture order: a message logged before
    the tick can be captured after it.
    """
    return reader.get_frame_locators(
        topic,
        sync_timestamps=[locator.capture_timestamp_ns for locator in sync_locators],
        sync_rule=sync_rule,
    )


def _channel_ids_by_component(
    reader: McapFileReader, components: Sequence[McapComponentSpec]
) -> dict[str, int]:
    """Return the MCAP channel of each component's topic in the file."""
    channel_id_by_topic: dict[str, int] = {}
    for topic_info in reader.get_topics():
        channel_id_by_topic.setdefault(topic_info.name, topic_info.channel_id)
    return {component.name: channel_id_by_topic[component.topic] for component in components}


def _topics_to_load(components: Sequence[McapComponentSpec]) -> list[str]:
    """Return the data topics of the components, plus the camera info topics."""
    topics = [component.topic for component in components]
    topics.extend(
        component.camera_info_topic
        for component in components
        if component.camera_info_topic is not None
    )
    return topics


def _tick_rows(
    components: Sequence[McapComponentSpec],
    locators: Mapping[str, Sequence[FrameLocator | None]],
) -> list[dict[str, FrameLocator]]:
    """Return one row per sync tick, omitting components that did not pair.

    The sync component is present on every row. A component farther than the pairing
    limit is left out of that tick.
    """
    names = [component.name for component in components]
    rows: list[dict[str, FrameLocator]] = []
    for tick in zip(*(locators[name] for name in names)):
        rows.append({name: locator for name, locator in zip(names, tick) if locator is not None})
    return rows


def _add_calibrations(
    session: Session,
    recording_id: UUID,
    components: Sequence[McapComponentSpec],
    component_collection_ids: Mapping[str, UUID],
    loaded: _LoadedRecording,
) -> None:
    """Store the intrinsics of the cameras of the recording, if it has any."""
    calibrations = [
        recording_rows.sensor_calibration_create(
            recording_id=recording_id,
            calibration=CreateSensorCalibration.from_camera_intrinsics(
                collection_id=component_collection_ids[component.name],
                intrinsics=loaded.intrinsics[component.name],
            ),
        )
        for component in components
        if component.is_camera
    ]
    if calibrations:
        sensor_calibration_resolver.create_many(session=session, rows=calibrations)


def _add_static_transforms(
    session: Session, recording_id: UUID, static_transforms: Sequence[StaticTransform]
) -> None:
    """Store the static transforms of the recording, if it has any.

    A later message for the same child frame replaces the earlier edge, which is how
    the transform tree composes `/tf_static`.
    """
    edges = _latest_static_transform_per_child(static_transforms)
    if edges:
        static_transform_resolver.create_many(
            session=session,
            rows=[
                recording_rows.static_transform_create(recording_id=recording_id, transform=edge)
                for edge in edges
            ],
        )


def _add_dynamic_transforms(
    session: Session, recording_id: UUID, dynamic_transforms: Sequence[StaticTransform]
) -> None:
    """Store every dynamic transform of the recording, if it has any.

    Each edge keeps its capture time, so a later lookup can pick the pose closest to
    a timestamp.
    """
    if dynamic_transforms:
        dynamic_transform_resolver.create_many(
            session=session,
            rows=[
                recording_rows.dynamic_transform_create(recording_id=recording_id, transform=edge)
                for edge in dynamic_transforms
            ],
        )


def _dynamic_edges(
    dynamic_transforms: Sequence[StaticTransform],
    static_transforms: Sequence[StaticTransform],
    reference_frame_ids: Sequence[str] | None,
) -> list[tuple[str, str]]:
    """Return each distinct dynamic edge once, if a requested frame is not in the static tree.

    No edges are returned when no frames are requested, or when every requested frame
    is already a parent or a child of a static transform.
    """
    if not reference_frame_ids:
        return []
    known = {
        frame_id
        for transform in static_transforms
        for frame_id in (transform.parent_frame_id, transform.child_frame_id)
    }
    if all(frame_id in known for frame_id in reference_frame_ids):
        return []
    return list(
        dict.fromkeys(
            (transform.parent_frame_id, transform.child_frame_id)
            for transform in dynamic_transforms
        )
    )


def _reference_frame_ids(
    loaded: _LoadedRecording,
    reference_frame_ids: Sequence[str] | None,
) -> list[str]:
    """Return the frames the scene of the recording can be shown in.

    None are returned when `reference_frame_ids` is not given.

    Raises:
        McapAccessError: If a frame of `reference_frame_ids` is not in the recording.
    """
    if reference_frame_ids is None:
        return []
    return reference_frames.known_reference_frame_ids(
        frame_ids=reference_frame_ids,
        static_transforms=_latest_static_transform_per_child(loaded.static_transforms),
        dynamic_edges=loaded.dynamic_edges,
    )


def _latest_static_transform_per_child(
    static_transforms: Sequence[StaticTransform],
) -> list[StaticTransform]:
    """Keep the last transform of each child frame."""
    latest_by_child: dict[str, StaticTransform] = {}
    for transform in static_transforms:
        latest_by_child[transform.child_frame_id] = transform
    return list(latest_by_child.values())


def _named_transforms(
    transforms: Sequence[StaticTransform], mcap_path: str, kind: str
) -> list[StaticTransform]:
    """Drop the transforms that have an empty parent or child frame id.

    Such an edge cannot be stored or looked up. The rest of the recording is still
    indexed.
    """
    named = [
        transform
        for transform in transforms
        if transform.parent_frame_id.strip() and transform.child_frame_id.strip()
    ]
    if len(named) < len(transforms):
        logger.warning(
            "Skipping %d %s transforms without a frame id in '%s'.",
            len(transforms) - len(named),
            kind,
            mcap_path,
        )
    return named


def _fill_mcap_definitions(
    session: Session,
    components: Sequence[McapComponentSpec],
    component_collection_ids: Mapping[str, UUID],
    loaded: _LoadedRecording,
) -> None:
    """Fill the channel and the frame of every component from the recording.

    The channel comes from the topic in the file, even when pairing finds no tick for
    that component. Only the first recording that is indexed fills them, so all
    recordings of a dataset keep one schema.
    """
    for component in components:
        intrinsics = loaded.intrinsics.get(component.name)
        mcap_group_component_definition_resolver.update(
            session=session,
            collection_id=component_collection_ids[component.name],
            channel_id=loaded.channel_ids[component.name],
            frame_id=intrinsics.frame_id if intrinsics is not None else component.frame_id,
        )


def _write_groups(
    session: Session,
    group_collection_id: UUID,
    components: Sequence[McapComponentSpec],
    component_collection_ids: Mapping[str, UUID],
    rows: Sequence[Mapping[str, FrameLocator]],
) -> list[UUID]:
    """Write the locators present on each tick and the groups that hold them.

    A tick may omit a component that did not pair. The locators of one component are
    written in a single call, so a recording costs one call per component rather than
    one per tick.

    Returns:
        The IDs of the group samples, in the order of `rows`.
    """
    sample_ids_by_row: list[set[UUID]] = [set() for _ in rows]
    for component in components:
        _add_component_samples(
            session=session,
            collection_id=component_collection_ids[component.name],
            component_name=component.name,
            rows=rows,
            sample_ids_by_row=sample_ids_by_row,
        )
    return group_resolver.create_many(
        session=session,
        collection_id=group_collection_id,
        groups=sample_ids_by_row,
    )


def _add_component_samples(
    session: Session,
    collection_id: UUID,
    component_name: str,
    rows: Sequence[Mapping[str, FrameLocator]],
    sample_ids_by_row: list[set[UUID]],
) -> None:
    """Write one component's locators and attach each sample to its tick."""
    present = [
        (index, row[component_name]) for index, row in enumerate(rows) if component_name in row
    ]
    if not present:
        return
    sample_ids = mcap_resolver.create_many(
        session=session,
        collection_id=collection_id,
        samples=[_mcap_create(locator=locator) for _, locator in present],
    )
    for (index, _), sample_id in zip(present, sample_ids):
        sample_ids_by_row[index].add(sample_id)


def _mcap_create(locator: FrameLocator) -> McapCreate:
    """Build the row of one locator from the reader factory."""
    creator = CreateMcap.from_frame_locator(locator=locator)
    return McapCreate(
        channel_id=creator.channel_id,
        log_time_ns=creator.log_time_ns,
        capture_timestamp_ns=creator.capture_timestamp_ns,
        keyframe_log_time_ns=creator.keyframe_log_time_ns,
    )


def _get_target(session: Session, collection_id: UUID) -> _Target:
    """Return the name, the dataset ID and the GROUP child collection of a root collection.

    Raises:
        ValueError: If the collection does not exist.
        RuntimeError: If the collection has no GROUP child collection.
    """
    collection = collection_resolver.get_by_id(session=session, collection_id=collection_id)
    if collection is None:
        raise ValueError(f"Collection with id {collection_id} not found.")
    children = collection_resolver.get_all_by_parent(
        session=session, parent_collection_id=collection_id, name=None
    )
    for child in children:
        if child.sample_type == SampleType.GROUP:
            return _Target(
                name=collection.name,
                dataset_id=collection.dataset_id,
                group_collection_id=child.collection_id,
            )
    raise RuntimeError(
        f"Dataset '{collection.name}' has no group collection. It was not created with "
        "`McapDataset.create`."
    )


def _component_collection_ids(session: Session, group_collection_id: UUID) -> dict[str, UUID]:
    """Look up each component once so indexing does not re-query the group schema."""
    components = collection_resolver.get_group_components(
        session=session, parent_collection_id=group_collection_id
    )
    return {name: collection.collection_id for name, collection in components.items()}


def _existing_uris(session: Session, dataset_id: UUID) -> set[str]:
    """Return the URIs of recordings already indexed into the dataset."""
    recordings = recording_resolver.get_all_by_dataset_id(session=session, dataset_id=dataset_id)
    return {recording.uri for recording in recordings}


def _require_new_recording(mcap_path: str, seen_uris: set[str], seen_file_names: set[str]) -> None:
    """Reject a URI or file name that is already indexed, and reserve the URI.

    The URI set starts with recordings already in the dataset and grows with each path
    this call attempts, so a repeated path is rejected before the file is read again.
    The file-name set grows only after a recording is indexed.

    Raises:
        AlreadyPresentInputFileError: If the URI or the file name is already indexed.
    """
    file_name = _file_name(mcap_path)
    if mcap_path in seen_uris:
        raise AlreadyPresentInputFileError()
    if file_name in seen_file_names:
        logger.info(
            "Skipping '%s': a recording named '%s' is already indexed.",
            mcap_path,
            file_name,
        )
        raise AlreadyPresentInputFileError()
    seen_uris.add(mcap_path)


def _file_name(uri: str) -> str:
    """Return the last path component of a local path or URI."""
    normalized = uri.replace("\\", "/").rstrip("/")
    return normalized.rsplit("/", maxsplit=1)[-1]
