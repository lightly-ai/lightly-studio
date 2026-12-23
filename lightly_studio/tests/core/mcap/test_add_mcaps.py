from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from uuid import UUID

import pytest
from pytest_mock import MockerFixture
from sqlmodel import Session

from lightly_studio.analytics import tracking
from lightly_studio.core.file_outcome_report import AllInputFilesFailedError
from lightly_studio.core.mcap import add_mcaps, matching
from lightly_studio.core.mcap.component_spec import McapComponentSpec
from lightly_studio.core.mcap.errors import McapAccessError, TopicNotFoundError
from lightly_studio.core.mcap.mcap_dataset import McapDataset
from lightly_studio.core.mcap.mcap_sample import McapSample
from lightly_studio.core.mcap.reader import McapFileReader
from lightly_studio.core.mcap.type_definitions import StaticTransform
from lightly_studio.database import db_manager
from lightly_studio.models.mcap_group_component_definition import McapDataType
from lightly_studio.models.sequence import SampleSequenceLinkTable
from lightly_studio.resolvers import (
    dynamic_transform_resolver,
    mcap_group_sequence_resolver,
    recording_resolver,
    sensor_calibration_resolver,
    sequence_resolver,
    static_transform_resolver,
)
from lightly_studio.transport import active_transport
from lightly_studio.transport.local import local_ingestion_transport
from tests.core.mcap import helpers

VIDEO_COMPONENT = "front"
POINT_CLOUD_COMPONENT = "pcl_front"

COMPONENTS = [
    McapComponentSpec(
        name=VIDEO_COMPONENT,
        mcap_data_type=McapDataType.VIDEO_FRAME,
        topic=helpers.CAMERA_VIDEO_TOPIC,
        camera_info_topic=helpers.CAMERA_INFO_TOPIC,
    ),
    McapComponentSpec(
        name=POINT_CLOUD_COMPONENT,
        mcap_data_type=McapDataType.POINT_CLOUD,
        topic=helpers.LIDAR_POINTS_TOPIC,
        frame_id=helpers.LIDAR_FRAME_ID,
    ),
]

# Each of the two lidar sweeps has a camera frame 50 ms away, so both are indexed.
MAX_PAIRING_DIFF_NS = 50_000_000


@pytest.fixture
def mcap_path(tmp_path: Path) -> Path:
    return helpers.write_mcap(tmp_path / "recording.mcap")


def test_index_recording(
    patch_collection: None,  # noqa: ARG001
    mcap_path: Path,
) -> None:
    dataset = McapDataset.create(components=COMPONENTS, name="perception")

    sequence_sample_id = add_mcaps.index_recording(
        session=db_manager.persistent_session(),
        collection_id=dataset.collection_id,
        mcap_path=str(mcap_path),
        sync_component=POINT_CLOUD_COMPONENT,
        components=COMPONENTS,
        sync_rule=matching.latest_at_or_before(max_diff_ns=MAX_PAIRING_DIFF_NS),
    )

    links = _get_sample_links(sequence_sample_id=sequence_sample_id)
    assert [link.timestamp_ns for link in links] == list(helpers.LIDAR_LOG_TIMES_NS)
    assert [link.seq_number for link in links] == [0, 1]


def test_index_recording__sequence_uses_capture_timestamp(
    patch_collection: None,  # noqa: ARG001
    tmp_path: Path,
) -> None:
    capture_offset_ns = -50_000_000
    mcap_path = helpers.write_mcap(
        tmp_path / "offset.mcap", lidar_stamp_offset_ns=capture_offset_ns
    )
    dataset = McapDataset.create(components=COMPONENTS, name="perception")

    sequence_sample_id = add_mcaps.index_recording(
        session=db_manager.persistent_session(),
        collection_id=dataset.collection_id,
        mcap_path=str(mcap_path),
        sync_component=POINT_CLOUD_COMPONENT,
        components=COMPONENTS,
        sync_rule=matching.latest_at_or_before(max_diff_ns=MAX_PAIRING_DIFF_NS),
    )

    links = _get_sample_links(sequence_sample_id=sequence_sample_id)
    assert [link.timestamp_ns for link in links] == [
        helpers.LIDAR_LOG_TIMES_NS[0] + capture_offset_ns,
        helpers.LIDAR_LOG_TIMES_NS[1] + capture_offset_ns,
    ]


def test_index_recording__does_not_pair_by_log_time_when_capture_clocks_differ(
    patch_collection: None,  # noqa: ARG001
    tmp_path: Path,
) -> None:
    # The camera capture timestamps are 10 s after the lidar ones. The log times match.
    mcap_path = helpers.write_mcap(
        tmp_path / "bad_camera_stamp.mcap", video_stamp_offset_ns=10_000_000_000
    )
    dataset = McapDataset.create(components=COMPONENTS, name="perception")

    sequence_sample_id = add_mcaps.index_recording(
        session=db_manager.persistent_session(),
        collection_id=dataset.collection_id,
        mcap_path=str(mcap_path),
        sync_component=POINT_CLOUD_COMPONENT,
        components=COMPONENTS,
        sync_rule=matching.latest_at_or_before(max_diff_ns=MAX_PAIRING_DIFF_NS),
    )

    links = _get_sample_links(sequence_sample_id=sequence_sample_id)
    assert [link.timestamp_ns for link in links] == list(helpers.LIDAR_LOG_TIMES_NS)
    assert [link.seq_number for link in links] == [0, 1]
    for link in links:
        group_sample = dataset.group_dataset.get_sample(sample_id=link.sample_id)
        assert group_sample[VIDEO_COMPONENT] is None


