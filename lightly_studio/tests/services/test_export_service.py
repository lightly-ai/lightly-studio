from __future__ import annotations

import pytest

from lightly_studio.models.export_format import ExportFormat
from lightly_studio.services import export_service


@pytest.mark.parametrize(
    ("export_format", "name"),
    [
        (ExportFormat.OBJECT_DETECTION_COCO, "coco_export.json"),
        (ExportFormat.CLASSIFICATION_CSV, "classification_export.csv"),
        (ExportFormat.PASCAL_VOC, "pascalvoc"),
        (ExportFormat.YOUTUBE_VIS_SEGMENTATION, "youtube_vis_segmentation_mask_export.json"),
    ],
)
def test_export_name(export_format: ExportFormat, name: str) -> None:
    assert export_service.export_name(export_format=export_format) == name
