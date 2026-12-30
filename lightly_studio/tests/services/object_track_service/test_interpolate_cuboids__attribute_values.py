"""Tests that interpolated cuboids keep the attribute values of the cuboids they replace."""

from __future__ import annotations

import pytest
import sqlalchemy
from pytest_mock import MockerFixture
from sqlmodel import Session

from lightly_studio.models.attribute import (
    AttributeOptionTable,
    AttributeTable,
    AttributeValueTable,
)
from lightly_studio.resolvers import annotation_resolver, attribute_value_resolver
from lightly_studio.services import object_track_service
from tests.services.object_track_service import helpers


def test_interpolate_cuboids__keeps_set_values_on_the_same_tick(db_session: Session) -> None:
    scene = helpers.create_scene(session=db_session)
    ticks = helpers.add_sequence(session=db_session, scene=scene, timestamps=[0, 10, 20, 30])
    track = helpers.create_track(session=db_session, scene=scene, number=1)
    start_id = helpers.add_cuboid(session=db_session, scene=scene, tick_id=ticks[0], track=track)
    first_old_id = helpers.add_cuboid(
        session=db_session, scene=scene, tick_id=ticks[1], track=track, interpolated=True
    )
    second_old_id = helpers.add_cuboid(
        session=db_session, scene=scene, tick_id=ticks[2], track=track, interpolated=True
    )
    helpers.add_cuboid(session=db_session, scene=scene, tick_id=ticks[3], track=track)
    visibility = AttributeTable(dataset_id=scene.dataset_id, name="visibility")
    moving = AttributeTable(dataset_id=scene.dataset_id, name="moving")
    db_session.add_all([visibility, moving])
    db_session.flush()
    fair = AttributeOptionTable(attribute_id=visibility.attribute_id, name="fair", position=0)
    good = AttributeOptionTable(attribute_id=visibility.attribute_id, name="good", position=1)
    yes = AttributeOptionTable(attribute_id=moving.attribute_id, name="yes", position=0)
    db_session.add_all([fair, good, yes])
    db_session.flush()
    db_session.add_all(
        [
            AttributeValueTable(
                sample_id=first_old_id,
                attribute_id=visibility.attribute_id,
                attribute_option_id=fair.attribute_option_id,
            ),
            AttributeValueTable(
                sample_id=second_old_id,
                attribute_id=visibility.attribute_id,
                attribute_option_id=good.attribute_option_id,
            ),
            AttributeValueTable(
                sample_id=second_old_id,
                attribute_id=moving.attribute_id,
                attribute_option_id=yes.attribute_option_id,
            ),
        ]
    )
    db_session.commit()

    object_track_service.interpolate_around_cuboid(session=db_session, annotation_id=start_id)

    by_tick = helpers.cuboids_by_tick(session=db_session, track=track)
    [first] = by_tick[ticks[1]]
    [second] = by_tick[ticks[2]]
    assert {first.sample_id, second.sample_id}.isdisjoint({first_old_id, second_old_id})
    values = attribute_value_resolver.get_by_sample_ids(
        session=db_session, sample_ids=[first.sample_id, second.sample_id]
    )
    assert {(value.sample_id, value.attribute_option_id) for value in values} == {
        (first.sample_id, fair.attribute_option_id),
        (second.sample_id, good.attribute_option_id),
        (second.sample_id, yes.attribute_option_id),
    }


def test_interpolate_cuboids__does_not_store_inherited_values(db_session: Session) -> None:
    scene = helpers.create_scene(session=db_session)
    ticks = helpers.add_sequence(session=db_session, scene=scene, timestamps=[0, 10, 20])
    track = helpers.create_track(session=db_session, scene=scene, number=1)
    start_id = helpers.add_cuboid(session=db_session, scene=scene, tick_id=ticks[0], track=track)
    old_id = helpers.add_cuboid(
        session=db_session, scene=scene, tick_id=ticks[1], track=track, interpolated=True
    )
    helpers.add_cuboid(session=db_session, scene=scene, tick_id=ticks[2], track=track)
    visibility = AttributeTable(dataset_id=scene.dataset_id, name="visibility")
    db_session.add(visibility)
    db_session.flush()
    fair = AttributeOptionTable(attribute_id=visibility.attribute_id, name="fair", position=0)
    db_session.add(fair)
    db_session.flush()
    db_session.add(
        AttributeValueTable(
            sample_id=start_id,
            attribute_id=visibility.attribute_id,
            attribute_option_id=fair.attribute_option_id,
        )
    )
    db_session.commit()

    object_track_service.interpolate_around_cuboid(session=db_session, annotation_id=start_id)

    [recreated] = helpers.cuboids_by_tick(session=db_session, track=track)[ticks[1]]
    assert recreated.sample_id != old_id
    assert (
        attribute_value_resolver.get_by_sample_ids(
            session=db_session, sample_ids=[recreated.sample_id]
        )
        == []
    )
    [inherited] = attribute_value_resolver.get_inherited_by_annotation_ids(
        session=db_session, annotation_ids=[recreated.sample_id]
    )
    assert inherited.attribute_option_id == fair.attribute_option_id


