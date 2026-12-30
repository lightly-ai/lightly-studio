"""The attributes that the Python API defines for the annotations of a dataset."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID

from lightly_studio.analytics import tracking
from lightly_studio.models.attribute import AddedAttributes, AttributeDefinition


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
    options: Sequence[str]
    """The names of the options, in display order. Each name is unique, ignoring case."""

    def __post_init__(self) -> None:
        """Check that the options are a sequence of strings, not one string."""
        if isinstance(self.options, str):
            raise ValueError(
                f"The options of the attribute '{self.name}' must be a sequence of names, "
                "not a string."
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


def track_added(dataset_id: UUID, added: AddedAttributes, remote: bool) -> None:
    """Report created attributes and existing attributes with new options, one event for each.

    Args:
        dataset_id: The ID of the dataset.
        added: What one call changed. An event without a changed attribute is not sent.
        remote: Whether the dataset is on a remote server.
    """
    count_by_event = {
        tracking.ATTRIBUTE_CREATED: len(added.created),
        tracking.ATTRIBUTE_UPDATED: added.updated_count,
    }
    for event, count in count_by_event.items():
        if count == 0:
            continue
        tracking.track(
            event=event,
            properties={
                "source": "sdk",
                "dataset_id": str(dataset_id),
                "single_choice_count": count,
                "remote": remote,
            },
        )
