"""Tests for the attribute values that `build_sequence_messages` puts on the cuboids."""

from __future__ import annotations

import sqlalchemy
from pytest_mock import MockerFixture
from sqlmodel import Session

from lightly_studio.core.mcap import add_labels
from lightly_studio.core.mcap.mcap_dataset import McapDataset
from lightly_studio.core.mcap.sequence import McapSequence
from lightly_studio.export import mcap_sequence_messages
from lightly_studio.export.frame_marker import FrameMarks
from tests.core.mcap import attribute_helpers
from tests.export import mcap_helpers
from tests.export.helpers import FakeFrameMarker
from tests.resolvers.mcap_group_sequence_resolver import helpers as sequence_helpers


def test_build_sequence_messages__set_and_inherited_values(persistent_session: Session) -> None:
    fixture = sequence_helpers.create_mcap_sequence(session=persistent_session)
    sequence_helpers.add_mcap_ticks_to_sequence(
        session=persistent_session,
        fixture=fixture,
        ticks=[(1000, None), (2000, None), (3000, None), (4000, None)],
    )
    attribute_helpers.add_attribute(
        session=persistent_session,
        dataset_id=fixture.sequence_collection.dataset_id,
        name="visibility",
        option_names=["fair", "good"],
    )
    dataset = McapDataset.load(name=fixture.sequence_collection.name)
    sequence = McapSequence(sample_id=fixture.sample_id, recording_id=fixture.recording_id)
    add_labels.write_sequence_labels(
        dataset=dataset,
        sequence=sequence,
        annotation_mcap_uri="memory://foo_labeled.mcap",
        messages=attribute_helpers.messages(
            attribute_helpers.cuboid(
                timestamp_ns=1000, track_id=7, attributes=(("visibility", "fair"),)
            ),
            attribute_helpers.cuboid(timestamp_ns=2000, track_id=7, attributes=()),
            attribute_helpers.cuboid(
                timestamp_ns=3000, track_id=7, attributes=(("visibility", "good"),)
            ),
            attribute_helpers.cuboid(
                timestamp_ns=4000, track_id=7, attributes=(), interpolated=True
            ),
        ),
    )

    messages = mcap_sequence_messages.build_sequence_messages(
        session=persistent_session,
        recording=mcap_helpers.recording(session=persistent_session, sequence=sequence),
        sequence_id=fixture.sample_id,
        cuboids=mcap_sequence_messages.CuboidExportOptions(
            annotation_collection_id=mcap_helpers.annotation_collection(
                session=persistent_session,
                dataset=dataset,
                name=add_labels.DEFAULT_ANNOTATION_SOURCE,
            ).collection_id,
            target_frame_id="odom",
        ),
    )

    assert [
        (cuboid.attributes, cuboid.interpolated)
        for _, labels in messages
        for cuboid in labels.cuboids
    ] == [
        ((("visibility", "fair"),), False),
        ((("visibility", "fair"),), False),
        ((("visibility", "good"),), False),
        ((("visibility", "good"),), True),
    ]


def test_build_sequence_messages__missing_values(persistent_session: Session) -> None:
    fixture = sequence_helpers.create_mcap_sequence(session=persistent_session)
    sequence_helpers.add_mcap_ticks_to_sequence(
        session=persistent_session,
        fixture=fixture,
        ticks=[(1000, None), (2000, None)],
    )
    attribute_helpers.add_attribute(
        session=persistent_session,
        dataset_id=fixture.sequence_collection.dataset_id,
        name="visibility",
        option_names=["fair", "good"],
    )
    attribute_helpers.add_attribute(
        session=persistent_session,
        dataset_id=fixture.sequence_collection.dataset_id,
        name="parked",
        option_names=["yes", "no"],
    )
    dataset = McapDataset.load(name=fixture.sequence_collection.name)
    sequence = McapSequence(sample_id=fixture.sample_id, recording_id=fixture.recording_id)
    add_labels.write_sequence_labels(
        dataset=dataset,
        sequence=sequence,
        annotation_mcap_uri="memory://foo_labeled.mcap",
        messages=attribute_helpers.messages(
            attribute_helpers.cuboid(timestamp_ns=1000, track_id=7, attributes=()),
            attribute_helpers.cuboid(
                timestamp_ns=2000, track_id=7, attributes=(("parked", "yes"),)
            ),
        ),
    )

    messages = mcap_sequence_messages.build_sequence_messages(
        session=persistent_session,
        recording=mcap_helpers.recording(session=persistent_session, sequence=sequence),
        sequence_id=fixture.sample_id,
        cuboids=mcap_sequence_messages.CuboidExportOptions(
            annotation_collection_id=mcap_helpers.annotation_collection(
                session=persistent_session,
                dataset=dataset,
                name=add_labels.DEFAULT_ANNOTATION_SOURCE,
            ).collection_id,
            target_frame_id="odom",
        ),
    )

    assert messages[0][1].cuboids[0].attributes == ()
    assert messages[1][1].cuboids[0].attributes == (("parked", "yes"),)


