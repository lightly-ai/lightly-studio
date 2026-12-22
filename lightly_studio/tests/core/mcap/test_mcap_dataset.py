from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from uuid import UUID

import pytest
from pytest_mock import MockerFixture
from sqlmodel import Session

from lightly_studio.core.mcap import add_labels
from lightly_studio.core.mcap.annotation_mcap import DEFAULT_SCENE_UPDATE_TOPIC
from lightly_studio.core.mcap.component_spec import McapComponentSpec
from lightly_studio.core.mcap.mcap_dataset import McapDataset
from lightly_studio.core.mcap.mcap_sample import McapSample
from lightly_studio.core.mcap.recording import Recording
from lightly_studio.core.mcap.type_definitions import SceneUpdateLabels
from lightly_studio.database import db_manager
from lightly_studio.errors import ExportError
from lightly_studio.export import mcap_scene_update_export
from lightly_studio.models.collection import CollectionWithoutChildrenView, SampleType
from lightly_studio.models.mcap_group_component_definition import McapDataType
from lightly_studio.models.recording import RecordingFormat
from lightly_studio.resolvers import (
    collection_resolver,
    mcap_group_component_definition_resolver,
    mcap_group_sequence_resolver,
)
from tests.core.mcap import helpers
from tests.export import mcap_helpers
from tests.helpers_resolvers import create_collection

COMPONENTS = [
    McapComponentSpec(
        name="front",
        mcap_data_type=McapDataType.VIDEO_FRAME,
        topic="/cam/front/compressed_video",
        camera_info_topic="/cam/front/camera_info",
    ),
    McapComponentSpec(
        name="pcl_front",
        mcap_data_type=McapDataType.POINT_CLOUD,
        topic="/lidar/points",
        frame_id="livox_front_left",
    ),
]


