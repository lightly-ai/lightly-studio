from __future__ import annotations

import pytest

from lightly_studio.core.annotation.object_detection import ObjectDetectionAnnotation
from lightly_studio.models.annotation.annotation_base import AnnotationType
from tests.core.annotation import helpers


class TestObjectDetectionAnnotation:
    def test_init__wrong_type(self) -> None:
        view = helpers.annotation_view(annotation_type=AnnotationType.CLASSIFICATION)

        with pytest.raises(ValueError, match="Expected annotation type: object detection"):
            ObjectDetectionAnnotation(view=view)

    def test_init__without_details(self) -> None:
        view = helpers.annotation_view(annotation_type=AnnotationType.OBJECT_DETECTION)

        with pytest.raises(ValueError, match="Expected annotation type: object detection"):
            ObjectDetectionAnnotation(view=view)
