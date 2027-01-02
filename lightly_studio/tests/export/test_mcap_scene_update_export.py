from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from uuid import UUID, uuid4

import fsspec
import pytest
from fsspec.implementations.memory import MemoryFileSystem
from mcap.reader import make_reader
from mcap_ros2.decoder import DecoderFactory
from pytest_mock import MockerFixture
from sqlmodel import Session

from lightly_studio.core.mcap import add_labels
from lightly_studio.core.mcap.annotation_mcap import DEFAULT_SCENE_UPDATE_TOPIC
from lightly_studio.core.mcap.type_definitions import SceneUpdateLabels
from lightly_studio.database import db_manager
from lightly_studio.errors import ExportError
from lightly_studio.export import mcap_scene_update_export
from lightly_studio.export.frame_marker import FrameMarks
from lightly_studio.models.collection import SampleType
from lightly_studio.resolvers import recording_resolver
from tests.core.mcap import attribute_helpers, helpers
from tests.export import mcap_helpers
from tests.export.helpers import FakeFrameMarker
from tests.helpers_resolvers import create_collection

METADATA_RECORDS = (("rosbag2", {"serialized_metadata": "x"}),)


@pytest.fixture(autouse=True)
def _clear_memory_fs() -> Iterator[None]:
    """Clears the fsspec in-memory filesystem before and after each test."""
    fsspec.filesystem("memory").store.clear()
    yield
    fsspec.filesystem("memory").store.clear()


@pytest.mark.usefixtures("patch_collection")
def test_common_reference_frame_ids(tmp_path: Path) -> None:
    _, sequence_a, _ = mcap_helpers.index_recording(
        tmp_path=tmp_path / "a", metadata_records=METADATA_RECORDS, dataset_name="perception_a"
    )
    _, sequence_b, _ = mcap_helpers.index_recording(
        tmp_path=tmp_path / "b", metadata_records=METADATA_RECORDS, dataset_name="perception_b"
    )
    session = db_manager.persistent_session()
    recording_a = recording_resolver.get_by_id(
        session=session, recording_id=sequence_a.recording_id
    )
    recording_b = recording_resolver.get_by_id(
        session=session, recording_id=sequence_b.recording_id
    )
    assert recording_a is not None
    assert recording_b is not None
    recording_a.reference_frame_ids = ["map", "base_link"]
    recording_b.reference_frame_ids = ["base_link", "map", "x"]
    session.add(recording_a)
    session.add(recording_b)
    session.commit()

    result = mcap_scene_update_export.common_reference_frame_ids(
        session=session, sequence_ids=[sequence_a.sample_id, sequence_b.sample_id]
    )

    assert result == ["map", "base_link"]


def test_common_reference_frame_ids__empty_input(db_session: Session) -> None:
    result = mcap_scene_update_export.common_reference_frame_ids(
        session=db_session, sequence_ids=[]
    )

    assert result == []


@pytest.mark.usefixtures("patch_collection")
def test_export_frame_ids(tmp_path: Path) -> None:
    dataset, sequence, _ = mcap_helpers.index_recording(
        tmp_path=tmp_path, metadata_records=METADATA_RECORDS
    )
    timestamp_ns = helpers.LIDAR_LOG_TIMES_NS[0]
    add_labels.write_sequence_labels(
        dataset=dataset,
        sequence=sequence,
        annotation_mcap_uri="memory://ground_truth_labeled.mcap",
        messages=[
            (
                timestamp_ns,
                SceneUpdateLabels(
                    cuboids=(
                        mcap_helpers.cuboid(timestamp_ns=timestamp_ns, track_id=7, frame_id="odom"),
                    )
                ),
            )
        ],
    )
    session = db_manager.persistent_session()
    _set_reference_frame_ids(
        session=session, recording_id=sequence.recording_id, frame_ids=["base_link"]
    )

    ground_truth = mcap_helpers.annotation_collection(
        session=session, dataset=dataset, name=add_labels.DEFAULT_ANNOTATION_SOURCE
    )

    result = mcap_scene_update_export.export_frame_ids(
        session=session,
        sequence_ids=[sequence.sample_id],
        annotation_collection_id=ground_truth.collection_id,
    )

    assert result == ["odom", "base_link"]


