"""LightlyStudio VideoFrameDataset."""

from __future__ import annotations

from lightly_studio.core.dataset import Dataset
from lightly_studio.core.dataset_query.dataset_query import DatasetQuery
from lightly_studio.core.video.video_frame_sample import VideoFrameSample
from lightly_studio.database import db_manager
from lightly_studio.export.video_frame_dataset_export import VideoFrameDatasetExport
from lightly_studio.models.collection import SampleType


class VideoFrameDataset(Dataset[VideoFrameSample]):
    """Video frame dataset.

    It is not created or loaded directly. It is obtained from a `VideoDataset` via
    `video_dataset.frames()` and exposes the individual video frames as queryable
    `VideoFrameSample` objects.

    The dataset frames can be accessed directly by iterating over it or slicing it:
    ```python
    from lightly_studio import VideoDataset

    frames = VideoDataset.load("my_dataset").frames()
    first_ten_frames = frames[:10]
    for frame in frames:
        print(frame.frame_number, frame.parent_video.file_name)
    ```

    For filtering or ordering frames first, use the query interface:
    ```python
    from lightly_studio.core.dataset_query import VideoFrameSampleField

    frames = VideoDataset.load("my_dataset").frames()
    query = frames.match(VideoFrameSampleField.frame_number > 10)
    for frame in query:
        ...
    ```
    """

    @staticmethod
    def sample_type() -> SampleType:
        """Returns the sample type."""
        return SampleType.VIDEO_FRAME

    @staticmethod
    def sample_class() -> type[VideoFrameSample]:
        """Returns the sample class."""
        return VideoFrameSample

    def export(
        self, query: DatasetQuery[VideoFrameSample] | None = None
    ) -> VideoFrameDatasetExport:
        """Return a VideoFrameDatasetExport which can export the frames in various formats.

        Args:
            query:
                The dataset query to export. If None, the default query `self.query()` is used.
        """
        if query is None:
            query = self.query()
        return VideoFrameDatasetExport(
            session=db_manager.persistent_session(),
            dataset_id=self.dataset_id,
            samples=query,
        )
