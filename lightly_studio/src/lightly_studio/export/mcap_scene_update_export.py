"""Writes and uploads SceneUpdate annotation files for one or many sequences."""

from __future__ import annotations

import re
from collections.abc import Sequence
from pathlib import Path
from uuid import UUID

import fsspec
from fsspec.implementations.local import LocalFileSystem
from mcap.exceptions import McapError
from sqlmodel import Session

from lightly_studio.core.mcap import annotation_mcap, write_scene_update_mcap
from lightly_studio.core.mcap.errors import McapAccessError
from lightly_studio.errors import ExportError
from lightly_studio.export import lightly_metadata, mcap_sequence_messages
from lightly_studio.export.frame_marker import FrameMarker
from lightly_studio.models.recording import RecordingTable
from lightly_studio.resolvers import (
    annotation_resolver,
    mcap_group_sequence_resolver,
    recording_resolver,
)
from lightly_studio.services.recording_service import reader_cache

# A recording in the `recordings` folder of an S3 bucket, e.g.
# `s3://bucket/recordings/run_1/foo.mcap` has bucket `s3://bucket` and folder `run_1/`.
_S3_RECORDING_URI_PATTERN = re.compile(
    r"^(?P<bucket>s3://[^/]+)/recordings/(?P<folder>(?:[^/]+/)*)[^/]+$"
)
_LABELS_FOLDER = "labels"
# Characters that change how fsspec parses a URI: `/` adds folders, `?` and `#` start a query
# or a fragment, and `::` chains file systems.
_UNSAFE_FOLDER_NAME_PATTERN = re.compile(r"[/?#]|::")


def common_reference_frame_ids(session: Session, sequence_ids: Sequence[UUID]) -> list[str]:
    """Returns the reference frames every sequence's recording has in common.

    Args:
        session: The database session.
        sequence_ids: The sequences to intersect. An empty sequence gives `[]`.

    Returns:
        The frames of the first sequence's recording that every other recording also
        has, kept in the first recording's order.
    """
    if not sequence_ids:
        return []
    frame_lists = [
        _sequence_recording(session=session, sequence_id=sequence_id).reference_frame_ids
        for sequence_id in sequence_ids
    ]
    first_frame_ids, other_frame_sets = frame_lists[0], [set(frames) for frames in frame_lists[1:]]
    return [
        frame_id
        for frame_id in first_frame_ids
        if all(frame_id in frame_set for frame_set in other_frame_sets)
    ]


def export_frame_ids(
    session: Session, sequence_ids: Sequence[UUID], annotation_collection_id: UUID
) -> list[str]:
    """Returns the coordinate frames the cuboids of the sequences can be exported in.

    The frames the cuboids are stored in come first, ordered by cuboid count
    descending, then by name. They need no transform. The common reference frames
    that are not listed yet come next, in the order of `common_reference_frame_ids`.

    Args:
        session: The database session.
        sequence_ids: The sequences to export. An empty sequence gives `[]`.
        annotation_collection_id: The annotation source to export cuboids from. Only
            its cuboids are counted.

    Returns:
        The frame IDs, without duplicates and without empty IDs.
    """
    stored_frame_ids = annotation_resolver.get_cuboid_frame_ids_by_sequence_ids(
        session=session,
        sequence_ids=sequence_ids,
        annotation_collection_id=annotation_collection_id,
    )
    reference_frame_ids = common_reference_frame_ids(session=session, sequence_ids=sequence_ids)
    return stored_frame_ids + [
        frame_id for frame_id in reference_frame_ids if frame_id not in stored_frame_ids
    ]