class TestMcapDataset:
    @pytest.mark.usefixtures("both_transports")
    def test_create(self, db_session: Session) -> None:
        mcap_ds = McapDataset.create(components=COMPONENTS, name="perception")

        assert mcap_ds.name == "perception"
        assert mcap_ds._inner.sample_type == SampleType.SEQUENCE
        group_dataset = mcap_ds.group_dataset
        assert group_dataset.name == "perception_groups"
        components = collection_resolver.get_group_components(
            session=db_session, parent_collection_id=group_dataset.collection_id
        )
        assert sorted(components) == ["front", "pcl_front"]
        assert components["front"].sample_type == SampleType.MCAP
        assert components["pcl_front"].sample_type == SampleType.MCAP
        created = mcap_group_component_definition_resolver.get_components_by_group_collection_id(
            session=db_session, group_collection_id=group_dataset.collection_id
        )
        assert [(c.name, c.mcap_data_type) for c in created] == [
            ("front", McapDataType.VIDEO_FRAME),
            ("pcl_front", McapDataType.POINT_CLOUD),
        ]

    def test_create__mcap_definitions(
        self,
        patch_collection: None,  # noqa: ARG002
    ) -> None:
        mcap_ds = McapDataset.create(components=COMPONENTS, name="perception")

        definitions = mcap_group_component_definition_resolver.get_all_by_group_collection_id(
            session=db_manager.persistent_session(),
            group_collection_id=mcap_ds.group_dataset.collection_id,
        )
        assert {definition.mcap_data_type for definition in definitions} == {
            McapDataType.VIDEO_FRAME,
            McapDataType.POINT_CLOUD,
        }
        # The channel and the frame are unknown until the first recording is indexed.
        assert all(definition.channel_id is None for definition in definitions)
        assert all(definition.frame_id is None for definition in definitions)

    def test_create__empty_components(
        self,
        patch_collection: None,  # noqa: ARG002
    ) -> None:
        with pytest.raises(ValueError, match="components must not be empty"):
            McapDataset.create(components=[], name="perception")

    def test_create__duplicate_component_name(
        self,
        patch_collection: None,  # noqa: ARG002
    ) -> None:
        with pytest.raises(
            ValueError,
            match=(
                r"components must not repeat a name\. These names are used more than once: "
                r"'front'\."
            ),
        ):
            McapDataset.create(components=_duplicate_name_components(), name="perception")

    def test_create__duplicate_component_name__nothing_written(
        self,
        patch_collection: None,  # noqa: ARG002
    ) -> None:
        with pytest.raises(ValueError, match="components must not repeat a name"):
            McapDataset.create(components=_duplicate_name_components(), name="perception")

        # The name stays free, so the call can be made again with corrected components.
        mcap_ds = McapDataset.create(components=COMPONENTS, name="perception")
        assert mcap_ds.name == "perception"

    def test_create__name_taken(
        self,
        patch_collection: None,  # noqa: ARG002
    ) -> None:
        McapDataset.create(components=COMPONENTS, name="perception")

        with pytest.raises(ValueError, match="A dataset named 'perception' already exists"):
            McapDataset.create(components=COMPONENTS, name="perception")

    def test_load(
        self,
        patch_collection: None,  # noqa: ARG002
    ) -> None:
        created = McapDataset.create(components=COMPONENTS, name="perception")

        loaded = McapDataset.load(name="perception")

        assert loaded.collection_id == created.collection_id
        assert loaded.dataset_id == created.dataset_id
        assert loaded.group_dataset.collection_id == created.group_dataset.collection_id

    @pytest.mark.parametrize("connect_transport", ["local", "remote"], indirect=True)
    @pytest.mark.usefixtures("patch_collection")
    def test_load__transport(
        self,
        connect_transport: Callable[[], None],
        tmp_path: Path,
    ) -> None:
        created, _, group_ids = mcap_helpers.index_recording(
            tmp_path=tmp_path, dataset_name="perception"
        )
        connect_transport()

        loaded = McapDataset.load(name="perception")

        assert loaded.collection_id == created.collection_id
        assert loaded.group_dataset.collection_id == created.group_dataset.collection_id
        front = loaded.group_dataset.get_component(name="front")
        assert front.mcap_data_type == McapDataType.VIDEO_FRAME
        pcl_front = loaded.group_dataset.get_sample(sample_id=group_ids[0])["pcl_front"]
        assert isinstance(pcl_front, McapSample)
        assert pcl_front.log_time_ns == helpers.LIDAR_LOG_TIMES_NS[0]

    def test_load__missing(
        self,
        patch_collection: None,  # noqa: ARG002
    ) -> None:
        with pytest.raises(ValueError, match="Dataset with name 'perception' not found"):
            McapDataset.load(name="perception")

    def test_load__wrong_sample_type(
        self,
        patch_collection: None,  # noqa: ARG002
    ) -> None:
        create_collection(
            session=db_manager.persistent_session(),
            sample_type=SampleType.IMAGE,
            collection_name="perception",
        )

        with pytest.raises(ValueError, match="already exists with sample type 'image'"):
            McapDataset.load(name="perception")

    def test_load_or_create(
        self,
        patch_collection: None,  # noqa: ARG002
    ) -> None:
        created = McapDataset.load_or_create(components=COMPONENTS, name="perception")

        loaded = McapDataset.load_or_create(components=COMPONENTS, name="perception")

        assert loaded.collection_id == created.collection_id

    @pytest.mark.parametrize("connect_transport", ["local", "remote"], indirect=True)
    @pytest.mark.usefixtures("patch_collection")
    def test_load_or_create__transport(
        self,
        connect_transport: Callable[[], None],
    ) -> None:
        created = McapDataset.create(components=COMPONENTS, name="perception")
        connect_transport()

        loaded = McapDataset.load_or_create(components=COMPONENTS, name="perception")

        assert loaded.collection_id == created.collection_id
        assert loaded.group_dataset.get_component(name="pcl_front").mcap_data_type == (
            McapDataType.POINT_CLOUD
        )

    def test_load_or_create__other_components(
        self,
        patch_collection: None,  # noqa: ARG002
    ) -> None:
        McapDataset.load_or_create(components=COMPONENTS, name="perception")

        with pytest.raises(
            ValueError,
            match=(
                r"already exists with the components \('front', 'video_frame'\), "
                r"\('pcl_front', 'point_cloud'\), but \('front', 'video_frame'\) were requested."
            ),
        ):
            McapDataset.load_or_create(components=[COMPONENTS[0]], name="perception")

    def test_load_or_create__other_component_order(
        self,
        patch_collection: None,  # noqa: ARG002
    ) -> None:
        McapDataset.load_or_create(components=COMPONENTS, name="perception")

        with pytest.raises(ValueError, match="already exists with the components"):
            McapDataset.load_or_create(components=list(reversed(COMPONENTS)), name="perception")

    def test_load_or_create__empty_components(
        self,
        patch_collection: None,  # noqa: ARG002
    ) -> None:
        with pytest.raises(ValueError, match="components must not be empty"):
            McapDataset.load_or_create(components=[], name="perception")

    def test_group_dataset(
        self,
        patch_collection: None,  # noqa: ARG002
    ) -> None:
        mcap_ds = McapDataset.create(components=COMPONENTS, name="perception")

        # The same object is returned on every access, so the components are looked up
        # against one collection.
        assert mcap_ds.group_dataset is mcap_ds.group_dataset
        assert mcap_ds.group_dataset.get_component("front").name == "front"

    def test_group_dataset__no_group_collection(
        self,
        patch_collection: None,  # noqa: ARG002
    ) -> None:
        collection = create_collection(
            session=db_manager.persistent_session(),
            sample_type=SampleType.SEQUENCE,
            collection_name="perception",
        )
        mcap_ds = McapDataset(collection=CollectionWithoutChildrenView.model_validate(collection))

        with pytest.raises(RuntimeError, match="has no group collection"):
            mcap_ds.group_dataset  # noqa: B018

    def test_get_sequences(
        self,
        patch_collection: None,  # noqa: ARG002
    ) -> None:
        mcap_ds = McapDataset.create(components=COMPONENTS, name="perception")
        first = mcap_ds.create_recording(uri="/data/first.mcap")
        second = mcap_ds.create_recording(uri="/data/second.mcap")
        mcap_ds.create_sequence(recording_id=first.recording_id)
        mcap_ds.create_sequence(recording_id=second.recording_id)

        sequences = mcap_ds.get_sequences()

        # Order is created_at, then sample_id. Two sequences created in the same tick
        # can share created_at, so the test only checks that both recordings are there.
        assert {sequence.recording_id for sequence in sequences} == {
            first.recording_id,
            second.recording_id,
        }

    def test_get_sequences__empty(
        self,
        patch_collection: None,  # noqa: ARG002
    ) -> None:
        mcap_ds = McapDataset.create(components=COMPONENTS, name="perception")

        assert mcap_ds.get_sequences() == []

    @pytest.mark.parametrize("connect_transport", ["remote"], indirect=True)
    @pytest.mark.usefixtures("patch_collection")
    def test_get_sequences__remote(
        self,
        connect_transport: Callable[[], None],
    ) -> None:
        created = McapDataset.create(components=COMPONENTS, name="perception")
        recording = created.create_recording(uri="/data/first.mcap")
        sequence = created.create_sequence(recording_id=recording.recording_id)
        connect_transport()
        mcap_ds = McapDataset.load(name="perception")

        sequences = mcap_ds.get_sequences()

        assert [(s.sample_id, s.recording_id) for s in sequences] == [
            (sequence.sample_id, recording.recording_id)
        ]

    def test_get_recording(
        self,
        patch_collection: None,  # noqa: ARG002
    ) -> None:
        mcap_ds = McapDataset.create(components=COMPONENTS, name="perception")
        created = mcap_ds.create_recording(uri="/data/perception.mcap")

        recording = mcap_ds.get_recording(recording_id=created.recording_id)

        assert recording.recording_id == created.recording_id
        assert recording.uri == "/data/perception.mcap"

    @pytest.mark.parametrize("connect_transport", ["remote"], indirect=True)
    @pytest.mark.usefixtures("patch_collection")
    def test_get_recording__remote(
        self,
        connect_transport: Callable[[], None],
    ) -> None:
        created = McapDataset.create(components=COMPONENTS, name="perception")
        created_recording = created.create_recording(uri="/data/perception.mcap")
        connect_transport()
        mcap_ds = McapDataset.load(name="perception")

        recording = mcap_ds.get_recording(recording_id=created_recording.recording_id)

        assert recording.recording_id == created_recording.recording_id
        assert recording.uri == "/data/perception.mcap"
        assert recording.recording_format == RecordingFormat.MCAP

    def test_get_recording__unknown(
        self,
        patch_collection: None,  # noqa: ARG002
    ) -> None:
        mcap_ds = McapDataset.create(components=COMPONENTS, name="perception")
        recording_id = UUID("00000000-0000-0000-0000-000000000002")

        with pytest.raises(ValueError, match=f"Recording with id {recording_id} not found"):
            mcap_ds.get_recording(recording_id=recording_id)

    def test_create_recording(
        self,
        patch_collection: None,  # noqa: ARG002
    ) -> None:
        mcap_ds = McapDataset.create(components=COMPONENTS, name="perception")

        recording = mcap_ds.create_recording(uri="/data/perception.mcap")

        assert isinstance(recording, Recording)
        assert recording.uri == "/data/perception.mcap"
        assert recording.recording_format == RecordingFormat.MCAP

    def test_create_recording__empty_uri(
        self,
        patch_collection: None,  # noqa: ARG002
    ) -> None:
        mcap_ds = McapDataset.create(components=COMPONENTS, name="perception")

        with pytest.raises(ValueError, match="uri must not be empty"):
            mcap_ds.create_recording(uri="   ")

    @pytest.mark.parametrize("connect_transport", ["remote"], indirect=True)
    @pytest.mark.usefixtures("patch_collection")
    def test_create_recording__remote(self, connect_transport: Callable[[], None]) -> None:
        McapDataset.create(components=COMPONENTS, name="perception")
        connect_transport()
        mcap_ds = McapDataset.load(name="perception")

        recording = mcap_ds.create_recording(uri="/data/perception.mcap")

        assert recording.uri == "/data/perception.mcap"
        assert recording.recording_format == RecordingFormat.MCAP
        assert mcap_ds.get_recording(recording_id=recording.recording_id).uri == (
            "/data/perception.mcap"
        )

    @pytest.mark.parametrize("connect_transport", ["remote"], indirect=True)
    @pytest.mark.usefixtures("patch_collection")
    def test_create_recording__remote_rejected_uri(
        self, connect_transport: Callable[[], None]
    ) -> None:
        McapDataset.create(components=COMPONENTS, name="perception")
        connect_transport()
        mcap_ds = McapDataset.load(name="perception")

        with pytest.raises(ValueError, match="The URI is not an MCAP file"):
            mcap_ds.create_recording(uri="http://host/perception.mcap")

    def test_create_sequence(
        self,
        patch_collection: None,  # noqa: ARG002
    ) -> None:
        mcap_ds = McapDataset.create(components=COMPONENTS, name="perception")
        recording = mcap_ds.create_recording(uri="/data/perception.mcap")

        sequence = mcap_ds.create_sequence(recording_id=recording.recording_id)

        assert sequence.recording_id == recording.recording_id
        mcap_sequence = mcap_group_sequence_resolver.get_by_id(
            session=db_manager.persistent_session(), sample_id=sequence.sample_id
        )
        assert mcap_sequence is not None
        assert mcap_sequence.recording_id == recording.recording_id

    def test_create_sequence__unknown_recording(
        self,
        patch_collection: None,  # noqa: ARG002
    ) -> None:
        mcap_ds = McapDataset.create(components=COMPONENTS, name="perception")
        recording_id = UUID("00000000-0000-0000-0000-000000000001")

        with pytest.raises(ValueError, match=f"Recording with id {recording_id} not found"):
            mcap_ds.create_sequence(recording_id=recording_id)

    @pytest.mark.parametrize("connect_transport", ["remote"], indirect=True)
    @pytest.mark.usefixtures("patch_collection")
    def test_create_sequence__remote(self, connect_transport: Callable[[], None]) -> None:
        created = McapDataset.create(components=COMPONENTS, name="perception")
        recording = created.create_recording(uri="/data/perception.mcap")
        connect_transport()
        mcap_ds = McapDataset.load(name="perception")

        sequence = mcap_ds.create_sequence(recording_id=recording.recording_id)

        assert sequence.recording_id == recording.recording_id
        assert [s.sample_id for s in mcap_ds.get_sequences()] == [sequence.sample_id]

    @pytest.mark.parametrize("connect_transport", ["remote"], indirect=True)
    @pytest.mark.usefixtures("patch_collection")
    def test_create_sequence__remote_unknown_recording(
        self, connect_transport: Callable[[], None]
    ) -> None:
        McapDataset.create(components=COMPONENTS, name="perception")
        connect_transport()
        mcap_ds = McapDataset.load(name="perception")
        recording_id = UUID("00000000-0000-0000-0000-000000000001")

        with pytest.raises(ValueError, match=f"Recording with id {recording_id} not found"):
            mcap_ds.create_sequence(recording_id=recording_id)

    def test_export_annotations_to_folder(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
    ) -> None:
        mcap_ds = _index_labeled_recording(tmp_path=tmp_path)
        output_dir = tmp_path / "out"

        uris = mcap_ds.export_annotations_to_folder(
            output_dir=str(output_dir),
            annotation_source="ground_truth",
            target_frame_id="odom",
        )

        expected = (output_dir / "recording_labeled.mcap").as_posix()
        assert [uri.replace("\\", "/") for uri in uris] == [expected]
        messages = add_labels.read_scene_updates(uris[0], DEFAULT_SCENE_UPDATE_TOPIC)
        assert len(messages) == 2

    def test_export_annotations_to_folder__unknown_source(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
    ) -> None:
        mcap_ds = _index_labeled_recording(tmp_path=tmp_path)

        with pytest.raises(ValueError, match=r"^Annotation source 'nope' not found"):
            mcap_ds.export_annotations_to_folder(
                output_dir=str(tmp_path / "out"), annotation_source="nope"
            )

    def test_export_annotations_to_folder__default_target_frame(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
    ) -> None:
        # The recording has no transform from "odom" to the reference frame "base_link",
        # so only the stored cuboid frame "odom" works as the default.
        mcap_ds, _, _ = mcap_helpers.index_recording(
            tmp_path=tmp_path, reference_frame_ids=[helpers.BASE_FRAME_ID]
        )
        _write_cuboid_labels(mcap_ds=mcap_ds, frame_id="odom")

        uris = mcap_ds.export_annotations_to_folder(output_dir=str(tmp_path / "out"))

        messages = add_labels.read_scene_updates(uris[0], DEFAULT_SCENE_UPDATE_TOPIC)
        cuboid_frame_ids = [cuboid.frame_id for _, labels in messages for cuboid in labels.cuboids]
        assert cuboid_frame_ids == ["odom"]

    def test_export_annotations_to_folder__default_target_frame_ignores_other_source(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
    ) -> None:
        # Most cuboids are in "base_link", but in another source. The recording has no
        # transform from "odom" to "base_link", so only "odom" works for "ground_truth".
        mcap_ds, sequence, _ = mcap_helpers.index_recording(
            tmp_path=tmp_path, reference_frame_ids=[helpers.BASE_FRAME_ID]
        )
        _write_cuboid_labels(mcap_ds=mcap_ds, frame_id="odom")
        timestamp_ns = helpers.LIDAR_LOG_TIMES_NS[0]
        add_labels.write_sequence_labels(
            dataset=mcap_ds,
            sequence=sequence,
            annotation_mcap_uri="memory://predictions_labeled.mcap",
            messages=[
                (
                    timestamp_ns,
                    SceneUpdateLabels(
                        cuboids=(
                            mcap_helpers.cuboid(
                                timestamp_ns=timestamp_ns, track_id=8, frame_id="base_link"
                            ),
                            mcap_helpers.cuboid(
                                timestamp_ns=timestamp_ns, track_id=9, frame_id="base_link"
                            ),
                        )
                    ),
                )
            ],
            annotation_source="predictions",
        )

        uris = mcap_ds.export_annotations_to_folder(output_dir=str(tmp_path / "out"))

        messages = add_labels.read_scene_updates(uris[0], DEFAULT_SCENE_UPDATE_TOPIC)
        cuboid_frame_ids = [cuboid.frame_id for _, labels in messages for cuboid in labels.cuboids]
        assert cuboid_frame_ids == ["odom"]

    def test_export_annotations_to_folder__no_common_frame(
        self,
        patch_collection: None,  # noqa: ARG002
        mocker: MockerFixture,
        tmp_path: Path,
    ) -> None:
        mcap_ds = _index_labeled_recording(tmp_path=tmp_path)
        mocker.patch.object(mcap_scene_update_export, "export_frame_ids", return_value=[])
        output_dir = tmp_path / "out"

        with pytest.raises(ExportError, match="share no coordinate frame"):
            mcap_ds.export_annotations_to_folder(output_dir=str(output_dir))

        assert not output_dir.exists()

    @pytest.mark.parametrize("connect_transport", ["remote"], indirect=True)
    @pytest.mark.usefixtures("patch_collection")
    def test_export_annotations_to_folder__remote(
        self, connect_transport: Callable[[], None], tmp_path: Path
    ) -> None:
        local_ds = _index_labeled_recording(tmp_path=tmp_path)
        local_uris = local_ds.export_annotations_to_folder(output_dir=str(tmp_path / "local"))
        mcap_ds = _connect(connect_transport=connect_transport)

        uris = mcap_ds.export_annotations_to_folder(output_dir=str(tmp_path / "remote"))

        assert uris == [str(tmp_path / "remote" / "recording_labeled.mcap")]
        assert Path(uris[0]).read_bytes() == Path(local_uris[0]).read_bytes()

    @pytest.mark.parametrize("connect_transport", ["remote"], indirect=True)
    @pytest.mark.usefixtures("patch_collection")
    def test_export_annotations_to_folder__remote_cloud(
        self, connect_transport: Callable[[], None], mocker: MockerFixture, tmp_path: Path
    ) -> None:
        _index_labeled_recording(tmp_path=tmp_path)
        mcap_ds = _connect(connect_transport=connect_transport)
        uri = "s3://bucket/labels/recording_labeled.mcap"
        upload = mocker.patch.object(mcap_scene_update_export, "upload", return_value=[uri])

        uris = mcap_ds.export_annotations_to_folder(output_dir="s3://bucket/labels")

        assert uris == [uri]
        assert upload.call_args.kwargs["output_dir"] == "s3://bucket/labels"

    @pytest.mark.parametrize("connect_transport", ["remote"], indirect=True)
    @pytest.mark.usefixtures("patch_collection")
    def test_export_annotations_to_folder__remote_unknown_source(
        self, connect_transport: Callable[[], None], tmp_path: Path
    ) -> None:
        _index_labeled_recording(tmp_path=tmp_path)
        mcap_ds = _connect(connect_transport=connect_transport)

        with pytest.raises(ValueError, match=r"^Annotation source 'nope' not found"):
            mcap_ds.export_annotations_to_folder(
                output_dir=str(tmp_path / "new"), annotation_source="nope"
            )

    @pytest.mark.parametrize("connect_transport", ["remote"], indirect=True)
    @pytest.mark.usefixtures("patch_collection")
    def test_export_annotations_to_folder__remote_existing_file(
        self, connect_transport: Callable[[], None], tmp_path: Path
    ) -> None:
        _index_labeled_recording(tmp_path=tmp_path)
        mcap_ds = _connect(connect_transport=connect_transport)
        (tmp_path / "out").mkdir()
        (tmp_path / "out" / "recording_labeled.mcap").write_bytes(b"old")

        with pytest.raises(ExportError, match=r"^Destination\(s\) already exist"):
            mcap_ds.export_annotations_to_folder(output_dir=str(tmp_path / "out"))

    @pytest.mark.parametrize("connect_transport", ["remote"], indirect=True)
    @pytest.mark.usefixtures("patch_collection")
    def test_export_annotations_to_folder__remote_no_shared_frame(
        self, connect_transport: Callable[[], None], mocker: MockerFixture, tmp_path: Path
    ) -> None:
        _index_labeled_recording(tmp_path=tmp_path)
        mcap_ds = _connect(connect_transport=connect_transport)
        mocker.patch.object(mcap_scene_update_export, "export_frame_ids", return_value=[])

        with pytest.raises(ExportError, match=r"^The recordings share no coordinate frame"):
            mcap_ds.export_annotations_to_folder(output_dir=str(tmp_path / "new"))


