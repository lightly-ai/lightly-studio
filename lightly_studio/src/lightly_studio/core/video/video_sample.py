"""Definition of VideoSample class, representing a dataset video sample."""

from lightly_studio.core.page_annotations import PageAnnotations
from lightly_studio.core.sample import Sample
from lightly_studio.models.collection import SampleType
from lightly_studio.models.sample_query import VideoSampleRecord


class VideoSample(Sample):
    """Interface to a dataset video sample.

    Many properties of the sample are directly accessible as attributes of this class.
    ```python
    print(f"Sample file name: {sample.file_name}")
    print(f"Sample file path: {sample.file_path_abs}")
    print(f"Sample width: {sample.width}")
    print(f"Sample height: {sample.height}")
    print(f"Sample duration (seconds): {sample.duration_s}")
    print(f"Sample FPS: {sample.fps}")
    ```

    The fields are a local copy. A read of a field sees a new value at once, also in a
    `with dataset.batch():` block. In remote mode, setting a field is not supported yet.
    """

    sample_type = SampleType.VIDEO
    _record: VideoSampleRecord

    def __init__(
        self, record: VideoSampleRecord, page_annotations: PageAnnotations | None = None
    ) -> None:
        """Initialize the Sample.

        Args:
            record: The sample data. Data that the record does not include is loaded on demand.
            page_annotations: The annotations of the page of samples that this sample is in.
                None loads the annotations of this sample only.
        """
        super().__init__(record=record, page_annotations=page_annotations)

    @property
    def file_name(self) -> str:
        """Video file name."""
        return self._record.file_name

    @file_name.setter
    def file_name(self, value: str) -> None:
        self._set_field(name="file_name", value=value)

    @property
    def width(self) -> int:
        """Video width in pixels."""
        return self._record.width

    @width.setter
    def width(self, value: int) -> None:
        self._set_field(name="width", value=value)

    @property
    def height(self) -> int:
        """Video height in pixels."""
        return self._record.height

    @height.setter
    def height(self, value: int) -> None:
        self._set_field(name="height", value=value)

    @property
    def file_path_abs(self) -> str:
        """Absolute path to video."""
        return self._record.file_path_abs

    @file_path_abs.setter
    def file_path_abs(self, value: str) -> None:
        self._set_field(name="file_path_abs", value=value)

    @property
    def duration_s(self) -> float | None:
        """Video duration in seconds. None if it is not known."""
        return self._record.duration_s

    @duration_s.setter
    def duration_s(self, value: float | None) -> None:
        self._set_field(name="duration_s", value=value)

    @property
    def fps(self) -> float:
        """Video FPS."""
        return self._record.fps

    @fps.setter
    def fps(self, value: float) -> None:
        self._set_field(name="fps", value=value)