def test_interpolate_cuboids__empty_tick_gets_no_stored_value(db_session: Session) -> None:
    scene = helpers.create_scene(session=db_session)
    ticks = helpers.add_sequence(session=db_session, scene=scene, timestamps=[0, 10, 20, 30])
    track = helpers.create_track(session=db_session, scene=scene, number=1)
    start_id = helpers.add_cuboid(session=db_session, scene=scene, tick_id=ticks[0], track=track)
    old_id = helpers.add_cuboid(
        session=db_session, scene=scene, tick_id=ticks[1], track=track, interpolated=True
    )
    helpers.add_cuboid(session=db_session, scene=scene, tick_id=ticks[3], track=track)
    visibility = AttributeTable(dataset_id=scene.dataset_id, name="visibility")
    db_session.add(visibility)
    db_session.flush()
    good = AttributeOptionTable(attribute_id=visibility.attribute_id, name="good", position=0)
    db_session.add(good)
    db_session.flush()
    db_session.add(
        AttributeValueTable(
            sample_id=old_id,
            attribute_id=visibility.attribute_id,
            attribute_option_id=good.attribute_option_id,
        )
    )
    db_session.commit()

    object_track_service.interpolate_around_cuboid(session=db_session, annotation_id=start_id)

    [filled] = helpers.cuboids_by_tick(session=db_session, track=track)[ticks[2]]
    assert (
        attribute_value_resolver.get_by_sample_ids(
            session=db_session, sample_ids=[filled.sample_id]
        )
        == []
    )


def test_interpolate_cuboids__two_replaced_cuboids_on_one_tick(db_session: Session) -> None:
    scene = helpers.create_scene(session=db_session)
    ticks = helpers.add_sequence(session=db_session, scene=scene, timestamps=[0, 10, 20])
    track = helpers.create_track(session=db_session, scene=scene, number=1)
    start_id = helpers.add_cuboid(session=db_session, scene=scene, tick_id=ticks[0], track=track)
    first_old_id = helpers.add_cuboid(
        session=db_session, scene=scene, tick_id=ticks[1], track=track, interpolated=True
    )
    second_old_id = helpers.add_cuboid(
        session=db_session, scene=scene, tick_id=ticks[1], track=track, interpolated=True
    )
    helpers.add_cuboid(session=db_session, scene=scene, tick_id=ticks[2], track=track)
    visibility = AttributeTable(dataset_id=scene.dataset_id, name="visibility")
    moving = AttributeTable(dataset_id=scene.dataset_id, name="moving")
    db_session.add_all([visibility, moving])
    db_session.flush()
    fair = AttributeOptionTable(attribute_id=visibility.attribute_id, name="fair", position=0)
    good = AttributeOptionTable(attribute_id=visibility.attribute_id, name="good", position=1)
    yes = AttributeOptionTable(attribute_id=moving.attribute_id, name="yes", position=0)
    db_session.add_all([fair, good, yes])
    db_session.flush()
    db_session.add_all(
        [
            AttributeValueTable(
                sample_id=max(first_old_id, second_old_id),
                attribute_id=visibility.attribute_id,
                attribute_option_id=fair.attribute_option_id,
            ),
            AttributeValueTable(
                sample_id=max(first_old_id, second_old_id),
                attribute_id=moving.attribute_id,
                attribute_option_id=yes.attribute_option_id,
            ),
            AttributeValueTable(
                sample_id=min(first_old_id, second_old_id),
                attribute_id=visibility.attribute_id,
                attribute_option_id=good.attribute_option_id,
            ),
        ]
    )
    db_session.commit()

    object_track_service.interpolate_around_cuboid(session=db_session, annotation_id=start_id)

    [recreated] = helpers.cuboids_by_tick(session=db_session, track=track)[ticks[1]]
    values = attribute_value_resolver.get_by_sample_ids(
        session=db_session, sample_ids=[recreated.sample_id]
    )
    # The lowest annotation ID wins for visibility. Only the other cuboid has a moving value.
    assert {value.attribute_option_id for value in values} == {
        good.attribute_option_id,
        yes.attribute_option_id,
    }


