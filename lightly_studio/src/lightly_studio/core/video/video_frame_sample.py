"""Definition of VideoFrameSample class, representing a dataset video frame sample."""

from lightly_studio.core.page_annotations import PageAnnotations
from lightly_studio.core.sample import Sample
from lightly_studio.core.video.video_sample import VideoSample
from lightly_studio.models.collection import SampleType
from lightly_studio.models.sample_query import VideoFrameSampleRecord


class VideoFrameSample(Sample):
    """Interface to a dataset video frame sample.

    Many properties of the sample are directly accessible as attributes of this class.
    ```python
    print(f"Frame number: {sample.frame_number}")
    print(f"Frame timestamp (seconds): {sample.frame_timestamp_s}")
    ```

    The parent video is accessible as a `VideoSample` via the `parent_video` property:
    ```python
    print(f"Parent video file path: {sample.parent_video.file_path_abs}")
    ```

    The fields are a local copy. A read of a field sees a new value at once, also in a
    `with dataset.batch():` block. In remote mode, setting a field is not supported yet.
    """

    sample_type = SampleType.VIDEO_FRAME
    _record: VideoFrameSampleRecord

    def __init__(
        self, record: VideoFrameSampleRecord, page_annotations: PageAnnotations | None = None
    ) -> None:
        """Initialize the Sample.

        Args:
            record: The sample data. Data that the record does not include is loaded on demand.
            page_annotations: The annotations of the page of samples that this sample is in.
                None loads the annotations of this sample only.
        """
        super().__init__(record=record, page_annotations=page_annotations)

    @property
    def frame_number(self) -> int:
        """Frame number within the parent video."""
        return self._record.frame_number

    @frame_number.setter
    def frame_number(self, value: int) -> None:
        self._set_field(name="frame_number", value=value)

    @property
    def frame_timestamp_s(self) -> float:
        """Presentation timestamp of the frame in seconds."""
        return self._record.frame_timestamp_s

    @frame_timestamp_s.setter
    def frame_timestamp_s(self, value: float) -> None:
        self._set_field(name="frame_timestamp_s", value=value)

    @property
    def frame_timestamp_pts(self) -> int:
        """Presentation timestamp of the frame in the video's time_base units."""
        return self._record.frame_timestamp_pts

    @frame_timestamp_pts.setter
    def frame_timestamp_pts(self, value: int) -> None:
        self._set_field(name="frame_timestamp_pts", value=value)

    @property
    def rotation_deg(self) -> int:
        """Rotation of the encoded frame in degrees (0, 90, 180, 270)."""
        return self._record.rotation_deg

    @rotation_deg.setter
    def rotation_deg(self, value: int) -> None:
        self._set_field(name="rotation_deg", value=value)

    @property
    def parent_video(self) -> VideoSample:
        """The parent video this frame belongs to.

        Each read returns a new sample object with its own copy of the fields. The tags, metadata
        and captions of the parent video load on demand.
        """
        return VideoSample(record=self._record.video.model_copy())
