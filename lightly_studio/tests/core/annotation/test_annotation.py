from __future__ import annotations

import pytest
from pytest_mock import MockerFixture

from lightly_studio.core.annotation.annotation import Annotation
from lightly_studio.models.annotation.annotation_base import AnnotationType
from lightly_studio.models.temporal_span import TemporalSpanView
from tests.core.annotation import helpers


class TestAnnotation:
    def test_init(self) -> None:
        annotation = Annotation(
            view=helpers.annotation_view(
                annotation_type=AnnotationType.CLASSIFICATION, class_name="cat", confidence=0.5
            )
        )

        assert annotation.annotation_id == helpers.ANNOTATION_ID
        assert annotation.class_name == "cat"
        assert annotation.confidence == 0.5
        assert annotation.start_time_s is None
        assert annotation.end_time_s is None

    def test_time_range(self) -> None:
        annotation = Annotation(
            view=helpers.annotation_view(
                annotation_type=AnnotationType.CLASSIFICATION,
                temporal_span_details=TemporalSpanView(start_time_s=1.5, end_time_s=4.0),
            )
        )

        assert annotation.start_time_s == 1.5
        assert annotation.end_time_s == 4.0

    def test_annotation_source(self, mocker: MockerFixture) -> None:
        transport = helpers.patch_transport(mocker=mocker)
        transport.collections.get_by_id.return_value.name = "predictions"
        annotation = Annotation(
            view=helpers.annotation_view(annotation_type=AnnotationType.CLASSIFICATION)
        )

        assert annotation.annotation_source == "predictions"
        transport.collections.get_by_id.assert_called_once_with(
            collection_id=helpers.ANNOTATION_COLLECTION_ID
        )

    def test_annotation_source__not_found(self, mocker: MockerFixture) -> None:
        transport = helpers.patch_transport(mocker=mocker)
        transport.collections.get_by_id.return_value = None
        annotation = Annotation(
            view=helpers.annotation_view(annotation_type=AnnotationType.CLASSIFICATION)
        )

        with pytest.raises(RuntimeError, match="does not exist"):
            _ = annotation.annotation_source
