from __future__ import annotations

import uuid
from pathlib import Path

import numpy as np
import pytest
from pytest_mock import MockerFixture
from sqlmodel import Session

from lightly_studio.core.mcap.errors import TransformNotFoundError
from lightly_studio.models.annotation.annotation_base import AnnotationCreate
from lightly_studio.models.annotation.cuboid_3d import Cuboid3DCreate
from lightly_studio.models.annotation.object_track import ObjectTrackCreate
from lightly_studio.models.dynamic_transform import DynamicTransformCoverage, DynamicTransformCreate
from lightly_studio.models.sequence import SampleSequenceLinkTable
from lightly_studio.models.static_transform import StaticTransformCreate
from lightly_studio.resolvers import (
    annotation_resolver,
    dynamic_transform_resolver,
    group_resolver,
    object_track_resolver,
    static_transform_resolver,
)
from lightly_studio.services import recording_service
from lightly_studio.services.recording_service.get_sequence_tracks import (
    _dynamic_edge_frames_lookup,
    _FrameMappingCheck,
    _is_covered,
)
from tests.core.mcap import helpers as mcap_helpers
from tests.helpers_resolvers import create_annotation_label, cuboid_create
from tests.resolvers.mcap_group_sequence_resolver import helpers
from tests.resolvers.mcap_group_sequence_resolver.helpers import McapSequenceFixture
from tests.resolvers.static_transform_resolver.helpers import create_recording


def test_get_sequence_tracks(db_session: Session) -> None:
    fixture = _create_tracked_sequence(session=db_session, timestamps_ns=[1_000, 1_001])

    result = recording_service.get_sequence_tracks(
        session=db_session,
        dataset_id=fixture.sequence_collection.dataset_id,
        sequence_id=fixture.sample_id,
    )

    assert result is not None
    assert len(result.tracks) == 1
    track = result.tracks[0]
    assert track.object_track_number == 7
    assert track.annotation_label_name == "truck"
    assert [annotation.seq_number for annotation in track.annotations] == [0, 1]
    assert [annotation.frame_id for annotation in track.annotations] == ["odom", "odom"]


def test_get_sequence_tracks__target_frame_of_cuboids(db_session: Session) -> None:
    # The cuboids are already in "odom", so no transform is needed.
    fixture = _create_tracked_sequence(session=db_session, timestamps_ns=[None, 1_001])

    result = recording_service.get_sequence_tracks(
        session=db_session,
        dataset_id=fixture.sequence_collection.dataset_id,
        sequence_id=fixture.sample_id,
        target_frame_id="odom",
    )

    assert result is not None
    assert [annotation.seq_number for annotation in result.tracks[0].annotations] == [0, 1]


def test_get_sequence_tracks__hides_ticks_without_timestamp(db_session: Session) -> None:
    # Tick 0 has no timestamp, so its "odom" cuboid cannot be mapped to "base_link".
    fixture = _create_tracked_sequence(session=db_session, timestamps_ns=[None])

    result = recording_service.get_sequence_tracks(
        session=db_session,
        dataset_id=fixture.sequence_collection.dataset_id,
        sequence_id=fixture.sample_id,
        target_frame_id="base_link",
    )

    assert result is not None
    assert len(result.tracks) == 1
    assert result.tracks[0].annotations == []


def test_get_sequence_tracks__keeps_sensor_frame_cuboids_without_transform(
    db_session: Session,
) -> None:
    # Without a timestamp the scene shows the sensor frames, so a cuboid drawn there stays
    # visible while an "odom" one does not.
    fixture = _create_tracked_sequence(
        session=db_session, timestamps_ns=[None], frame_id="livox_front_left"
    )

    result = recording_service.get_sequence_tracks(
        session=db_session,
        dataset_id=fixture.sequence_collection.dataset_id,
        sequence_id=fixture.sample_id,
        target_frame_id="base_link",
    )

    assert result is not None
    assert [annotation.seq_number for annotation in result.tracks[0].annotations] == [0]


def test_get_sequence_tracks__hides_ticks_without_transform_to_target_frame(
    db_session: Session, tmp_path: Path
) -> None:
    # "odom" is fixed in "map". The pose of "base_link" in "map" is known only near tick 0.
    mcap_path = mcap_helpers.write_mcap(path=tmp_path / "recording.mcap")
    fixture = _create_tracked_sequence(
        session=db_session,
        timestamps_ns=[1_000_000_000, 5_000_000_000],
        frame_id="odom",
        uri=str(mcap_path),
    )
    static_transform_resolver.create_many(
        session=db_session,
        rows=[
            StaticTransformCreate(
                recording_id=fixture.recording_id,
                parent="map",
                child="odom",
                qx=0.0,
                qy=0.0,
                qz=0.0,
                qw=1.0,
                tx=0.0,
                ty=0.0,
                tz=0.0,
            )
        ],
    )
    _store_edges(
        session=db_session,
        recording_id=fixture.recording_id,
        edges=[("map", "base_link", 1_000_000_000)],
    )

    result = recording_service.get_sequence_tracks(
        session=db_session,
        dataset_id=fixture.sequence_collection.dataset_id,
        sequence_id=fixture.sample_id,
        target_frame_id="base_link",
    )

    assert result is not None
    assert [annotation.seq_number for annotation in result.tracks[0].annotations] == [0]