def test_index_recording__pairs_the_latest_frame_at_or_before_the_tick(
    patch_collection: None,  # noqa: ARG001
    tmp_path: Path,
) -> None:
    # The sweeps are captured at 1.08 s and 1.28 s. The closest frames, at 1.1 s and
    # 1.3 s, come after the sweeps.
    mcap_path = helpers.write_mcap(tmp_path / "late_sweeps.mcap", lidar_stamp_offset_ns=30_000_000)
    dataset = McapDataset.create(components=COMPONENTS, name="perception")

    sequence_sample_id = add_mcaps.index_recording(
        session=db_manager.persistent_session(),
        collection_id=dataset.collection_id,
        mcap_path=str(mcap_path),
        sync_component=POINT_CLOUD_COMPONENT,
        components=COMPONENTS,
        sync_rule=matching.latest_at_or_before(max_diff_ns=100_000_000),
    )

    # A frame after the sweep is never paired, so the sweep at 1.08 s pairs with the
    # frame at 1.0 s and the sweep at 1.28 s with the frame at 1.2 s.
    assert _paired_video_log_times_ns(dataset=dataset, sequence_sample_id=sequence_sample_id) == [
        helpers.VIDEO_LOG_TIMES_NS[0],
        helpers.VIDEO_LOG_TIMES_NS[2],
    ]


def test_index_recording__closest_rule_pairs_a_frame_after_the_tick(
    patch_collection: None,  # noqa: ARG001
    tmp_path: Path,
) -> None:
    # The sweeps are captured at 1.08 s and 1.28 s. The closest frames, at 1.1 s and
    # 1.3 s, come after the sweeps.
    mcap_path = helpers.write_mcap(tmp_path / "late_sweeps.mcap", lidar_stamp_offset_ns=30_000_000)
    dataset = McapDataset.create(components=COMPONENTS, name="perception")

    sequence_sample_id = add_mcaps.index_recording(
        session=db_manager.persistent_session(),
        collection_id=dataset.collection_id,
        mcap_path=str(mcap_path),
        sync_component=POINT_CLOUD_COMPONENT,
        components=COMPONENTS,
        sync_rule=matching.closest(max_diff_ns=50_000_000),
    )

    assert _paired_video_log_times_ns(dataset=dataset, sequence_sample_id=sequence_sample_id) == [
        helpers.VIDEO_LOG_TIMES_NS[1],
        helpers.VIDEO_LOG_TIMES_NS[3],
    ]


def test_index_recording__default_rule_does_not_pair_a_frame_after_the_tick(
    patch_collection: None,  # noqa: ARG001
    tmp_path: Path,
) -> None:
    # The sweeps are captured at 1.08 s and 1.28 s. The frames at 1.1 s and 1.3 s are
    # after the sweeps, and the frames at 1.0 s and 1.2 s are 80 ms before them. The
    # default rule pairs only a frame at most 50 ms before a sweep.
    mcap_path = helpers.write_mcap(tmp_path / "late_sweeps.mcap", lidar_stamp_offset_ns=30_000_000)
    dataset = McapDataset.create(components=COMPONENTS, name="perception")

    sequence_sample_id = add_mcaps.index_recording(
        session=db_manager.persistent_session(),
        collection_id=dataset.collection_id,
        mcap_path=str(mcap_path),
        sync_component=POINT_CLOUD_COMPONENT,
        components=COMPONENTS,
    )

    for link in _get_sample_links(sequence_sample_id=sequence_sample_id):
        group_sample = dataset.group_dataset.get_sample(sample_id=link.sample_id)
        assert group_sample[VIDEO_COMPONENT] is None


def test_index_recording__keeps_ticks_without_a_paired_component(
    patch_collection: None,  # noqa: ARG001
    mcap_path: Path,
) -> None:
    dataset = McapDataset.create(components=COMPONENTS, name="perception")

    # No camera frame is within 1 ms of a sweep, so the camera is left off every tick.
    sequence_sample_id = add_mcaps.index_recording(
        session=db_manager.persistent_session(),
        collection_id=dataset.collection_id,
        mcap_path=str(mcap_path),
        sync_component=POINT_CLOUD_COMPONENT,
        components=COMPONENTS,
        sync_rule=matching.latest_at_or_before(max_diff_ns=1_000_000),
    )

    links = _get_sample_links(sequence_sample_id=sequence_sample_id)
    assert [link.timestamp_ns for link in links] == list(helpers.LIDAR_LOG_TIMES_NS)
    for link in links:
        group_sample = dataset.group_dataset.get_sample(sample_id=link.sample_id)
        assert group_sample[VIDEO_COMPONENT] is None
        assert isinstance(group_sample[POINT_CLOUD_COMPONENT], McapSample)
    # The channel is a property of the topic, so it is filled even with no paired frames.
    front = dataset.group_dataset.get_component(name=VIDEO_COMPONENT)
    pcl_front = dataset.group_dataset.get_component(name=POINT_CLOUD_COMPONENT)
    assert front.channel_id is not None
    assert pcl_front.channel_id is not None


