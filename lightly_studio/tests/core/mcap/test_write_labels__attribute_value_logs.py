"""Tests for the attribute value logs of `write_sequence_labels`."""

from __future__ import annotations

import pytest
from sqlmodel import Session

from lightly_studio.core.mcap import add_labels
from lightly_studio.core.mcap.mcap_dataset import McapDataset
from lightly_studio.core.mcap.sequence import McapSequence
from tests.core.mcap import attribute_helpers as helpers
from tests.resolvers.mcap_group_sequence_resolver import helpers as sequence_helpers


def test_write_sequence_labels__logs_stored_and_missing_values(
    persistent_session: Session, caplog: pytest.LogCaptureFixture
) -> None:
    fixture = sequence_helpers.create_mcap_sequence(session=persistent_session)
    sequence_helpers.add_mcap_ticks_to_sequence(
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

    with caplog.at_level("INFO"):
        add_labels.write_sequence_labels(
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

    assert "Annotation MCAP 'memory://foo_labeled.mcap': 3 attribute values stored." in caplog.text
    assert (
        "Annotation MCAP 'memory://foo_labeled.mcap': 1 attribute values are missing on later "
        "cuboids of their track. These cuboids get the value of the earlier cuboid."
    ) in caplog.text


def test_write_sequence_labels__no_warning_without_missing_values(
    persistent_session: Session, caplog: pytest.LogCaptureFixture
) -> None:
    fixture = sequence_helpers.create_mcap_sequence(session=persistent_session)
    sequence_helpers.add_mcap_ticks_to_sequence(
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
    # The value starts on the second frame.

    add_labels.write_sequence_labels(
        dataset=McapDataset.load(name=fixture.sequence_collection.name),
        sequence=McapSequence(sample_id=fixture.sample_id, recording_id=fixture.recording_id),
        annotation_mcap_uri="memory://foo_labeled.mcap",
        messages=helpers.messages(
            helpers.cuboid(timestamp_ns=1000, track_id=7, attributes=()),
            helpers.cuboid(timestamp_ns=2000, track_id=7, attributes=(("visibility", "fair"),)),
            helpers.cuboid(timestamp_ns=3000, track_id=7, attributes=(("visibility", "fair"),)),
        ),
    )

    assert "missing" not in caplog.text


def test_write_sequence_labels__counts_missing_values_of_each_attribute(
    persistent_session: Session, caplog: pytest.LogCaptureFixture
) -> None:
    fixture = sequence_helpers.create_mcap_sequence(session=persistent_session)
    sequence_helpers.add_mcap_ticks_to_sequence(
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

    add_labels.write_sequence_labels(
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
            helpers.cuboid(timestamp_ns=2000, track_id=7, attributes=()),
            helpers.cuboid(timestamp_ns=3000, track_id=7, attributes=(("parked", "yes"),)),
        ),
    )

    assert "3 attribute values are missing" in caplog.text


def test_write_sequence_labels__no_attribute_log_without_values(
    persistent_session: Session, caplog: pytest.LogCaptureFixture
) -> None:
    fixture = sequence_helpers.create_mcap_sequence(session=persistent_session)
    sequence_helpers.add_mcap_ticks_to_sequence(
        session=persistent_session,
        fixture=fixture,
        ticks=[(1000, None)],
    )
    helpers.add_attribute(
        session=persistent_session,
        dataset_id=fixture.sequence_collection.dataset_id,
        name="visibility",
        option_names=["fair", "good"],
    )

    add_labels.write_sequence_labels(
        dataset=McapDataset.load(name=fixture.sequence_collection.name),
        sequence=McapSequence(sample_id=fixture.sample_id, recording_id=fixture.recording_id),
        annotation_mcap_uri="memory://foo_labeled.mcap",
        messages=helpers.messages(
            helpers.cuboid(timestamp_ns=1000, track_id=7, attributes=()),
        ),
    )

    assert "attribute values" not in caplog.text