@pytest.mark.usefixtures("patch_collection")
def test_export_frame_ids__ordered_by_cuboid_count(tmp_path: Path) -> None:
    dataset, sequence, _ = mcap_helpers.index_recording(
        tmp_path=tmp_path, metadata_records=METADATA_RECORDS
    )
    first_ns, second_ns = helpers.LIDAR_LOG_TIMES_NS
    add_labels.write_sequence_labels(
        dataset=dataset,
        sequence=sequence,
        annotation_mcap_uri="memory://ground_truth_labeled.mcap",
        messages=[
            (
                first_ns,
                SceneUpdateLabels(
                    cuboids=(
                        mcap_helpers.cuboid(timestamp_ns=first_ns, track_id=7, frame_id="odom"),
                        mcap_helpers.cuboid(
                            timestamp_ns=first_ns, track_id=8, frame_id="base_link"
                        ),
                    )
                ),
            ),
            (
                second_ns,
                SceneUpdateLabels(
                    cuboids=(
                        mcap_helpers.cuboid(
                            timestamp_ns=second_ns, track_id=8, frame_id="base_link"
                        ),
                    )
                ),
            ),
        ],
    )
    session = db_manager.persistent_session()
    _set_reference_frame_ids(
        session=session, recording_id=sequence.recording_id, frame_ids=["map", "base_link"]
    )

    ground_truth = mcap_helpers.annotation_collection(
        session=session, dataset=dataset, name=add_labels.DEFAULT_ANNOTATION_SOURCE
    )

    result = mcap_scene_update_export.export_frame_ids(
        session=session,
        sequence_ids=[sequence.sample_id],
        annotation_collection_id=ground_truth.collection_id,
    )

    # 2 cuboids in "base_link", 1 in "odom", then the reference frames not listed yet.
    assert result == ["base_link", "odom", "map"]


@pytest.mark.usefixtures("patch_collection")
def test_export_frame_ids__no_cuboids(tmp_path: Path) -> None:
    _, sequence, _ = mcap_helpers.index_recording(
        tmp_path=tmp_path, metadata_records=METADATA_RECORDS
    )
    session = db_manager.persistent_session()
    _set_reference_frame_ids(
        session=session, recording_id=sequence.recording_id, frame_ids=["map", "base_link"]
    )

    result = mcap_scene_update_export.export_frame_ids(
        session=session, sequence_ids=[sequence.sample_id], annotation_collection_id=uuid4()
    )

    assert result == ["map", "base_link"]


@pytest.mark.usefixtures("patch_collection")
def test_write_annotation_files__one_file_per_sequence(tmp_path: Path) -> None:
    dataset, sequence, _ = mcap_helpers.index_recording(
        tmp_path=tmp_path, metadata_records=METADATA_RECORDS, dataset_name="perception"
    )
    session = db_manager.persistent_session()
    timestamp_ns = helpers.LIDAR_LOG_TIMES_NS[0]
    add_labels.write_sequence_labels(
        dataset=dataset,
        sequence=sequence,
        annotation_mcap_uri="memory://ground_truth_labeled.mcap",
        messages=[
            (
                timestamp_ns,
                SceneUpdateLabels(
                    cuboids=(mcap_helpers.cuboid(timestamp_ns=timestamp_ns, track_id=7),)
                ),
            )
        ],
    )
    ground_truth = mcap_helpers.annotation_collection(
        session=session, dataset=dataset, name=add_labels.DEFAULT_ANNOTATION_SOURCE
    )
    local_dir = tmp_path / "out"
    local_dir.mkdir()

    result = mcap_scene_update_export.write_annotation_files(
        session=session,
        sequence_ids=[sequence.sample_id],
        annotation_collection_id=ground_truth.collection_id,
        target_frame_id="odom",
        local_dir=local_dir,
    )

    assert result == [local_dir / "recording_labeled.mcap"]
    messages = add_labels.read_scene_updates(str(result[0]), DEFAULT_SCENE_UPDATE_TOPIC)
    assert len(messages) == 2

    with result[0].open("rb") as stream:
        reader = make_reader(stream)
        records = [(record.name, dict(record.metadata)) for record in reader.iter_metadata()]
    assert records == [
        *METADATA_RECORDS,
        (
            "lightly_metadata",
            {
                "dataset_name": "perception",
                "dataset_id": str(dataset.dataset_id),
                "annotation_source_name": add_labels.DEFAULT_ANNOTATION_SOURCE,
                "annotation_source_id": str(ground_truth.collection_id),
            },
        ),
    ]