def write_annotation_files(  # noqa: PLR0913
    session: Session,
    sequence_ids: Sequence[UUID],
    annotation_collection_id: UUID,
    target_frame_id: str,
    local_dir: Path,
    topic: str = annotation_mcap.DEFAULT_SCENE_UPDATE_TOPIC,
    suffix: str = annotation_mcap.DEFAULT_ANNOTATION_MCAP_SUFFIX,
    frame_marker: FrameMarker | None = None,
) -> list[Path]:
    """Writes one SceneUpdate annotation file per sequence into `local_dir`.

    Each file has the metadata records of its recording, then a `lightly_metadata`
    record with the names and IDs of the dataset and the annotation source.

    Every file name is checked for clashes before anything is written. A later
    failure, e.g. a missing transform in the second sequence, leaves the files of the
    sequences before it in `local_dir`.

    Args:
        session: The database session.
        sequence_ids: The sequences to export. Must not be empty.
        annotation_collection_id: The annotation source to export cuboids from.
        target_frame_id: The coordinate frame every cuboid is mapped into.
        local_dir: The directory to write the annotation files into. Must already exist.
        topic: The topic to write the SceneUpdate messages on.
        suffix: Inserted before the `.mcap` extension of the source recording's name.
        frame_marker: Adds extra frame tags, decides per frame whether its cuboids are
            written, and adds extra metadata records after the `lightly_metadata` record.
            `None` changes nothing.

    Returns:
        The written file paths, in `sequence_ids` order.

    Raises:
        ExportError: If `sequence_ids` is empty, a sequence has no recording, two
            sequences would write to the same file name, the annotation source does not
            exist, the metadata of a recording cannot be read, or the cuboids of a
            sequence cannot be exported.
    """
    if not sequence_ids:
        raise ExportError("No sequences to export.")
    recordings = [
        _sequence_recording(session=session, sequence_id=sequence_id)
        for sequence_id in sequence_ids
    ]
    file_names = [
        annotation_mcap.annotation_mcap_file_name(recording_uri=recording.uri, suffix=suffix)
        for recording in recordings
    ]
    _check_no_name_clash(sequence_ids=sequence_ids, file_names=file_names)
    lightly_record = lightly_metadata.lightly_metadata_record(
        session=session, annotation_collection_id=annotation_collection_id
    )

    return [
        _write_annotation_file(
            session=session,
            sequence_id=sequence_id,
            recording=recording,
            annotation_collection_id=annotation_collection_id,
            target_frame_id=target_frame_id,
            local_path=local_dir / file_name,
            topic=topic,
            frame_marker=frame_marker,
            lightly_record=lightly_record,
        )
        for sequence_id, recording, file_name in zip(sequence_ids, recordings, file_names)
    ]


def label_uris(
    session: Session, sequence_ids: Sequence[UUID], suffix: str, dataset_name: str | None
) -> list[str]:
    """Returns the URI of the label file of each sequence, next to its recording's path.

    The label file mirrors the recording's path in the `labels` folder of the same
    bucket: `s3://bucket/recordings/run_1/foo.mcap` gives
    `s3://bucket/labels/run_1/foo{suffix}.mcap`. With a dataset name, the files go into
    a folder with that name in the `labels` folder:
    `s3://bucket/labels/{dataset_name}/run_1/foo{suffix}.mcap`.

    Args:
        session: The database session.
        sequence_ids: The sequences to export.
        suffix: Inserted before the `.mcap` extension of the recording's file name.
        dataset_name: The name of the folder after `labels/`, or `None` for no folder.

    Returns:
        The label file URIs, in `sequence_ids` order.

    Raises:
        ExportError: If a sequence has no recording, a recording is not in the
            `recordings` folder of an S3 bucket, or the dataset name is empty or contains
            `/`, `?`, `#`, or `::`.
    """
    return [
        _label_uri(
            recording_uri=_sequence_recording(session=session, sequence_id=sequence_id).uri,
            suffix=suffix,
            dataset_name=dataset_name,
        )
        for sequence_id in sequence_ids
    ]


def upload(local_paths: Sequence[Path], output_dir: str) -> list[str]:
    """Uploads local files to a local or remote directory, never overwriting one.

    Args:
        local_paths: The local files to upload.
        output_dir: The destination directory, with or without a trailing slash. Any
            fsspec protocol works, e.g. a local path or `s3://bucket/prefix`.

    Returns:
        The destination URIs, in `local_paths` order.

    Raises:
        ExportError: If a destination has another protocol than `output_dir`, e.g. for
            `s3://` without a bucket, or any destination already exists. Nothing is
            uploaded then. A missing local `output_dir` is created after these checks
            pass. Also raised if a destination cannot be checked or written. The files
            uploaded before a failed write are removed again, so a retry does not fail
            on them. The error names any file that cannot be removed.
    """
    prefix = output_dir.rstrip("/")
    destinations = [f"{prefix}/{local_path.name}" for local_path in local_paths]
    _check_same_protocol(output_dir=output_dir, destinations=destinations)
    upload_to_destinations(local_paths=local_paths, destinations=destinations)
    return destinations


