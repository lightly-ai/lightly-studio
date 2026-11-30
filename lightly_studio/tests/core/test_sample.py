from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import UUID

import pytest
from pytest_mock import MockerFixture
from sqlmodel import Session

from lightly_studio.core import sample, sample_writes
from lightly_studio.core.annotation import CreateClassification
from lightly_studio.core.annotation.annotation import Annotation
from lightly_studio.core.annotation.classification import ClassificationAnnotation
from lightly_studio.core.page_annotations import PageAnnotations
from lightly_studio.core.sample import Sample
from lightly_studio.database import db_manager
from lightly_studio.metadata.gps_coordinate import GPSCoordinate
from lightly_studio.models.annotation.annotation_base import AnnotationType
from lightly_studio.models.annotation_label import AnnotationLabelView
from lightly_studio.models.caption import CaptionView
from lightly_studio.models.sample_query import MetadataRecord, SampleRecord
from lightly_studio.transport import active_transport
from tests.core.annotation import helpers
from tests.helpers_resolvers import create_collection, create_image, to_image_sample

SAMPLE_ID = UUID("00000000-0000-0000-0000-000000000003")
COLLECTION_ID = UUID("00000000-0000-0000-0000-000000000004")
CAPTION_ID = UUID("00000000-0000-0000-0000-000000000005")
LABEL_ID = UUID("00000000-0000-0000-0000-000000000006")
DATASET_ID = UUID("00000000-0000-0000-0000-000000000007")
OTHER_SAMPLE_ID = UUID("00000000-0000-0000-0000-000000000008")
CREATED_AT = datetime(2026, 1, 2, tzinfo=timezone.utc)


