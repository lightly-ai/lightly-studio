"""Check the attribute values of the cuboids of an annotation MCAP."""

from __future__ import annotations

from collections.abc import Sequence

from lightly_studio.models.attribute import AttributeWithOptions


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


def _check_option(attribute: AttributeWithOptions, option_name: str) -> None:
    if any(option.name.lower() == option_name.lower() for option in attribute.options):
        return
    known_names = ", ".join(option.name for option in attribute.options)
    raise ValueError(
        f"'{option_name}' is not an option of the attribute '{attribute.name}'. "
        f"Options: {known_names}."
    )