def upload_to_destinations(local_paths: Sequence[Path], destinations: Sequence[str]) -> None:
    """Uploads each local file to its own destination URI, never overwriting one.

    Args:
        local_paths: The local files to upload.
        destinations: The destination URI of each local file, in `local_paths` order.
            Any fsspec protocol works, e.g. a local path or `s3://bucket/key`.

    Raises:
        ExportError: If any destination already exists. Nothing is uploaded then.
            Missing local parent folders are created after this check passes. Also
            raised if a destination cannot be checked or written. The files uploaded
            before a failed write are removed again, so a retry does not fail on them.
            The error names any file that cannot be removed.
    """
    existing = [destination for destination in destinations if _destination_exists(destination)]
    if existing:
        raise ExportError(f"Destination(s) already exist: {', '.join(existing)}")

    _create_local_parent_dirs(destinations=destinations)
    for index, (local_path, destination) in enumerate(zip(local_paths, destinations)):
        try:
            _put_file(local_path=local_path, destination=destination)
        except ExportError as error:
            # The failed destination may hold a partial file, so it is removed too.
            leftovers = _remove_destinations(destinations=destinations[: index + 1])
            if leftovers:
                raise ExportError(
                    f"{error} These files could not be removed and must be deleted by "
                    f"hand: {', '.join(leftovers)}"
                ) from error
            raise


def _sequence_recording(session: Session, sequence_id: UUID) -> RecordingTable:
    """Returns the recording of an MCAP sequence.

    Raises:
        ExportError: If the sequence has no MCAP recording.
    """
    mcap_sequence = mcap_group_sequence_resolver.get_by_id(session=session, sample_id=sequence_id)
    if mcap_sequence is None:
        raise ExportError(f"Sequence {sequence_id} has no MCAP recording.")
    recording = recording_resolver.get_by_id(
        session=session, recording_id=mcap_sequence.recording_id
    )
    if recording is None:
        raise ExportError(f"Recording {mcap_sequence.recording_id} not found.")
    return recording


def _label_uri(recording_uri: str, suffix: str, dataset_name: str | None) -> str:
    """Returns the label file URI that mirrors a recording in the `labels` folder.

    Raises:
        ExportError: If the recording is not in the `recordings` folder of an S3 bucket,
            or the dataset name is not a safe folder name.
    """
    match = _S3_RECORDING_URI_PATTERN.match(recording_uri)
    if match is None:
        raise ExportError(
            f"Cannot use the recording path of {recording_uri}: the recording is not in the "
            "'recordings' folder of an S3 bucket."
        )
    file_name = annotation_mcap.annotation_mcap_file_name(
        recording_uri=recording_uri, suffix=suffix
    )
    labels_folder = (
        _LABELS_FOLDER
        if dataset_name is None
        else f"{_LABELS_FOLDER}/{_dataset_folder_name(dataset_name=dataset_name)}"
    )
    return f"{match['bucket']}/{labels_folder}/{match['folder']}{file_name}"


def _dataset_folder_name(dataset_name: str) -> str:
    """Returns the dataset name if it is safe to use as one folder of a URI.

    Raises:
        ExportError: If the name is empty or contains `/`, `?`, `#`, or `::`.
    """
    if not dataset_name or _UNSAFE_FOLDER_NAME_PATTERN.search(dataset_name):
        raise ExportError(
            f"Cannot use the dataset name '{dataset_name}' as a folder name. The name must not "
            "be empty or contain '/', '?', '#', or '::'."
        )
    return dataset_name