class TestSample:
    def test_init(self) -> None:
        plain_sample = Sample(record=_record())

        assert plain_sample.sample_id == SAMPLE_ID
        assert plain_sample.collection_id == COLLECTION_ID

    def test_tags__from_record(self, mocker: MockerFixture) -> None:
        transport = helpers.patch_transport(mocker=mocker)
        plain_sample = Sample(record=_record(tags=["cat"]))

        assert plain_sample.tags == {"cat"}
        transport.tags.get_names_by_sample_ids.assert_not_called()

    def test_tags__loaded_once(self, mocker: MockerFixture) -> None:
        transport = helpers.patch_transport(mocker=mocker)
        transport.tags.get_names_by_sample_ids.return_value = {SAMPLE_ID: ["cat"]}
        plain_sample = Sample(record=_record())

        assert plain_sample.tags == {"cat"}
        assert plain_sample.tags == {"cat"}
        transport.tags.get_names_by_sample_ids.assert_called_once_with(sample_ids=[SAMPLE_ID])

    def test_add_tag(self, mocker: MockerFixture) -> None:
        transport = helpers.patch_transport(mocker=mocker)
        plain_sample = Sample(record=_record(tags=["cat"]))

        plain_sample.add_tag("dog")

        assert plain_sample.tags == {"cat", "dog"}
        transport.tags.add_to_samples.assert_called_once_with(
            collection_id=COLLECTION_ID, tag_name="dog", sample_ids=[SAMPLE_ID]
        )

    def test_add_tag__tags_not_loaded(self, mocker: MockerFixture) -> None:
        transport = helpers.patch_transport(mocker=mocker)
        transport.tags.get_names_by_sample_ids.return_value = {SAMPLE_ID: ["cat", "dog"]}
        plain_sample = Sample(record=_record())

        plain_sample.add_tag("dog")

        assert plain_sample.tags == {"cat", "dog"}
        transport.tags.get_names_by_sample_ids.assert_called_once_with(sample_ids=[SAMPLE_ID])

    def test_tags__read_in_batch(self, persistent_session: Session) -> None:
        collection = create_collection(session=persistent_session)
        image = create_image(session=persistent_session, collection_id=collection.collection_id)
        image_sample = to_image_sample(session=persistent_session, image=image)

        with sample_writes.batch(transport=active_transport.get_transport()):
            image_sample.add_tag("cat")
            assert image_sample.tags == set()

        assert image_sample.tags == {"cat"}

    def test_remove_tag(self, mocker: MockerFixture) -> None:
        transport = helpers.patch_transport(mocker=mocker)
        plain_sample = Sample(record=_record(tags=["cat", "dog"]))

        plain_sample.remove_tag("cat")

        assert plain_sample.tags == {"dog"}
        transport.tags.remove_from_samples.assert_called_once_with(
            collection_id=COLLECTION_ID, tag_name="cat", sample_ids=[SAMPLE_ID]
        )

    def test_tags__set(self, mocker: MockerFixture) -> None:
        transport = helpers.patch_transport(mocker=mocker)
        transport.tags.get_names_by_sample_ids.return_value = {SAMPLE_ID: ["cat"]}
        plain_sample = Sample(record=_record())

        plain_sample.tags = ["dog"]

        transport.tags.add_to_samples.assert_called_once_with(
            collection_id=COLLECTION_ID, tag_name="dog", sample_ids=[SAMPLE_ID]
        )
        transport.tags.remove_from_samples.assert_called_once_with(
            collection_id=COLLECTION_ID, tag_name="cat", sample_ids=[SAMPLE_ID]
        )
        transport.tags.get_names_by_sample_ids.return_value = {SAMPLE_ID: ["dog"]}
        assert plain_sample.tags == {"dog"}

    def test_tags__set_with_old_local_copy(self, mocker: MockerFixture) -> None:
        transport = helpers.patch_transport(mocker=mocker)
        transport.tags.get_names_by_sample_ids.return_value = {SAMPLE_ID: ["cat", "dog"]}
        plain_sample = Sample(record=_record(tags=["cat"]))

        plain_sample.tags = []

        removed_tags = {
            call.kwargs["tag_name"] for call in transport.tags.remove_from_samples.call_args_list
        }
        assert removed_tags == {"cat", "dog"}

    def test_tags__set_after_add_tag_in_batch(self, persistent_session: Session) -> None:
        collection = create_collection(session=persistent_session)
        image = create_image(session=persistent_session, collection_id=collection.collection_id)
        image_sample = to_image_sample(session=persistent_session, image=image)
        assert image_sample.tags == set()

        with sample_writes.batch(transport=active_transport.get_transport()):
            image_sample.add_tag("cat")
            image_sample.tags = ["cat"]

        assert to_image_sample(session=persistent_session, image=image).tags == {"cat"}
        assert image_sample.tags == {"cat"}

    def test_tags__set_empty_after_remove_tag_in_batch(self, persistent_session: Session) -> None:
        collection = create_collection(session=persistent_session)
        image = create_image(session=persistent_session, collection_id=collection.collection_id)
        image_sample = to_image_sample(session=persistent_session, image=image)
        image_sample.add_tag("cat")
        assert image_sample.tags == {"cat"}

        with sample_writes.batch(transport=active_transport.get_transport()):
            image_sample.remove_tag("cat")
            image_sample.tags = []

        assert to_image_sample(session=persistent_session, image=image).tags == set()
        assert image_sample.tags == set()

    def test_add_tag__write_fails(self, mocker: MockerFixture) -> None:
        transport = helpers.patch_transport(mocker=mocker)
        transport.tags.add_to_samples.side_effect = NotImplementedError
        plain_sample = Sample(record=_record(tags=["cat"]))

        with pytest.raises(NotImplementedError):
            plain_sample.add_tag("dog")
        assert plain_sample.tags == {"cat"}

    def test_add_tag__batch_fails(self, persistent_session: Session) -> None:
        collection = create_collection(session=persistent_session)
        image = create_image(session=persistent_session, collection_id=collection.collection_id)
        image_sample = to_image_sample(session=persistent_session, image=image)
        assert image_sample.tags == set()

        def add_tag_and_fail() -> None:
            with sample_writes.batch(transport=active_transport.get_transport()):
                image_sample.add_tag("cat")
                raise ValueError("stop")

        with pytest.raises(ValueError, match="stop"):
            add_tag_and_fail()

        assert image_sample.tags == set()

    def test_captions__from_record(self, mocker: MockerFixture) -> None:
        transport = helpers.patch_transport(mocker=mocker)
        plain_sample = Sample(record=_record(captions=[_caption(text="a cat")]))

        assert plain_sample.captions == ["a cat"]
        transport.captions.get.assert_not_called()

    def test_captions__loaded_once(self, mocker: MockerFixture) -> None:
        transport = helpers.patch_transport(mocker=mocker)
        transport.captions.get.return_value = [_caption(text="a cat")]
        plain_sample = Sample(record=_record())

        assert plain_sample.captions == ["a cat"]
        assert plain_sample.captions == ["a cat"]
        transport.captions.get.assert_called_once_with(parent_sample_ids=[SAMPLE_ID])

    def test_captions__read_in_batch(self, persistent_session: Session) -> None:
        collection = create_collection(session=persistent_session)
        image = create_image(session=persistent_session, collection_id=collection.collection_id)
        image_sample = to_image_sample(session=persistent_session, image=image)

        with sample_writes.batch(transport=active_transport.get_transport()):
            image_sample.add_caption("a cat")
            assert image_sample.captions == []

        assert image_sample.captions == ["a cat"]

    def test_add_captions(self, mocker: MockerFixture) -> None:
        transport = helpers.patch_transport(mocker=mocker)
        transport.captions.get.return_value = [_caption(text="a cat"), _caption(text="a dog")]
        plain_sample = Sample(record=_record(captions=[_caption(text="a cat")]))

        plain_sample.add_captions(captions=["a dog"])

        # The next read loads the captions again, to get the IDs of the new captions.
        assert plain_sample.captions == ["a cat", "a dog"]
        transport.captions.get.assert_called_once_with(parent_sample_ids=[SAMPLE_ID])

    def test_captions__set(self, mocker: MockerFixture) -> None:
        transport = helpers.patch_transport(mocker=mocker)
        transport.captions.get.return_value = [_caption(text="a cat")]
        # The local copy is old: the setter must delete the stored caption.
        plain_sample = Sample(record=_record(captions=[]))

        plain_sample.captions = ["a dog"]

        transport.captions.delete.assert_called_once_with(caption_ids=[CAPTION_ID])
        transport.captions.add.assert_called_once()
        transport.captions.get.return_value = [_caption(text="a dog")]
        assert plain_sample.captions == ["a dog"]

    def test_annotations__from_record(self, mocker: MockerFixture) -> None:
        transport = helpers.patch_transport(mocker=mocker)
        view = helpers.annotation_view(annotation_type=AnnotationType.CLASSIFICATION)
        plain_sample = Sample(record=_record(annotations=[view]))

        annotations = plain_sample.annotations

        assert [annotation.annotation_id for annotation in annotations] == [helpers.ANNOTATION_ID]
        transport.annotations.get_by_sample_ids.assert_not_called()

    def test_annotations__from_record_used_once(self, mocker: MockerFixture) -> None:
        transport = helpers.patch_transport(mocker=mocker)
        transport.annotations.get_by_sample_ids.return_value = []
        view = helpers.annotation_view(annotation_type=AnnotationType.CLASSIFICATION)
        plain_sample = Sample(record=_record(annotations=[view]))

        _ = plain_sample.annotations

        assert plain_sample.annotations == []
        transport.annotations.get_by_sample_ids.assert_called_once_with(sample_ids=[SAMPLE_ID])

    def test_annotations__loaded_on_each_read(self, mocker: MockerFixture) -> None:
        transport = helpers.patch_transport(mocker=mocker)
        transport.annotations.get_by_sample_ids.return_value = []
        plain_sample = Sample(record=_record())

        assert plain_sample.annotations == []
        assert plain_sample.annotations == []
        assert transport.annotations.get_by_sample_ids.call_count == 2

    def test_annotations__from_record_before_page(self, mocker: MockerFixture) -> None:
        transport = helpers.patch_transport(mocker=mocker)
        transport.annotations.get_by_sample_ids.return_value = []
        view = helpers.annotation_view(annotation_type=AnnotationType.CLASSIFICATION)
        page_annotations = PageAnnotations(sample_ids=[SAMPLE_ID, OTHER_SAMPLE_ID])
        plain_sample = Sample(record=_record(annotations=[view]), page_annotations=page_annotations)

        first_annotations = plain_sample.annotations

        assert [annotation.annotation_id for annotation in first_annotations] == [
            helpers.ANNOTATION_ID
        ]
        assert plain_sample.annotations == []
        transport.annotations.get_by_sample_ids.assert_called_once_with(sample_ids=[SAMPLE_ID])

    def test_annotations__from_page(self, mocker: MockerFixture) -> None:
        transport = helpers.patch_transport(mocker=mocker)
        view = helpers.annotation_view(annotation_type=AnnotationType.CLASSIFICATION)
        transport.annotations.get_by_sample_ids.return_value = [view]
        page_annotations = PageAnnotations(sample_ids=[SAMPLE_ID, OTHER_SAMPLE_ID])
        plain_sample = Sample(record=_record(), page_annotations=page_annotations)

        first_annotations = plain_sample.annotations
        second_annotations = plain_sample.annotations

        assert [annotation.annotation_id for annotation in first_annotations] == [
            helpers.ANNOTATION_ID
        ]
        assert [annotation.annotation_id for annotation in second_annotations] == [
            helpers.ANNOTATION_ID
        ]
        # The first read loads the page, the second read loads only this sample.
        requested_sample_ids = [
            call.kwargs["sample_ids"]
            for call in transport.annotations.get_by_sample_ids.call_args_list
        ]
        assert requested_sample_ids == [[SAMPLE_ID, OTHER_SAMPLE_ID], [SAMPLE_ID]]

    def test_annotations__from_page_taken_before(self, mocker: MockerFixture) -> None:
        transport = helpers.patch_transport(mocker=mocker)
        view = helpers.annotation_view(annotation_type=AnnotationType.CLASSIFICATION)
        transport.annotations.get_by_sample_ids.return_value = [view]
        page_annotations = PageAnnotations(sample_ids=[SAMPLE_ID, OTHER_SAMPLE_ID])
        first_sample = Sample(record=_record(), page_annotations=page_annotations)
        second_sample = Sample(record=_record(), page_annotations=page_annotations)

        _ = first_sample.annotations
        annotations = second_sample.annotations

        assert [annotation.annotation_id for annotation in annotations] == [helpers.ANNOTATION_ID]
        requested_sample_ids = [
            call.kwargs["sample_ids"]
            for call in transport.annotations.get_by_sample_ids.call_args_list
        ]
        assert requested_sample_ids == [[SAMPLE_ID, OTHER_SAMPLE_ID], [SAMPLE_ID]]

    def test_annotations__from_page_in_batch(self, mocker: MockerFixture) -> None:
        transport = helpers.patch_transport(mocker=mocker)
        transport.annotations.get_by_sample_ids.return_value = []
        page_annotations = PageAnnotations(sample_ids=[SAMPLE_ID, OTHER_SAMPLE_ID])
        plain_sample = Sample(record=_record(), page_annotations=page_annotations)

        with sample_writes.batch(transport=transport):
            assert plain_sample.annotations == []

        transport.annotations.get_by_sample_ids.assert_called_once_with(
            sample_ids=[SAMPLE_ID, OTHER_SAMPLE_ID]
        )

    def test_annotations__from_page_after_add_annotations(self, mocker: MockerFixture) -> None:
        transport = helpers.patch_transport(mocker=mocker)
        transport.annotations.get_by_sample_ids.return_value = []
        page_annotations = PageAnnotations(sample_ids=[SAMPLE_ID, OTHER_SAMPLE_ID])
        plain_sample = Sample(record=_record(), page_annotations=page_annotations)

        plain_sample.add_annotations(annotations=[])

        assert plain_sample.annotations == []
        transport.annotations.get_by_sample_ids.assert_called_once_with(sample_ids=[SAMPLE_ID])

    def test_annotations__from_page_after_delete_annotation(self, mocker: MockerFixture) -> None:
        transport = helpers.patch_transport(mocker=mocker)
        transport.annotations.get_by_sample_ids.return_value = []
        view = helpers.annotation_view(annotation_type=AnnotationType.CLASSIFICATION)
        annotation = Sample(record=_record(annotations=[view])).annotations[0]
        page_annotations = PageAnnotations(sample_ids=[SAMPLE_ID, OTHER_SAMPLE_ID])
        plain_sample = Sample(record=_record(), page_annotations=page_annotations)

        plain_sample.delete_annotation(annotation=annotation)

        assert plain_sample.annotations == []
        transport.annotations.get_by_sample_ids.assert_called_once_with(sample_ids=[SAMPLE_ID])

    def test_add_annotations(self, mocker: MockerFixture) -> None:
        transport = helpers.patch_transport(mocker=mocker)
        transport.annotations.get_by_sample_ids.return_value = []
        transport.annotations.get_or_create_labels.return_value = [
            AnnotationLabelView(
                annotation_label_id=LABEL_ID, dataset_id=DATASET_ID, annotation_label_name="cat"
            )
        ]
        plain_sample = Sample(record=_record(annotations=[]))

        plain_sample.add_annotations(annotations=[CreateClassification(class_name="cat")])

        transport.annotations.create.assert_called_once()
        assert plain_sample.annotations == []
        transport.annotations.get_by_sample_ids.assert_called_once_with(sample_ids=[SAMPLE_ID])

    def test_delete_annotation(self, mocker: MockerFixture) -> None:
        transport = helpers.patch_transport(mocker=mocker)
        transport.annotations.get_by_sample_ids.return_value = []
        view = helpers.annotation_view(annotation_type=AnnotationType.CLASSIFICATION)
        plain_sample = Sample(record=_record(annotations=[view]))

        plain_sample.delete_annotation(annotation=plain_sample.annotations[0])

        transport.annotations.delete.assert_called_once_with(annotation_ids=[helpers.ANNOTATION_ID])
        assert plain_sample.annotations == []

    def test_sample_table(self, persistent_session: Session) -> None:
        collection = create_collection(session=persistent_session)
        image = create_image(session=persistent_session, collection_id=collection.collection_id)
        image_sample = to_image_sample(session=persistent_session, image=image)

        with pytest.warns(DeprecationWarning, match="sample_table is deprecated"):
            sample_table = image_sample.sample_table

        assert sample_table.sample_id == image.sample_id

    def test_sample_table__remote(self, mocker: MockerFixture) -> None:
        mocker.patch.object(db_manager._client_mode, "remote", True)
        plain_sample = Sample(record=_record())

        with (
            pytest.warns(DeprecationWarning, match="sample_table"),
            pytest.raises(NotImplementedError),
        ):
            _ = plain_sample.sample_table

    def test_get_object_session(self, persistent_session: Session) -> None:
        plain_sample = Sample(record=_record())

        with pytest.warns(DeprecationWarning, match="get_object_session"):
            session = plain_sample.get_object_session()

        assert session is persistent_session


