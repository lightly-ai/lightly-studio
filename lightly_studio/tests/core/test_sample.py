from __future__ import annotations

from lightly_studio.core import sample
from lightly_studio.core.annotation.annotation import Annotation
from lightly_studio.core.annotation.classification import ClassificationAnnotation
from lightly_studio.models.annotation.annotation_base import AnnotationType
from tests.core.annotation import helpers


def test_annotation_from_view() -> None:
    view = helpers.annotation_view(annotation_type=AnnotationType.CLASSIFICATION)

    annotation = sample._annotation_from_view(view=view)

    assert isinstance(annotation, ClassificationAnnotation)


def test_annotation_from_view__unmapped_type() -> None:
    view = helpers.annotation_view(annotation_type=AnnotationType.CUBOID_3D)

    annotation = sample._annotation_from_view(view=view)

    assert type(annotation) is Annotation
    assert annotation.annotation_id == helpers.ANNOTATION_ID
