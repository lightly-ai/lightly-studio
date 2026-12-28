"""Tests for the attribute values that `write_sequence_labels` stores."""

from __future__ import annotations

from sqlmodel import Session

from lightly_studio.core.mcap import add_labels
from lightly_studio.core.mcap.mcap_dataset import McapDataset
from lightly_studio.core.mcap.sequence import McapSequence
from tests.core.mcap import attribute_helpers as helpers
from tests.resolvers.mcap_group_sequence_resolver import helpers as sequence_helpers


def test_write_sequence_labels__stores_changes_along_track(persistent_session: Session) -> None:
    fixture = sequence_helpers.create_mcap_sequence(session=persistent_session)
    group_ids = sequence_helpers.add_mcap_ticks_to_sequence(
        session=persistent_session,
        fixture=fixture,
        ticks=[(1000, None), (2000, None), (3000, None), (4000, None), (5000, None)],
    )
    helpers.add_attribute(
        session=persistent_session,
        dataset_id=fixture.sequence_collection.dataset_id,
        name="visibility",
        option_names=["fair", "good"],
    )

    stored_count = add_labels.write_sequence_labels(
        dataset=McapDataset.load(name=fixture.sequence_collection.name),
        sequence=McapSequence(sample_id=fixture.sample_id, recording_id=fixture.recording_id),
        annotation_mcap_uri="memory://foo_labeled.mcap",
        messages=helpers.messages(
            helpers.cuboid(timestamp_ns=1000, track_id=7, attributes=(("visibility", "fair"),)),
            helpers.cuboid(timestamp_ns=2000, track_id=7, attributes=(("visibility", "fair"),)),
            helpers.cuboid(timestamp_ns=3000, track_id=7, attributes=(("visibility", "good"),)),
            helpers.cuboid(timestamp_ns=4000, track_id=7, attributes=()),
            helpers.cuboid(timestamp_ns=5000, track_id=7, attributes=(("visibility", "fair"),)),
        ),
    )

    assert stored_count == 3
    assert helpers.effective_values(session=persistent_session, group_ids=group_ids) == [
        [("visibility", "fair", "set")],
        [("visibility", "fair", "inherited")],
        [("visibility", "good", "set")],
        [("visibility", "good", "inherited")],
        [("visibility", "fair", "set")],
    ]


def test_write_sequence_labels__ignores_file_order(persistent_session: Session) -> None:
    fixture = sequence_helpers.create_mcap_sequence(session=persistent_session)
    group_ids = sequence_helpers.add_mcap_ticks_to_sequence(
        session=persistent_session,
        fixture=fixture,
        ticks=[(1000, None), (2000, None), (3000, None)],
    )
    helpers.add_attribute(
        session=persistent_session,
        dataset_id=fixture.sequence_collection.dataset_id,
        name="visibility",
        option_names=["fair", "good"],
    )

    stored_count = add_labels.write_sequence_labels(
        dataset=McapDataset.load(name=fixture.sequence_collection.name),
        sequence=McapSequence(sample_id=fixture.sample_id, recording_id=fixture.recording_id),
        annotation_mcap_uri="memory://foo_labeled.mcap",
        messages=helpers.messages(
            helpers.cuboid(timestamp_ns=3000, track_id=7, attributes=(("visibility", "good"),)),
            helpers.cuboid(timestamp_ns=1000, track_id=7, attributes=(("visibility", "fair"),)),
            helpers.cuboid(timestamp_ns=2000, track_id=7, attributes=(("visibility", "fair"),)),
        ),
    )

    assert stored_count == 2
    assert helpers.effective_values(session=persistent_session, group_ids=group_ids) == [
        [("visibility", "fair", "set")],
        [("visibility", "fair", "inherited")],
        [("visibility", "good", "set")],
    ]


