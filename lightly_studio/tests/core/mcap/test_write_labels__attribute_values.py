"""Tests for the attribute values that `write_sequence_labels` stores."""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

import pytest
from sqlmodel import Session

from lightly_studio.core.mcap import add_labels
from lightly_studio.core.mcap.mcap_dataset import McapDataset
from lightly_studio.core.mcap.sequence import McapSequence
from lightly_studio.core.mcap.type_definitions import CuboidLabel, SceneUpdateLabels
from lightly_studio.models.attribute import AttributeOptionTable, AttributeTable
from lightly_studio.services import attribute_service
from lightly_studio.transport import active_transport
from tests.resolvers.mcap_group_sequence_resolver import helpers as sequence_helpers


def test_write_sequence_labels__stores_changes_along_track(
    persistent_session: Session, caplog: pytest.LogCaptureFixture
) -> None:
    fixture = sequence_helpers.create_mcap_sequence(session=persistent_session)
    group_ids = sequence_helpers.add_mcap_ticks_to_sequence(
        session=persistent_session,
        fixture=fixture,
        ticks=[(1000, None), (2000, None), (3000, None), (4000, None), (5000, None)],
    )
    _add_attribute(
        session=persistent_session,
        dataset_id=fixture.sequence_collection.dataset_id,
        name="visibility",
        option_names=["fair", "good"],
    )

    with caplog.at_level("INFO"):
        stored_count = add_labels.write_sequence_labels(
            dataset=McapDataset.load(name=fixture.sequence_collection.name),
            sequence=McapSequence(sample_id=fixture.sample_id, recording_id=fixture.recording_id),
            annotation_mcap_uri="memory://foo_labeled.mcap",
            messages=_messages(
                _cuboid(timestamp_ns=1000, attributes=(("visibility", "fair"),)),
                _cuboid(timestamp_ns=2000, attributes=(("visibility", "fair"),)),
                _cuboid(timestamp_ns=3000, attributes=(("visibility", "good"),)),
                _cuboid(timestamp_ns=4000, attributes=()),
                _cuboid(timestamp_ns=5000, attributes=(("visibility", "fair"),)),
            ),
        )

    assert stored_count == 3
    assert _effective_values(session=persistent_session, group_ids=group_ids) == [
        [("visibility", "fair", "set")],
        [("visibility", "fair", "inherited")],
        [("visibility", "good", "set")],
        [("visibility", "good", "inherited")],
        [("visibility", "fair", "set")],
    ]
    assert "Annotation MCAP 'memory://foo_labeled.mcap': 3 attribute values stored." in caplog.text
    assert (
        "Annotation MCAP 'memory://foo_labeled.mcap': 1 attribute values are missing on later "
        "cuboids of their track. These cuboids get the value of the earlier cuboid."
    ) in caplog.text


