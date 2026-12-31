"""Check the attribute values of the cuboids of an annotation MCAP and select those to store."""

from __future__ import annotations

import itertools
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from uuid import UUID

from lightly_studio.models.attribute import AttributeValueCreate, AttributeWithOptions

# The option ids of each attribute id. A track can have two cuboids on a frame, so an attribute can
# have two options.
_OptionIds = dict[UUID, set[UUID]]


@dataclass(frozen=True)
class FrameCuboid:
    """The track and the attribute values of a cuboid on a frame.

    Attributes:
        seq_number: The position of the frame in the sequence.
        track_id: The track id of the cuboid. An untracked cuboid needs an id of its own,
            because cuboids with the same id inherit values from each other.
        attributes: The (attribute name, option name) pairs of the cuboid.
    """

    seq_number: int
    track_id: int
    attributes: tuple[tuple[str, str], ...]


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
            "Create them with `add_attributes` before you add the annotations."
        )
    for name, option_name in values:
        _check_option(attribute=attributes_by_name[name.lower()], option_name=option_name)


def select_changed_values(
    frame_cuboids: Sequence[FrameCuboid], attributes: Sequence[AttributeWithOptions]
) -> ChangedValues:
    """Select the values that differ from the value that their cuboid inherits.

    A cuboid inherits the value of the nearest earlier frame of its track. Cuboids on the same
    frame do not inherit from each other. This rule must stay the same as in
    `attribute_value_resolver.get_inherited_by_annotation_ids`, which reads the values.

    Args:
        frame_cuboids: The cuboids, in any order. Their values pass `check_values`.
        attributes: The attributes of the dataset.

    Returns:
        The values to store and the number of missing values.
    """
    values_by_names = _values_by_names(attributes=attributes)
    values_by_cuboid: list[list[AttributeValueCreate]] = [[] for _ in frame_cuboids]
    missing_count = 0
    inherited_by_track: defaultdict[int, _OptionIds] = defaultdict(dict)
    ordered_indices = sorted(
        range(len(frame_cuboids)), key=lambda index: frame_cuboids[index].seq_number
    )
    for _, index_group in itertools.groupby(
        ordered_indices, key=lambda index: frame_cuboids[index].seq_number
    ):
        frame_indices = list(index_group)
        cuboids = [frame_cuboids[index] for index in frame_indices]
        frame_values = _select_frame_values(
            cuboids=cuboids, inherited_by_track=inherited_by_track, values_by_names=values_by_names
        )
        missing_count += frame_values.missing_count
        for index, values in zip(frame_indices, frame_values.values_by_cuboid, strict=True):
            values_by_cuboid[index] = values
        stored_by_track = _option_ids_by_track(
            cuboids=cuboids, values_by_cuboid=frame_values.values_by_cuboid
        )
        for track_id, option_ids in stored_by_track.items():
            inherited_by_track[track_id].update(option_ids)
    return ChangedValues(values_by_cuboid=values_by_cuboid, missing_count=missing_count)


def _values_by_names(
    attributes: Sequence[AttributeWithOptions],
) -> dict[tuple[str, str], AttributeValueCreate]:
    """Map the lowercase (attribute name, option name) pairs to the values to store."""
    return {
        (attribute.name.lower(), option.name.lower()): AttributeValueCreate(
            attribute_id=attribute.attribute_id, attribute_option_id=option.attribute_option_id
        )
        for attribute in attributes
        for option in attribute.options
    }


def _select_frame_values(
    cuboids: Sequence[FrameCuboid],
    inherited_by_track: Mapping[int, _OptionIds],
    values_by_names: Mapping[tuple[str, str], AttributeValueCreate],
) -> ChangedValues:
    """Select the values of the cuboids of one frame that differ from the inherited values."""
    values_by_cuboid: list[list[AttributeValueCreate]] = []
    missing_count = 0
    for cuboid in cuboids:
        inherited = inherited_by_track.get(cuboid.track_id, {})
        values = [
            values_by_names[(name.lower(), option_name.lower())]
            for name, option_name in cuboid.attributes
        ]
        missing_count += len(inherited.keys() - {value.attribute_id for value in values})
        values_by_cuboid.append(
            [
                value
                for value in values
                if inherited.get(value.attribute_id) != {value.attribute_option_id}
            ]
        )
    return ChangedValues(values_by_cuboid=values_by_cuboid, missing_count=missing_count)


def _option_ids_by_track(
    cuboids: Sequence[FrameCuboid], values_by_cuboid: Sequence[Sequence[AttributeValueCreate]]
) -> dict[int, _OptionIds]:
    """Collect the option ids that the cuboids of one frame store on each track."""
    option_ids_by_track: defaultdict[int, _OptionIds] = defaultdict(dict)
    for cuboid, values in zip(cuboids, values_by_cuboid, strict=True):
        for value in values:
            option_ids = option_ids_by_track[cuboid.track_id].setdefault(value.attribute_id, set())
            option_ids.add(value.attribute_option_id)
    return dict(option_ids_by_track)


def _check_option(attribute: AttributeWithOptions, option_name: str) -> None:
    if any(option.name.lower() == option_name.lower() for option in attribute.options):
        return
    known_names = ", ".join(option.name for option in attribute.options)
    raise ValueError(
        f"'{option_name}' is not an option of the attribute '{attribute.name}'. "
        f"Options: {known_names}. "
        "Add the option with `add_attributes` before you add the annotations."
    )