@pytest.mark.usefixtures("patch_collection")
def test_write_annotation_files__frame_marker_records_and_marks(
    tmp_path: Path,
) -> None:
    dataset, sequence, _ = mcap_helpers.index_recording(
        tmp_path=tmp_path, metadata_records=METADATA_RECORDS
    )
    session = db_manager.persistent_session()
    first_ns, second_ns = helpers.LIDAR_LOG_TIMES_NS
    add_labels.write_sequence_labels(
        dataset=dataset,
        sequence=sequence,
        annotation_mcap_uri="memory://marker_labeled.mcap",
        messages=[
            (
                first_ns,
                SceneUpdateLabels(
                    cuboids=(mcap_helpers.cuboid(timestamp_ns=first_ns, track_id=7),)
                ),
            ),
            (
                second_ns,
                SceneUpdateLabels(
                    cuboids=(mcap_helpers.cuboid(timestamp_ns=second_ns, track_id=7),)
                ),
            ),
        ],
    )
    ground_truth = mcap_helpers.annotation_collection(
        session=session, dataset=dataset, name=add_labels.DEFAULT_ANNOTATION_SOURCE
    )
    local_dir = tmp_path / "out"
    local_dir.mkdir()
    marker = FakeFrameMarker(
        marks_by_index={0: FrameMarks(extra_tags=("m",), writes_cuboids=False)},
        records=[("extra", {"k": "v"})],
    )

    result = mcap_scene_update_export.write_annotation_files(
        session=session,
        sequence_ids=[sequence.sample_id],
        annotation_collection_id=ground_truth.collection_id,
        target_frame_id="odom",
        local_dir=local_dir,
        frame_marker=marker,
    )

    with result[0].open("rb") as stream:
        reader = make_reader(stream)
        records = [(record.name, dict(record.metadata)) for record in reader.iter_metadata()]
    assert [name for name, _ in records] == [
        *(name for name, _ in METADATA_RECORDS),
        "lightly_metadata",
        "extra",
    ]
    assert records[-1] == ("extra", {"k": "v"})
    messages = add_labels.read_scene_updates(str(result[0]), DEFAULT_SCENE_UPDATE_TOPIC)
    assert len(messages) == 2
    _, labels_0 = messages[0]
    assert labels_0.cuboids == ()
    assert labels_0.frame_tags is not None
    assert labels_0.frame_tags.tags == ("m",)
    assert len(messages[1][1].cuboids) == 1