def test_index_recording__fills_the_component_definitions(
    patch_collection: None,  # noqa: ARG001
    mcap_path: Path,
) -> None:
    dataset = McapDataset.create(components=COMPONENTS, name="perception")

    add_mcaps.index_recording(
        session=db_manager.persistent_session(),
        collection_id=dataset.collection_id,
        mcap_path=str(mcap_path),
        sync_component=POINT_CLOUD_COMPONENT,
        components=COMPONENTS,
        sync_rule=matching.latest_at_or_before(max_diff_ns=MAX_PAIRING_DIFF_NS),
    )

    front = dataset.group_dataset.get_component(name=VIDEO_COMPONENT)
    pcl_front = dataset.group_dataset.get_component(name=POINT_CLOUD_COMPONENT)
    assert front.channel_id is not None
    assert pcl_front.channel_id is not None
    assert front.channel_id != pcl_front.channel_id
    # The camera takes its frame from the camera info topic, the lidar from its spec.
    assert front.frame_id == helpers.CAMERA_FRAME_ID
    assert pcl_front.frame_id == helpers.LIDAR_FRAME_ID


def test_index_recording__stores_the_camera_calibration(
    patch_collection: None,  # noqa: ARG001
    mcap_path: Path,
) -> None:
    dataset = McapDataset.create(components=COMPONENTS, name="perception")

    add_mcaps.index_recording(
        session=db_manager.persistent_session(),
        collection_id=dataset.collection_id,
        mcap_path=str(mcap_path),
        sync_component=POINT_CLOUD_COMPONENT,
        components=COMPONENTS,
        sync_rule=matching.latest_at_or_before(max_diff_ns=MAX_PAIRING_DIFF_NS),
    )

    session = db_manager.persistent_session()
    recordings = recording_resolver.get_all_by_dataset_id(
        session=session, dataset_id=dataset.dataset_id
    )
    assert len(recordings) == 1
    assert recordings[0].uri == str(mcap_path)
    calibrations = sensor_calibration_resolver.get_all_by_recording_id(
        session=session, recording_id=recordings[0].recording_id
    )
    assert len(calibrations) == 1
    assert calibrations[0].width == helpers.IMAGE_WIDTH
    assert calibrations[0].height == helpers.IMAGE_HEIGHT
    assert calibrations[0].k == list(helpers.CAMERA_MATRIX)


def test_index_recording__stores_the_static_transforms(
    patch_collection: None,  # noqa: ARG001
    mcap_path: Path,
) -> None:
    dataset = McapDataset.create(components=COMPONENTS, name="perception")

    add_mcaps.index_recording(
        session=db_manager.persistent_session(),
        collection_id=dataset.collection_id,
        mcap_path=str(mcap_path),
        sync_component=POINT_CLOUD_COMPONENT,
        components=COMPONENTS,
        sync_rule=matching.latest_at_or_before(max_diff_ns=MAX_PAIRING_DIFF_NS),
    )

    session = db_manager.persistent_session()
    recordings = recording_resolver.get_all_by_dataset_id(
        session=session, dataset_id=dataset.dataset_id
    )
    rows = static_transform_resolver.get_all_by_recording_id(
        session=session, recording_id=recordings[0].recording_id
    )
    by_child = {row.child: row for row in rows}
    assert set(by_child) == {helpers.CAMERA_FRAME_ID, helpers.LIDAR_FRAME_ID}
    # Without `reference_frame_ids`, no frames are stored.
    assert recordings[0].reference_frame_ids == []


def test_index_recording__accepts_a_reference_frame_from_tf(
    patch_collection: None,  # noqa: ARG001
    tmp_path: Path,
) -> None:
    mcap_path = helpers.write_mcap(
        tmp_path / "with_tf.mcap", base_link_poses=[(1_000_000_000, (10.0, 0.0, 0.0))]
    )
    dataset = McapDataset.create(components=COMPONENTS, name="perception")

    add_mcaps.index_recording(
        session=db_manager.persistent_session(),
        collection_id=dataset.collection_id,
        mcap_path=str(mcap_path),
        sync_component=POINT_CLOUD_COMPONENT,
        components=COMPONENTS,
        sync_rule=matching.latest_at_or_before(max_diff_ns=MAX_PAIRING_DIFF_NS),
        reference_frame_ids=["map", "base_link"],
    )

    session = db_manager.persistent_session()
    recordings = recording_resolver.get_all_by_dataset_id(
        session=session, dataset_id=dataset.dataset_id
    )
    # `map` is a parent only on `/tf`, so the check also reads the dynamic edges.
    assert recordings[0].reference_frame_ids == ["map", "base_link"]
    rows = dynamic_transform_resolver.get_near(
        session=session,
        recording_id=recordings[0].recording_id,
        start_ns=0,
        end_ns=2_000_000_000,
    )
    assert [(row.parent, row.child, row.timestamp_ns, row.tx) for row in rows] == [
        ("map", "base_link", 1_000_000_000, 10.0)
    ]


def test_index_recording__stores_configured_reference_frames(
    patch_collection: None,  # noqa: ARG001
    mcap_path: Path,
) -> None:
    dataset = McapDataset.create(components=COMPONENTS, name="perception")

    add_mcaps.index_recording(
        session=db_manager.persistent_session(),
        collection_id=dataset.collection_id,
        mcap_path=str(mcap_path),
        sync_component=POINT_CLOUD_COMPONENT,
        components=COMPONENTS,
        sync_rule=matching.latest_at_or_before(max_diff_ns=MAX_PAIRING_DIFF_NS),
        reference_frame_ids=[helpers.LIDAR_FRAME_ID, helpers.BASE_FRAME_ID],
    )

    session = db_manager.persistent_session()
    recordings = recording_resolver.get_all_by_dataset_id(
        session=session, dataset_id=dataset.dataset_id
    )
    assert recordings[0].reference_frame_ids == [
        helpers.LIDAR_FRAME_ID,
        helpers.BASE_FRAME_ID,
    ]


