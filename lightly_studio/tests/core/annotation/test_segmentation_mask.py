from __future__ import annotations

import pytest
from pytest_mock import MockerFixture
from sqlmodel import Session

from lightly_studio.core.annotation.segmentation_mask import SegmentationMaskAnnotation
from lightly_studio.models.annotation.annotation_base import AnnotationType
from lightly_studio.models.annotation.segmentation import SegmentationAnnotationView
from lightly_studio.resolvers import annotation_resolver
from tests.core.annotation import helpers


class TestSegmentationMaskAnnotation:
    def test_init__wrong_type(self) -> None:
        view = helpers.annotation_view(annotation_type=AnnotationType.CLASSIFICATION)

        with pytest.raises(ValueError, match="Expected annotation type: segmentation mask"):
            SegmentationMaskAnnotation(view=view)

    def test_segmentation_mask__set(self, mocker: MockerFixture) -> None:
        transport = helpers.patch_transport(mocker=mocker)
        annotation = SegmentationMaskAnnotation(
            view=helpers.annotation_view(
                annotation_type=AnnotationType.SEGMENTATION_MASK,
                segmentation_details=SegmentationAnnotationView(
                    x=1, y=2, width=3, height=4, segmentation_mask=[1, 2]
                ),
            )
        )

        annotation.segmentation_mask = [5, 6]

        transport.annotations.update_segmentation_mask.assert_called_once_with(
            annotation_id=helpers.ANNOTATION_ID, segmentation_mask=[5, 6]
        )
        assert annotation.segmentation_mask == [5, 6]
        assert (annotation.x, annotation.y, annotation.width, annotation.height) == (1, 2, 3, 4)

    @pytest.mark.usefixtures("both_transports")
    def test_segmentation_mask__set__stored(self, db_session: Session) -> None:
        annotation = helpers.load_stored_annotation(
            session=db_session,
            annotation_type=AnnotationType.SEGMENTATION_MASK,
            annotation_data={"segmentation_mask": [1, 2]},
        )
        assert isinstance(annotation, SegmentationMaskAnnotation)

        annotation.segmentation_mask = [5, 6]

        assert annotation.segmentation_mask == [5, 6]
        stored = annotation_resolver.get_by_id(
            session=db_session, annotation_id=annotation.annotation_id
        )
        assert stored is not None
        assert stored.segmentation_details is not None
        assert stored.segmentation_details.segmentation_mask == [5, 6]