def test_get_sequence_tracks__unknown_sequence(db_session: Session) -> None:
    fixture = helpers.create_mcap_sequence(session=db_session)

    result = recording_service.get_sequence_tracks(
        session=db_session,
        dataset_id=fixture.sequence_collection.dataset_id,
        sequence_id=fixture.group_collection.collection_id,
    )

    assert result is None


class TestFrameMappingCheck:
    def test_can_map__reuses_the_result_for_the_same_frames(self, mocker: MockerFixture) -> None:
        reader = mocker.MagicMock()
        check = _FrameMappingCheck(reader=reader, target_frame_id="base_link", static_transforms=[])

        for timestamp_ns in [1_000_000_000, 2_000_000_000]:
            assert check.can_map(
                source_frame_ids={"odom"},
                timestamp_ns=timestamp_ns,
                dynamic_edge_frames=(("odom", "base_link"),),
            )
        reader.get_transform_at.assert_called_once()
        dynamic_transforms = reader.get_transform_at.call_args.kwargs["dynamic_transforms"]
        assert [
            (edge.parent_frame_id, edge.child_frame_id, edge.timestamp_ns)
            for edge in dynamic_transforms
        ] == [("odom", "base_link", 1_000_000_000)]

    def test_can_map__checks_other_frames_again(self, mocker: MockerFixture) -> None:
        reader = mocker.MagicMock()
        reader.get_transform_at.side_effect = [np.eye(4), TransformNotFoundError("No chain.")]
        check = _FrameMappingCheck(reader=reader, target_frame_id="base_link", static_transforms=[])

        assert check.can_map(
            source_frame_ids={"odom"},
            timestamp_ns=1_000_000_000,
            dynamic_edge_frames=(("odom", "base_link"),),
        )
        assert not check.can_map(
            source_frame_ids={"odom"},
            timestamp_ns=2_000_000_000,
            dynamic_edge_frames=(("map", "base_link"),),
        )
        assert reader.get_transform_at.call_count == 2

    def test_can_map__reuses_a_missing_chain(self, mocker: MockerFixture) -> None:
        reader = mocker.MagicMock()
        reader.get_transform_at.side_effect = TransformNotFoundError("No chain.")
        check = _FrameMappingCheck(reader=reader, target_frame_id="base_link", static_transforms=[])

        for timestamp_ns in [1_000_000_000, 2_000_000_000]:
            assert not check.can_map(
                source_frame_ids={"odom"}, timestamp_ns=timestamp_ns, dynamic_edge_frames=()
            )
        reader.get_transform_at.assert_called_once()

    def test_can_map__dynamic_transforms_from_the_file(self, mocker: MockerFixture) -> None:
        reader = mocker.MagicMock()
        check = _FrameMappingCheck(reader=reader, target_frame_id="base_link", static_transforms=[])

        for timestamp_ns in [1_000_000_000, 2_000_000_000]:
            assert check.can_map(
                source_frame_ids={"odom"}, timestamp_ns=timestamp_ns, dynamic_edge_frames=None
            )
        assert reader.get_transform_at.call_count == 2
        assert reader.get_transform_at.call_args.kwargs["dynamic_transforms"] is None


def test_dynamic_edge_frames_lookup(db_session: Session) -> None:
    recording_id = create_recording(session=db_session)
    _store_edges(
        session=db_session,
        recording_id=recording_id,
        edges=[("map", "odom", 0), ("map", "odom", 1_000_000_000), ("odom", "lidar", 0)],
    )

    lookup = _dynamic_edge_frames_lookup(
        session=db_session, recording_id=recording_id, start_ns=0, end_ns=1_000_000_000
    )

    assert lookup(0) == (("odom", "lidar"), ("map", "odom"))
    assert lookup(500_000_000) == ()
    assert lookup(1_000_000_000) == (("map", "odom"),)