def test_write_sequence_labels__untracked_cuboids_share_no_values(
    persistent_session: Session,
) -> None:
    fixture = sequence_helpers.create_mcap_sequence(session=persistent_session)
    group_ids = sequence_helpers.add_mcap_ticks_to_sequence(
        session=persistent_session,
        fixture=fixture,
        ticks=[(1000, None), (2000, None)],
    )
    helpers.add_attribute(
        session=persistent_session,
        dataset_id=fixture.sequence_collection.dataset_id,
        name="visibility",
        option_names=["fair", "good"],
    )

    stored_count = add_labels.write_sequence_labels(
        dataset=McapDataset.load(name=fixture.sequence_collection.name),
        sequence=McapSequence(sample_id=fixture.sample_id, recording_id=fixture.recording_id),
        annotation_mcap_uri="memory://foo_labeled.mcap",
        messages=helpers.messages(
            helpers.cuboid(timestamp_ns=1000, track_id=None, attributes=(("visibility", "fair"),)),
            helpers.cuboid(timestamp_ns=2000, track_id=None, attributes=(("visibility", "fair"),)),
        ),
    )

    assert stored_count == 2
    assert helpers.effective_values(session=persistent_session, group_ids=group_ids) == [
        [("visibility", "fair", "set")],
        [("visibility", "fair", "set")],
    ]


def test_write_sequence_labels__interpolated_cuboid(persistent_session: Session) -> None:
    fixture = sequence_helpers.create_mcap_sequence(session=persistent_session)
    group_ids = sequence_helpers.add_mcap_ticks_to_sequence(
        session=persistent_session,
        fixture=fixture,
        ticks=[(1000, None), (2000, None), (3000, None)],
    )
    helpers.add_attribute(
        session=persistent_session,
        dataset_id=fixture.sequence_collection.dataset_id,
        name="visibility",
        option_names=["fair", "good"],
    )

    stored_count = add_labels.write_sequence_labels(
        dataset=McapDataset.load(name=fixture.sequence_collection.name),
        sequence=McapSequence(sample_id=fixture.sample_id, recording_id=fixture.recording_id),
        annotation_mcap_uri="memory://foo_labeled.mcap",
        messages=helpers.messages(
            helpers.cuboid(timestamp_ns=1000, track_id=7, attributes=(("visibility", "fair"),)),
            helpers.cuboid(
                timestamp_ns=2000,
                track_id=7,
                attributes=(("visibility", "good"),),
                interpolated=True,
            ),
            helpers.cuboid(timestamp_ns=3000, track_id=7, attributes=(("visibility", "good"),)),
        ),
    )

    assert stored_count == 2
    assert helpers.effective_values(session=persistent_session, group_ids=group_ids) == [
        [("visibility", "fair", "set")],
        [("visibility", "good", "set")],
        [("visibility", "good", "inherited")],
    ]


def test_write_sequence_labels__two_attributes(persistent_session: Session) -> None:
    fixture = sequence_helpers.create_mcap_sequence(session=persistent_session)
    group_ids = sequence_helpers.add_mcap_ticks_to_sequence(
        session=persistent_session,
        fixture=fixture,
        ticks=[(1000, None), (2000, None), (3000, None)],
    )
    helpers.add_attribute(
        session=persistent_session,
        dataset_id=fixture.sequence_collection.dataset_id,
        name="visibility",
        option_names=["fair", "good"],
    )
    helpers.add_attribute(
        session=persistent_session,
        dataset_id=fixture.sequence_collection.dataset_id,
        name="parked",
        option_names=["yes", "no"],
    )

    stored_count = add_labels.write_sequence_labels(
        dataset=McapDataset.load(name=fixture.sequence_collection.name),
        sequence=McapSequence(sample_id=fixture.sample_id, recording_id=fixture.recording_id),
        annotation_mcap_uri="memory://foo_labeled.mcap",
        messages=helpers.messages(
            helpers.cuboid(
                timestamp_ns=1000,
                track_id=7,
                attributes=(
                    ("visibility", "fair"),
                    ("parked", "yes"),
                ),
            ),
            helpers.cuboid(
                timestamp_ns=2000,
                track_id=7,
                attributes=(
                    ("visibility", "fair"),
                    ("parked", "no"),
                ),
            ),
            helpers.cuboid(
                timestamp_ns=3000,
                track_id=7,
                attributes=(
                    ("visibility", "good"),
                    ("parked", "no"),
                ),
            ),
        ),
    )

    assert stored_count == 4
    assert helpers.effective_values(session=persistent_session, group_ids=group_ids) == [
        [("parked", "yes", "set"), ("visibility", "fair", "set")],
        [("parked", "no", "set"), ("visibility", "fair", "inherited")],
        [("parked", "no", "inherited"), ("visibility", "good", "set")],
    ]