class TestSampleMetadata:
    def test_getitem__from_record(self, mocker: MockerFixture) -> None:
        transport = helpers.patch_transport(mocker=mocker)
        metadata = MetadataRecord(data={"weather": "sunny"})
        plain_sample = Sample(record=_record(metadata=metadata))

        assert plain_sample.metadata["weather"] == "sunny"
        assert plain_sample.metadata["missing"] is None
        transport.metadata.get.assert_not_called()

    def test_getitem__complex_type_from_record(self) -> None:
        metadata = MetadataRecord(
            data={"location": {"lat": 47.4, "lon": 8.5}},
            metadata_schema={"location": "gps_coordinate"},
        )
        plain_sample = Sample(record=_record(metadata=metadata))

        location = plain_sample.metadata["location"]

        assert isinstance(location, GPSCoordinate)
        assert (location.lat, location.lon) == (47.4, 8.5)

    def test_getitem__loaded_once(self, mocker: MockerFixture) -> None:
        transport = helpers.patch_transport(mocker=mocker)
        transport.metadata.get.return_value = {SAMPLE_ID: {"weather": "sunny"}}
        plain_sample = Sample(record=_record())

        assert plain_sample.metadata["weather"] == "sunny"
        assert plain_sample.metadata["weather"] == "sunny"
        transport.metadata.get.assert_called_once_with(sample_ids=[SAMPLE_ID])

    def test_setitem(self, mocker: MockerFixture) -> None:
        transport = helpers.patch_transport(mocker=mocker)
        metadata = MetadataRecord(data={"weather": "sunny", "speed": 3})
        plain_sample = Sample(record=_record(metadata=metadata))

        plain_sample.metadata["weather"] = "cloudy"

        assert plain_sample.metadata["weather"] == "cloudy"
        assert plain_sample.metadata["speed"] == 3
        transport.metadata.update.assert_called_once_with(
            sample_metadata=[(SAMPLE_ID, {"weather": "cloudy"})]
        )

    def test_getitem__read_in_batch(self, persistent_session: Session) -> None:
        collection = create_collection(session=persistent_session)
        image = create_image(session=persistent_session, collection_id=collection.collection_id)
        image_sample = to_image_sample(session=persistent_session, image=image)

        with sample_writes.batch(transport=active_transport.get_transport()):
            image_sample.metadata["weather"] = "sunny"
            assert image_sample.metadata["weather"] is None

        assert image_sample.metadata["weather"] == "sunny"

    def test_update__batch_fails(self, persistent_session: Session) -> None:
        collection = create_collection(session=persistent_session)
        image = create_image(session=persistent_session, collection_id=collection.collection_id)
        image_sample = to_image_sample(session=persistent_session, image=image)
        assert image_sample.metadata["weather"] is None

        def set_metadata_and_fail() -> None:
            with sample_writes.batch(transport=active_transport.get_transport()):
                image_sample.metadata["weather"] = "sunny"
                raise ValueError("stop")

        with pytest.raises(ValueError, match="stop"):
            set_metadata_and_fail()

        assert image_sample.metadata["weather"] is None

    def test_update__complex_type(self, mocker: MockerFixture) -> None:
        helpers.patch_transport(mocker=mocker)
        plain_sample = Sample(record=_record(metadata=MetadataRecord()))
        location = GPSCoordinate(lat=47.4, lon=8.5)

        plain_sample.metadata.update({"location": location}, speed=3)

        assert plain_sample.metadata["location"] is location
        assert plain_sample.metadata["speed"] == 3

    def test_update__metadata_not_loaded(self, mocker: MockerFixture) -> None:
        transport = helpers.patch_transport(mocker=mocker)
        transport.metadata.get.return_value = {SAMPLE_ID: {"weather": "cloudy"}}
        plain_sample = Sample(record=_record())

        plain_sample.metadata.update(weather="cloudy")

        assert plain_sample.metadata["weather"] == "cloudy"
        transport.metadata.get.assert_called_once_with(sample_ids=[SAMPLE_ID])