@pytest.mark.usefixtures("patch_collection")
def test_write_annotation_files__frame_marker_none_unchanged(
    tmp_path: Path,
) -> None:
    dataset, sequence, _ = mcap_helpers.index_recording(
        tmp_path=tmp_path, metadata_records=METADATA_RECORDS
    )
    session = db_manager.persistent_session()
    timestamp_ns = helpers.LIDAR_LOG_TIMES_NS[0]
    add_labels.write_sequence_labels(
        dataset=dataset,
        sequence=sequence,
        annotation_mcap_uri="memory://marker_none_labeled.mcap",
        messages=[
            (
                timestamp_ns,
                SceneUpdateLabels(
                    cuboids=(mcap_helpers.cuboid(timestamp_ns=timestamp_ns, track_id=7),)
                ),
            )
        ],
    )
    ground_truth = mcap_helpers.annotation_collection(
        session=session, dataset=dataset, name=add_labels.DEFAULT_ANNOTATION_SOURCE
    )
    without_argument_dir = tmp_path / "without_argument"
    with_none_dir = tmp_path / "with_none"
    without_argument_dir.mkdir()
    with_none_dir.mkdir()

    without_argument = mcap_scene_update_export.write_annotation_files(
        session=session,
        sequence_ids=[sequence.sample_id],
        annotation_collection_id=ground_truth.collection_id,
        target_frame_id="odom",
        local_dir=without_argument_dir,
    )
    with_none = mcap_scene_update_export.write_annotation_files(
        session=session,
        sequence_ids=[sequence.sample_id],
        annotation_collection_id=ground_truth.collection_id,
        target_frame_id="odom",
        local_dir=with_none_dir,
        frame_marker=None,
    )

    assert with_none[0].read_bytes() == without_argument[0].read_bytes()


@pytest.mark.usefixtures("patch_collection")
def test_write_annotation_files__attribute_values(tmp_path: Path) -> None:
    dataset, sequence, _ = mcap_helpers.index_recording(
        tmp_path=tmp_path,
        base_link_poses=(
            (1_000_000_000, (10.0, 0.0, 0.0)),
            (1_300_000_000, (10.0, 0.0, 0.0)),
        ),
    )
    session = db_manager.persistent_session()
    attribute_helpers.add_attribute(
        session=session, dataset_id=dataset.dataset_id, name="parked", option_names=["yes", "no"]
    )
    attribute_helpers.add_attribute(
        session=session,
        dataset_id=dataset.dataset_id,
        name="visibility",
        option_names=["fair", "good"],
    )
    attribute_helpers.add_attribute(
        session=session, dataset_id=dataset.dataset_id, name="towed", option_names=["yes", "no"]
    )
    first_ns, second_ns = helpers.LIDAR_LOG_TIMES_NS
    first_cuboid = mcap_helpers.cuboid(
        timestamp_ns=first_ns, track_id=7, frame_id=helpers.BASE_FRAME_ID
    )
    second_cuboid = mcap_helpers.cuboid(
        timestamp_ns=second_ns, track_id=7, frame_id=helpers.BASE_FRAME_ID, interpolated=True
    )
    add_labels.write_sequence_labels(
        dataset=dataset,
        sequence=sequence,
        annotation_mcap_uri="memory://attributes_labeled.mcap",
        messages=attribute_helpers.messages(
            replace(first_cuboid, attributes=(("parked", "yes"), ("visibility", "fair"))),
            replace(second_cuboid, attributes=(("visibility", "good"),)),
        ),
    )
    ground_truth = mcap_helpers.annotation_collection(
        session=session, dataset=dataset, name=add_labels.DEFAULT_ANNOTATION_SOURCE
    )
    local_dir = tmp_path / "out"
    local_dir.mkdir()

    # The export maps the cuboids from the frame `base_link` to the frame `map`.
    result = mcap_scene_update_export.write_annotation_files(
        session=session,
        sequence_ids=[sequence.sample_id],
        annotation_collection_id=ground_truth.collection_id,
        target_frame_id=helpers.WORLD_FRAME_ID,
        local_dir=local_dir,
    )

    with result[0].open("rb") as stream:
        reader = make_reader(stream, decoder_factories=[DecoderFactory()])
        first_metadata, second_metadata = [
            [(entry.key, entry.value) for entry in entity.metadata]
            for _, _, _, message in reader.iter_decoded_messages()
            for entity in message.entities
            if entity.cubes
        ]
    # The attribute `towed` has no value, so it has no entry.
    assert first_metadata == [
        ("class", "truck"),
        ("track_id", "1"),
        ("parent_track_id", ""),
        ("interpolated", "false"),
        ("attribute.parked", "yes"),
        ("attribute.visibility", "fair"),
    ]
    assert second_metadata == [
        ("class", "truck"),
        ("track_id", "1"),
        ("parent_track_id", ""),
        ("interpolated", "true"),
        ("attribute.parked", "yes"),
        ("attribute.visibility", "good"),
    ]