def _index_labeled_recording(tmp_path: Path) -> McapDataset:
    mcap_ds, _, _ = mcap_helpers.index_recording(tmp_path=tmp_path)
    _write_cuboid_labels(mcap_ds=mcap_ds, frame_id="odom")
    return mcap_ds


def _connect(connect_transport: Callable[[], None]) -> McapDataset:
    connect_transport()
    return McapDataset.load(name="perception")


def _write_cuboid_labels(mcap_ds: McapDataset, frame_id: str) -> None:
    timestamp_ns = helpers.LIDAR_LOG_TIMES_NS[0]
    cuboid = mcap_helpers.cuboid(timestamp_ns=timestamp_ns, track_id=7, frame_id=frame_id)
    add_labels.write_sequence_labels(
        dataset=mcap_ds,
        sequence=mcap_ds.get_sequences()[0],
        annotation_mcap_uri="memory://ground_truth_labeled.mcap",
        messages=[(timestamp_ns, SceneUpdateLabels(cuboids=(cuboid,)))],
    )


def _duplicate_name_components() -> list[McapComponentSpec]:
    """Return two components that use the same name."""
    return [
        McapComponentSpec(
            name="front",
            mcap_data_type=McapDataType.VIDEO_FRAME,
            topic="/cam/front/compressed_video",
        ),
        McapComponentSpec(
            name="front",
            mcap_data_type=McapDataType.POINT_CLOUD,
            topic="/lidar/points",
        ),
    ]