def test_write_sequence_labels__ignores_file_order(persistent_session: Session) -> None:
    fixture = sequence_helpers.create_mcap_sequence(session=persistent_session)
    group_ids = sequence_helpers.add_mcap_ticks_to_sequence(
        session=persistent_session,
        fixture=fixture,
        ticks=[(1000, None), (2000, None), (3000, None)],
    )
    _add_attribute(
        session=persistent_session,
        dataset_id=fixture.sequence_collection.dataset_id,
        name="visibility",
        option_names=["fair", "good"],
    )

    stored_count = add_labels.write_sequence_labels(
        dataset=McapDataset.load(name=fixture.sequence_collection.name),
        sequence=McapSequence(sample_id=fixture.sample_id, recording_id=fixture.recording_id),
        annotation_mcap_uri="memory://foo_labeled.mcap",
        messages=_messages(
            _cuboid(timestamp_ns=3000, attributes=(("visibility", "good"),)),
            _cuboid(timestamp_ns=1000, attributes=(("visibility", "fair"),)),
            _cuboid(timestamp_ns=2000, attributes=(("visibility", "fair"),)),
        ),
    )

    assert stored_count == 2
    assert _effective_values(session=persistent_session, group_ids=group_ids) == [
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
    _add_attribute(
        session=persistent_session,
        dataset_id=fixture.sequence_collection.dataset_id,
        name="visibility",
        option_names=["fair", "good"],
    )

    stored_count = add_labels.write_sequence_labels(
        dataset=McapDataset.load(name=fixture.sequence_collection.name),
        sequence=McapSequence(sample_id=fixture.sample_id, recording_id=fixture.recording_id),
        annotation_mcap_uri="memory://foo_labeled.mcap",
        messages=_messages(
            _cuboid(timestamp_ns=1000, attributes=(("visibility", "fair"),), track_id=None),
            _cuboid(timestamp_ns=2000, attributes=(("visibility", "fair"),), track_id=None),
        ),
    )

    assert stored_count == 2
    assert _effective_values(session=persistent_session, group_ids=group_ids) == [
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
    _add_attribute(
        session=persistent_session,
        dataset_id=fixture.sequence_collection.dataset_id,
        name="visibility",
        option_names=["fair", "good"],
    )

    stored_count = add_labels.write_sequence_labels(
        dataset=McapDataset.load(name=fixture.sequence_collection.name),
        sequence=McapSequence(sample_id=fixture.sample_id, recording_id=fixture.recording_id),
        annotation_mcap_uri="memory://foo_labeled.mcap",
        messages=_messages(
            _cuboid(timestamp_ns=1000, attributes=(("visibility", "fair"),)),
            _cuboid(timestamp_ns=2000, attributes=(("visibility", "good"),), interpolated=True),
            _cuboid(timestamp_ns=3000, attributes=(("visibility", "good"),)),
        ),
    )

    assert stored_count == 2
    assert _effective_values(session=persistent_session, group_ids=group_ids) == [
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
    _add_attribute(
        session=persistent_session,
        dataset_id=fixture.sequence_collection.dataset_id,
        name="visibility",
        option_names=["fair", "good"],
    )
    _add_attribute(
        session=persistent_session,
        dataset_id=fixture.sequence_collection.dataset_id,
        name="parked",
        option_names=["yes", "no"],
    )

    stored_count = add_labels.write_sequence_labels(
        dataset=McapDataset.load(name=fixture.sequence_collection.name),
        sequence=McapSequence(sample_id=fixture.sample_id, recording_id=fixture.recording_id),
        annotation_mcap_uri="memory://foo_labeled.mcap",
        messages=_messages(
            _cuboid(
                timestamp_ns=1000,
                attributes=(
                    ("visibility", "fair"),
                    ("parked", "yes"),
                ),
            ),
            _cuboid(
                timestamp_ns=2000,
                attributes=(
                    ("visibility", "fair"),
                    ("parked", "no"),
                ),
            ),
            _cuboid(
                timestamp_ns=3000,
                attributes=(
                    ("visibility", "good"),
                    ("parked", "no"),
                ),
            ),
        ),
    )

    assert stored_count == 4
    assert _effective_values(session=persistent_session, group_ids=group_ids) == [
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
    _add_attribute(
        session=persistent_session,
        dataset_id=fixture.sequence_collection.dataset_id,
        name="Visibility",
        option_names=["Fair"],
    )

    stored_count = add_labels.write_sequence_labels(
        dataset=McapDataset.load(name=fixture.sequence_collection.name),
        sequence=McapSequence(sample_id=fixture.sample_id, recording_id=fixture.recording_id),
        annotation_mcap_uri="memory://foo_labeled.mcap",
        messages=_messages(
            _cuboid(timestamp_ns=1000, attributes=(("visibility", "FAIR"),)),
            _cuboid(timestamp_ns=2000, attributes=(("VISIBILITY", "fair"),)),
        ),
    )

    assert stored_count == 1
    assert _effective_values(session=persistent_session, group_ids=group_ids) == [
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
    _add_attribute(
        session=persistent_session,
        dataset_id=fixture.sequence_collection.dataset_id,
        name="visibility",
        option_names=["fair", "good"],
    )

    stored_count = add_labels.write_sequence_labels(
        dataset=McapDataset.load(name=fixture.sequence_collection.name),
        sequence=McapSequence(sample_id=fixture.sample_id, recording_id=fixture.recording_id),
        annotation_mcap_uri="memory://foo_labeled.mcap",
        messages=_messages(
            _cuboid(timestamp_ns=1000, attributes=(("visibility", "fair"),)),
            _cuboid(timestamp_ns=1000, attributes=(("visibility", "fair"),)),
            _cuboid(timestamp_ns=2000, attributes=(("visibility", "fair"),)),
        ),
    )

    assert stored_count == 2
    assert _effective_values(session=persistent_session, group_ids=group_ids) == [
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
    _add_attribute(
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
        messages=_messages(
            _cuboid(timestamp_ns=1000, attributes=(("visibility", "fair"),)),
            _cuboid(timestamp_ns=1000, attributes=(("visibility", "good"),)),
            _cuboid(timestamp_ns=2000, attributes=(("visibility", "fair"),)),
        ),
    )

    assert stored_count == 3
    assert _effective_values(session=persistent_session, group_ids=group_ids) == [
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
    _add_attribute(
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
        messages=_messages(
            _cuboid(timestamp_ns=1000, attributes=(("visibility", "fair"),)),
            _cuboid(timestamp_ns=1500, attributes=(("visibility", "good"),)),
            _cuboid(timestamp_ns=2000, attributes=(("visibility", "fair"),)),
        ),
    )

    assert stored_count == 1
    assert _effective_values(session=persistent_session, group_ids=group_ids) == [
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
    _add_attribute(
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
        messages=_messages(
            _cuboid(timestamp_ns=1000, attributes=(("visibility", "good"),)),
            _cuboid(timestamp_ns=2000, attributes=(("visibility", "fair"),)),
            _cuboid(timestamp_ns=3000, attributes=(("visibility", "fair"),)),
        ),
    )

    assert stored_count == 3
    assert _effective_values(session=persistent_session, group_ids=group_ids) == [
        [("visibility", "fair", "set")],
        [("visibility", "good", "set")],
        [("visibility", "fair", "set")],
    ]


def test_write_sequence_labels__no_warning_without_missing_values(
    persistent_session: Session, caplog: pytest.LogCaptureFixture
) -> None:
    fixture = sequence_helpers.create_mcap_sequence(session=persistent_session)
    group_ids = sequence_helpers.add_mcap_ticks_to_sequence(
        session=persistent_session,
        fixture=fixture,
        ticks=[(1000, None), (2000, None), (3000, None)],
    )
    _add_attribute(
        session=persistent_session,
        dataset_id=fixture.sequence_collection.dataset_id,
        name="visibility",
        option_names=["fair", "good"],
    )
    # The value starts on the second frame.

    stored_count = add_labels.write_sequence_labels(
        dataset=McapDataset.load(name=fixture.sequence_collection.name),
        sequence=McapSequence(sample_id=fixture.sample_id, recording_id=fixture.recording_id),
        annotation_mcap_uri="memory://foo_labeled.mcap",
        messages=_messages(
            _cuboid(timestamp_ns=1000, attributes=()),
            _cuboid(timestamp_ns=2000, attributes=(("visibility", "fair"),)),
            _cuboid(timestamp_ns=3000, attributes=(("visibility", "fair"),)),
        ),
    )

    assert stored_count == 1
    assert _effective_values(session=persistent_session, group_ids=group_ids) == [
        [],
        [("visibility", "fair", "set")],
        [("visibility", "fair", "inherited")],
    ]
    assert "missing" not in caplog.text


def test_write_sequence_labels__counts_missing_values_of_each_attribute(
    persistent_session: Session, caplog: pytest.LogCaptureFixture
) -> None:
    fixture = sequence_helpers.create_mcap_sequence(session=persistent_session)
    group_ids = sequence_helpers.add_mcap_ticks_to_sequence(
        session=persistent_session,
        fixture=fixture,
        ticks=[(1000, None), (2000, None), (3000, None)],
    )
    _add_attribute(
        session=persistent_session,
        dataset_id=fixture.sequence_collection.dataset_id,
        name="visibility",
        option_names=["fair", "good"],
    )
    _add_attribute(
        session=persistent_session,
        dataset_id=fixture.sequence_collection.dataset_id,
        name="parked",
        option_names=["yes", "no"],
    )

    stored_count = add_labels.write_sequence_labels(
        dataset=McapDataset.load(name=fixture.sequence_collection.name),
        sequence=McapSequence(sample_id=fixture.sample_id, recording_id=fixture.recording_id),
        annotation_mcap_uri="memory://foo_labeled.mcap",
        messages=_messages(
            _cuboid(
                timestamp_ns=1000,
                attributes=(
                    ("visibility", "fair"),
                    ("parked", "yes"),
                ),
            ),
            _cuboid(timestamp_ns=2000, attributes=()),
            _cuboid(timestamp_ns=3000, attributes=(("parked", "yes"),)),
        ),
    )

    assert stored_count == 2
    assert _effective_values(session=persistent_session, group_ids=group_ids) == [
        [("parked", "yes", "set"), ("visibility", "fair", "set")],
        [("parked", "yes", "inherited"), ("visibility", "fair", "inherited")],
        [("parked", "yes", "inherited"), ("visibility", "fair", "inherited")],
    ]
    assert "3 attribute values are missing" in caplog.text


def test_write_sequence_labels__no_attribute_log_without_values(
    persistent_session: Session, caplog: pytest.LogCaptureFixture
) -> None:
    fixture = sequence_helpers.create_mcap_sequence(session=persistent_session)
    group_ids = sequence_helpers.add_mcap_ticks_to_sequence(
        session=persistent_session,
        fixture=fixture,
        ticks=[(1000, None)],
    )
    _add_attribute(
        session=persistent_session,
        dataset_id=fixture.sequence_collection.dataset_id,
        name="visibility",
        option_names=["fair", "good"],
    )

    stored_count = add_labels.write_sequence_labels(
        dataset=McapDataset.load(name=fixture.sequence_collection.name),
        sequence=McapSequence(sample_id=fixture.sample_id, recording_id=fixture.recording_id),
        annotation_mcap_uri="memory://foo_labeled.mcap",
        messages=_messages(
            _cuboid(timestamp_ns=1000, attributes=()),
        ),
    )

    assert stored_count == 0
    assert _effective_values(session=persistent_session, group_ids=group_ids) == [[]]
    assert "attribute values" not in caplog.text


def _add_attribute(
    session: Session, dataset_id: UUID, name: str, option_names: Sequence[str]
) -> None:
    attribute = AttributeTable(dataset_id=dataset_id, name=name)
    session.add(attribute)
    session.commit()
    session.add_all(
        AttributeOptionTable(
            attribute_id=attribute.attribute_id, name=option_name, position=position
        )
        for position, option_name in enumerate(option_names)
    )
    session.commit()


def _cuboid(
    timestamp_ns: int,
    attributes: tuple[tuple[str, str], ...],
    track_id: int | None = 7,
    interpolated: bool = False,
) -> CuboidLabel:
    return CuboidLabel(
        timestamp_ns=timestamp_ns,
        frame_id="odom",
        class_name="truck",
        track_id=track_id,
        parent_track_id=None,
        interpolated=interpolated,
        position=(4.0, 0.0, 0.5),
        rotation=(0.0, 0.0, 0.0, 1.0),
        size=(2.0, 1.0, 1.5),
        attributes=attributes,
    )


def _messages(*cuboids: CuboidLabel) -> list[tuple[int, SceneUpdateLabels]]:
    """Return one message for each cuboid."""
    return [(cuboid.timestamp_ns, SceneUpdateLabels(cuboids=(cuboid,))) for cuboid in cuboids]


def _effective_values(
    session: Session, group_ids: Sequence[UUID]
) -> list[list[tuple[str, str, str]]]:
    """Return the (attribute, option, source) triples of the values of each group.

    A value with the source `set` is stored on the annotation.
    """
    annotations = active_transport.get_transport().annotations.get_by_sample_ids(
        sample_ids=group_ids
    )
    views = attribute_service.add_values_to_views(session=session, annotations=annotations)
    return [
        sorted(
            (value.attribute.name, value.option.name, value.source.value)
            for view in views
            if view.parent_sample_id == group_id
            for value in view.attribute_values or []
        )
        for group_id in group_ids
    ]