def test_index_recording__unknown_reference_frame(
    patch_collection: None,  # noqa: ARG001
    mcap_path: Path,
) -> None:
    dataset = McapDataset.create(components=COMPONENTS, name="perception")

    with pytest.raises(McapAccessError, match="map"):
        add_mcaps.index_recording(
            session=db_manager.persistent_session(),
            collection_id=dataset.collection_id,
            mcap_path=str(mcap_path),
            sync_component=POINT_CLOUD_COMPONENT,
            components=COMPONENTS,
            sync_rule=matching.latest_at_or_before(max_diff_ns=MAX_PAIRING_DIFF_NS),
            reference_frame_ids=["map"],
        )

    # The frames are checked before the recording is written.
    session = db_manager.persistent_session()
    assert (
        recording_resolver.get_all_by_dataset_id(session=session, dataset_id=dataset.dataset_id)
        == []
    )


def test_index_recording__skips_static_transforms_without_frame_id(
    patch_collection: None,  # noqa: ARG001
    mcap_path: Path,
    mocker: MockerFixture,
) -> None:
    mocker.patch.object(
        McapFileReader,
        "get_static_transforms",
        return_value=[
            StaticTransform(
                parent_frame_id="",
                child_frame_id="camera",
                translation=(0.0, 0.0, 0.0),
                rotation=(0.0, 0.0, 0.0, 1.0),
                timestamp_ns=0,
            ),
            StaticTransform(
                parent_frame_id="base_link",
                child_frame_id="lidar",
                translation=(0.0, 1.0, 2.0),
                rotation=(0.0, 0.0, 0.0, 1.0),
                timestamp_ns=0,
            ),
        ],
    )
    dataset = McapDataset.create(components=COMPONENTS, name="perception")

    add_mcaps.index_recording(
        session=db_manager.persistent_session(),
        collection_id=dataset.collection_id,
        mcap_path=str(mcap_path),
        sync_component=POINT_CLOUD_COMPONENT,
        components=COMPONENTS,
        sync_rule=matching.latest_at_or_before(max_diff_ns=MAX_PAIRING_DIFF_NS),
    )

    session = db_manager.persistent_session()
    recordings = recording_resolver.get_all_by_dataset_id(
        session=session, dataset_id=dataset.dataset_id
    )
    rows = static_transform_resolver.get_all_by_recording_id(
        session=session, recording_id=recordings[0].recording_id
    )
    assert [(row.parent, row.child) for row in rows] == [("base_link", "lidar")]


def test_index_recording__unknown_sync_component(
    patch_collection: None,  # noqa: ARG001
    mcap_path: Path,
) -> None:
    dataset = McapDataset.create(components=COMPONENTS, name="perception")

    with pytest.raises(ValueError, match="sync_component 'rear' is not a component"):
        add_mcaps.index_recording(
            session=db_manager.persistent_session(),
            collection_id=dataset.collection_id,
            mcap_path=str(mcap_path),
            sync_component="rear",
            components=COMPONENTS,
        )


def test_index_recording__after_load(
    patch_collection: None,  # noqa: ARG001
    mcap_path: Path,
) -> None:
    McapDataset.create(components=COMPONENTS, name="perception")
    loaded = McapDataset.load(name="perception")

    sequence_sample_id = add_mcaps.index_recording(
        session=db_manager.persistent_session(),
        collection_id=loaded.collection_id,
        mcap_path=str(mcap_path),
        sync_component=POINT_CLOUD_COMPONENT,
        components=COMPONENTS,
        sync_rule=matching.latest_at_or_before(max_diff_ns=MAX_PAIRING_DIFF_NS),
    )

    assert _get_sample_links(sequence_sample_id=sequence_sample_id) != []


def test_index_recording__components_do_not_match(
    patch_collection: None,  # noqa: ARG001
    mcap_path: Path,
) -> None:
    dataset = McapDataset.create(components=COMPONENTS, name="perception")

    with pytest.raises(ValueError, match="already exists with the components"):
        add_mcaps.index_recording(
            session=db_manager.persistent_session(),
            collection_id=dataset.collection_id,
            mcap_path=str(mcap_path),
            sync_component=POINT_CLOUD_COMPONENT,
            components=[COMPONENTS[0]],
        )


def test_index_recordings__continues_after_a_broken_recording(
    patch_collection: None,  # noqa: ARG001
    mcap_path: Path,
    tmp_path: Path,
) -> None:
    dataset = McapDataset.create(components=COMPONENTS, name="perception")
    # A recording without the topics of the components cannot be indexed.
    other_path = helpers.write_unchunked_mcap(tmp_path / "unchunked.mcap")

    sequence_sample_ids = add_mcaps.index_recordings(
        session=db_manager.persistent_session(),
        collection_id=dataset.collection_id,
        mcap_paths=[str(other_path), str(mcap_path)],
        sync_component=POINT_CLOUD_COMPONENT,
        components=COMPONENTS,
        sync_rule=matching.latest_at_or_before(max_diff_ns=MAX_PAIRING_DIFF_NS),
    )

    assert len(sequence_sample_ids) == 1
    assert _get_sample_links(sequence_sample_id=sequence_sample_ids[0]) != []


