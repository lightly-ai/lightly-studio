"""One named component of the groups of an MCAP dataset."""

from __future__ import annotations

from uuid import UUID

from lightly_studio.models.mcap_group_component_definition import (
    McapComponentView,
    McapDataType,
)
from lightly_studio.transport import active_transport


class McapComponent:
    """A component of the groups of an MCAP dataset, e.g. one camera or one lidar.

    The component holds what stays the same over all recordings of the dataset: which
    kind of data it carries, which MCAP channel it is read from, and which coordinate
    frame its data is in. The channel and the frame are unknown until the first
    recording is indexed:

    ```python
    front = group_dataset.get_component("front")
    front.update_mcap_definition(channel_id=frames[0].channel_id, frame_id="cam_front")
    print(front.channel_id, front.frame_id)
    ```
    """

    def __init__(self, group_collection_id: UUID, collection_id: UUID, name: str) -> None:
        """Initialize the component.

        Args:
            group_collection_id: The ID of the GROUP collection holding the component.
            collection_id: The ID of the component collection, which is also the ID of
                its MCAP component definition.
            name: The name of the component in the group schema, e.g. `"front"`.
        """
        self._group_collection_id = group_collection_id
        self._collection_id = collection_id
        self._name = name

    @property
    def name(self) -> str:
        """The name of the component in the group schema."""
        return self._name

    @property
    def collection_id(self) -> UUID:
        """The ID of the component collection.

        It is also the ID the calibration of a camera component refers to.
        """
        return self._collection_id

    @property
    def mcap_data_type(self) -> McapDataType:
        """Whether the component carries video frames or point clouds."""
        return self._definition().mcap_data_type

    @property
    def channel_id(self) -> int | None:
        """The MCAP channel the component is read from.

        `None` until the first recording is indexed.
        """
        return self._definition().channel_id

    @property
    def frame_id(self) -> str | None:
        """The coordinate frame the data of the component is in.

        `None` until the first recording is indexed, or if the recording names no frame.
        """
        return self._definition().frame_id

    def update_mcap_definition(
        self, channel_id: int | None = None, frame_id: str | None = None
    ) -> None:
        """Fill the channel and the frame of the component from a recording.

        The first recording that is indexed fills them. A later recording does not
        change them, so that all recordings of a dataset keep one schema. An argument
        that is `None` leaves its value untouched.

        Args:
            channel_id: The MCAP channel of the component, e.g.
                `locators[0].channel_id`.
            frame_id: The coordinate frame of the data, e.g. `intrinsics.frame_id` for a
                camera.
        """
        active_transport.get_transport().ingestion.update_mcap_component_definition(
            collection_id=self._collection_id, channel_id=channel_id, frame_id=frame_id
        )

    def _definition(self) -> McapComponentView:
        components = active_transport.get_transport().collections.get_mcap_components(
            group_collection_id=self._group_collection_id
        )
        for component in components:
            if component.collection_id == self._collection_id:
                return component
        raise RuntimeError(f"Component '{self._name}' has no MCAP component definition.")
