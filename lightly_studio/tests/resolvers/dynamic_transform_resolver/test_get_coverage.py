"""Tests for get_coverage."""

from __future__ import annotations

import uuid

from sqlmodel import Session

from lightly_studio.models.dynamic_transform import DynamicTransformCoverage, DynamicTransformCreate
from lightly_studio.resolvers import dynamic_transform_resolver
from tests.resolvers.static_transform_resolver.helpers import create_recording


def test_get_coverage(db_session: Session) -> None:
    recording_id = create_recording(session=db_session)
    dynamic_transform_resolver.create_many(
        session=db_session,
        rows=[
            *(
                _edge(recording_id=recording_id, parent="map", child="base_link", timestamp_ns=t)
                for t in [0, 100, 200, 1_000, 1_100, 2_000]
            ),
            _edge(recording_id=recording_id, parent="base_link", child="lidar", timestamp_ns=50),
        ],
    )

    result = dynamic_transform_resolver.get_coverage(
        session=db_session, recording_id=recording_id, start_ns=0, end_ns=2_000, max_gap_ns=300
    )

    assert result == [
        DynamicTransformCoverage(
            parent="map",
            child="base_link",
            first_timestamp_ns=0,
            last_timestamp_ns=2_000,
            gap_starts_ns=[200, 1_100],
            gap_ends_ns=[1_000, 2_000],
        ),
        DynamicTransformCoverage(
            parent="base_link",
            child="lidar",
            first_timestamp_ns=50,
            last_timestamp_ns=50,
            gap_starts_ns=[],
            gap_ends_ns=[],
        ),
    ]


def test_get_coverage__keeps_the_range(db_session: Session) -> None:
    recording_id = create_recording(session=db_session)
    other_recording_id = create_recording(session=db_session)
    dynamic_transform_resolver.create_many(
        session=db_session,
        rows=[
            *(
                _edge(recording_id=recording_id, parent="map", child="base_link", timestamp_ns=t)
                for t in [0, 100, 200, 300]
            ),
            _edge(recording_id=other_recording_id, parent="map", child="odom", timestamp_ns=150),
        ],
    )

    result = dynamic_transform_resolver.get_coverage(
        session=db_session, recording_id=recording_id, start_ns=100, end_ns=200, max_gap_ns=50
    )

    assert result == [
        DynamicTransformCoverage(
            parent="map",
            child="base_link",
            first_timestamp_ns=100,
            last_timestamp_ns=200,
            gap_starts_ns=[100],
            gap_ends_ns=[200],
        )
    ]


def test_get_coverage__no_edges(db_session: Session) -> None:
    recording_id = create_recording(session=db_session)

    result = dynamic_transform_resolver.get_coverage(
        session=db_session, recording_id=recording_id, start_ns=0, end_ns=100, max_gap_ns=10
    )

    assert result == []


def _edge(
    recording_id: uuid.UUID, parent: str, child: str, timestamp_ns: int
) -> DynamicTransformCreate:
    return DynamicTransformCreate(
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
