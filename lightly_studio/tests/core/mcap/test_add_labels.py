from __future__ import annotations

from pathlib import Path
from uuid import uuid4

import pytest
from pytest_mock import MockerFixture
from sqlmodel import Session

from lightly_studio.core.mcap import add_labels
from lightly_studio.core.mcap.errors import McapAccessError
from lightly_studio.core.mcap.sequence import McapSequenceEntry
from lightly_studio.core.mcap.type_definitions import CuboidLabel, FrameTags, SceneUpdateLabels
from lightly_studio.database import db_manager
from lightly_studio.models.annotation.object_track import ObjectTrackCreate
from lightly_studio.resolvers import object_track_resolver, tag_resolver
from lightly_studio.transport import active_transport
from tests.core.mcap import helpers
from tests.export import mcap_helpers
from tests.helpers_resolvers import create_collection

TIMESTAMP_NS = helpers.LIDAR_LOG_TIMES_NS[0]
SCENE_UPDATE_SCHEMA = "foxglove_msgs/msg/SceneUpdate"
SCENE_UPDATE_TOPIC = "/scene_update"


def _cuboid(timestamp_ns: int = TIMESTAMP_NS, track_id: int = 1, px: float = 4.0) -> CuboidLabel:
    return CuboidLabel(
        timestamp_ns=timestamp_ns,
        frame_id="odom",
        class_name="truck",
        track_id=track_id,
        parent_track_id=None,
        interpolated=False,
        position=(px, 0.0, 0.5),
        rotation=(0.0, 0.0, 0.0, 1.0),
        size=(2.0, 1.0, 1.5),
    )


def test_match_labels__joins_cuboid_to_tick() -> None:
    group_id = uuid4()
    ticks = {TIMESTAMP_NS: group_id}
    messages = [(TIMESTAMP_NS, SceneUpdateLabels(cuboids=(_cuboid(),)))]

    matched = add_labels.match_labels(messages=messages, ticks=ticks)

    assert matched.matched_count == 1
    assert matched.unmatched_count == 0
    assert matched.cuboids_by_group[group_id][0].track_id == 1


