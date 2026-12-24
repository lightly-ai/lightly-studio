from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import replace
from pathlib import Path
from uuid import UUID

import pytest

from lightly_studio.core.mcap import add_labels, add_mcaps, matching
from lightly_studio.core.mcap.component_spec import McapComponentSpec
from lightly_studio.core.mcap.mcap_dataset import McapDataset
from lightly_studio.core.mcap.sequence import McapSequence
from lightly_studio.core.mcap.type_definitions import CuboidLabel, FrameTags, SceneUpdateLabels
from lightly_studio.database import db_manager
from lightly_studio.models.annotation.annotation_base import AnnotationBaseTable, AnnotationType
from lightly_studio.models.annotation.object_track import ObjectTrackCreate
from lightly_studio.models.mcap_group_component_definition import McapDataType
from lightly_studio.resolvers import annotation_resolver, object_track_resolver, tag_resolver
from tests.core.mcap import helpers

POINT_CLOUD_COMPONENT = "pcl_front"
MAX_PAIRING_DIFF_NS = 50_000_000
COMPONENTS = [
    McapComponentSpec(
        name="front",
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


def test_write_sequence_labels(
    patch_collection: None,  # noqa: ARG001
    tmp_path: Path,
) -> None:
    dataset, sequence, group_ids = _index_recording(tmp_path=tmp_path)
    timestamp_ns = helpers.LIDAR_LOG_TIMES_NS[0]
    messages = [
        (
            timestamp_ns + 10_000_000,
            SceneUpdateLabels(cuboids=(_cuboid(timestamp_ns=timestamp_ns, track_id=7, px=4.0),)),
        )
    ]

    add_labels.write_sequence_labels(
        dataset=dataset,
        sequence=sequence,
        annotation_mcap_uri="memory://foo_labeled.mcap",
        messages=messages,
    )

    annotations = annotation_resolver.get_all_by_parent_sample_ids(
        session=db_manager.persistent_session(),
        parent_sample_ids=group_ids,
        annotation_types=[AnnotationType.CUBOID_3D],
    )
    assert len(annotations) == 1
    assert annotations[0].parent_sample_id == group_ids[0]
    assert annotations[0].cuboid_3d_details is not None
    assert annotations[0].cuboid_3d_details.px == pytest.approx(4.0)
    assert annotations[0].annotation_label.annotation_label_name == "truck"
    assert annotations[0].object_track_id is not None
    track = object_track_resolver.get_by_id(
        session=db_manager.persistent_session(),
        object_track_id=annotations[0].object_track_id,
    )
    assert track is not None
    assert track.source_track_id == 7


def test_write_sequence_labels__overwrite_deletes_empty_tracks(
    patch_collection: None,  # noqa: ARG001
    tmp_path: Path,
) -> None:
    dataset, sequence, _ = _index_recording(tmp_path=tmp_path)
    timestamp_ns = helpers.LIDAR_LOG_TIMES_NS[0]
    # Track 8 is a parent track without cuboids of its own.
    _write_cuboids(
        dataset=dataset,
        sequence=sequence,
        cuboids=(_cuboid(timestamp_ns=timestamp_ns, track_id=7, parent_track_id=8),),
    )

    _write_cuboids(
        dataset=dataset,
        sequence=sequence,
        cuboids=(_cuboid(timestamp_ns=timestamp_ns, track_id=1),),
        overwrite=True,
    )

    tracks = object_track_resolver.get_all_by_dataset_id(
        session=db_manager.persistent_session(), dataset_id=dataset.dataset_id
    )
    # The new track reuses the number of a deleted track.
    assert [(track.source_track_id, track.object_track_number) for track in tracks] == [(1, 1)]


def test_write_sequence_labels__reuses_free_track_numbers(
    patch_collection: None,  # noqa: ARG001
    tmp_path: Path,
) -> None:
    dataset, sequence, _ = _index_recording(tmp_path=tmp_path)
    timestamp_ns = helpers.LIDAR_LOG_TIMES_NS[0]
    object_track_resolver.create_many(
        session=db_manager.persistent_session(),
        tracks=[ObjectTrackCreate(object_track_number=2, dataset_id=dataset.dataset_id)],
    )

    _write_cuboids(
        dataset=dataset,
        sequence=sequence,
        cuboids=(
            _cuboid(timestamp_ns=timestamp_ns, track_id=1),
            _cuboid(timestamp_ns=timestamp_ns, track_id=7),
        ),
    )

    tracks = object_track_resolver.get_all_by_dataset_id(
        session=db_manager.persistent_session(), dataset_id=dataset.dataset_id
    )
    number_by_source_track = {track.source_track_id: track.object_track_number for track in tracks}
    assert number_by_source_track == {None: 2, 1: 1, 7: 3}


def test_write_sequence_labels__overwrite_keeps_annotations_of_invalid_labels(
    patch_collection: None,  # noqa: ARG001
    tmp_path: Path,
) -> None:
    dataset, sequence, group_ids = _index_recording(tmp_path=tmp_path)
    timestamp_ns = helpers.LIDAR_LOG_TIMES_NS[0]
    _write_cuboids(
        dataset=dataset,
        sequence=sequence,
        cuboids=(_cuboid(timestamp_ns=timestamp_ns, track_id=1),),
    )
    # Tracks 7 and 8 parent each other.
    invalid_cuboids = (
        _cuboid(timestamp_ns=timestamp_ns, track_id=7, parent_track_id=8),
        _cuboid(timestamp_ns=timestamp_ns, track_id=8, parent_track_id=7),
    )

    with pytest.raises(ValueError, match="A parent track must not have a parent track itself"):
        _write_cuboids(dataset=dataset, sequence=sequence, cuboids=invalid_cuboids, overwrite=True)

    assert len(_cuboid_annotations(group_ids=group_ids)) == 1


def test_write_sequence_labels__overwrite_keeps_annotations_without_matched_labels(
    patch_collection: None,  # noqa: ARG001
    tmp_path: Path,
) -> None:
    dataset, sequence, group_ids = _index_recording(tmp_path=tmp_path)
    timestamp_ns = helpers.LIDAR_LOG_TIMES_NS[0]
    _write_cuboids(
        dataset=dataset,
        sequence=sequence,
        cuboids=(_cuboid(timestamp_ns=timestamp_ns, track_id=1),),
    )
    # No tick has this timestamp.
    unmatched_cuboids = (_cuboid(timestamp_ns=timestamp_ns + 1, track_id=1),)

    with pytest.raises(ValueError, match="matches a tick of the sequence"):
        _write_cuboids(
            dataset=dataset, sequence=sequence, cuboids=unmatched_cuboids, overwrite=True
        )

    assert len(_cuboid_annotations(group_ids=group_ids)) == 1
    tracks = object_track_resolver.get_all_by_dataset_id(
        session=db_manager.persistent_session(), dataset_id=dataset.dataset_id
    )
    assert len(tracks) == 1


def test_write_sequence_labels__overwrite_keeps_annotations_with_only_reserved_frame_tags(
    patch_collection: None,  # noqa: ARG001
    tmp_path: Path,
) -> None:
    dataset, sequence, group_ids = _index_recording(tmp_path=tmp_path)
    timestamp_ns = helpers.LIDAR_LOG_TIMES_NS[0]
    _write_cuboids(
        dataset=dataset,
        sequence=sequence,
        cuboids=(_cuboid(timestamp_ns=timestamp_ns, track_id=1),),
    )
    reserved_tags_only = SceneUpdateLabels(
        cuboids=(),
        frame_tags=FrameTags(timestamp_ns=timestamp_ns, tags=("lightly_x",), note=None),
    )

    with pytest.raises(ValueError, match="matches a tick of the sequence"):
        add_labels.write_sequence_labels(
            dataset=dataset,
            sequence=sequence,
            annotation_mcap_uri="memory://reserved_tags.mcap",
            messages=[(timestamp_ns, reserved_tags_only)],
            overwrite=True,
        )

    assert len(_cuboid_annotations(group_ids=group_ids)) == 1


def test_write_sequence_labels__checks_attributes_of_unmatched_cuboids(
    patch_collection: None,  # noqa: ARG001
    tmp_path: Path,
) -> None:
    dataset, sequence, group_ids = _index_recording(tmp_path=tmp_path)
    timestamp_ns = helpers.LIDAR_LOG_TIMES_NS[0]
    matched_cuboid = _cuboid(timestamp_ns=timestamp_ns, track_id=1)
    # No tick has this timestamp.
    unmatched_cuboid = replace(
        _cuboid(timestamp_ns=timestamp_ns + 1, track_id=1), attributes=(("colour", "red"),)
    )

    with pytest.raises(ValueError, match="The dataset has no attributes named 'colour'"):
        _write_cuboids(
            dataset=dataset, sequence=sequence, cuboids=(matched_cuboid, unmatched_cuboid)
        )

    assert _cuboid_annotations(group_ids=group_ids) == []
    tracks = object_track_resolver.get_all_by_dataset_id(
        session=db_manager.persistent_session(), dataset_id=dataset.dataset_id
    )
    assert tracks == []


@pytest.mark.parametrize("connect_transport", ["remote"], indirect=True)
@pytest.mark.usefixtures("patch_collection")
def test_write_sequence_labels__attributes_on_remote_server(
    connect_transport: Callable[[], None],
    tmp_path: Path,
) -> None:
    dataset, sequence, _ = _index_recording(tmp_path=tmp_path)
    cuboid = replace(
        _cuboid(timestamp_ns=helpers.LIDAR_LOG_TIMES_NS[0], track_id=1),
        attributes=(("visibility", "fair"),),
    )
    connect_transport()

    with pytest.raises(ValueError, match="Attributes are not supported on a remote server"):
        _write_cuboids(dataset=dataset, sequence=sequence, cuboids=(cuboid,))


@pytest.mark.parametrize("connect_transport", ["local", "remote"], indirect=True)
@pytest.mark.usefixtures("patch_collection")
def test_write_sequence_labels__frame_tags(
    connect_transport: Callable[[], None],
    tmp_path: Path,
) -> None:
    dataset, sequence, group_ids = _index_recording(tmp_path=tmp_path)
    session = db_manager.persistent_session()
    connect_transport()
    first_ns, second_ns = helpers.LIDAR_LOG_TIMES_NS[0], helpers.LIDAR_LOG_TIMES_NS[1]
    messages = [
        (
            first_ns,
            SceneUpdateLabels(
                cuboids=(),
                frame_tags=FrameTags(
                    timestamp_ns=first_ns, tags=("lidar_dropout", "night"), note=None
                ),
            ),
        ),
        (
            second_ns,
            SceneUpdateLabels(
                cuboids=(),
                frame_tags=FrameTags(timestamp_ns=second_ns, tags=("lidar_dropout",), note=None),
            ),
        ),
    ]

    add_labels.write_sequence_labels(
        dataset=dataset,
        sequence=sequence,
        annotation_mcap_uri="memory://foo_labeled.mcap",
        messages=messages,
    )

    tags = tag_resolver.get_all_by_collection_id(
        session=session, collection_id=dataset.group_dataset.collection_id
    )
    sample_ids_by_tag_name = {
        tag.name: set(tag_resolver.get_sample_ids_by_tag_id(session=session, tag_id=tag.tag_id))
        for tag in tags
    }
    assert sample_ids_by_tag_name == {
        "lidar_dropout": {group_ids[0], group_ids[1]},
        "night": {group_ids[0]},
    }


def test_write_sequence_labels__links_parent_tracks(
    patch_collection: None,  # noqa: ARG001
    tmp_path: Path,
) -> None:
    dataset, sequence, _ = _index_recording(tmp_path=tmp_path)
    timestamp_ns = helpers.LIDAR_LOG_TIMES_NS[0]
    # Track 8 has a parent with cuboids. Track 9 has a parent without cuboids.
    cuboids = (
        _cuboid(timestamp_ns=timestamp_ns, track_id=7),
        _cuboid(timestamp_ns=timestamp_ns, track_id=8, parent_track_id=7),
        _cuboid(timestamp_ns=timestamp_ns, track_id=9, parent_track_id=5),
    )

    add_labels.write_sequence_labels(
        dataset=dataset,
        sequence=sequence,
        annotation_mcap_uri="memory://foo_labeled.mcap",
        messages=[(timestamp_ns, SceneUpdateLabels(cuboids=cuboids))],
    )

    tracks = object_track_resolver.get_all_by_dataset_id(
        session=db_manager.persistent_session(), dataset_id=dataset.dataset_id
    )
    by_source = {track.source_track_id: track for track in tracks}
    assert set(by_source) == {5, 7, 8, 9}
    assert by_source[5].parent_object_track_id is None
    assert by_source[7].parent_object_track_id is None
    assert by_source[8].parent_object_track_id == by_source[7].object_track_id
    assert by_source[9].parent_object_track_id == by_source[5].object_track_id
    assert sorted(track.object_track_number for track in tracks) == [1, 2, 3, 4]


def test_write_sequence_labels__untracked_cuboids_get_own_tracks(
    patch_collection: None,  # noqa: ARG001
    tmp_path: Path,
) -> None:
    dataset, sequence, group_ids = _index_recording(tmp_path=tmp_path)
    timestamp_ns = helpers.LIDAR_LOG_TIMES_NS[0]
    # Track 7 has a parent 8. The untracked ids must not reuse 7 or 8.
    cuboids = (
        _cuboid(timestamp_ns=timestamp_ns, track_id=7, parent_track_id=8),
        _cuboid(timestamp_ns=timestamp_ns, track_id=None, px=5.0),
        _cuboid(timestamp_ns=timestamp_ns, track_id=None, px=6.0),
    )

    _write_cuboids(dataset=dataset, sequence=sequence, cuboids=cuboids)

    annotations = _cuboid_annotations(group_ids=group_ids)
    assert len({annotation.object_track_id for annotation in annotations}) == 3
    tracks = object_track_resolver.get_all_by_dataset_id(
        session=db_manager.persistent_session(), dataset_id=dataset.dataset_id
    )
    untracked_tracks = [track for track in tracks if track.source_track_id is None]
    source_ids = {track.source_track_id for track in tracks if track.source_track_id is not None}
    assert len(untracked_tracks) == 2
    assert source_ids == {7, 8}
    assert all(track.parent_object_track_id is None for track in untracked_tracks)
    assert sorted(track.object_track_number for track in tracks) == [1, 2, 3, 4]


def test_write_sequence_labels__conflicting_parent_tracks(
    patch_collection: None,  # noqa: ARG001
    tmp_path: Path,
) -> None:
    dataset, sequence, _ = _index_recording(tmp_path=tmp_path)
    timestamp_ns = helpers.LIDAR_LOG_TIMES_NS[0]
    cuboids = (
        _cuboid(timestamp_ns=timestamp_ns, track_id=8, parent_track_id=7),
        _cuboid(timestamp_ns=timestamp_ns, track_id=8, parent_track_id=6),
    )

    with pytest.raises(ValueError, match="Track 8 has more than one parent track id"):
        add_labels.write_sequence_labels(
            dataset=dataset,
            sequence=sequence,
            annotation_mcap_uri="memory://foo_labeled.mcap",
            messages=[(timestamp_ns, SceneUpdateLabels(cuboids=cuboids))],
        )


def test_write_sequence_labels__parent_track_cycle(
    patch_collection: None,  # noqa: ARG001
    tmp_path: Path,
) -> None:
    dataset, sequence, _ = _index_recording(tmp_path=tmp_path)
    timestamp_ns = helpers.LIDAR_LOG_TIMES_NS[0]
    # Track 1 is a root. Tracks 7 and 8 parent each other.
    cuboids = (
        _cuboid(timestamp_ns=timestamp_ns, track_id=1),
        _cuboid(timestamp_ns=timestamp_ns, track_id=7, parent_track_id=8),
        _cuboid(timestamp_ns=timestamp_ns, track_id=8, parent_track_id=7),
    )

    with pytest.raises(ValueError, match="A parent track must not have a parent track itself"):
        add_labels.write_sequence_labels(
            dataset=dataset,
            sequence=sequence,
            annotation_mcap_uri="memory://foo_labeled.mcap",
            messages=[(timestamp_ns, SceneUpdateLabels(cuboids=cuboids))],
        )

    tracks = object_track_resolver.get_all_by_dataset_id(
        session=db_manager.persistent_session(), dataset_id=dataset.dataset_id
    )
    assert len(tracks) == 0


def _index_recording(tmp_path: Path) -> tuple[McapDataset, McapSequence, list[UUID]]:
    mcap_path = helpers.write_mcap(tmp_path / "recording.mcap")
    dataset = McapDataset.create(components=COMPONENTS, name="perception")
    add_mcaps.index_recording(
        session=db_manager.persistent_session(),
        collection_id=dataset.collection_id,
        mcap_path=str(mcap_path),
        sync_component=POINT_CLOUD_COMPONENT,
        components=COMPONENTS,
        sync_rule=matching.latest_at_or_before(max_diff_ns=MAX_PAIRING_DIFF_NS),
    )
    sequence = dataset.get_sequences()[0]
    group_ids = [entry.sample_id for entry in sequence.get_samples()]
    return dataset, sequence, group_ids


def _cuboid(
    timestamp_ns: int, track_id: int | None, px: float = 4.0, parent_track_id: int | None = None
) -> CuboidLabel:
    return CuboidLabel(
        timestamp_ns=timestamp_ns,
        frame_id="odom",
        class_name="truck",
        track_id=track_id,
        parent_track_id=parent_track_id,
        interpolated=False,
        position=(px, 0.0, 0.5),
        rotation=(0.0, 0.0, 0.0, 1.0),
        size=(2.0, 1.0, 1.5),
    )


def _write_cuboids(
    dataset: McapDataset,
    sequence: McapSequence,
    cuboids: tuple[CuboidLabel, ...],
    overwrite: bool = False,
) -> None:
    add_labels.write_sequence_labels(
        dataset=dataset,
        sequence=sequence,
        annotation_mcap_uri="memory://foo_labeled.mcap",
        messages=[(cuboids[0].timestamp_ns, SceneUpdateLabels(cuboids=cuboids))],
        overwrite=overwrite,
    )


def _cuboid_annotations(group_ids: list[UUID]) -> Sequence[AnnotationBaseTable]:
    return annotation_resolver.get_all_by_parent_sample_ids(
        session=db_manager.persistent_session(),
        parent_sample_ids=group_ids,
        annotation_types=[AnnotationType.CUBOID_3D],
    )