def _check_no_name_clash(sequence_ids: Sequence[UUID], file_names: Sequence[str]) -> None:
    """Raises `ExportError` naming the first two sequences that share a file name."""
    sequence_id_by_file_name: dict[str, UUID] = {}
    for sequence_id, file_name in zip(sequence_ids, file_names):
        clashing_sequence_id = sequence_id_by_file_name.get(file_name)
        if clashing_sequence_id is not None:
            raise ExportError(
                f"Sequences {clashing_sequence_id} and {sequence_id} both map to file name "
                f"'{file_name}'."
            )
        sequence_id_by_file_name[file_name] = sequence_id


def _write_annotation_file(  # noqa: PLR0913
    session: Session,
    sequence_id: UUID,
    recording: RecordingTable,
    annotation_collection_id: UUID,
    target_frame_id: str,
    local_path: Path,
    topic: str,
    frame_marker: FrameMarker | None,
    lightly_record: tuple[str, dict[str, str]],
) -> Path:
    """Writes one sequence's SceneUpdate annotation file to `local_path`."""
    messages = mcap_sequence_messages.build_sequence_messages(
        session=session,
        recording=recording,
        sequence_id=sequence_id,
        cuboids=mcap_sequence_messages.CuboidExportOptions(
            annotation_collection_id=annotation_collection_id,
            target_frame_id=target_frame_id,
        ),
        frame_marker=frame_marker,
    )
    try:
        with reader_cache.borrow_reader(uri=recording.uri) as reader:
            recording_records = reader.get_metadata_records()
    except (OSError, McapError, McapAccessError) as e:
        raise ExportError(f"Cannot read the metadata of recording {recording.uri}: {e}") from e
    metadata_records = [*recording_records, lightly_record]
    if frame_marker is not None:
        metadata_records = [
            *metadata_records,
            *frame_marker.metadata_records(session=session, sequence_id=sequence_id),
        ]
    with local_path.open("wb") as output:
        write_scene_update_mcap.write_scene_update_mcap(
            output=output,
            messages=messages,
            frame_id=target_frame_id,
            topic=topic,
            metadata_records=metadata_records,
        )
    return local_path


def _check_same_protocol(output_dir: str, destinations: Sequence[str]) -> None:
    """Raises `ExportError` if a destination resolves to another filesystem.

    For example, `"s3://"` has no bucket: its destinations start with `s3:/`, which
    fsspec resolves to the local filesystem.
    """
    protocol = fsspec.utils.get_protocol(output_dir)
    for destination in destinations:
        if fsspec.utils.get_protocol(destination) != protocol:
            raise ExportError(
                f"Cannot write {destination}: the output folder {output_dir} is not valid."
            )


def _put_file(local_path: Path, destination: str) -> None:
    """Uploads one local file to a local or remote destination URI.

    Raises:
        ExportError: If the destination cannot be written.
    """
    try:
        fs, fs_path = fsspec.core.url_to_fs(url=destination)
        fs.put_file(str(local_path), fs_path)
    except OSError as e:
        raise ExportError(f"Cannot write {destination}: {e}") from e


def _create_local_parent_dirs(destinations: Sequence[str]) -> None:
    """Creates the missing parent folders of the destinations, only on the local filesystem.

    Other filesystems are left alone: S3 needs no folders, and `makedirs` of s3fs can
    try to create buckets.
    """
    for destination in destinations:
        fs, fs_path = fsspec.core.url_to_fs(url=destination)
        if isinstance(fs, LocalFileSystem):
            fs.makedirs(str(Path(fs_path).parent), exist_ok=True)


def _destination_exists(destination: str) -> bool:
    """Returns whether a local or remote destination URI already exists.

    Raises:
        ExportError: If the destination cannot be checked.
    """
    try:
        fs, fs_path = fsspec.core.url_to_fs(url=destination)
        return bool(fs.exists(fs_path))
    except OSError as e:
        raise ExportError(f"Cannot check whether {destination} exists: {e}") from e


def _remove_destinations(destinations: Sequence[str]) -> list[str]:
    """Removes uploaded destinations and returns the ones that could not be removed.

    A destination that does not exist counts as removed.
    """
    leftovers = []
    for destination in destinations:
        fs, fs_path = fsspec.core.url_to_fs(url=destination)
        try:
            fs.rm_file(fs_path)
        except FileNotFoundError:
            pass
        except OSError:
            leftovers.append(destination)
    return leftovers
