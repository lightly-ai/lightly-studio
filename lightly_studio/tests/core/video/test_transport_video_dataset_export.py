from __future__ import annotations

from pathlib import Path

import pytest
from pytest_mock import MockerFixture

from lightly_studio.analytics import tracking
from lightly_studio.core.video.transport_video_dataset_export import TransportVideoDatasetExport
from lightly_studio.core.video.video_dataset import VideoDataset
from lightly_studio.models.export_format import ExportFormat
from lightly_studio.models.export_task import ExportTask
from lightly_studio.models.sample_query import SampleQueryRequest
from lightly_studio.transport import active_transport


@pytest.mark.usefixtures("patch_collection")
class TestTransportVideoDatasetExport:
    def test_to_youtube_vis_segmentation_mask(self, mocker: MockerFixture) -> None:
        dataset = VideoDataset.create(name="test_dataset")
        transport = mocker.patch.object(active_transport, "get_transport").return_value
        track = mocker.patch.object(tracking, "track")

        TransportVideoDatasetExport(query=dataset.query()[:2]).to_youtube_vis_segmentation_mask()

        transport.export.export.assert_called_once_with(
            collection_id=dataset.collection_id,
            request=SampleQueryRequest(),
            limit=2,
            task=ExportTask(
                export_format=ExportFormat.YOUTUBE_VIS_SEGMENTATION,
                output_path=Path("youtube_vis_export.json"),
                annotation_collection_id=None,
            ),
        )
        track.assert_called_once_with(
            event="export_triggered",
            properties={
                "source": "sdk",
                "export_format": "youtube_vis_segmentation",
                "remote": True,
            },
        )