def test_index_recording__missing_topics_are_all_named(
    patch_collection: None,  # noqa: ARG001
    mcap_path: Path,
) -> None:
    components = [
        McapComponentSpec(
            name="front",
            mcap_data_type=McapDataType.VIDEO_FRAME,
            topic="/cam/wrong",
            camera_info_topic="/cam/wrong_info",
        ),
        McapComponentSpec(
            name=POINT_CLOUD_COMPONENT,
            mcap_data_type=McapDataType.POINT_CLOUD,
            topic=helpers.LIDAR_POINTS_TOPIC,
            frame_id=helpers.LIDAR_FRAME_ID,
        ),
    ]
    dataset = McapDataset.create(components=components, name="perception")

    with pytest.raises(TopicNotFoundError) as exc_info:
        add_mcaps.index_recording(
            session=db_manager.persistent_session(),
            collection_id=dataset.collection_id,
            mcap_path=str(mcap_path),
            sync_component=POINT_CLOUD_COMPONENT,
            components=components,
        )

    message = str(exc_info.value)
    assert "'/cam/wrong' (component 'front')" in message
    assert "'/cam/wrong_info' (camera info of component 'front')" in message
    assert helpers.LIDAR_POINTS_TOPIC in message.split("Topics in the file:")[1]


def test_index_recording__warns_when_no_component_pairs_to_sync(
    patch_collection: None,  # noqa: ARG001
    mcap_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    dataset = McapDataset.create(components=COMPONENTS, name="perception")

    sequence_sample_id = add_mcaps.index_recording(
        session=db_manager.persistent_session(),
        collection_id=dataset.collection_id,
        mcap_path=str(mcap_path),
        sync_component=POINT_CLOUD_COMPONENT,
        components=COMPONENTS,
        sync_rule=matching.latest_at_or_before(max_diff_ns=1),
    )

    links = _get_sample_links(sequence_sample_id=sequence_sample_id)
    assert [link.timestamp_ns for link in links] == list(helpers.LIDAR_LOG_TIMES_NS)
    assert "No message of component(s) 'front'" in caplog.text
    assert "pairs with a message of the sync component 'pcl_front'" in caplog.text


def test_index_recordings__logs_reason_of_not_an_mcap_file(
    patch_collection: None,  # noqa: ARG001
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    dataset = McapDataset.create(components=COMPONENTS, name="perception")
    not_mcap = tmp_path / "text.mcap"
    not_mcap.write_text("this is not an mcap file")

    with pytest.raises(AllInputFilesFailedError):
        add_mcaps.index_recordings(
            session=db_manager.persistent_session(),
            collection_id=dataset.collection_id,
            mcap_paths=[str(not_mcap)],
            sync_component=POINT_CLOUD_COMPONENT,
            components=COMPONENTS,
        )

    assert f"Cannot index '{not_mcap}'" in caplog.text


def test_index_recordings__missing_file_is_reported(
    patch_collection: None,  # noqa: ARG001
    mcap_path: Path,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    dataset = McapDataset.create(components=COMPONENTS, name="perception")
    missing = tmp_path / "missing.mcap"

    sequence_sample_ids = add_mcaps.index_recordings(
        session=db_manager.persistent_session(),
        collection_id=dataset.collection_id,
        mcap_paths=[str(missing), str(mcap_path)],
        sync_component=POINT_CLOUD_COMPONENT,
        components=COMPONENTS,
        sync_rule=matching.latest_at_or_before(max_diff_ns=MAX_PAIRING_DIFF_NS),
    )

    assert len(sequence_sample_ids) == 1
    assert f"Cannot index '{missing}': the file does not exist." in caplog.text


def test_index_recordings__logs_missing_topics_of_broken_recording(
    patch_collection: None,  # noqa: ARG001
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    dataset = McapDataset.create(components=COMPONENTS, name="perception")
    other_path = helpers.write_unchunked_mcap(tmp_path / "unchunked.mcap")

    with pytest.raises(AllInputFilesFailedError):
        add_mcaps.index_recordings(
            session=db_manager.persistent_session(),
            collection_id=dataset.collection_id,
            mcap_paths=[str(other_path)],
            sync_component=POINT_CLOUD_COMPONENT,
            components=COMPONENTS,
        )

    assert helpers.CAMERA_VIDEO_TOPIC in caplog.text


def test_index_recordings__repeated_reference_frame(
    patch_collection: None,  # noqa: ARG001
    mcap_path: Path,
) -> None:
    dataset = McapDataset.create(components=COMPONENTS, name="perception")

    with pytest.raises(ValueError, match="map"):
        add_mcaps.index_recordings(
            session=db_manager.persistent_session(),
            collection_id=dataset.collection_id,
            mcap_paths=[str(mcap_path)],
            sync_component=POINT_CLOUD_COMPONENT,
            components=COMPONENTS,
            sync_rule=matching.latest_at_or_before(max_diff_ns=MAX_PAIRING_DIFF_NS),
            reference_frame_ids=["map", "map"],
        )

    # The ids are checked before the recording is written.
    session = db_manager.persistent_session()
    assert (
        recording_resolver.get_all_by_dataset_id(session=session, dataset_id=dataset.dataset_id)
        == []
    )


def test_index_recordings__all_broken(
    patch_collection: None,  # noqa: ARG001
    tmp_path: Path,
) -> None:
    dataset = McapDataset.create(components=COMPONENTS, name="perception")
    other_path = helpers.write_unchunked_mcap(tmp_path / "unchunked.mcap")

    with pytest.raises(AllInputFilesFailedError):
        add_mcaps.index_recordings(
            session=db_manager.persistent_session(),
            collection_id=dataset.collection_id,
            mcap_paths=[str(other_path)],
            sync_component=POINT_CLOUD_COMPONENT,
            components=COMPONENTS,
        )


def test_index_recordings__empty(
    patch_collection: None,  # noqa: ARG001
) -> None:
    dataset = McapDataset.create(components=COMPONENTS, name="perception")

    assert (
        add_mcaps.index_recordings(
            session=db_manager.persistent_session(),
            collection_id=dataset.collection_id,
            mcap_paths=[],
            sync_component=POINT_CLOUD_COMPONENT,
            components=COMPONENTS,
        )
        == []
    )


def test_index_recordings__skips_already_present(
    patch_collection: None,  # noqa: ARG001
    mcap_path: Path,
) -> None:
    dataset = McapDataset.create(components=COMPONENTS, name="perception")
    first_ids = add_mcaps.index_recordings(
        session=db_manager.persistent_session(),
        collection_id=dataset.collection_id,
        mcap_paths=[str(mcap_path)],
        sync_component=POINT_CLOUD_COMPONENT,
        components=COMPONENTS,
        sync_rule=matching.latest_at_or_before(max_diff_ns=MAX_PAIRING_DIFF_NS),
    )

    second_ids = add_mcaps.index_recordings(
        session=db_manager.persistent_session(),
        collection_id=dataset.collection_id,
        mcap_paths=[str(mcap_path)],
        sync_component=POINT_CLOUD_COMPONENT,
        components=COMPONENTS,
        sync_rule=matching.latest_at_or_before(max_diff_ns=MAX_PAIRING_DIFF_NS),
    )

    assert first_ids != []
    assert second_ids == []
    recordings = recording_resolver.get_all_by_dataset_id(
        session=db_manager.persistent_session(), dataset_id=dataset.dataset_id
    )
    assert len(recordings) == 1


def test_index_recordings__skips_same_file_name_at_another_path(
    patch_collection: None,  # noqa: ARG001
    tmp_path: Path,
) -> None:
    first = tmp_path / "bucket-a" / "recording.mcap"
    second = tmp_path / "bucket-b" / "recording.mcap"
    first.parent.mkdir()
    second.parent.mkdir()
    helpers.write_mcap(first)
    helpers.write_mcap(second)
    dataset = McapDataset.create(components=COMPONENTS, name="perception")
    first_ids = add_mcaps.index_recordings(
        session=db_manager.persistent_session(),
        collection_id=dataset.collection_id,
        mcap_paths=[str(first)],
        sync_component=POINT_CLOUD_COMPONENT,
        components=COMPONENTS,
        sync_rule=matching.latest_at_or_before(max_diff_ns=MAX_PAIRING_DIFF_NS),
    )

    second_ids = add_mcaps.index_recordings(
        session=db_manager.persistent_session(),
        collection_id=dataset.collection_id,
        mcap_paths=[str(second), f"s3://other-bucket/runs/{second.name}"],
        sync_component=POINT_CLOUD_COMPONENT,
        components=COMPONENTS,
        sync_rule=matching.latest_at_or_before(max_diff_ns=MAX_PAIRING_DIFF_NS),
    )

    assert first_ids != []
    assert second_ids == []
    recordings = recording_resolver.get_all_by_dataset_id(
        session=db_manager.persistent_session(), dataset_id=dataset.dataset_id
    )
    assert [recording.uri for recording in recordings] == [str(first)]


def test_index_recordings__skips_same_file_name_in_the_same_call(
    patch_collection: None,  # noqa: ARG001
    tmp_path: Path,
) -> None:
    first = tmp_path / "bucket-a" / "recording.mcap"
    second = tmp_path / "bucket-b" / "recording.mcap"
    first.parent.mkdir()
    second.parent.mkdir()
    helpers.write_mcap(first)
    helpers.write_mcap(second)
    dataset = McapDataset.create(components=COMPONENTS, name="perception")

    sequence_sample_ids = add_mcaps.index_recordings(
        session=db_manager.persistent_session(),
        collection_id=dataset.collection_id,
        mcap_paths=[str(first), str(second)],
        sync_component=POINT_CLOUD_COMPONENT,
        components=COMPONENTS,
        sync_rule=matching.latest_at_or_before(max_diff_ns=MAX_PAIRING_DIFF_NS),
    )

    assert len(sequence_sample_ids) == 1
    recordings = recording_resolver.get_all_by_dataset_id(
        session=db_manager.persistent_session(), dataset_id=dataset.dataset_id
    )
    assert [recording.uri for recording in recordings] == [str(first)]


def test_index_recordings__indexes_same_file_name_after_a_broken_copy(
    patch_collection: None,  # noqa: ARG001
    tmp_path: Path,
) -> None:
    broken = tmp_path / "bucket-a" / "recording.mcap"
    valid = tmp_path / "bucket-b" / "recording.mcap"
    broken.parent.mkdir()
    valid.parent.mkdir()
    # A recording without the topics of the components cannot be indexed.
    helpers.write_unchunked_mcap(broken)
    helpers.write_mcap(valid)
    dataset = McapDataset.create(components=COMPONENTS, name="perception")

    sequence_sample_ids = add_mcaps.index_recordings(
        session=db_manager.persistent_session(),
        collection_id=dataset.collection_id,
        mcap_paths=[str(broken), str(valid)],
        sync_component=POINT_CLOUD_COMPONENT,
        components=COMPONENTS,
        sync_rule=matching.latest_at_or_before(max_diff_ns=MAX_PAIRING_DIFF_NS),
    )

    assert len(sequence_sample_ids) == 1
    recordings = recording_resolver.get_all_by_dataset_id(
        session=db_manager.persistent_session(), dataset_id=dataset.dataset_id
    )
    assert [recording.uri for recording in recordings] == [str(valid)]


def test_index_recordings__skips_duplicate_paths_in_the_same_call(
    patch_collection: None,  # noqa: ARG001
    mcap_path: Path,
) -> None:
    dataset = McapDataset.create(components=COMPONENTS, name="perception")

    sequence_sample_ids = add_mcaps.index_recordings(
        session=db_manager.persistent_session(),
        collection_id=dataset.collection_id,
        mcap_paths=[str(mcap_path), str(mcap_path)],
        sync_component=POINT_CLOUD_COMPONENT,
        components=COMPONENTS,
        sync_rule=matching.latest_at_or_before(max_diff_ns=MAX_PAIRING_DIFF_NS),
    )

    assert len(sequence_sample_ids) == 1
    recordings = recording_resolver.get_all_by_dataset_id(
        session=db_manager.persistent_session(), dataset_id=dataset.dataset_id
    )
    assert len(recordings) == 1


class TestMcapDatasetAddMcapsFromPath:
    @pytest.mark.usefixtures("both_transports")
    def test_add_mcaps_from_path(
        self,
        db_session: Session,
        tmp_path: Path,
    ) -> None:
        helpers.write_mcap(tmp_path / "first.mcap")
        helpers.write_mcap(tmp_path / "second.mcap")
        dataset = McapDataset.create(components=COMPONENTS, name="perception")

        dataset.add_mcaps_from_path(
            path=tmp_path,
            sync_component=POINT_CLOUD_COMPONENT,
            components=COMPONENTS,
            sync_rule=matching.latest_at_or_before(max_diff_ns=MAX_PAIRING_DIFF_NS),
        )

        recordings = recording_resolver.get_all_by_dataset_id(
            session=db_session, dataset_id=dataset.dataset_id
        )
        assert sorted(Path(recording.uri).name for recording in recordings) == [
            "first.mcap",
            "second.mcap",
        ]

    def test_add_mcaps_from_path__relative_path(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        mocker: MockerFixture,
    ) -> None:
        dataset = McapDataset.create(components=COMPONENTS, name="perception")
        transport = mocker.Mock()
        mocker.patch.object(active_transport._active, "transport", transport)
        monkeypatch.chdir(tmp_path)

        dataset.add_mcaps_from_path(
            path="bags", sync_component=POINT_CLOUD_COMPONENT, components=COMPONENTS
        )

        transport.ingestion.add_mcaps_from_path.assert_called_once_with(
            collection_id=dataset.collection_id,
            path=(tmp_path / "bags").as_posix(),
            sync_component=POINT_CLOUD_COMPONENT,
            components=COMPONENTS,
            sync_rule=add_mcaps.DEFAULT_SYNC_RULE,
            limit=None,
            reference_frame_ids=None,
            embed=True,
        )

    @pytest.mark.usefixtures("patch_collection")
    @pytest.mark.parametrize("path", ["", "  "])
    def test_add_mcaps_from_path__empty_path(self, path: str) -> None:
        dataset = McapDataset.create(components=COMPONENTS, name="perception")

        with pytest.raises(ValueError, match=r"^path must not be empty\.$"):
            dataset.add_mcaps_from_path(
                path=path, sync_component=POINT_CLOUD_COMPONENT, components=COMPONENTS
            )

    @pytest.mark.usefixtures("both_transports")
    def test_add_mcaps_from_path__tracks_ingest(
        self,
        mocker: MockerFixture,
        tmp_path: Path,
    ) -> None:
        mock_track = mocker.patch.object(tracking, "track")
        helpers.write_mcap(tmp_path / "recording.mcap")
        dataset = McapDataset.create(components=COMPONENTS, name="perception")

        dataset.add_mcaps_from_path(
            path=tmp_path,
            sync_component=POINT_CLOUD_COMPONENT,
            components=COMPONENTS,
            sync_rule=matching.latest_at_or_before(max_diff_ns=MAX_PAIRING_DIFF_NS),
        )

        mock_track.assert_called_once_with(
            event="samples_ingested",
            properties={"source": "local", "sample_type": "mcap", "format": "mcap"},
        )

    @pytest.mark.usefixtures("both_transports")
    def test_add_mcaps_from_path__skips_annotation_mcaps(
        self,
        db_session: Session,
        tmp_path: Path,
    ) -> None:
        helpers.write_mcap(tmp_path / "recording.mcap")
        helpers.write_mcap(tmp_path / "recording_labeled.mcap")
        dataset = McapDataset.create(components=COMPONENTS, name="perception")

        dataset.add_mcaps_from_path(
            path=tmp_path,
            sync_component=POINT_CLOUD_COMPONENT,
            components=COMPONENTS,
            sync_rule=matching.latest_at_or_before(max_diff_ns=MAX_PAIRING_DIFF_NS),
        )

        recordings = recording_resolver.get_all_by_dataset_id(
            session=db_session, dataset_id=dataset.dataset_id
        )
        assert [Path(recording.uri).name for recording in recordings] == ["recording.mcap"]

    @pytest.mark.usefixtures("both_transports")
    def test_add_mcaps_from_path__skips_already_present(
        self,
        db_session: Session,
        tmp_path: Path,
    ) -> None:
        helpers.write_mcap(tmp_path / "first.mcap")
        helpers.write_mcap(tmp_path / "second.mcap")
        dataset = McapDataset.create(components=COMPONENTS, name="perception")
        dataset.add_mcaps_from_path(
            path=tmp_path,
            sync_component=POINT_CLOUD_COMPONENT,
            components=COMPONENTS,
            sync_rule=matching.latest_at_or_before(max_diff_ns=MAX_PAIRING_DIFF_NS),
        )

        dataset.add_mcaps_from_path(
            path=tmp_path,
            sync_component=POINT_CLOUD_COMPONENT,
            components=COMPONENTS,
            sync_rule=matching.latest_at_or_before(max_diff_ns=MAX_PAIRING_DIFF_NS),
        )

        recordings = recording_resolver.get_all_by_dataset_id(
            session=db_session, dataset_id=dataset.dataset_id
        )
        assert sorted(Path(recording.uri).name for recording in recordings) == [
            "first.mcap",
            "second.mcap",
        ]
        sequences = mcap_group_sequence_resolver.get_all_by_collection_id(
            session=db_session, collection_id=dataset.collection_id, pagination=None
        )
        assert len(sequences.samples) == 2

    @pytest.mark.usefixtures("both_transports")
    def test_add_mcaps_from_path__limit(
        self,
        db_session: Session,
        tmp_path: Path,
    ) -> None:
        helpers.write_mcap(tmp_path / "first.mcap")
        helpers.write_mcap(tmp_path / "second.mcap")
        dataset = McapDataset.create(components=COMPONENTS, name="perception")

        dataset.add_mcaps_from_path(
            path=tmp_path,
            sync_component=POINT_CLOUD_COMPONENT,
            components=COMPONENTS,
            sync_rule=matching.latest_at_or_before(max_diff_ns=MAX_PAIRING_DIFF_NS),
            limit=1,
        )

        recordings = recording_resolver.get_all_by_dataset_id(
            session=db_session, dataset_id=dataset.dataset_id
        )
        assert len(recordings) == 1

    @pytest.mark.usefixtures("both_transports")
    def test_add_mcaps_from_path__filters_annotation_mcaps_before_limit(
        self,
        db_session: Session,
        tmp_path: Path,
    ) -> None:
        helpers.write_mcap(tmp_path / "a_labeled.mcap")
        helpers.write_mcap(tmp_path / "b.mcap")
        helpers.write_mcap(tmp_path / "c.mcap")
        dataset = McapDataset.create(components=COMPONENTS, name="perception")

        dataset.add_mcaps_from_path(
            path=tmp_path,
            sync_component=POINT_CLOUD_COMPONENT,
            components=COMPONENTS,
            sync_rule=matching.latest_at_or_before(max_diff_ns=MAX_PAIRING_DIFF_NS),
            limit=2,
        )

        recordings = recording_resolver.get_all_by_dataset_id(
            session=db_session,
            dataset_id=dataset.dataset_id,
        )
        assert sorted(Path(recording.uri).name for recording in recordings) == [
            "b.mcap",
            "c.mcap",
        ]

    def test_recording_paths__stops_discovery_at_limit(self) -> None:
        def discovered_paths() -> Iterator[str]:
            yield "a_labeled.mcap"
            yield "b.mcap"
            raise AssertionError("Discovery continued past the recording limit.")

        assert local_ingestion_transport._recording_paths(
            discovered_paths=discovered_paths(),
            limit=1,
        ) == ["b.mcap"]

    @pytest.mark.usefixtures("both_transports")
    def test_add_mcaps_from_path__invalid_limit(
        self,
        tmp_path: Path,
    ) -> None:
        dataset = McapDataset.create(components=COMPONENTS, name="perception")

        with pytest.raises(ValueError, match="limit must be greater than 0"):
            dataset.add_mcaps_from_path(
                path=tmp_path,
                sync_component=POINT_CLOUD_COMPONENT,
                components=COMPONENTS,
                limit=0,
            )

    @pytest.mark.usefixtures("both_transports")
    def test_add_mcaps_from_path__after_load(
        self,
        db_session: Session,
        tmp_path: Path,
    ) -> None:
        helpers.write_mcap(tmp_path / "first.mcap")
        McapDataset.create(components=COMPONENTS, name="perception")
        loaded = McapDataset.load(name="perception")

        loaded.add_mcaps_from_path(
            path=tmp_path,
            sync_component=POINT_CLOUD_COMPONENT,
            components=COMPONENTS,
            sync_rule=matching.latest_at_or_before(max_diff_ns=MAX_PAIRING_DIFF_NS),
        )

        recordings = recording_resolver.get_all_by_dataset_id(
            session=db_session, dataset_id=loaded.dataset_id
        )
        assert [Path(recording.uri).name for recording in recordings] == ["first.mcap"]

    @pytest.mark.usefixtures("both_transports")
    def test_add_mcaps_from_path__components_do_not_match(
        self,
        tmp_path: Path,
    ) -> None:
        McapDataset.create(components=COMPONENTS, name="perception")
        loaded = McapDataset.load(name="perception")

        with pytest.raises(ValueError, match="already exists with the components"):
            loaded.add_mcaps_from_path(
                path=tmp_path,
                sync_component=POINT_CLOUD_COMPONENT,
                components=[COMPONENTS[0]],
            )


def _get_sample_links(sequence_sample_id: UUID) -> list[SampleSequenceLinkTable]:
    """Read the slots of a sequence back, in order."""
    return sequence_resolver.get_sample_links(
        session=db_manager.persistent_session(), sequence_sample_id=sequence_sample_id
    )


def _paired_video_log_times_ns(dataset: McapDataset, sequence_sample_id: UUID) -> list[int]:
    """Return the log time of the video frame of each tick, in sequence order."""
    log_times_ns = []
    for link in _get_sample_links(sequence_sample_id=sequence_sample_id):
        group_sample = dataset.group_dataset.get_sample(sample_id=link.sample_id)
        frame_sample = group_sample[VIDEO_COMPONENT]
        assert isinstance(frame_sample, McapSample)
        log_times_ns.append(frame_sample.log_time_ns)
    return log_times_ns
