from __future__ import annotations

import pytest

from lightly_studio.models.export_format import ExportFormat
from lightly_studio.services import image_export_service


@pytest.mark.parametrize(
    ("export_format", "name"),
    [
        (ExportFormat.OBJECT_DETECTION_COCO, "coco_export.json"),
        (ExportFormat.CLASSIFICATION_CSV, "classification_export.csv"),
        (ExportFormat.PASCAL_VOC, "pascalvoc"),
    ],
)
def test_export_name(export_format: ExportFormat, name: str) -> None:
    assert image_export_service.export_name(export_format=export_format) == name


def test_export_name__format_not_for_images() -> None:
    with pytest.raises(ValueError, match=r"'youtube_vis_segmentation' is not supported"):
        image_export_service.export_name(export_format=ExportFormat.YOUTUBE_VIS_SEGMENTATION)