def test_record_from_sample_table(persistent_session: Session) -> None:
    collection = create_collection(session=persistent_session)
    image = create_image(session=persistent_session, collection_id=collection.collection_id)

    record = sample.record_from_sample_table(sample_table=image.sample)

    assert record.sample_id == image.sample_id
    assert record.collection_id == collection.collection_id
    assert record.tags is None


def test_annotation_from_view() -> None:
    view = helpers.annotation_view(annotation_type=AnnotationType.CLASSIFICATION)

    annotation = sample._annotation_from_view(view=view)

    assert isinstance(annotation, ClassificationAnnotation)


def test_annotation_from_view__unmapped_type() -> None:
    view = helpers.annotation_view(annotation_type=AnnotationType.CUBOID_3D)

    annotation = sample._annotation_from_view(view=view)

    assert type(annotation) is Annotation
    assert annotation.annotation_id == helpers.ANNOTATION_ID


def _record(**included: Any) -> SampleRecord:
    return SampleRecord(
        sample_id=SAMPLE_ID,
        collection_id=COLLECTION_ID,
        created_at=CREATED_AT,
        updated_at=CREATED_AT,
        **included,
    )


def _caption(text: str) -> CaptionView:
    return CaptionView(parent_sample_id=SAMPLE_ID, sample_id=CAPTION_ID, text=text)