def test_interpolate_cuboids__keeps_old_cuboid_and_value_if_create_fails(
    db_session: Session, mocker: MockerFixture
) -> None:
    scene = helpers.create_scene(session=db_session)
    ticks = helpers.add_sequence(session=db_session, scene=scene, timestamps=[0, 10, 20])
    track = helpers.create_track(session=db_session, scene=scene, number=1)
    start_id = helpers.add_cuboid(session=db_session, scene=scene, tick_id=ticks[0], track=track)
    old_id = helpers.add_cuboid(
        session=db_session, scene=scene, tick_id=ticks[1], track=track, interpolated=True
    )
    helpers.add_cuboid(session=db_session, scene=scene, tick_id=ticks[2], track=track)
    visibility = AttributeTable(dataset_id=scene.dataset_id, name="visibility")
    db_session.add(visibility)
    db_session.flush()
    good = AttributeOptionTable(attribute_id=visibility.attribute_id, name="good", position=0)
    db_session.add(good)
    db_session.flush()
    db_session.add(
        AttributeValueTable(
            sample_id=old_id,
            attribute_id=visibility.attribute_id,
            attribute_option_id=good.attribute_option_id,
        )
    )
    db_session.commit()
    mocker.patch.object(
        annotation_resolver, "create_many", side_effect=RuntimeError("create failed")
    )

    with pytest.raises(RuntimeError, match="create failed"):
        object_track_service.interpolate_around_cuboid(session=db_session, annotation_id=start_id)

    db_session.rollback()
    [kept] = helpers.cuboids_by_tick(session=db_session, track=track)[ticks[1]]
    assert kept.sample_id == old_id
    [value] = attribute_value_resolver.get_by_sample_ids(session=db_session, sample_ids=[old_id])
    assert value.attribute_option_id == good.attribute_option_id


def test_interpolate_cuboids__query_count(db_session: Session, mocker: MockerFixture) -> None:
    scene = helpers.create_scene(session=db_session)
    ticks = helpers.add_sequence(session=db_session, scene=scene, timestamps=[0, 10, 20, 30])
    # The first track has 1 interpolated cuboid to replace, the second has 2.
    track_1 = helpers.create_track(session=db_session, scene=scene, number=1)
    start_1_id = helpers.add_cuboid(
        session=db_session, scene=scene, tick_id=ticks[0], track=track_1
    )
    old_1_id = helpers.add_cuboid(
        session=db_session, scene=scene, tick_id=ticks[1], track=track_1, interpolated=True
    )
    helpers.add_cuboid(session=db_session, scene=scene, tick_id=ticks[2], track=track_1)
    track_2 = helpers.create_track(session=db_session, scene=scene, number=2)
    start_2_id = helpers.add_cuboid(
        session=db_session, scene=scene, tick_id=ticks[0], track=track_2
    )
    old_2_id = helpers.add_cuboid(
        session=db_session, scene=scene, tick_id=ticks[1], track=track_2, interpolated=True
    )
    old_3_id = helpers.add_cuboid(
        session=db_session, scene=scene, tick_id=ticks[2], track=track_2, interpolated=True
    )
    helpers.add_cuboid(session=db_session, scene=scene, tick_id=ticks[3], track=track_2)
    visibility = AttributeTable(dataset_id=scene.dataset_id, name="visibility")
    db_session.add(visibility)
    db_session.flush()
    good = AttributeOptionTable(attribute_id=visibility.attribute_id, name="good", position=0)
    db_session.add(good)
    db_session.flush()
    db_session.add_all(
        [
            AttributeValueTable(
                sample_id=old_1_id,
                attribute_id=visibility.attribute_id,
                attribute_option_id=good.attribute_option_id,
            ),
            AttributeValueTable(
                sample_id=old_2_id,
                attribute_id=visibility.attribute_id,
                attribute_option_id=good.attribute_option_id,
            ),
            AttributeValueTable(
                sample_id=old_3_id,
                attribute_id=visibility.attribute_id,
                attribute_option_id=good.attribute_option_id,
            ),
        ]
    )
    db_session.commit()
    first_listener = mocker.Mock()
    second_listener = mocker.Mock()
    engine = db_session.get_bind()
    db_session.expunge_all()

    sqlalchemy.event.listen(engine, "before_cursor_execute", first_listener)
    try:
        object_track_service.interpolate_around_cuboid(session=db_session, annotation_id=start_1_id)
    finally:
        sqlalchemy.event.remove(engine, "before_cursor_execute", first_listener)
    db_session.expunge_all()
    sqlalchemy.event.listen(engine, "before_cursor_execute", second_listener)
    try:
        object_track_service.interpolate_around_cuboid(session=db_session, annotation_id=start_2_id)
    finally:
        sqlalchemy.event.remove(engine, "before_cursor_execute", second_listener)

    assert first_listener.call_count > 0
    assert first_listener.call_count == second_listener.call_count