def test_dynamic_edge_frames_lookup__child_with_two_parents(db_session: Session) -> None:
    # The closest edge decides the parent of "odom" at each capture time.
    recording_id = create_recording(session=db_session)
    _store_edges(
        session=db_session,
        recording_id=recording_id,
        edges=[("map", "odom", 0), ("world", "odom", 50_000_000)],
    )

    lookup = _dynamic_edge_frames_lookup(
        session=db_session, recording_id=recording_id, start_ns=0, end_ns=50_000_000
    )

    assert lookup(10_000_000) == (("map", "odom"),)
    assert lookup(40_000_000) == (("world", "odom"),)


def test_dynamic_edge_frames_lookup__no_edge_in_the_range(db_session: Session) -> None:
    recording_id = create_recording(session=db_session)
    _store_edges(session=db_session, recording_id=recording_id, edges=[("map", "odom", 0)])

    lookup = _dynamic_edge_frames_lookup(
        session=db_session, recording_id=recording_id, start_ns=1_000, end_ns=2_000
    )

    assert lookup(1_500) == ()


def test_dynamic_edge_frames_lookup__no_stored_edges(db_session: Session) -> None:
    recording_id = create_recording(session=db_session)

    lookup = _dynamic_edge_frames_lookup(
        session=db_session, recording_id=recording_id, start_ns=0, end_ns=1_000
    )

    assert lookup(500) is None


@pytest.mark.parametrize(
    ("timestamp_ns", "expected"),
    [
        (89, False),  # Before the first capture time and the window.
        (90, True),
        (200, True),
        (210, True),  # Last capture time before the gap plus the window.
        (211, False),  # Inside the gap.
        (489, False),
        (490, True),  # First capture time after the gap minus the window.
        (510, True),
        (511, False),  # After the last capture time and the window.
    ],
)
def test_is_covered(timestamp_ns: int, expected: bool) -> None:
    coverage = DynamicTransformCoverage(
        parent="map",
        child="odom",
        first_timestamp_ns=100,
        last_timestamp_ns=500,
        gap_starts_ns=[200],
        gap_ends_ns=[500],
    )

    assert _is_covered(coverage=coverage, timestamp_ns=timestamp_ns, window_ns=10) == expected


def _store_edges(
    session: Session, recording_id: uuid.UUID, edges: list[tuple[str, str, int]]
) -> None:
    """Stores one edge for each (parent, child, capture time)."""
    dynamic_transform_resolver.create_many(
        session=session,
        rows=[
            DynamicTransformCreate(
                recording_id=recording_id,
                parent=parent,
                child=child,
                timestamp_ns=timestamp_ns,
                qx=0.0,
                qy=0.0,
                qz=0.0,
                qw=1.0,
                tx=0.0,
                ty=0.0,
                tz=0.0,
            )
            for parent, child, timestamp_ns in edges
        ],
    )


def _create_tracked_sequence(
    session: Session,
    timestamps_ns: list[int | None],
    frame_id: str = "odom",
    uri: str = "/data/perception.mcap",
) -> McapSequenceFixture:
    """Creates a sequence with one tracked cuboid in `frame_id` per tick."""
    fixture = helpers.create_mcap_sequence(session=session, uri=uri)
    group_ids = group_resolver.create_many(
        session=session,
        collection_id=fixture.group_collection.collection_id,
        groups=[set() for _ in timestamps_ns],
    )
    for seq_number, (group_id, timestamp_ns) in enumerate(zip(group_ids, timestamps_ns)):
        session.add(
            SampleSequenceLinkTable(
                sample_id=group_id,
                sequence_sample_id=fixture.sample_id,
                seq_number=seq_number,
                timestamp_ns=timestamp_ns,
            )
        )
    label = create_annotation_label(
        session=session,
        root_collection_id=fixture.group_collection.collection_id,
        label_name="truck",
    )
    track_id = object_track_resolver.create_many(
        session=session,
        tracks=[
            ObjectTrackCreate(
                object_track_number=7, dataset_id=fixture.sequence_collection.dataset_id
            )
        ],
    )[0]
    annotation_resolver.create_many(
        session=session,
        parent_collection_id=fixture.group_collection.collection_id,
        annotations=[
            _cuboid_in_frame(
                cuboid_create(
                    parent_sample_id=group_id,
                    annotation_label_id=label.annotation_label_id,
                    object_track_id=track_id,
                ),
                frame_id=frame_id,
            )
            for group_id in group_ids
        ],
        collection_name="ground_truth",
    )
    session.commit()
    return fixture


def _cuboid_in_frame(annotation: AnnotationCreate, frame_id: str) -> AnnotationCreate:
    assert annotation.cuboid_3d is not None
    annotation.cuboid_3d = Cuboid3DCreate(
        **{**annotation.cuboid_3d.model_dump(), "frame_id": frame_id}
    )
    return annotation
