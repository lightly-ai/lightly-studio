"""Tests for creating the MCAP component collections of a group collection."""

from __future__ import annotations

import pytest
from sqlmodel import Session

from lightly_studio.models.collection import SampleType
from lightly_studio.models.mcap_group_component_definition import McapDataType
from lightly_studio.resolvers import collection_resolver, mcap_group_component_definition_resolver
from tests.helpers_resolvers import create_collection


def test_create_components(db_session: Session) -> None:
    group = create_collection(session=db_session, sample_type=SampleType.GROUP)

    mcap_group_component_definition_resolver.create_components(
        session=db_session,
        group_collection_id=group.collection_id,
        components=[("front", McapDataType.VIDEO_FRAME), ("lidar", McapDataType.POINT_CLOUD)],
    )

    components = collection_resolver.get_group_components(
        session=db_session, parent_collection_id=group.collection_id
    )
    assert {name: c.sample_type for name, c in components.items()} == {
        "front": SampleType.MCAP,
        "lidar": SampleType.MCAP,
    }
    created = mcap_group_component_definition_resolver.get_components_by_group_collection_id(
        session=db_session, group_collection_id=group.collection_id
    )
    assert [(c.name, c.mcap_data_type) for c in created] == [
        ("front", McapDataType.VIDEO_FRAME),
        ("lidar", McapDataType.POINT_CLOUD),
    ]
    front = mcap_group_component_definition_resolver.get_by_collection_id(
        session=db_session, collection_id=components["front"].collection_id
    )
    assert front is not None
    assert (front.channel_id, front.frame_id) == (None, None)


def test_create_components__not_group(db_session: Session) -> None:
    collection = create_collection(session=db_session, sample_type=SampleType.IMAGE)

    with pytest.raises(ValueError, match="Can only create group components"):
        mcap_group_component_definition_resolver.create_components(
            session=db_session,
            group_collection_id=collection.collection_id,
            components=[("front", McapDataType.VIDEO_FRAME)],
        )


def test_create_components__duplicate_name(db_session: Session) -> None:
    group = create_collection(session=db_session, sample_type=SampleType.GROUP)

    with pytest.raises(ValueError, match="Duplicate component name 'front'"):
        mcap_group_component_definition_resolver.create_components(
            session=db_session,
            group_collection_id=group.collection_id,
            components=[("front", McapDataType.VIDEO_FRAME), ("front", McapDataType.POINT_CLOUD)],
        )

    assert (
        collection_resolver.get_group_components(
            session=db_session, parent_collection_id=group.collection_id
        )
        == {}
    )