@pytest.mark.usefixtures("patch_collection")
def test_write_annotation_files__no_attributes(tmp_path: Path) -> None:
    dataset, sequence, _ = mcap_helpers.index_recording(tmp_path=tmp_path)
    session = db_manager.persistent_session()
    timestamp_ns = helpers.LIDAR_LOG_TIMES_NS[0]
    add_labels.write_sequence_labels(
        dataset=dataset,
        sequence=sequence,
        annotation_mcap_uri="memory://no_attributes_labeled.mcap",
        messages=[
            (
                timestamp_ns,
                SceneUpdateLabels(
                    cuboids=(mcap_helpers.cuboid(timestamp_ns=timestamp_ns, track_id=7),)
                ),
            )
        ],
    )
    ground_truth = mcap_helpers.annotation_collection(
        session=session, dataset=dataset, name=add_labels.DEFAULT_ANNOTATION_SOURCE
    )
    local_dir = tmp_path / "out"
    local_dir.mkdir()

    result = mcap_scene_update_export.write_annotation_files(
        session=session,
        sequence_ids=[sequence.sample_id],
        annotation_collection_id=ground_truth.collection_id,
        target_frame_id="odom",
        local_dir=local_dir,
    )

    with result[0].open("rb") as stream:
        reader = make_reader(stream, decoder_factories=[DecoderFactory()])
        assert [
            [entry.key for entry in entity.metadata]
            for _, _, _, message in reader.iter_decoded_messages()
            for entity in message.entities
            if entity.cubes
        ] == [["class", "track_id", "parent_track_id", "interpolated"]]


def test_write_annotation_files__no_sequences_fails(db_session: Session, tmp_path: Path) -> None:
    with pytest.raises(ExportError, match=r"No sequences to export\."):
        mcap_scene_update_export.write_annotation_files(
            session=db_session,
            sequence_ids=[],
            annotation_collection_id=uuid4(),
            target_frame_id="odom",
            local_dir=tmp_path,
        )


@pytest.mark.usefixtures("patch_collection")
def test_write_annotation_files__name_clash_fails(tmp_path: Path) -> None:
    session = db_manager.persistent_session()
    _, sequence_a, _ = mcap_helpers.index_recording(
        tmp_path=tmp_path / "a", metadata_records=METADATA_RECORDS, dataset_name="perception_a"
    )
    _, sequence_b, _ = mcap_helpers.index_recording(
        tmp_path=tmp_path / "b", metadata_records=METADATA_RECORDS, dataset_name="perception_b"
    )
    local_dir = tmp_path / "out"
    local_dir.mkdir()

    # The name clash is found before any sequence is read, so a made-up annotation
    # collection id is enough; `build_sequence_messages` is never called.
    with pytest.raises(ExportError, match=r"recording_labeled\.mcap"):
        mcap_scene_update_export.write_annotation_files(
            session=session,
            sequence_ids=[sequence_a.sample_id, sequence_b.sample_id],
            annotation_collection_id=uuid4(),
            target_frame_id="odom",
            local_dir=local_dir,
        )

    assert list(local_dir.iterdir()) == []


