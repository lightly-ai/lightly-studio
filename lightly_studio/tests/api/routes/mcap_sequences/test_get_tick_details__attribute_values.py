"""Tests for the attribute values in the MCAP sequence tick responses."""

from __future__ import annotations

import sqlalchemy
from fastapi.testclient import TestClient
from pytest_mock import MockerFixture
from sqlmodel import Session

from lightly_studio.models.annotation.object_track import ObjectTrackCreate
from lightly_studio.models.attribute import (
    AttributeOptionTable,
    AttributeTable,
    AttributeValueTable,
)
from lightly_studio.models.sequence import SampleSequenceLinkTable
from lightly_studio.resolvers import annotation_resolver, group_resolver, object_track_resolver
from tests.helpers_resolvers import (
    create_annotation_label,
    cuboid_create,
)
from tests.resolvers.mcap_group_sequence_resolver import helpers as sequence_helpers


def test_get_tick_details(db_session: Session, test_client: TestClient) -> None:
    sequence = sequence_helpers.create_mcap_sequence(session=db_session)
    dataset_id = sequence.sequence_collection.dataset_id
    label = create_annotation_label(
        session=db_session, root_collection_id=sequence.group_collection.collection_id
    )
    first_tick_id, second_tick_id = group_resolver.create_many(
        session=db_session,
        collection_id=sequence.group_collection.collection_id,
        groups=[set(), set()],
    )
    db_session.add(
        SampleSequenceLinkTable(
            sample_id=first_tick_id, sequence_sample_id=sequence.sample_id, seq_number=0
        )
    )
    db_session.add(
        SampleSequenceLinkTable(
            sample_id=second_tick_id, sequence_sample_id=sequence.sample_id, seq_number=1
        )
    )
    [track_id] = object_track_resolver.create_many(
        session=db_session,
        tracks=[ObjectTrackCreate(dataset_id=dataset_id, object_track_number=1)],
    )
    first_id, _ = annotation_resolver.create_many(
        session=db_session,
        parent_collection_id=sequence.group_collection.collection_id,
        annotations=[
            cuboid_create(
                parent_sample_id=first_tick_id,
                annotation_label_id=label.annotation_label_id,
                object_track_id=track_id,
            ),
            cuboid_create(
                parent_sample_id=second_tick_id,
                annotation_label_id=label.annotation_label_id,
                object_track_id=track_id,
            ),
        ],
    )
    parked = AttributeTable(dataset_id=dataset_id, name="parked")
    db_session.add(parked)
    db_session.commit()
    yes = AttributeOptionTable(attribute_id=parked.attribute_id, name="yes", position=0)
    db_session.add(yes)
    db_session.commit()
    db_session.add(
        AttributeValueTable(
            sample_id=first_id,
            attribute_id=parked.attribute_id,
            attribute_option_id=yes.attribute_option_id,
        )
    )
    db_session.commit()

    first_response = test_client.get(
        f"/datasets/{dataset_id}/mcap-sequences/{sequence.sample_id}/ticks/0"
    )
    second_response = test_client.get(
        f"/datasets/{dataset_id}/mcap-sequences/{sequence.sample_id}/ticks/1"
    )

    assert first_response.json()["annotations"][0]["attribute_values"] == [
        {
            "attribute": {"attribute_id": str(parked.attribute_id), "name": "parked"},
            "option": {"attribute_option_id": str(yes.attribute_option_id), "name": "yes"},
            "source": "set",
        }
    ]
    assert second_response.json()["annotations"][0]["attribute_values"] == [
        {
            "attribute": {"attribute_id": str(parked.attribute_id), "name": "parked"},
            "option": {"attribute_option_id": str(yes.attribute_option_id), "name": "yes"},
            "source": "inherited",
        }
    ]


def test_get_tick_details__query_count(
    db_session: Session, test_client: TestClient, mocker: MockerFixture
) -> None:
    sequence = sequence_helpers.create_mcap_sequence(session=db_session)
    sequence_id = sequence.sample_id
    dataset_id = sequence.sequence_collection.dataset_id
    label = create_annotation_label(
        session=db_session, root_collection_id=sequence.group_collection.collection_id
    )
    first_tick_id, second_tick_id = group_resolver.create_many(
        session=db_session,
        collection_id=sequence.group_collection.collection_id,
        groups=[set(), set()],
    )
    db_session.add(
        SampleSequenceLinkTable(
            sample_id=first_tick_id, sequence_sample_id=sequence_id, seq_number=0
        )
    )
    db_session.add(
        SampleSequenceLinkTable(
            sample_id=second_tick_id, sequence_sample_id=sequence_id, seq_number=1
        )
    )
    track_1, track_2 = object_track_resolver.create_many(
        session=db_session,
        tracks=[
            ObjectTrackCreate(dataset_id=dataset_id, object_track_number=1),
            ObjectTrackCreate(dataset_id=dataset_id, object_track_number=2),
        ],
    )
    # The first tick has 1 annotation, the second has 2.
    annotation_resolver.create_many(
        session=db_session,
        parent_collection_id=sequence.group_collection.collection_id,
        annotations=[
            cuboid_create(
                parent_sample_id=first_tick_id,
                annotation_label_id=label.annotation_label_id,
                object_track_id=track_1,
            ),
            cuboid_create(
                parent_sample_id=second_tick_id,
                annotation_label_id=label.annotation_label_id,
                object_track_id=track_1,
            ),
            cuboid_create(
                parent_sample_id=second_tick_id,
                annotation_label_id=label.annotation_label_id,
                object_track_id=track_2,
            ),
        ],
    )
    db_session.add(AttributeTable(dataset_id=dataset_id, name="parked"))
    db_session.commit()
    ticks_url = f"/datasets/{dataset_id}/mcap-sequences/{sequence_id}/ticks"
    first_listener = mocker.Mock()
    second_listener = mocker.Mock()
    engine = db_session.get_bind()
    db_session.expunge_all()

    sqlalchemy.event.listen(engine, "before_cursor_execute", first_listener)
    try:
        first_response = test_client.get(f"{ticks_url}/0")
    finally:
        sqlalchemy.event.remove(engine, "before_cursor_execute", first_listener)
    db_session.expunge_all()
    sqlalchemy.event.listen(engine, "before_cursor_execute", second_listener)
    try:
        second_response = test_client.get(f"{ticks_url}/1")
    finally:
        sqlalchemy.event.remove(engine, "before_cursor_execute", second_listener)

    assert len(first_response.json()["annotations"]) == 1
    assert len(second_response.json()["annotations"]) == 2
    assert first_listener.call_count == second_listener.call_count
