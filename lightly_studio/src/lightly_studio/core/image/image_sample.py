"""Definition of ImageSample class, representing a dataset image sample."""

from datetime import datetime

from lightly_studio.core.page_annotations import PageAnnotations
from lightly_studio.core.sample import Sample
from lightly_studio.models.collection import SampleType
from lightly_studio.models.sample_query import ImageSampleRecord


class ImageSample(Sample):
    """Interface to a dataset image sample.

    Many properties of the sample are directly accessible as attributes of this class.
    ```python
    print(f"Sample file name: {sample.file_name}")
    print(f"Sample file path: {sample.file_path_abs}")
    print(f"Sample width: {sample.width}")
    print(f"Sample height: {sample.height}")
    ```

    The fields are a local copy. A read of a field sees a new value at once, also in a
    `with dataset.batch():` block. In remote mode, setting a field is not supported yet.
    """

    sample_type = SampleType.IMAGE
    _record: ImageSampleRecord

    def __init__(
        self, record: ImageSampleRecord, page_annotations: PageAnnotations | None = None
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
        """Image file name."""
        return self._record.file_name

    @file_name.setter
    def file_name(self, value: str) -> None:
        self._set_field(name="file_name", value=value)

    @property
    def file_path_abs(self) -> str:
        """Absolute path to image."""
        return self._record.file_path_abs

    @file_path_abs.setter
    def file_path_abs(self, value: str) -> None:
        self._set_field(name="file_path_abs", value=value)

    @property
    def width(self) -> int:
        """Image width in pixels."""
        return self._record.width

    @width.setter
    def width(self, value: int) -> None:
        self._set_field(name="width", value=value)

    @property
    def height(self) -> int:
        """Image height in pixels."""
        return self._record.height

    @height.setter
    def height(self, value: int) -> None:
        self._set_field(name="height", value=value)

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