@pytest.mark.usefixtures("patch_collection")
def test_write_annotation_files__missing_recording_file_fails(tmp_path: Path) -> None:
    dataset, sequence, _ = mcap_helpers.index_recording(
        tmp_path=tmp_path, metadata_records=METADATA_RECORDS
    )
    session = db_manager.persistent_session()
    recording = recording_resolver.get_by_id(session=session, recording_id=sequence.recording_id)
    assert recording is not None
    missing_uri = str(tmp_path / "missing.mcap")
    recording.uri = missing_uri
    session.add(recording)
    session.commit()
    annotation_collection = create_collection(
        session=session,
        collection_name="ground_truth",
        parent_collection_id=dataset.group_dataset.collection_id,
        sample_type=SampleType.ANNOTATION,
    )
    local_dir = tmp_path / "out"
    local_dir.mkdir()

    # The sequence has no cuboids, so only the metadata read opens the recording.
    with pytest.raises(ExportError, match=re.escape(missing_uri)):
        mcap_scene_update_export.write_annotation_files(
            session=session,
            sequence_ids=[sequence.sample_id],
            annotation_collection_id=annotation_collection.collection_id,
            target_frame_id="odom",
            local_dir=local_dir,
        )


@pytest.mark.parametrize(
    ("recording_uri", "suffix", "expected"),
    [
        (
            "s3://test/recordings/recordingId=rec_1/auto-upload/bag_0/bag_0_0.mcap",
            "",
            "s3://test/labels/recordingId=rec_1/auto-upload/bag_0/bag_0_0.mcap",
        ),
        ("s3://bucket/recordings/foo.mcap", "_labeled", "s3://bucket/labels/foo_labeled.mcap"),
    ],
)
@pytest.mark.usefixtures("patch_collection")
def test_label_uris(tmp_path: Path, recording_uri: str, suffix: str, expected: str) -> None:
    _, sequence, _ = mcap_helpers.index_recording(
        tmp_path=tmp_path, metadata_records=METADATA_RECORDS
    )
    session = db_manager.persistent_session()
    _set_recording_uri(session=session, recording_id=sequence.recording_id, uri=recording_uri)

    result = mcap_scene_update_export.label_uris(
        session=session, sequence_ids=[sequence.sample_id], suffix=suffix, dataset_name=None
    )

    assert result == [expected]


@pytest.mark.usefixtures("patch_collection")
def test_label_uris__dataset_folder(tmp_path: Path) -> None:
    _, sequence, _ = mcap_helpers.index_recording(
        tmp_path=tmp_path, metadata_records=METADATA_RECORDS
    )
    session = db_manager.persistent_session()
    _set_recording_uri(
        session=session,
        recording_id=sequence.recording_id,
        uri="s3://bucket/recordings/run_1/foo.mcap",
    )

    result = mcap_scene_update_export.label_uris(
        session=session, sequence_ids=[sequence.sample_id], suffix="", dataset_name="my_dataset"
    )

    assert result == ["s3://bucket/labels/my_dataset/run_1/foo.mcap"]


@pytest.mark.usefixtures("patch_collection")
@pytest.mark.parametrize("dataset_name", ["", "a/b", "a?b", "a#b", "fleet::archive"])
def test_label_uris__unsafe_dataset_name_fails(tmp_path: Path, dataset_name: str) -> None:
    _, sequence, _ = mcap_helpers.index_recording(
        tmp_path=tmp_path, metadata_records=METADATA_RECORDS
    )
    session = db_manager.persistent_session()
    _set_recording_uri(
        session=session,
        recording_id=sequence.recording_id,
        uri="s3://bucket/recordings/run_1/foo.mcap",
    )

    with pytest.raises(ExportError, match=r"as a folder name"):
        mcap_scene_update_export.label_uris(
            session=session,
            sequence_ids=[sequence.sample_id],
            suffix="",
            dataset_name=dataset_name,
        )


@pytest.mark.parametrize(
    "recording_uri",
    [
        "s3://bucket/runs/foo.mcap",
        "s3://bucket/data/recordings/foo.mcap",
        "s3://bucket/recordings/",
        "/local/recordings/foo.mcap",
    ],
)
@pytest.mark.usefixtures("patch_collection")
def test_label_uris__not_in_recordings_folder_fails(tmp_path: Path, recording_uri: str) -> None:
    _, sequence, _ = mcap_helpers.index_recording(
        tmp_path=tmp_path, metadata_records=METADATA_RECORDS
    )
    session = db_manager.persistent_session()
    _set_recording_uri(session=session, recording_id=sequence.recording_id, uri=recording_uri)

    with pytest.raises(ExportError, match=r"'recordings' folder"):
        mcap_scene_update_export.label_uris(
            session=session, sequence_ids=[sequence.sample_id], suffix="", dataset_name=None
        )