def test_build_sequence_messages__inherits_from_dropped_frame(
    persistent_session: Session,
) -> None:
    fixture = sequence_helpers.create_mcap_sequence(session=persistent_session)
    sequence_helpers.add_mcap_ticks_to_sequence(
        session=persistent_session,
        fixture=fixture,
        ticks=[(1000, None), (2000, None)],
    )
    attribute_helpers.add_attribute(
        session=persistent_session,
        dataset_id=fixture.sequence_collection.dataset_id,
        name="visibility",
        option_names=["fair", "good"],
    )
    dataset = McapDataset.load(name=fixture.sequence_collection.name)
    sequence = McapSequence(sample_id=fixture.sample_id, recording_id=fixture.recording_id)
    add_labels.write_sequence_labels(
        dataset=dataset,
        sequence=sequence,
        annotation_mcap_uri="memory://foo_labeled.mcap",
        messages=attribute_helpers.messages(
            attribute_helpers.cuboid(
                timestamp_ns=1000, track_id=7, attributes=(("visibility", "fair"),)
            ),
            attribute_helpers.cuboid(timestamp_ns=2000, track_id=7, attributes=()),
        ),
    )

    messages = mcap_sequence_messages.build_sequence_messages(
        session=persistent_session,
        recording=mcap_helpers.recording(session=persistent_session, sequence=sequence),
        sequence_id=fixture.sample_id,
        cuboids=mcap_sequence_messages.CuboidExportOptions(
            annotation_collection_id=mcap_helpers.annotation_collection(
                session=persistent_session,
                dataset=dataset,
                name=add_labels.DEFAULT_ANNOTATION_SOURCE,
            ).collection_id,
            target_frame_id="odom",
        ),
        frame_marker=FakeFrameMarker(
            marks_by_index={0: FrameMarks(writes_cuboids=False)}, records=[]
        ),
    )

    assert messages[0][1].cuboids == ()
    assert messages[1][1].cuboids[0].attributes == (("visibility", "fair"),)


def test_build_sequence_messages__same_query_count_for_more_cuboids(
    persistent_session: Session, mocker: MockerFixture
) -> None:
    fixture = sequence_helpers.create_mcap_sequence(session=persistent_session)
    sequence_helpers.add_mcap_ticks_to_sequence(
        session=persistent_session,
        fixture=fixture,
        ticks=[(1000, None), (2000, None), (3000, None)],
    )
    attribute_helpers.add_attribute(
        session=persistent_session,
        dataset_id=fixture.sequence_collection.dataset_id,
        name="visibility",
        option_names=["fair", "good"],
    )
    dataset = McapDataset.load(name=fixture.sequence_collection.name)
    sequence = McapSequence(sample_id=fixture.sample_id, recording_id=fixture.recording_id)
    add_labels.write_sequence_labels(
        dataset=dataset,
        sequence=sequence,
        annotation_mcap_uri="memory://one_labeled.mcap",
        messages=attribute_helpers.messages(
            attribute_helpers.cuboid(
                timestamp_ns=1000, track_id=7, attributes=(("visibility", "fair"),)
            ),
        ),
        annotation_source="one_cuboid",
    )
    add_labels.write_sequence_labels(
        dataset=dataset,
        sequence=sequence,
        annotation_mcap_uri="memory://three_labeled.mcap",
        messages=attribute_helpers.messages(
            attribute_helpers.cuboid(
                timestamp_ns=1000, track_id=7, attributes=(("visibility", "fair"),)
            ),
            attribute_helpers.cuboid(timestamp_ns=2000, track_id=7, attributes=()),
            attribute_helpers.cuboid(timestamp_ns=3000, track_id=8, attributes=()),
        ),
        annotation_source="three_cuboids",
    )
    recording = mcap_helpers.recording(session=persistent_session, sequence=sequence)
    one_cuboid = mcap_sequence_messages.CuboidExportOptions(
        annotation_collection_id=mcap_helpers.annotation_collection(
            session=persistent_session, dataset=dataset, name="one_cuboid"
        ).collection_id,
        target_frame_id="odom",
    )
    three_cuboids = mcap_sequence_messages.CuboidExportOptions(
        annotation_collection_id=mcap_helpers.annotation_collection(
            session=persistent_session, dataset=dataset, name="three_cuboids"
        ).collection_id,
        target_frame_id="odom",
    )
    engine = persistent_session.get_bind()
    one_cuboid_listener = mocker.Mock()
    three_cuboids_listener = mocker.Mock()

    persistent_session.expunge_all()
    sqlalchemy.event.listen(engine, "before_cursor_execute", one_cuboid_listener)
    try:
        mcap_sequence_messages.build_sequence_messages(
            session=persistent_session,
            recording=recording,
            sequence_id=fixture.sample_id,
            cuboids=one_cuboid,
        )
    finally:
        sqlalchemy.event.remove(engine, "before_cursor_execute", one_cuboid_listener)
    persistent_session.expunge_all()
    sqlalchemy.event.listen(engine, "before_cursor_execute", three_cuboids_listener)
    try:
        mcap_sequence_messages.build_sequence_messages(
            session=persistent_session,
            recording=recording,
            sequence_id=fixture.sample_id,
            cuboids=three_cuboids,
        )
    finally:
        sqlalchemy.event.remove(engine, "before_cursor_execute", three_cuboids_listener)

    assert three_cuboids_listener.call_count == one_cuboid_listener.call_count