def test_write_sequence_labels__ignores_case(persistent_session: Session) -> None:
    fixture = sequence_helpers.create_mcap_sequence(session=persistent_session)
    group_ids = sequence_helpers.add_mcap_ticks_to_sequence(
        session=persistent_session,
        fixture=fixture,
        ticks=[(1000, None), (2000, None)],
    )
    helpers.add_attribute(
        session=persistent_session,
        dataset_id=fixture.sequence_collection.dataset_id,
        name="Visibility",
        option_names=["Fair"],
    )

    stored_count = add_labels.write_sequence_labels(
        dataset=McapDataset.load(name=fixture.sequence_collection.name),
        sequence=McapSequence(sample_id=fixture.sample_id, recording_id=fixture.recording_id),
        annotation_mcap_uri="memory://foo_labeled.mcap",
        messages=helpers.messages(
            helpers.cuboid(timestamp_ns=1000, track_id=7, attributes=(("visibility", "FAIR"),)),
            helpers.cuboid(timestamp_ns=2000, track_id=7, attributes=(("VISIBILITY", "fair"),)),
        ),
    )

    assert stored_count == 1
    assert helpers.effective_values(session=persistent_session, group_ids=group_ids) == [
        [("Visibility", "Fair", "set")],
        [("Visibility", "Fair", "inherited")],
    ]


def test_write_sequence_labels__track_twice_on_a_frame(persistent_session: Session) -> None:
    fixture = sequence_helpers.create_mcap_sequence(session=persistent_session)
    group_ids = sequence_helpers.add_mcap_ticks_to_sequence(
        session=persistent_session,
        fixture=fixture,
        ticks=[(1000, None), (2000, None)],
    )
    helpers.add_attribute(
        session=persistent_session,
        dataset_id=fixture.sequence_collection.dataset_id,
        name="visibility",
        option_names=["fair", "good"],
    )

    stored_count = add_labels.write_sequence_labels(
        dataset=McapDataset.load(name=fixture.sequence_collection.name),
        sequence=McapSequence(sample_id=fixture.sample_id, recording_id=fixture.recording_id),
        annotation_mcap_uri="memory://foo_labeled.mcap",
        messages=helpers.messages(
            helpers.cuboid(timestamp_ns=1000, track_id=7, attributes=(("visibility", "fair"),)),
            helpers.cuboid(timestamp_ns=1000, track_id=7, attributes=(("visibility", "fair"),)),
            helpers.cuboid(timestamp_ns=2000, track_id=7, attributes=(("visibility", "fair"),)),
        ),
    )

    assert stored_count == 2
    assert helpers.effective_values(session=persistent_session, group_ids=group_ids) == [
        [("visibility", "fair", "set"), ("visibility", "fair", "set")],
        [("visibility", "fair", "inherited")],
    ]