def test_upload__writes_to_prefix(tmp_path: Path) -> None:
    local_path = tmp_path / "recording_labeled.mcap"
    local_path.write_bytes(b"mcap-bytes")

    result = mcap_scene_update_export.upload(
        local_paths=[local_path], output_dir="memory://bucket/out"
    )

    assert result == ["memory://bucket/out/recording_labeled.mcap"]
    assert fsspec.filesystem("memory").cat("bucket/out/recording_labeled.mcap") == b"mcap-bytes"


def test_upload__prefix_with_trailing_slash(tmp_path: Path) -> None:
    local_path = tmp_path / "recording_labeled.mcap"
    local_path.write_bytes(b"mcap-bytes")

    result = mcap_scene_update_export.upload(
        local_paths=[local_path], output_dir="memory://bucket/out/"
    )

    assert result == ["memory://bucket/out/recording_labeled.mcap"]


def test_upload__creates_missing_local_dir(tmp_path: Path) -> None:
    local_path = tmp_path / "recording_labeled.mcap"
    local_path.write_bytes(b"mcap-bytes")
    output_dir = tmp_path / "new" / "out"

    result = mcap_scene_update_export.upload(local_paths=[local_path], output_dir=str(output_dir))

    assert result == [f"{output_dir}/recording_labeled.mcap"]
    assert (output_dir / "recording_labeled.mcap").read_bytes() == b"mcap-bytes"


def test_upload__existing_file_fails(tmp_path: Path) -> None:
    filesystem = fsspec.filesystem("memory")
    filesystem.pipe("bucket/out/recording_labeled.mcap", b"existing-bytes")
    local_path = tmp_path / "recording_labeled.mcap"
    local_path.write_bytes(b"new-bytes")

    with pytest.raises(ExportError, match=r"recording_labeled\.mcap"):
        mcap_scene_update_export.upload(local_paths=[local_path], output_dir="memory://bucket/out")

    assert filesystem.cat("bucket/out/recording_labeled.mcap") == b"existing-bytes"


def test_upload__protocol_without_path_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    local_path = tmp_path / "in" / "recording_labeled.mcap"
    local_path.parent.mkdir()
    local_path.write_bytes(b"mcap-bytes")
    cwd = tmp_path / "cwd"
    cwd.mkdir()
    monkeypatch.chdir(cwd)

    # "s3://" without a bucket must not fall back to a local "s3:" folder.
    with pytest.raises(ExportError, match=r"s3://"):
        mcap_scene_update_export.upload(local_paths=[local_path], output_dir="s3://")

    assert list(cwd.iterdir()) == []


def test_upload__write_error_names_destination(tmp_path: Path, mocker: MockerFixture) -> None:
    local_path = tmp_path / "recording_labeled.mcap"
    local_path.write_bytes(b"mcap-bytes")
    mocker.patch.object(MemoryFileSystem, "put_file", side_effect=PermissionError("denied"))

    with pytest.raises(ExportError, match=r"memory://bucket/out/recording_labeled\.mcap: denied"):
        mcap_scene_update_export.upload(local_paths=[local_path], output_dir="memory://bucket/out")


