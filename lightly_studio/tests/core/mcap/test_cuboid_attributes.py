from __future__ import annotations

import re
from uuid import uuid4

import pytest

from lightly_studio.core.mcap import cuboid_attributes
from lightly_studio.core.mcap.cuboid_attributes import FrameCuboid
from lightly_studio.models.attribute import AttributeOptionView, AttributeWithOptions


@pytest.mark.parametrize(
    ("name", "value"), [("visibility", "fair"), ("Visibility", "FAIR"), ("visibility", "good")]
)
def test_check_values(name: str, value: str) -> None:
    attributes = [
        AttributeWithOptions(
            attribute_id=uuid4(),
            name="visibility",
            options=[
                AttributeOptionView(attribute_option_id=uuid4(), name="fair"),
                AttributeOptionView(attribute_option_id=uuid4(), name="Good"),
            ],
        )
    ]

    cuboid_attributes.check_values(values=[(name, value)], attributes=attributes)


def test_check_values__unknown_attributes() -> None:
    attributes = [
        AttributeWithOptions(
            attribute_id=uuid4(),
            name="visibility",
            options=[AttributeOptionView(attribute_option_id=uuid4(), name="fair")],
        )
    ]

    # The message has each unknown attribute once, also if an option is unknown too.
    message = (
        "The dataset has no attributes named 'colour', 'Material'. "
        "Create them with `add_attributes` before you add the annotations."
    )
    with pytest.raises(ValueError, match=f"^{re.escape(message)}$"):
        cuboid_attributes.check_values(
            values=[
                ("visibility", "perfect"),
                ("Material", "steel"),
                ("colour", "red"),
                ("material", "wood"),
            ],
            attributes=attributes,
        )


def test_check_values__unknown_option() -> None:
    attributes = [
        AttributeWithOptions(
            attribute_id=uuid4(),
            name="visibility",
            options=[
                AttributeOptionView(attribute_option_id=uuid4(), name="poor"),
                AttributeOptionView(attribute_option_id=uuid4(), name="fair"),
                AttributeOptionView(attribute_option_id=uuid4(), name="good"),
            ],
        )
    ]

    message = (
        "'perfect' is not an option of the attribute 'visibility'. Options: poor, fair, good. "
        "Add the option with `add_attributes` before you add the annotations."
    )
    with pytest.raises(ValueError, match=f"^{re.escape(message)}$"):
        cuboid_attributes.check_values(values=[("Visibility", "perfect")], attributes=attributes)


@pytest.mark.parametrize("value", ["true", "1"])
def test_check_values__boolean_text_is_not_special(value: str) -> None:
    attributes = [
        AttributeWithOptions(
            attribute_id=uuid4(),
            name="parked",
            options=[
                AttributeOptionView(attribute_option_id=uuid4(), name="yes"),
                AttributeOptionView(attribute_option_id=uuid4(), name="no"),
            ],
        )
    ]

    with pytest.raises(ValueError, match="is not an option of the attribute 'parked'"):
        cuboid_attributes.check_values(values=[("parked", value)], attributes=attributes)


def test_select_changed_values__ignores_input_order() -> None:
    fair = AttributeOptionView(attribute_option_id=uuid4(), name="fair")
    good = AttributeOptionView(attribute_option_id=uuid4(), name="good")
    visibility = AttributeWithOptions(attribute_id=uuid4(), name="visibility", options=[fair, good])

    changed_values = cuboid_attributes.select_changed_values(
        frame_cuboids=[
            FrameCuboid(seq_number=2, track_id=7, attributes=(("visibility", "fair"),)),
            FrameCuboid(seq_number=0, track_id=7, attributes=(("visibility", "fair"),)),
            FrameCuboid(seq_number=1, track_id=7, attributes=(("visibility", "good"),)),
        ],
        attributes=[visibility],
    )

    # The value changes on each frame. Without the order of the frames, the second one is dropped.
    assert [
        [value.attribute_option_id for value in values]
        for values in changed_values.values_by_cuboid
    ] == [
        [fair.attribute_option_id],
        [fair.attribute_option_id],
        [good.attribute_option_id],
    ]


