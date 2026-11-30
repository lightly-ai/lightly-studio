from __future__ import annotations

from uuid import UUID

from pytest_mock import MockerFixture

from lightly_studio.core.page_annotations import PageAnnotations
from lightly_studio.models.annotation.annotation_base import AnnotationType, AnnotationView
from tests.core.annotation import helpers

SAMPLE_ID_A = UUID("00000000-0000-0000-0000-00000000000a")
SAMPLE_ID_B = UUID("00000000-0000-0000-0000-00000000000b")
SAMPLE_ID_C = UUID("00000000-0000-0000-0000-00000000000c")


class TestPageAnnotations:
    def test_init(self, mocker: MockerFixture) -> None:
        transport = helpers.patch_transport(mocker=mocker)

        PageAnnotations(sample_ids=[SAMPLE_ID_A])

        transport.annotations.get_by_sample_ids.assert_not_called()

    def test_take(self, mocker: MockerFixture) -> None:
        transport = helpers.patch_transport(mocker=mocker)
        cat_a = _view(parent_sample_id=SAMPLE_ID_A, class_name="cat")
        dog_b = _view(parent_sample_id=SAMPLE_ID_B, class_name="dog")
        dog_a = _view(parent_sample_id=SAMPLE_ID_A, class_name="dog")
        transport.annotations.get_by_sample_ids.return_value = [cat_a, dog_b, dog_a]
        page_annotations = PageAnnotations(sample_ids=[SAMPLE_ID_A, SAMPLE_ID_B, SAMPLE_ID_C])

        assert page_annotations.take(sample_id=SAMPLE_ID_A) == [cat_a, dog_a]
        assert page_annotations.take(sample_id=SAMPLE_ID_B) == [dog_b]
        assert page_annotations.take(sample_id=SAMPLE_ID_C) == []
        transport.annotations.get_by_sample_ids.assert_called_once_with(
            sample_ids=[SAMPLE_ID_A, SAMPLE_ID_B, SAMPLE_ID_C]
        )

    def test_take__second_call(self, mocker: MockerFixture) -> None:
        transport = helpers.patch_transport(mocker=mocker)
        transport.annotations.get_by_sample_ids.return_value = [
            _view(parent_sample_id=SAMPLE_ID_A, class_name="cat")
        ]
        page_annotations = PageAnnotations(sample_ids=[SAMPLE_ID_A])
        page_annotations.take(sample_id=SAMPLE_ID_A)

        assert page_annotations.take(sample_id=SAMPLE_ID_A) is None
        transport.annotations.get_by_sample_ids.assert_called_once()

    def test_take__sample_not_in_page(self, mocker: MockerFixture) -> None:
        transport = helpers.patch_transport(mocker=mocker)
        transport.annotations.get_by_sample_ids.return_value = []
        page_annotations = PageAnnotations(sample_ids=[SAMPLE_ID_A])

        assert page_annotations.take(sample_id=SAMPLE_ID_B) is None


def _view(parent_sample_id: UUID, class_name: str) -> AnnotationView:
    view = helpers.annotation_view(
        annotation_type=AnnotationType.CLASSIFICATION, class_name=class_name
    )
    return view.model_copy(update={"parent_sample_id": parent_sample_id})