def test_upload__write_error_removes_uploaded_files(tmp_path: Path, mocker: MockerFixture) -> None:
    local_paths = [tmp_path / "a_labeled.mcap", tmp_path / "b_labeled.mcap"]
    for local_path in local_paths:
        local_path.write_bytes(b"mcap-bytes")
    put_file = MemoryFileSystem.put_file

    def _fail_on_b(self: MemoryFileSystem, lpath: str, rpath: str, **kwargs: object) -> None:
        if rpath.endswith("b_labeled.mcap"):
            raise PermissionError("denied")
        put_file(self, lpath, rpath, **kwargs)

    mocker.patch.object(MemoryFileSystem, "put_file", autospec=True, side_effect=_fail_on_b)

    with pytest.raises(ExportError, match=r"b_labeled\.mcap: denied$"):
        mcap_scene_update_export.upload(local_paths=local_paths, output_dir="memory://bucket/out")

    assert not fsspec.filesystem("memory").exists("bucket/out/a_labeled.mcap")


def test_upload__write_error_names_files_not_removed(tmp_path: Path, mocker: MockerFixture) -> None:
    local_paths = [tmp_path / "a_labeled.mcap", tmp_path / "b_labeled.mcap"]
    for local_path in local_paths:
        local_path.write_bytes(b"mcap-bytes")
    put_file = MemoryFileSystem.put_file

    def _fail_on_b(self: MemoryFileSystem, lpath: str, rpath: str, **kwargs: object) -> None:
        if rpath.endswith("b_labeled.mcap"):
            raise PermissionError("denied")
        put_file(self, lpath, rpath, **kwargs)

    mocker.patch.object(MemoryFileSystem, "put_file", autospec=True, side_effect=_fail_on_b)
    mocker.patch.object(MemoryFileSystem, "rm_file", side_effect=PermissionError("denied"))

    with pytest.raises(ExportError, match=r"deleted by hand: memory://bucket/out/a_labeled\.mcap"):
        mcap_scene_update_export.upload(local_paths=local_paths, output_dir="memory://bucket/out")


def test_upload_to_destinations__writes_each_file(tmp_path: Path) -> None:
    local_paths = [tmp_path / "a.mcap", tmp_path / "b.mcap"]
    local_paths[0].write_bytes(b"a-bytes")
    local_paths[1].write_bytes(b"b-bytes")

    mcap_scene_update_export.upload_to_destinations(
        local_paths=local_paths,
        destinations=["memory://bucket/labels/run_1/a.mcap", "memory://bucket/labels/run_2/b.mcap"],
    )

    filesystem = fsspec.filesystem("memory")
    assert filesystem.cat("bucket/labels/run_1/a.mcap") == b"a-bytes"
    assert filesystem.cat("bucket/labels/run_2/b.mcap") == b"b-bytes"


def test_upload_to_destinations__creates_missing_local_dirs(tmp_path: Path) -> None:
    local_path = tmp_path / "a.mcap"
    local_path.write_bytes(b"a-bytes")
    destination = tmp_path / "labels" / "run_1" / "a.mcap"

    mcap_scene_update_export.upload_to_destinations(
        local_paths=[local_path], destinations=[str(destination)]
    )

    assert destination.read_bytes() == b"a-bytes"


def test_upload_to_destinations__existing_file_fails(tmp_path: Path) -> None:
    filesystem = fsspec.filesystem("memory")
    filesystem.pipe("bucket/labels/a.mcap", b"existing-bytes")
    local_path = tmp_path / "a.mcap"
    local_path.write_bytes(b"new-bytes")

    with pytest.raises(ExportError, match=r"labels/a\.mcap"):
        mcap_scene_update_export.upload_to_destinations(
            local_paths=[local_path], destinations=["memory://bucket/labels/a.mcap"]
        )

    assert filesystem.cat("bucket/labels/a.mcap") == b"existing-bytes"


def _set_recording_uri(session: Session, recording_id: UUID, uri: str) -> None:
    recording = recording_resolver.get_by_id(session=session, recording_id=recording_id)
    assert recording is not None
    recording.uri = uri
    session.add(recording)
    session.commit()


def _set_reference_frame_ids(session: Session, recording_id: UUID, frame_ids: list[str]) -> None:
    recording = recording_resolver.get_by_id(session=session, recording_id=recording_id)
    assert recording is not None
    recording.reference_frame_ids = frame_ids
    session.add(recording)
    session.commit()
