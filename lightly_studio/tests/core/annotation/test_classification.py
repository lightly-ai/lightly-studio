from __future__ import annotations

import pytest

from lightly_studio.core.annotation.classification import ClassificationAnnotation
from lightly_studio.models.annotation.annotation_base import AnnotationType
from tests.core.annotation import helpers


class TestClassificationAnnotation:
    def test_init__wrong_type(self) -> None:
        view = helpers.annotation_view(annotation_type=AnnotationType.POLYGON)

        with pytest.raises(ValueError, match="Expected annotation type: classification"):
            ClassificationAnnotation(view=view)
