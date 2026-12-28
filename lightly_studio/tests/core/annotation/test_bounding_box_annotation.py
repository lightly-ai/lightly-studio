from __future__ import annotations

import pytest
from pytest_mock import MockerFixture
from sqlmodel import Session

from lightly_studio.core.annotation.object_detection import ObjectDetectionAnnotation
from lightly_studio.models.annotation.annotation_base import AnnotationType
from lightly_studio.models.annotation.object_detection import ObjectDetectionAnnotationView
from lightly_studio.resolvers import annotation_resolver
from lightly_studio.resolvers.annotation_resolver.update_bounding_box import BoundingBoxCoordinates
from tests.core.annotation import helpers


class TestBoundingBoxAnnotation:
    def test_x(self) -> None:
        annotation = _object_detection(x=1.0, y=2.0, width=3.0, height=4.0)

        assert (annotation.x, annotation.y, annotation.width, annotation.height) == (1, 2, 3, 4)
        assert isinstance(annotation.x, int)

    @pytest.mark.parametrize(
        ("name", "expected"),
        [
            ("x", BoundingBoxCoordinates(x=10, y=2, width=3, height=4)),
            ("y", BoundingBoxCoordinates(x=1, y=10, width=3, height=4)),
            ("width", BoundingBoxCoordinates(x=1, y=2, width=10, height=4)),
            ("height", BoundingBoxCoordinates(x=1, y=2, width=3, height=10)),
        ],
    )
    def test_x__set(
        self, mocker: MockerFixture, name: str, expected: BoundingBoxCoordinates
    ) -> None:
        transport = helpers.patch_transport(mocker=mocker)
        annotation = _object_detection(x=1.0, y=2.0, width=3.0, height=4.0)

        setattr(annotation, name, 10)

        transport.annotations.update_bounding_box.assert_called_once_with(
            annotation_id=helpers.ANNOTATION_ID, bounding_box=expected
        )
        coordinates = (annotation.x, annotation.y, annotation.width, annotation.height)
        assert coordinates == (expected.x, expected.y, expected.width, expected.height)

    @pytest.mark.usefixtures("both_transports")
    def test_x__set__stored(self, db_session: Session) -> None:
        annotation = helpers.load_stored_annotation(
            session=db_session,
            annotation_type=AnnotationType.OBJECT_DETECTION,
            annotation_data={"x": 1, "y": 2, "width": 3, "height": 4},
        )
        assert isinstance(annotation, ObjectDetectionAnnotation)

        annotation.x = 10
        annotation.y = 20
        annotation.width = 30
        annotation.height = 40

        stored = annotation_resolver.get_by_id(
            session=db_session, annotation_id=annotation.annotation_id
        )
        assert stored is not None
        details = stored.object_detection_details
        assert details is not None
        assert (details.x, details.y, details.width, details.height) == (10, 20, 30, 40)


def _object_detection(x: float, y: float, width: float, height: float) -> ObjectDetectionAnnotation:
    return ObjectDetectionAnnotation(
        view=helpers.annotation_view(
            annotation_type=AnnotationType.OBJECT_DETECTION,
            object_detection_details=ObjectDetectionAnnotationView(
                x=x, y=y, width=width, height=height
            ),
        )
    )
