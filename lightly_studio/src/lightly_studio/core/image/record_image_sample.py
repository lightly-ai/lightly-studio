"""Image sample with the plain data of a sample query, without a database session."""

from __future__ import annotations

from lightly_studio.core.image.image_sample import ImageSample
from lightly_studio.core.sample import Sample
from lightly_studio.models.image import ImageTable
from lightly_studio.models.sample_query import ImageSampleRecord


class RecordImageSample(ImageSample):
    """Image sample from a query through the transport.

    It reads the image fields and the included data of the query result. Other data is loaded
    through the transport on demand.
    """

    def __init__(self, record: ImageSampleRecord) -> None:
        """Create the sample from a query result.

        Args:
            record: The sample data.
        """
        # A detached row, so that the image fields of `ImageSample` read the record.
        self.inner = ImageTable(**record.model_dump(include=set(ImageTable.model_fields)))
        # `ImageSample.__init__` reads the record from a row in a session.
        Sample.__init__(self, record=record)