def test_select_changed_values__two_attributes() -> None:
    fair = AttributeOptionView(attribute_option_id=uuid4(), name="fair")
    good = AttributeOptionView(attribute_option_id=uuid4(), name="good")
    visibility = AttributeWithOptions(attribute_id=uuid4(), name="visibility", options=[fair, good])
    yes = AttributeOptionView(attribute_option_id=uuid4(), name="yes")
    no = AttributeOptionView(attribute_option_id=uuid4(), name="no")
    parked = AttributeWithOptions(attribute_id=uuid4(), name="parked", options=[yes, no])

    changed_values = cuboid_attributes.select_changed_values(
        frame_cuboids=[
            FrameCuboid(
                seq_number=0, track_id=7, attributes=(("visibility", "fair"), ("parked", "yes"))
            ),
            FrameCuboid(
                seq_number=1, track_id=7, attributes=(("visibility", "fair"), ("parked", "no"))
            ),
            FrameCuboid(
                seq_number=2, track_id=7, attributes=(("visibility", "good"), ("parked", "no"))
            ),
            FrameCuboid(
                seq_number=3, track_id=7, attributes=(("visibility", "good"), ("parked", "no"))
            ),
        ],
        attributes=[visibility, parked],
    )

    # A change of one attribute keeps the inherited value of the other one.
    assert [
        [value.attribute_option_id for value in values]
        for values in changed_values.values_by_cuboid
    ] == [
        [fair.attribute_option_id, yes.attribute_option_id],
        [no.attribute_option_id],
        [good.attribute_option_id],
        [],
    ]


def test_select_changed_values__ignores_case() -> None:
    fair = AttributeOptionView(attribute_option_id=uuid4(), name="Fair")
    visibility = AttributeWithOptions(attribute_id=uuid4(), name="Visibility", options=[fair])

    changed_values = cuboid_attributes.select_changed_values(
        frame_cuboids=[
            FrameCuboid(seq_number=0, track_id=7, attributes=(("visibility", "FAIR"),)),
            FrameCuboid(seq_number=1, track_id=7, attributes=(("VISIBILITY", "fair"),)),
        ],
        attributes=[visibility],
    )

    assert [
        [value.attribute_option_id for value in values]
        for values in changed_values.values_by_cuboid
    ] == [
        [fair.attribute_option_id],
        [],
    ]


def test_select_changed_values__track_twice_on_a_frame() -> None:
    fair = AttributeOptionView(attribute_option_id=uuid4(), name="fair")
    good = AttributeOptionView(attribute_option_id=uuid4(), name="good")
    visibility = AttributeWithOptions(attribute_id=uuid4(), name="visibility", options=[fair, good])

    changed_values = cuboid_attributes.select_changed_values(
        frame_cuboids=[
            FrameCuboid(seq_number=0, track_id=7, attributes=(("visibility", "fair"),)),
            FrameCuboid(seq_number=0, track_id=7, attributes=(("visibility", "fair"),)),
            FrameCuboid(seq_number=1, track_id=7, attributes=(("visibility", "fair"),)),
        ],
        attributes=[visibility],
    )

    assert [
        [value.attribute_option_id for value in values]
        for values in changed_values.values_by_cuboid
    ] == [
        [fair.attribute_option_id],
        [fair.attribute_option_id],
        [],
    ]


def test_select_changed_values__counts_missing_values_of_each_attribute() -> None:
    fair = AttributeOptionView(attribute_option_id=uuid4(), name="fair")
    good = AttributeOptionView(attribute_option_id=uuid4(), name="good")
    visibility = AttributeWithOptions(attribute_id=uuid4(), name="visibility", options=[fair, good])
    yes = AttributeOptionView(attribute_option_id=uuid4(), name="yes")
    no = AttributeOptionView(attribute_option_id=uuid4(), name="no")
    parked = AttributeWithOptions(attribute_id=uuid4(), name="parked", options=[yes, no])

    changed_values = cuboid_attributes.select_changed_values(
        frame_cuboids=[
            FrameCuboid(
                seq_number=0, track_id=7, attributes=(("visibility", "fair"), ("parked", "yes"))
            ),
            FrameCuboid(seq_number=1, track_id=7, attributes=()),
            FrameCuboid(seq_number=2, track_id=7, attributes=(("parked", "yes"),)),
        ],
        attributes=[visibility, parked],
    )

    # The second frame misses both values, the third frame misses the visibility.
    assert changed_values.missing_count == 3