def test_match_labels__unmatched_entity(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("WARNING")
    group_id = uuid4()
    ticks = {TIMESTAMP_NS: group_id}
    messages = [(TIMESTAMP_NS, SceneUpdateLabels(cuboids=(_cuboid(timestamp_ns=9_999_000_000),)))]

    matched = add_labels.match_labels(messages=messages, ticks=ticks)
    add_labels.log_match_summary(
        annotation_mcap_uri="memory://foo_labeled.mcap",
        matched=matched,
        ticks=ticks,
        messages=messages,
    )

    assert matched.matched_count == 0
    assert matched.unmatched_count == 1
    assert matched.cuboids_by_group == {}
    assert "Clock mismatch" in caplog.text
    assert "first ticks" in caplog.text
    assert str(TIMESTAMP_NS) in caplog.text


def test_match_labels__empty_scene_is_counted(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    ticks = {TIMESTAMP_NS: uuid4()}
    messages = [(TIMESTAMP_NS, SceneUpdateLabels(cuboids=()))]

    matched = add_labels.match_labels(messages=messages, ticks=ticks)
    add_labels.log_match_summary(
        annotation_mcap_uri="memory://foo_labeled.mcap",
        matched=matched,
        ticks=ticks,
        messages=messages,
    )

    assert matched.empty_count == 1
    assert matched.matched_count == 0
    assert matched.unmatched_count == 0
    assert "1 empty messages" in caplog.text
    assert "Clock mismatch" not in caplog.text


def test_match_labels__frame_tags() -> None:
    group_id = uuid4()
    ticks = {TIMESTAMP_NS: group_id}
    frame_tags = FrameTags(timestamp_ns=TIMESTAMP_NS, tags=("lidar_dropout",), note="sparse")
    messages = [(TIMESTAMP_NS, SceneUpdateLabels(cuboids=(), frame_tags=frame_tags))]

    matched = add_labels.match_labels(messages=messages, ticks=ticks)

    assert matched.tags_by_group[group_id] == frame_tags
    assert matched.matched_count == 1


def test_match_labels__only_reserved_frame_tags_are_empty() -> None:
    ticks = {TIMESTAMP_NS: uuid4()}
    frame_tags = FrameTags(timestamp_ns=TIMESTAMP_NS, tags=("lightly_x",), note=None)
    messages = [(TIMESTAMP_NS, SceneUpdateLabels(cuboids=(), frame_tags=frame_tags))]

    matched = add_labels.match_labels(messages=messages, ticks=ticks)

    assert matched.tags_by_group == {}
    assert matched.empty_count == 1
    assert matched.matched_count == 0


def test_match_labels__duplicate_frame_tags() -> None:
    group_id = uuid4()
    ticks = {TIMESTAMP_NS: group_id}
    frame_tags = FrameTags(timestamp_ns=TIMESTAMP_NS, tags=("lidar_dropout",), note=None)
    messages = [
        (TIMESTAMP_NS, SceneUpdateLabels(cuboids=(), frame_tags=frame_tags)),
        (TIMESTAMP_NS, SceneUpdateLabels(cuboids=(), frame_tags=frame_tags)),
    ]

    with pytest.raises(McapAccessError, match="Multiple frame tag entities"):
        add_labels.match_labels(messages=messages, ticks=ticks)


def test_ticks_by_timestamp__drops_missing_time() -> None:
    group_id = uuid4()
    entries = [
        McapSequenceEntry(sample_id=group_id, seq_number=0, timestamp_ns=TIMESTAMP_NS),
        McapSequenceEntry(sample_id=uuid4(), seq_number=1, timestamp_ns=None),
    ]

    ticks = add_labels.ticks_by_timestamp(entries=entries)

    assert ticks == {TIMESTAMP_NS: group_id}


def test_ticks_by_timestamp__duplicate_timestamp() -> None:
    entries = [
        McapSequenceEntry(sample_id=uuid4(), seq_number=0, timestamp_ns=TIMESTAMP_NS),
        McapSequenceEntry(sample_id=uuid4(), seq_number=1, timestamp_ns=TIMESTAMP_NS),
    ]

    with pytest.raises(ValueError, match="multiple ticks"):
        add_labels.ticks_by_timestamp(entries=entries)


def test_read_scene_updates(tmp_path: Path) -> None:
    path = helpers.write_json_mcap(
        path=tmp_path / "foo_labeled.mcap",
        topic=SCENE_UPDATE_TOPIC,
        schema_name=SCENE_UPDATE_SCHEMA,
        messages=[
            (
                TIMESTAMP_NS,
                {
                    "entities": [
                        {
                            "id": "truck_1",
                            "timestamp": {
                                "sec": TIMESTAMP_NS // 1_000_000_000,
                                "nsec": TIMESTAMP_NS % 1_000_000_000,
                            },
                            "frame_id": "odom",
                            "metadata": [
                                {"key": "class", "value": "truck"},
                                {"key": "track_id", "value": "7"},
                            ],
                            "cubes": [
                                {
                                    "pose": {
                                        "position": {"x": 4.0, "y": 0.0, "z": 0.5},
                                        "orientation": {"x": 0.0, "y": 0.0, "z": 0.0, "w": 1.0},
                                    },
                                    "size": {"x": 2.0, "y": 1.0, "z": 1.5},
                                }
                            ],
                        }
                    ]
                },
            )
        ],
    )

    messages = add_labels.read_scene_updates(
        annotation_mcap_uri=str(path),
        topic=SCENE_UPDATE_TOPIC,
    )

    assert len(messages) == 1
    log_time_ns, labels = messages[0]
    assert log_time_ns == TIMESTAMP_NS
    assert labels.cuboids[0].track_id == 7
    assert labels.cuboids[0].timestamp_ns == TIMESTAMP_NS


@pytest.mark.usefixtures("both_transports")
def test_allocate_tracks__in_batches(persistent_session: Session, mocker: MockerFixture) -> None:
    mocker.patch.object(add_labels, "MAX_FREE_OBJECT_TRACK_NUMBERS", 2)
    get_numbers = mocker.spy(
        active_transport.get_transport().annotations, "get_free_object_track_numbers"
    )
    dataset_id = create_collection(session=persistent_session).dataset_id
    object_track_resolver.create_many(
        session=persistent_session,
        tracks=[ObjectTrackCreate(object_track_number=2, dataset_id=dataset_id)],
    )

    # Tracks 10, 11 and 12 are root tracks. Tracks 20, 21 and 22 have a parent.
    track_ids = add_labels._allocate_tracks(
        dataset_id=dataset_id,
        parent_by_source={10: None, 20: 10, 11: None, 21: 12, 12: None, 22: 10},
        untracked_ids=set(),
    )

    assert [call.kwargs["count"] for call in get_numbers.call_args_list] == [2, 1, 2, 1]
    tracks = object_track_resolver.get_by_ids(
        session=persistent_session, object_track_ids=list(track_ids.values())
    )
    assert {
        track.source_track_id: (track.object_track_number, track.parent_object_track_id)
        for track in tracks
    } == {
        10: (1, None),
        11: (3, None),
        12: (4, None),
        20: (5, track_ids[10]),
        21: (6, track_ids[12]),
        22: (7, track_ids[10]),
    }


@pytest.mark.usefixtures("patch_collection")
def test_add_labels__skips_reserved_frame_tags(
    tmp_path: Path,
) -> None:
    dataset, sequence, group_ids = mcap_helpers.index_recording(tmp_path=tmp_path)
    first_ns = helpers.LIDAR_LOG_TIMES_NS[0]

    add_labels.write_sequence_labels(
        dataset=dataset,
        sequence=sequence,
        annotation_mcap_uri="memory://reserved_tags.mcap",
        messages=[
            (
                first_ns,
                SceneUpdateLabels(
                    cuboids=(),
                    frame_tags=FrameTags(
                        timestamp_ns=first_ns, tags=("lightly_x", "keep_me"), note=None
                    ),
                ),
            ),
        ],
    )

    tag_names = tag_resolver.get_names_by_sample_ids(
        session=db_manager.persistent_session(), sample_ids=group_ids
    )
    assert tag_names == {group_ids[0]: ["keep_me"]}
