from __future__ import annotations

import pytest
from pytest_mock import MockerFixture
from sqlmodel import Session

from lightly_studio.core.annotation.polygon import PolygonAnnotation
from lightly_studio.models.annotation.annotation_base import AnnotationType
from lightly_studio.models.annotation.polygon import PolygonAnnotationView
from lightly_studio.resolvers import annotation_resolver
from tests.core.annotation import helpers


class TestPolygonAnnotation:
    def test_init__wrong_type(self) -> None:
        view = helpers.annotation_view(annotation_type=AnnotationType.CLASSIFICATION)

        with pytest.raises(ValueError, match="Expected annotation type: polygon"):
            PolygonAnnotation(view=view)

    def test_polygons__set(self, mocker: MockerFixture) -> None:
        transport = helpers.patch_transport(mocker=mocker)
        annotation = PolygonAnnotation(
            view=helpers.annotation_view(
                annotation_type=AnnotationType.POLYGON,
                polygon_details=PolygonAnnotationView(
                    x=0, y=0, width=4, height=4, polygons=[[(0, 0), (4, 0), (4, 4)]]
                ),
            )
        )

        annotation.polygons = [[(1, 2), (9.5, 2), (9.5, 7)]]

        transport.annotations.update_polygons.assert_called_once_with(
            annotation_id=helpers.ANNOTATION_ID, polygons=[[(1, 2), (9.5, 2), (9.5, 7)]]
        )
        assert annotation.polygons == [[(1, 2), (9.5, 2), (9.5, 7)]]
        assert (annotation.x, annotation.y, annotation.width, annotation.height) == (1, 2, 9, 5)

    @pytest.mark.usefixtures("both_transports")
    def test_polygons__set__stored(self, db_session: Session) -> None:
        annotation = helpers.load_stored_annotation(
            session=db_session,
            annotation_type=AnnotationType.POLYGON,
            annotation_data={},
            polygons=[[(0, 0), (4, 0), (4, 4)]],
        )
        assert isinstance(annotation, PolygonAnnotation)

        annotation.polygons = [[(1, 2), (9.5, 2), (9.5, 7)]]

        assert annotation.polygons == [[(1, 2), (9.5, 2), (9.5, 7)]]
        assert (annotation.x, annotation.y, annotation.width, annotation.height) == (1, 2, 9, 5)
        stored = annotation_resolver.get_by_id(
            session=db_session, annotation_id=annotation.annotation_id
        )
        assert stored is not None
        details = stored.polygon_details
        assert details is not None
        assert details.polygons == [[[1, 2], [9.5, 2], [9.5, 7]]]
        assert (details.x, details.y, details.width, details.height) == (1, 2, 9, 5)
