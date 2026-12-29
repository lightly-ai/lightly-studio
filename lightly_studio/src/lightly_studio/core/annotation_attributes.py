"""The attributes that the Python API defines for the annotations of a dataset."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID

from lightly_studio.analytics import tracking
from lightly_studio.models.attribute import AttributeDefinition


@dataclass(frozen=True)
class SingleChoiceAttribute:
    """An attribute of annotations that has one of its options as the value.

    Add it to a dataset with `dataset.add_attributes`.

    Example:
        ```python
        import lightly_studio as ls

        visibility = ls.SingleChoiceAttribute(name="visibility", options=["poor", "fair", "good"])
        ```
    """

    name: str
    """The name of the attribute. It is unique in the dataset, ignoring case."""
    options: list[str]
    """The names of the options, in display order. Each name is unique, ignoring case."""

    def __post_init__(self) -> None:
        """Check that the options are a list of strings, not one string."""
        if isinstance(self.options, str):
            raise ValueError(
                f"The options of the attribute '{self.name}' must be a list of names, not a string."
            )
        for option in self.options:
            if not isinstance(option, str):
                raise ValueError(
                    f"The options of the attribute '{self.name}' must be strings, "
                    f"but {option!r} is not."
                )


def to_definitions(attributes: Sequence[SingleChoiceAttribute]) -> list[AttributeDefinition]:
    """Convert attributes to the definitions that the transport takes."""
    return [
        AttributeDefinition(name=attribute.name, option_names=list(attribute.options))
        for attribute in attributes
    ]


def track_created(dataset_id: UUID, created_count: int, remote: bool) -> None:
    """Report the created attributes with one event. Without a created attribute, report nothing.

    Args:
        dataset_id: The ID of the dataset.
        created_count: The number of attributes that one call created.
        remote: Whether the dataset is on a remote server.
    """
    if created_count == 0:
        return
    tracking.track(
        event=tracking.ATTRIBUTE_CREATED,
        properties={
            "source": "sdk",
            "dataset_id": str(dataset_id),
            "single_choice_count": created_count,
            "remote": remote,
        },
    )
