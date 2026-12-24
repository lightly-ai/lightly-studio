from __future__ import annotations

import re
from uuid import uuid4

import pytest

from lightly_studio.core.mcap import cuboid_attributes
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
        "Add them with `dataset.add_attributes` before you add the annotations."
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

    message = "'perfect' is not an option of the attribute 'visibility'. Options: poor, fair, good."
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
