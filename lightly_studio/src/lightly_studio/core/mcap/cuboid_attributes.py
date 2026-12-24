"""Check the attribute values of the cuboids of an annotation MCAP and select those to store."""

from __future__ import annotations

import itertools
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID

from lightly_studio.core.mcap.type_definitions import CuboidLabel
from lightly_studio.models.attribute import AttributeValueCreate, AttributeWithOptions


@dataclass(frozen=True)
class FrameCuboid:
    """A cuboid and the position of its frame in the sequence."""

    seq_number: int
    cuboid: CuboidLabel


@dataclass(frozen=True)
class ChangedValues:
    """The attribute values that change along the tracks of cuboids.

    Attributes:
        values_by_cuboid: The values to store on each cuboid, in the order of the cuboids.
        missing_count: The number of attribute values that a cuboid does not have, but an
            earlier cuboid of its track has.
    """

    values_by_cuboid: list[list[AttributeValueCreate]]
    missing_count: int


def check_values(
    values: Sequence[tuple[str, str]], attributes: Sequence[AttributeWithOptions]
) -> None:
    """Check that the dataset has the attribute and the option of each value.

    The case of attribute names and option names is ignored.

    Args:
        values: The (attribute name, option name) pairs to check.
        attributes: The attributes of the dataset.

    Raises:
        ValueError: If the dataset does not have an attribute, or if an attribute does not
            have an option.
    """
    attributes_by_name = {attribute.name.lower(): attribute for attribute in attributes}
    unknown_names: dict[str, str] = {}
    for name, _ in values:
        if name.lower() not in attributes_by_name:
            unknown_names.setdefault(name.lower(), name)
    if unknown_names:
        names = ", ".join(f"'{unknown_names[key]}'" for key in sorted(unknown_names))
        raise ValueError(
            f"The dataset has no attributes named {names}. "
            "Add them with `dataset.add_attributes` before you add the annotations."
        )
    for name, option_name in values:
        _check_option(attribute=attributes_by_name[name.lower()], option_name=option_name)


def select_changed_values(
    frame_cuboids: Sequence[FrameCuboid], attributes: Sequence[AttributeWithOptions]
) -> ChangedValues:
    """Select the values that differ from the value that their cuboid inherits.

    A cuboid inherits the value of the nearest earlier frame of its track. Cuboids on the same
    frame do not inherit from each other.

    Args:
        frame_cuboids: The cuboids, in any order. Each cuboid has a track id, and its values
            pass `check_values`.
        attributes: The attributes of the dataset.

    Returns:
        The values to store and the number of missing values.
    """
    values_by_names = {
        (attribute.name.lower(), option.name.lower()): AttributeValueCreate(
            attribute_id=attribute.attribute_id, attribute_option_id=option.attribute_option_id
        )
        for attribute in attributes
        for option in attribute.options
    }
    values_by_cuboid: list[list[AttributeValueCreate]] = [[] for _ in frame_cuboids]
    missing_count = 0
    # A track can have two cuboids on a frame, so an attribute can have two inherited options.
    inherited_by_track: defaultdict[int | None, dict[UUID, set[UUID]]] = defaultdict(dict)
    ordered_indices = sorted(
        range(len(frame_cuboids)), key=lambda index: frame_cuboids[index].seq_number
    )
    for _, frame_indices in itertools.groupby(
        ordered_indices, key=lambda index: frame_cuboids[index].seq_number
    ):
        stored_by_track: defaultdict[int | None, dict[UUID, set[UUID]]] = defaultdict(dict)
        for index in frame_indices:
            cuboid = frame_cuboids[index].cuboid
            inherited = inherited_by_track[cuboid.track_id]
            values = [
                values_by_names[(name.lower(), option_name.lower())]
                for name, option_name in cuboid.attributes
            ]
            missing_count += len(inherited.keys() - {value.attribute_id for value in values})
            values_by_cuboid[index] = [
                value
                for value in values
                if inherited.get(value.attribute_id) != {value.attribute_option_id}
            ]
            for value in values_by_cuboid[index]:
                stored_by_track[cuboid.track_id].setdefault(value.attribute_id, set()).add(
                    value.attribute_option_id
                )
        for track_id, stored in stored_by_track.items():
            inherited_by_track[track_id].update(stored)
    return ChangedValues(values_by_cuboid=values_by_cuboid, missing_count=missing_count)


def _check_option(attribute: AttributeWithOptions, option_name: str) -> None:
    if any(option.name.lower() == option_name.lower() for option in attribute.options):
        return
    known_names = ", ".join(option.name for option in attribute.options)
    raise ValueError(
        f"'{option_name}' is not an option of the attribute '{attribute.name}'. "
        f"Options: {known_names}."
    )
