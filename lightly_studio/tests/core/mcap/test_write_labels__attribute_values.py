"""Tests for the attribute values that `write_sequence_labels` stores."""

from __future__ import annotations

import pytest
from sqlmodel import Session

from lightly_studio.core.mcap import add_labels
from lightly_studio.core.mcap.mcap_dataset import McapDataset
from lightly_studio.core.mcap.sequence import McapSequence
from tests.core.mcap import attribute_helpers as helpers
from tests.resolvers.mcap_group_sequence_resolver import helpers as sequence_helpers


@pytest.mark.usefixtures("both_transports")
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
        [(7, "visibility", "fair", "set")],
        [(7, "visibility", "fair", "inherited")],
        [(7, "visibility", "good", "set")],
        [(7, "visibility", "good", "inherited")],
        [(7, "visibility", "fair", "set")],
    ]


@pytest.mark.usefixtures("both_transports")
def test_write_sequence_labels__two_tracks_on_a_frame(persistent_session: Session) -> None:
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
            helpers.cuboid(timestamp_ns=1000, track_id=8, attributes=(("visibility", "good"),)),
            helpers.cuboid(timestamp_ns=2000, track_id=7, attributes=(("visibility", "fair"),)),
            helpers.cuboid(timestamp_ns=2000, track_id=8, attributes=(("visibility", "good"),)),
        ),
    )

    assert stored_count == 2
    assert helpers.effective_values(session=persistent_session, group_ids=group_ids) == [
        [(7, "visibility", "fair", "set"), (8, "visibility", "good", "set")],
        [(7, "visibility", "fair", "inherited"), (8, "visibility", "good", "inherited")],
    ]


@pytest.mark.usefixtures("both_transports")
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
        [(None, "visibility", "fair", "set")],
        [(None, "visibility", "fair", "set")],
    ]


@pytest.mark.usefixtures("both_transports")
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
        [(7, "visibility", "fair", "set")],
        [(7, "visibility", "good", "set")],
        [(7, "visibility", "good", "inherited")],
    ]


@pytest.mark.usefixtures("both_transports")
@pytest.mark.parametrize("next_value", ["fair", "good"])
def test_write_sequence_labels__track_twice_on_a_frame_with_different_values(
    persistent_session: Session, next_value: str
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
            helpers.cuboid(timestamp_ns=2000, track_id=7, attributes=(("visibility", next_value),)),
        ),
    )

    assert stored_count == 3
    assert helpers.effective_values(session=persistent_session, group_ids=group_ids) == [
        [(7, "visibility", "fair", "set"), (7, "visibility", "good", "set")],
        [(7, "visibility", next_value, "set")],
    ]


@pytest.mark.usefixtures("both_transports")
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
        [(7, "visibility", "fair", "set")],
        [(7, "visibility", "fair", "inherited")],
    ]


@pytest.mark.usefixtures("both_transports")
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
        [(7, "visibility", "fair", "set")],
        [(7, "visibility", "good", "set")],
        [(7, "visibility", "fair", "set")],
    ]
