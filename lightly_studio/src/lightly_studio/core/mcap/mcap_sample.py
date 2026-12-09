"""Definition of McapSample class, representing a dataset mcap sample."""

from datetime import datetime

from lightly_studio.core.page_annotations import PageAnnotations
from lightly_studio.core.sample import Sample
from lightly_studio.models.collection import SampleType
from lightly_studio.models.sample_query import McapSampleRecord


class McapSample(Sample):
    """Interface to a dataset mcap sample.

    Stores a seek key into an ``.mcap`` file, not pixels or point clouds.
    ```python
    print(f"Sample channel id: {sample.channel_id}")
    print(f"Sample log time: {sample.log_time_ns}")
    ```

    The fields are a local copy. A read of a field sees a new value at once, also in a
    `with dataset.batch():` block. In remote mode, setting a field is not supported yet.
    """

    sample_type = SampleType.MCAP
    _record: McapSampleRecord

    def __init__(
        self, record: McapSampleRecord, page_annotations: PageAnnotations | None = None
    ) -> None:
        """Initialize the Sample.

        Args:
            record: The sample data. Data that the record does not include is loaded on demand.
            page_annotations: The annotations of the page of samples that this sample is in.
                None loads the annotations of this sample only.
        """
        super().__init__(record=record, page_annotations=page_annotations)

    @property
    def channel_id(self) -> int:
        """MCAP channel id, unique within the source bag."""
        return self._record.channel_id

    @channel_id.setter
    def channel_id(self, value: int) -> None:
        self._set_field(name="channel_id", value=value)

    @property
    def log_time_ns(self) -> int:
        """MCAP log time, in nanoseconds."""
        return self._record.log_time_ns

    @log_time_ns.setter
    def log_time_ns(self, value: int) -> None:
        self._set_field(name="log_time_ns", value=value)

    @property
    def capture_timestamp_ns(self) -> int:
        """Sensor/header capture timestamp, in nanoseconds."""
        return self._record.capture_timestamp_ns

    @capture_timestamp_ns.setter
    def capture_timestamp_ns(self, value: int) -> None:
        self._set_field(name="capture_timestamp_ns", value=value)

    @property
    def keyframe_log_time_ns(self) -> int | None:
        """Log time of the keyframe to seek to before decoding. Required for camera channels."""
        return self._record.keyframe_log_time_ns

    @keyframe_log_time_ns.setter
    def keyframe_log_time_ns(self, value: int | None) -> None:
        self._set_field(name="keyframe_log_time_ns", value=value)

    @property
    def created_at(self) -> datetime:
        """Creation timestamp."""
        return self._record.created_at

    @created_at.setter
    def created_at(self, value: datetime) -> None:
        self._set_field(name="created_at", value=value)

    @property
    def updated_at(self) -> datetime:
        """Timestamp of the latest update."""
        return self._record.updated_at

    @updated_at.setter
    def updated_at(self, value: datetime) -> None:
        self._set_field(name="updated_at", value=value)
