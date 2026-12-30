"""Helpers for the tests of attribute values from annotation MCAPs."""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

from sqlmodel import Session

from lightly_studio.core.mcap.type_definitions import CuboidLabel, SceneUpdateLabels
from lightly_studio.models.attribute import AttributeOptionTable, AttributeTable
from lightly_studio.resolvers import object_track_resolver
from lightly_studio.services import attribute_service
from lightly_studio.transport import active_transport


def add_attribute(
    session: Session, dataset_id: UUID, name: str, option_names: Sequence[str]
) -> None:
    """Add an attribute with options to a dataset."""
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


def cuboid(
    timestamp_ns: int,
    track_id: int | None,
    attributes: tuple[tuple[str, str], ...],
    interpolated: bool = False,
) -> CuboidLabel:
    """Return a cuboid label with attribute values."""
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


def messages(*cuboids: CuboidLabel) -> list[tuple[int, SceneUpdateLabels]]:
    """Return one message for each cuboid."""
    return [(label.timestamp_ns, SceneUpdateLabels(cuboids=(label,))) for label in cuboids]


def effective_values(
    session: Session, group_ids: Sequence[UUID]
) -> list[list[tuple[int | None, str, str, str]]]:
    """Return the (track, attribute, option, source) of the values of each group.

    The track is the track id from the file, `None` for an untracked cuboid. A value with the
    source `set` is stored on the annotation.
    """
    annotations = active_transport.get_transport().annotations.get_by_sample_ids(
        sample_ids=group_ids
    )
    views = attribute_service.add_values_to_views(session=session, annotations=annotations)
    tracks = object_track_resolver.get_by_ids(
        session=session,
        object_track_ids=[view.object_track_id for view in views if view.object_track_id],
    )
    source_track_ids = {track.object_track_id: track.source_track_id for track in tracks}
    return [
        sorted(
            (
                source_track_ids[view.object_track_id] if view.object_track_id else None,
                value.attribute.name,
                value.option.name,
                value.source.value,
            )
            for view in views
            if view.parent_sample_id == group_id
            for value in view.attribute_values or []
        )
        for group_id in group_ids
    ]
