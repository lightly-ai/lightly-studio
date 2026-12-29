"""Tests for the attribute values of replaced interpolated cuboids."""

from __future__ import annotations

from sqlmodel import Session

from lightly_studio.models.annotation.annotation_base import AnnotationWithAttributeValuesCreate
from lightly_studio.models.attribute import (
    AttributeOptionTable,
    AttributeTable,
    AttributeValueCreate,
    AttributeValueTable,
)
from lightly_studio.services.object_track_service import replaced_attribute_values
from tests.helpers_resolvers import cuboid_create
from tests.services.object_track_service import helpers


def test_with_replaced_values__lowest_id_wins_in_any_order(db_session: Session) -> None:
    scene = helpers.create_scene(session=db_session)
    [tick_id] = helpers.add_sequence(session=db_session, scene=scene, timestamps=[0])
    track = helpers.create_track(session=db_session, scene=scene, number=1)
    first_old_id = helpers.add_cuboid(
        session=db_session, scene=scene, tick_id=tick_id, track=track, interpolated=True
    )
    second_old_id = helpers.add_cuboid(
        session=db_session, scene=scene, tick_id=tick_id, track=track, interpolated=True
    )
    low_id = min(first_old_id, second_old_id)
    high_id = max(first_old_id, second_old_id)
    visibility = AttributeTable(dataset_id=scene.dataset_id, name="visibility")
    db_session.add(visibility)
    db_session.flush()
    fair = AttributeOptionTable(attribute_id=visibility.attribute_id, name="fair", position=0)
    good = AttributeOptionTable(attribute_id=visibility.attribute_id, name="good", position=1)
    db_session.add_all([fair, good])
    db_session.flush()
    db_session.add_all(
        [
            AttributeValueTable(
                sample_id=high_id,
                attribute_id=visibility.attribute_id,
                attribute_option_id=fair.attribute_option_id,
            ),
            AttributeValueTable(
                sample_id=low_id,
                attribute_id=visibility.attribute_id,
                attribute_option_id=good.attribute_option_id,
            ),
        ]
    )
    db_session.commit()

    [create] = replaced_attribute_values.with_replaced_values(
        session=db_session,
        creates=[
            cuboid_create(
                parent_sample_id=tick_id,
                annotation_label_id=scene.label_id,
                object_track_id=track.object_track_id,
            )
        ],
        tick_id_by_replaced_id={high_id: tick_id, low_id: tick_id},
    )

    assert isinstance(create, AnnotationWithAttributeValuesCreate)
    assert create.attribute_values == [
        AttributeValueCreate(
            attribute_id=visibility.attribute_id, attribute_option_id=good.attribute_option_id
        )
    ]
