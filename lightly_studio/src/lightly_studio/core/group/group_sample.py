"""Definition of GroupSample class, representing a dataset group sample."""

from __future__ import annotations

from lightly_studio.core.image.image_sample import ImageSample
from lightly_studio.core.mcap.mcap_sample import McapSample
from lightly_studio.core.page_annotations import PageAnnotations
from lightly_studio.core.sample import Sample
from lightly_studio.core.video.video_sample import VideoSample
from lightly_studio.models.collection import SampleType
from lightly_studio.models.sample_query import (
    GroupSampleRecord,
    ImageSampleRecord,
    McapSampleRecord,
    SampleRecord,
    VideoSampleRecord,
)
from lightly_studio.transport import active_transport

_COMPONENT_SAMPLE_CLASSES: dict[type[SampleRecord], type[Sample]] = {
    ImageSampleRecord: ImageSample,
    VideoSampleRecord: VideoSample,
    McapSampleRecord: McapSample,
}


class GroupSample(Sample):
    """Interface to a dataset group sample.

    Group components can be accessed via getitem:
    ```python
    print(f"Sample 'component_key' component: {sample['component_key']}")
    ```
    """

    sample_type = SampleType.GROUP
    _record: GroupSampleRecord

    def __init__(
        self, record: GroupSampleRecord, page_annotations: PageAnnotations | None = None
    ) -> None:
        """Initialize the Sample.

        Args:
            record: The sample data. Data that the record does not include is loaded on demand.
            page_annotations: The annotations of the page of samples that this sample is in.
                None loads the annotations of this sample only.
        """
        super().__init__(record=record, page_annotations=page_annotations)

    def __getitem__(self, key: str) -> Sample | None:
        """Get a component sample by its key.

        Args:
            key: The key of the component sample.

        Returns:
            The component sample if it is set, None otherwise.

        Raises:
            KeyError: If the component key is not in the group schema.
            NotImplementedError: If the sample type of the component is not supported.
        """
        record = active_transport.get_transport().samples.get_group_component(
            group_sample_id=self.sample_id, key=key
        )
        if record is None:
            return None
        if isinstance(record, GroupSampleRecord):
            return GroupSample(record=record)
        sample_class = _COMPONENT_SAMPLE_CLASSES.get(type(record))
        if sample_class is None:
            raise NotImplementedError(
                f"Group component '{key}' is not supported yet. Supported components are "
                "images, videos, MCAP samples and groups."
            )
        return sample_class(record=record)