def test_write_sequence_labels__track_twice_on_a_frame_with_different_values(
    persistent_session: Session,
) -> None:
    fixture = sequence_helpers.create_mcap_sequence(session=persistent_session)
    group_ids = sequence_helpers.add_mcap_ticks_to_sequence(
        session=persistent_session,
        fixture=fixture,
        ticks=[(1000, None), (2000, None)],
    )
    helpers.add_attribute(
        session=persistent_session,
        dataset_id=fixture.sequence_collection.dataset_id,
        name="visibility",
        option_names=["fair", "good"],
    )
    # The second frame can inherit either value, so it stores its own.

    stored_count = add_labels.write_sequence_labels(
        dataset=McapDataset.load(name=fixture.sequence_collection.name),
        sequence=McapSequence(sample_id=fixture.sample_id, recording_id=fixture.recording_id),
        annotation_mcap_uri="memory://foo_labeled.mcap",
        messages=helpers.messages(
            helpers.cuboid(timestamp_ns=1000, track_id=7, attributes=(("visibility", "fair"),)),
            helpers.cuboid(timestamp_ns=1000, track_id=7, attributes=(("visibility", "good"),)),
            helpers.cuboid(timestamp_ns=2000, track_id=7, attributes=(("visibility", "fair"),)),
        ),
    )

    assert stored_count == 3
    assert helpers.effective_values(session=persistent_session, group_ids=group_ids) == [
        [("visibility", "fair", "set"), ("visibility", "good", "set")],
        [("visibility", "fair", "set")],
    ]


def test_write_sequence_labels__ignores_values_of_unmatched_cuboid(
    persistent_session: Session,
) -> None:
    fixture = sequence_helpers.create_mcap_sequence(session=persistent_session)
    group_ids = sequence_helpers.add_mcap_ticks_to_sequence(
        session=persistent_session,
        fixture=fixture,
        ticks=[(1000, None), (2000, None)],
    )
    helpers.add_attribute(
        session=persistent_session,
        dataset_id=fixture.sequence_collection.dataset_id,
        name="visibility",
        option_names=["fair", "good"],
    )
    # No frame has the timestamp 1500.

    stored_count = add_labels.write_sequence_labels(
        dataset=McapDataset.load(name=fixture.sequence_collection.name),
        sequence=McapSequence(sample_id=fixture.sample_id, recording_id=fixture.recording_id),
        annotation_mcap_uri="memory://foo_labeled.mcap",
        messages=helpers.messages(
            helpers.cuboid(timestamp_ns=1000, track_id=7, attributes=(("visibility", "fair"),)),
            helpers.cuboid(timestamp_ns=1500, track_id=7, attributes=(("visibility", "good"),)),
            helpers.cuboid(timestamp_ns=2000, track_id=7, attributes=(("visibility", "fair"),)),
        ),
    )

    assert stored_count == 1
    assert helpers.effective_values(session=persistent_session, group_ids=group_ids) == [
        [("visibility", "fair", "set")],
        [("visibility", "fair", "inherited")],
    ]


def test_write_sequence_labels__follows_sequence_order(persistent_session: Session) -> None:
    fixture = sequence_helpers.create_mcap_sequence(session=persistent_session)
    group_ids = sequence_helpers.add_mcap_ticks_to_sequence(
        session=persistent_session,
        fixture=fixture,
        ticks=[(2000, None), (1000, None), (3000, None)],
    )
    helpers.add_attribute(
        session=persistent_session,
        dataset_id=fixture.sequence_collection.dataset_id,
        name="visibility",
        option_names=["fair", "good"],
    )
    # The capture time of the second frame is before the first frame.

    stored_count = add_labels.write_sequence_labels(
        dataset=McapDataset.load(name=fixture.sequence_collection.name),
        sequence=McapSequence(sample_id=fixture.sample_id, recording_id=fixture.recording_id),
        annotation_mcap_uri="memory://foo_labeled.mcap",
        messages=helpers.messages(
            helpers.cuboid(timestamp_ns=1000, track_id=7, attributes=(("visibility", "good"),)),
            helpers.cuboid(timestamp_ns=2000, track_id=7, attributes=(("visibility", "fair"),)),
            helpers.cuboid(timestamp_ns=3000, track_id=7, attributes=(("visibility", "fair"),)),
        ),
    )

    assert stored_count == 3
    assert helpers.effective_values(session=persistent_session, group_ids=group_ids) == [
        [("visibility", "fair", "set")],
        [("visibility", "good", "set")],
        [("visibility", "fair", "set")],
    ]
