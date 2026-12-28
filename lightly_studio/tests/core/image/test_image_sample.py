import uuid
from datetime import datetime, timezone

import pytest
from pytest_mock import MockerFixture
from sqlmodel import Session

from lightly_studio.core import sample_writes
from lightly_studio.core.annotation import (
    CreateAnnotation,
    CreateClassification,
    CreateObjectDetection,
    CreatePolygon,
    CreateSegmentationMask,
)
from lightly_studio.core.annotation.classification import ClassificationAnnotation
from lightly_studio.core.annotation.object_detection import ObjectDetectionAnnotation
from lightly_studio.core.annotation.polygon import PolygonAnnotation
from lightly_studio.core.annotation.segmentation_mask import SegmentationMaskAnnotation
from lightly_studio.database import db_manager
from lightly_studio.models.annotation.annotation_base import AnnotationCreate, AnnotationType
from lightly_studio.models.annotation_label import AnnotationLabelView
from lightly_studio.models.collection import CollectionCreate, SampleType
from lightly_studio.models.evaluation_run import EvaluationRunCreate, EvaluationTaskType
from lightly_studio.resolvers import collection_resolver, evaluation_run_resolver
from lightly_studio.transport import active_transport
from tests.helpers_resolvers import (
    create_annotation,
    create_annotation_label,
    create_collection,
    create_image,
    create_tag,
    to_image_sample,
)


class TestImageSample:
    def test_basic_fields_get(self, db_session: Session) -> None:
        collection = create_collection(session=db_session)
        image_table = create_image(
            session=db_session,
            collection_id=collection.collection_id,
            file_path_abs="/path/to/sample1.png",
            width=640,
            height=480,
        )
        sample = to_image_sample(session=db_session, image=image_table)

        # Test "get".
        assert sample.file_name == "sample1.png"
        assert sample.width == 640
        assert sample.height == 480
        assert sample.collection_id == collection.collection_id
        assert sample.file_path_abs == "/path/to/sample1.png"
        assert sample.sample_id == image_table.sample_id
        assert sample.created_at == image_table.created_at
        assert sample.updated_at == image_table.updated_at

    @pytest.mark.parametrize(
        ("field", "value"),
        [
            ("file_name", "sample1.png"),
            ("file_path_abs", "/new/path/sample1.png"),
            ("width", 1000),
            ("height", 500),
            ("created_at", datetime(2026, 1, 2, tzinfo=timezone.utc)),
            ("updated_at", datetime(2026, 1, 3, tzinfo=timezone.utc)),
        ],
    )
    @pytest.mark.usefixtures("both_transports")
    def test_basic_fields_set(
        self, mocker: MockerFixture, persistent_session: Session, field: str, value: object
    ) -> None:
        collection = create_collection(session=persistent_session)
        image_table = create_image(
            session=persistent_session,
            collection_id=collection.collection_id,
        )
        sample = to_image_sample(session=persistent_session, image=image_table)
        spy_update_fields = mocker.spy(active_transport.get_transport().samples, "update_fields")

        setattr(sample, field, value)

        spy_update_fields.assert_called_once_with(
            sample_type=SampleType.IMAGE, sample_fields=[(sample.sample_id, {field: value})]
        )
        assert getattr(sample, field) == value

    @pytest.mark.usefixtures("both_transports")
    def test_basic_fields_set__in_batch(
        self, mocker: MockerFixture, persistent_session: Session
    ) -> None:
        collection = create_collection(session=persistent_session)
        image_table = create_image(
            session=persistent_session,
            collection_id=collection.collection_id,
        )
        sample = to_image_sample(session=persistent_session, image=image_table)
        spy_update_fields = mocker.spy(active_transport.get_transport().samples, "update_fields")

        with sample_writes.batch(transport=active_transport.get_transport()):
            sample.width = 1000
            sample.height = 500
            assert spy_update_fields.call_count == 0
            assert sample.width == 1000

        spy_update_fields.assert_called_once_with(
            sample_type=SampleType.IMAGE,
            sample_fields=[(sample.sample_id, {"width": 1000, "height": 500})],
        )

    @pytest.mark.usefixtures("both_transports")
    def test_add_tag(self, db_session: Session) -> None:
        collection = create_collection(session=db_session)
        image_table = create_image(
            session=db_session,
            collection_id=collection.collection_id,
        )
        sample = to_image_sample(session=db_session, image=image_table)

        # Test adding a tag.
        assert sample.tags == set()
        sample.add_tag("tag1")
        assert sample.tags == {"tag1"}
        sample.add_tag("tag2")
        assert sample.tags == {"tag1", "tag2"}
        sample.add_tag("tag1")
        assert sample.tags == {"tag1", "tag2"}

    @pytest.mark.usefixtures("both_transports")
    def test_remove_tag(self, db_session: Session) -> None:
        collection = create_collection(session=db_session)
        image_table = create_image(
            session=db_session,
            collection_id=collection.collection_id,
        )
        sample = to_image_sample(session=db_session, image=image_table)

        # Add some tags first
        sample.add_tag("tag1")
        sample.add_tag("tag2")
        assert sample.tags == {"tag1", "tag2"}

        # Test removing an existing, associated tag
        sample.remove_tag("tag1")
        assert sample.tags == {"tag2"}

        # Test removing a non-existent tag (should not error)
        sample.remove_tag("nonexistent")
        assert sample.tags == {"tag2"}

        # Test removing a tag that exists in database but isn't associated with sample
        create_tag(
            session=db_session, collection_id=collection.collection_id, tag_name="unassociated"
        )
        sample.remove_tag("unassociated")
        assert sample.tags == {"tag2"}

        # Remove the last tag
        sample.remove_tag("tag2")
        assert sample.tags == set()

    @pytest.mark.usefixtures("both_transports")
    def test_tags_property_get(self, db_session: Session) -> None:
        collection = create_collection(session=db_session)
        image_table = create_image(
            session=db_session,
            collection_id=collection.collection_id,
        )
        sample = to_image_sample(session=db_session, image=image_table)

        # Test empty tags
        assert sample.tags == set()

        # Test with tags
        sample.add_tag("tag1")
        sample.add_tag("tag2")
        assert sample.tags == {"tag1", "tag2"}

    @pytest.mark.usefixtures("both_transports")
    def test_tags_property_set(self, db_session: Session) -> None:
        collection = create_collection(session=db_session)
        image_table = create_image(
            session=db_session,
            collection_id=collection.collection_id,
        )
        sample = to_image_sample(session=db_session, image=image_table)

        # Test setting tags from empty to multiple
        sample.tags = {"tag1", "tag2", "tag3"}
        assert sample.tags == {"tag1", "tag2", "tag3"}

        # Test replacing existing tags with new ones
        sample.tags = {"tag2", "tag4", "tag5"}
        assert sample.tags == {"tag2", "tag4", "tag5"}

        # Test clearing all tags
        sample.tags = set()
        assert sample.tags == set()

    @pytest.mark.usefixtures("both_transports")
    def test_metadata(self, db_session: Session) -> None:
        collection = create_collection(session=db_session)
        image_table = create_image(
            session=db_session,
            collection_id=collection.collection_id,
        )
        sample = to_image_sample(session=db_session, image=image_table)

        # Test getting from empty metadata
        assert sample.metadata["nonexistent"] is None

        # Test setting metadata on a sample with no existing metadata
        sample.metadata["string_key"] = "string_value"
        sample.metadata["int_key"] = 123
        sample.metadata["float_key"] = 45.67
        sample.metadata["bool_key"] = True
        sample.metadata["list_key"] = [1, 2, 3]
        sample.metadata["dict_key"] = {"nested": "value"}

        # Verify all values were set correctly
        assert sample.metadata["string_key"] == "string_value"
        assert sample.metadata["int_key"] == 123
        assert sample.metadata["float_key"] == 45.67
        assert sample.metadata["bool_key"] is True
        assert sample.metadata["list_key"] == [1, 2, 3]
        assert sample.metadata["dict_key"] == {"nested": "value"}

        # Test overwriting existing metadata values
        sample.metadata["string_key"] = "updated_value"
        assert sample.metadata["string_key"] == "updated_value"

        # A new sample has no local copy and reads the values from the backend
        metadata = to_image_sample(session=db_session, image=image_table).metadata
        assert metadata["string_key"] == "updated_value"
        assert metadata["int_key"] == 123
        assert metadata["float_key"] == 45.67
        assert metadata["bool_key"] is True
        assert metadata["list_key"] == [1, 2, 3]
        assert metadata["dict_key"] == {"nested": "value"}

    @pytest.mark.usefixtures("both_transports")
    def test_metadata__update(self, db_session: Session) -> None:
        collection = create_collection(session=db_session)
        image_table = create_image(
            session=db_session,
            collection_id=collection.collection_id,
        )
        sample = to_image_sample(session=db_session, image=image_table)

        # Initial metadata
        sample.metadata["key1"] = "val1"

        # Update metadata using dict
        sample.metadata.update({"key2": "val2", "key3": 3})
        assert sample.metadata["key1"] == "val1"
        assert sample.metadata["key2"] == "val2"
        assert sample.metadata["key3"] == 3

        # Update metadata using kwargs
        sample.metadata.update(key1="new_val1", key4=4.0)
        assert sample.metadata["key1"] == "new_val1"
        assert sample.metadata["key4"] == 4.0

    @pytest.mark.usefixtures("patch_collection")
    def test_metadata__schema_must_match(self) -> None:
        session = db_manager.persistent_session()
        collection = create_collection(session=session)
        image_table1 = create_image(
            session=session,
            collection_id=collection.collection_id,
            file_path_abs="/path/to/sample1.png",
        )
        image_table2 = create_image(
            session=session,
            collection_id=collection.collection_id,
            file_path_abs="/path/to/sample2.png",
        )
        sample1 = to_image_sample(session=session, image=image_table1)
        sample2 = to_image_sample(session=session, image=image_table2)

        # Set the initial value to a string
        sample1.metadata["key"] = "string_value"

        # Test setting the value to a different type fails
        with pytest.raises(ValueError, match="Expected string, got integer"):
            sample1.metadata["key"] = 123

        # For a different sample, the same schema check does not apply
        # TODO(Michal, 9/2025): But shouldn't it?
        sample2.metadata["key"] = 123

    @pytest.mark.usefixtures("patch_collection")
    def test_add_caption(self) -> None:
        session = db_manager.persistent_session()
        collection = create_collection(session=session)
        image_table = create_image(
            session=session,
            collection_id=collection.collection_id,
        )
        sample = to_image_sample(session=session, image=image_table)

        sample.add_caption(text="caption3")
        assert sample.captions == ["caption3"]
        sample.add_caption(text="caption2")
        sample.add_caption(text="caption1")
        assert sample.captions == ["caption3", "caption2", "caption1"]

    @pytest.mark.usefixtures("patch_collection")
    def test_add_captions(self) -> None:
        session = db_manager.persistent_session()
        collection = create_collection(session=session)
        image_table = create_image(
            session=session,
            collection_id=collection.collection_id,
        )
        sample = to_image_sample(session=session, image=image_table)

        sample.add_captions(captions=["bright", "day", "city"])
        assert sample.captions == ["bright", "day", "city"]

    @pytest.mark.usefixtures("patch_collection")
    def test_captions_setter(self) -> None:
        session = db_manager.persistent_session()
        collection = create_collection(session=session)
        image_table = create_image(
            session=session,
            collection_id=collection.collection_id,
        )
        sample = to_image_sample(session=session, image=image_table)

        sample.captions = ["caption1", "caption2"]
        assert sorted(sample.captions) == ["caption1", "caption2"]

        sample.captions = ["caption3"]
        assert sample.captions == ["caption3"]

    def test_annotations_object_detection(
        self,
        persistent_session: Session,
    ) -> None:
        collection = create_collection(session=persistent_session)
        image_table = create_image(
            session=persistent_session,
            collection_id=collection.collection_id,
        )
        zebra_label = create_annotation_label(
            session=persistent_session,
            root_collection_id=collection.collection_id,
            label_name="zebra",
        )
        image = to_image_sample(session=persistent_session, image=image_table)
        create_annotation(
            session=persistent_session,
            collection_id=collection.collection_id,
            sample_id=image.sample_id,
            annotation_label_id=zebra_label.annotation_label_id,
            annotation_data={"x": 47, "y": 64, "width": 400, "height": 300, "confidence": 0.7},
        )

        annotations = image.annotations
        assert len(annotations) == 1
        assert isinstance(annotations[0], ObjectDetectionAnnotation)
        assert annotations[0].class_name == "zebra"
        assert annotations[0].confidence == pytest.approx(0.7)
        assert annotations[0].x == 47
        assert annotations[0].y == 64
        assert annotations[0].width == 400
        assert annotations[0].height == 300

    def test_annotations_segmentation_mask(
        self,
        persistent_session: Session,
    ) -> None:
        collection = create_collection(session=persistent_session)
        image_table = create_image(
            session=persistent_session,
            collection_id=collection.collection_id,
        )
        cat_label = create_annotation_label(
            session=persistent_session,
            root_collection_id=collection.collection_id,
            label_name="cat",
        )
        image = to_image_sample(session=persistent_session, image=image_table)
        create_annotation(
            session=persistent_session,
            collection_id=collection.collection_id,
            sample_id=image.sample_id,
            annotation_label_id=cat_label.annotation_label_id,
            annotation_type=AnnotationType.SEGMENTATION_MASK,
            annotation_data={
                "x": 10,
                "y": 20,
                "width": 100,
                "height": 200,
                "confidence": 0.9,
                "segmentation_mask": [1, 2, 3],
            },
        )

        annotations = image.annotations
        assert len(annotations) == 1
        assert isinstance(annotations[0], SegmentationMaskAnnotation)
        assert annotations[0].class_name == "cat"
        assert annotations[0].confidence == pytest.approx(0.9)
        assert annotations[0].x == 10
        assert annotations[0].y == 20
        assert annotations[0].width == 100
        assert annotations[0].height == 200
        assert annotations[0].segmentation_mask == [1, 2, 3]

    def test_annotations_classification(
        self,
        persistent_session: Session,
    ) -> None:
        collection = create_collection(session=persistent_session)
        image_table = create_image(
            session=persistent_session,
            collection_id=collection.collection_id,
        )
        cat_label = create_annotation_label(
            session=persistent_session,
            root_collection_id=collection.collection_id,
            label_name="cat",
        )
        image = to_image_sample(session=persistent_session, image=image_table)
        create_annotation(
            session=persistent_session,
            collection_id=collection.collection_id,
            sample_id=image.sample_id,
            annotation_label_id=cat_label.annotation_label_id,
            annotation_type=AnnotationType.CLASSIFICATION,
            annotation_data={"confidence": 0.8},
        )

        annotations = image.annotations
        assert len(annotations) == 1
        assert isinstance(annotations[0], ClassificationAnnotation)
        assert annotations[0].class_name == "cat"
        assert annotations[0].confidence == pytest.approx(0.8)

    def test_annotations_multiple_types(
        self,
        persistent_session: Session,
    ) -> None:
        collection = create_collection(session=persistent_session)
        image_table = create_image(
            session=persistent_session,
            collection_id=collection.collection_id,
        )
        cat_label = create_annotation_label(
            session=persistent_session,
            root_collection_id=collection.collection_id,
            label_name="cat",
        )
        image = to_image_sample(session=persistent_session, image=image_table)
        create_annotation(
            session=persistent_session,
            collection_id=collection.collection_id,
            sample_id=image.sample_id,
            annotation_label_id=cat_label.annotation_label_id,
            annotation_data={"x": 47, "y": 64, "width": 100, "height": 200},
        )
        create_annotation(
            session=persistent_session,
            collection_id=collection.collection_id,
            sample_id=image.sample_id,
            annotation_label_id=cat_label.annotation_label_id,
            annotation_type=AnnotationType.SEGMENTATION_MASK,
            annotation_data={
                "x": 10,
                "y": 20,
                "width": 100,
                "height": 200,
                "segmentation_mask": [1, 2, 3],
            },
        )
        create_annotation(
            session=persistent_session,
            collection_id=collection.collection_id,
            sample_id=image.sample_id,
            annotation_label_id=cat_label.annotation_label_id,
            annotation_type=AnnotationType.CLASSIFICATION,
        )

        annotations = image.annotations
        assert len(annotations) == 3
        assert isinstance(annotations[0], ObjectDetectionAnnotation)
        assert isinstance(annotations[1], SegmentationMaskAnnotation)
        assert isinstance(annotations[2], ClassificationAnnotation)

    @pytest.mark.usefixtures("patch_collection")
    def test_add_annotation_classification(self) -> None:
        session = db_manager.persistent_session()
        collection = create_collection(session=session)
        image_table = create_image(
            session=session,
            collection_id=collection.collection_id,
        )
        image = to_image_sample(session=session, image=image_table)

        # Add classification annotation.
        annotation_create = CreateClassification(
            class_name="cat",
            confidence=0.75,
        )
        image.add_annotation(annotation_create)

        # Verify annotation was added.
        annotations = image.annotations
        assert len(annotations) == 1
        assert isinstance(annotations[0], ClassificationAnnotation)
        assert annotations[0].class_name == "cat"
        assert annotations[0].confidence == pytest.approx(0.75)

    @pytest.mark.usefixtures("patch_collection")
    def test_add_annotation_object_detection(self) -> None:
        session = db_manager.persistent_session()
        collection = create_collection(session=session)
        image_table = create_image(
            session=session,
            collection_id=collection.collection_id,
        )
        image = to_image_sample(session=session, image=image_table)

        # Add object detection annotation.
        annotation_create = CreateObjectDetection(
            class_name="dog",
            confidence=0.9,
            x=10,
            y=20,
            width=30,
            height=40,
        )
        image.add_annotation(annotation_create)

        # Verify annotation was added.
        annotations = image.annotations
        assert len(annotations) == 1
        assert isinstance(annotations[0], ObjectDetectionAnnotation)
        assert annotations[0].class_name == "dog"
        assert annotations[0].confidence == pytest.approx(0.9)
        assert annotations[0].x == 10
        assert annotations[0].y == 20
        assert annotations[0].width == 30
        assert annotations[0].height == 40

    @pytest.mark.usefixtures("patch_collection")
    def test_add_annotation_segmentation_mask(self) -> None:
        session = db_manager.persistent_session()
        collection = create_collection(session=session)
        image_table = create_image(
            session=session,
            collection_id=collection.collection_id,
        )
        image = to_image_sample(session=session, image=image_table)

        # Add segmentation mask annotation.
        annotation_create = CreateSegmentationMask(
            class_name="cat",
            confidence=0.95,
            x=5,
            y=15,
            width=25,
            height=35,
            segmentation_mask=[1, 2, 3, 4, 5],
        )
        image.add_annotation(annotation_create)

        # Verify annotation was added.
        annotations = image.annotations
        assert len(annotations) == 1
        assert isinstance(annotations[0], SegmentationMaskAnnotation)
        assert annotations[0].class_name == "cat"
        assert annotations[0].confidence == pytest.approx(0.95)
        assert annotations[0].x == 5
        assert annotations[0].y == 15
        assert annotations[0].width == 25
        assert annotations[0].height == 35
        assert annotations[0].segmentation_mask == [1, 2, 3, 4, 5]

    @pytest.mark.usefixtures("patch_collection")
    def test_object_detection_annotation__set_box(self) -> None:
        session = db_manager.persistent_session()
        collection = create_collection(session=session)
        image = to_image_sample(
            session=session,
            image=create_image(session=session, collection_id=collection.collection_id),
        )
        image.add_annotation(CreateObjectDetection(class_name="cat", x=1, y=2, width=3, height=4))
        (annotation,) = image.annotations
        assert isinstance(annotation, ObjectDetectionAnnotation)

        annotation.width = 30

        assert (annotation.x, annotation.y, annotation.width, annotation.height) == (1, 2, 30, 4)

    @pytest.mark.usefixtures("patch_collection")
    def test_segmentation_mask_annotation__set_segmentation_mask(self) -> None:
        session = db_manager.persistent_session()
        collection = create_collection(session=session)
        image = to_image_sample(
            session=session,
            image=create_image(session=session, collection_id=collection.collection_id),
        )
        image.add_annotation(
            CreateSegmentationMask(
                class_name="cat", x=1, y=2, width=3, height=4, segmentation_mask=[1, 2]
            )
        )
        (annotation,) = image.annotations
        assert isinstance(annotation, SegmentationMaskAnnotation)

        annotation.segmentation_mask = [5, 6]

        assert annotation.segmentation_mask == [5, 6]

    @pytest.mark.usefixtures("patch_collection")
    def test_add_annotation_polygon(self) -> None:
        session = db_manager.persistent_session()
        collection = create_collection(session=session)
        image = to_image_sample(
            session=session,
            image=create_image(session=session, collection_id=collection.collection_id),
        )

        image.add_annotation(
            CreatePolygon(
                class_name="cat",
                confidence=0.9,
                polygons=[[(1.5, 2), (5, 2), (5, 6)], [(10, 10), (12, 10), (12, 13)]],
            )
        )

        (annotation,) = image.annotations
        assert isinstance(annotation, PolygonAnnotation)
        assert annotation.class_name == "cat"
        assert annotation.confidence == pytest.approx(0.9)
        assert annotation.polygons == [
            [(1.5, 2), (5, 2), (5, 6)],
            [(10, 10), (12, 10), (12, 13)],
        ]
        assert isinstance(annotation.polygons[0][0], tuple)
        assert (annotation.x, annotation.y) == (1, 2)
        assert (annotation.width, annotation.height) == (11, 11)

    @pytest.mark.usefixtures("patch_collection")
    def test_polygon_annotation__box_is_read_only(self) -> None:
        session = db_manager.persistent_session()
        collection = create_collection(session=session)
        image = to_image_sample(
            session=session,
            image=create_image(session=session, collection_id=collection.collection_id),
        )
        image.add_annotation(CreatePolygon(class_name="cat", polygons=[[(0, 0), (4, 0), (4, 4)]]))
        (annotation,) = image.annotations
        assert isinstance(annotation, PolygonAnnotation)

        for name, value in [("x", 1), ("y", 1), ("width", 10), ("height", 10)]:
            with pytest.raises(AttributeError):
                setattr(annotation, name, value)

    @pytest.mark.usefixtures("patch_collection")
    def test_polygon_annotation__set_polygons(self) -> None:
        session = db_manager.persistent_session()
        collection = create_collection(session=session)
        image = to_image_sample(
            session=session,
            image=create_image(session=session, collection_id=collection.collection_id),
        )
        image.add_annotation(CreatePolygon(class_name="cat", polygons=[[(0, 0), (4, 0), (4, 4)]]))
        (annotation,) = image.annotations
        assert isinstance(annotation, PolygonAnnotation)

        annotation.polygons = [[(0, 0), (9, 0), (9, 7)]]

        assert annotation.polygons == [[(0, 0), (9, 0), (9, 7)]]
        assert (annotation.width, annotation.height) == (9, 7)

    @pytest.mark.usefixtures("patch_collection")
    def test_polygon_annotation__set_invalid_polygons(self) -> None:
        session = db_manager.persistent_session()
        collection = create_collection(session=session)
        image = to_image_sample(
            session=session,
            image=create_image(session=session, collection_id=collection.collection_id),
        )
        image.add_annotation(CreatePolygon(class_name="cat", polygons=[[(0, 0), (4, 0), (4, 4)]]))
        (annotation,) = image.annotations
        assert isinstance(annotation, PolygonAnnotation)

        with pytest.raises(ValueError, match="at least 3 vertices"):
            annotation.polygons = [[(0, 0), (9, 9)]]

        assert annotation.polygons == [[(0, 0), (4, 0), (4, 4)]]
        assert annotation.width == 4

    @pytest.mark.usefixtures("patch_collection")
    def test_add_annotations(self) -> None:
        session = db_manager.persistent_session()
        collection = create_collection(session=session)
        image_table = create_image(
            session=session,
            collection_id=collection.collection_id,
        )
        image = to_image_sample(session=session, image=image_table)

        # Add multiple annotations.
        annotations_create: list[CreateAnnotation] = [
            CreateClassification(class_name="cat", confidence=0.75),
            CreateObjectDetection(
                class_name="dog", confidence=0.9, x=10, y=20, width=30, height=40
            ),
        ]
        image.add_annotations(annotations_create)

        annotations = image.annotations
        assert len(annotations) == 2
        # Use sorted to ensure stable comparison if order is not guaranteed.
        labels = sorted([a.class_name for a in annotations])
        assert labels == ["cat", "dog"]

        cat_ann = next(a for a in annotations if a.class_name == "cat")
        assert isinstance(cat_ann, ClassificationAnnotation)
        assert cat_ann.confidence == pytest.approx(0.75)

        dog_ann = next(a for a in annotations if a.class_name == "dog")
        assert isinstance(dog_ann, ObjectDetectionAnnotation)
        assert dog_ann.confidence == pytest.approx(0.9)
        assert dog_ann.x == 10
        assert dog_ann.y == 20
        assert dog_ann.width == 30
        assert dog_ann.height == 40

    @pytest.mark.usefixtures("patch_collection")
    def test_add_annotation__annotation_source(self) -> None:
        session = db_manager.persistent_session()
        collection = create_collection(session=session)
        image_table = create_image(
            session=session,
            collection_id=collection.collection_id,
        )
        image = to_image_sample(session=session, image=image_table)

        # Add annotations with and without an explicit annotation source.
        image.add_annotation(CreateClassification(class_name="cat", confidence=0.75))
        image.add_annotation(
            CreateClassification(class_name="dog", confidence=0.9),
            annotation_source="model-v1",
        )

        annotations = image.annotations
        assert len(annotations) == 2
        cat_ann = next(a for a in annotations if a.class_name == "cat")
        dog_ann = next(a for a in annotations if a.class_name == "dog")

        # Without an explicit source, the default source is used.
        assert cat_ann.annotation_source == "annotation"
        assert cat_ann.confidence == pytest.approx(0.75)
        assert dog_ann.annotation_source == "model-v1"
        assert dog_ann.confidence == pytest.approx(0.9)

    @pytest.mark.usefixtures("patch_collection")
    def test_add_annotations__annotation_source_appends(self) -> None:
        session = db_manager.persistent_session()
        collection = create_collection(session=session)
        image_table = create_image(
            session=session,
            collection_id=collection.collection_id,
        )
        image = to_image_sample(session=session, image=image_table)

        # Reusing the same source name appends to the same source.
        image.add_annotations(
            [CreateClassification(class_name="cat")],
            annotation_source="model-v1",
        )
        image.add_annotations(
            [CreateObjectDetection(class_name="dog", x=10, y=20, width=30, height=40)],
            annotation_source="model-v1",
        )

        annotations = image.annotations
        assert len(annotations) == 2
        assert all(a.annotation_source == "model-v1" for a in annotations)

    @pytest.mark.usefixtures("patch_collection")
    def test_add_annotations__transport(self, mocker: MockerFixture) -> None:
        session = db_manager.persistent_session()
        collection = create_collection(session=session)
        image_table = create_image(session=session, collection_id=collection.collection_id)
        image = to_image_sample(session=session, image=image_table)
        label = AnnotationLabelView(
            dataset_id=collection.dataset_id,
            annotation_label_name="cat",
            annotation_label_id=uuid.uuid4(),
        )
        transport = mocker.Mock()
        transport.collections.get_by_id.return_value = collection
        transport.annotations.get_or_create_labels.return_value = [label]
        mocker.patch.object(active_transport._active, "transport", transport)

        image.add_annotations(
            annotations=[CreateClassification(class_name="cat")], annotation_source="gt"
        )

        transport.annotations.get_or_create_labels.assert_called_once_with(
            dataset_id=collection.dataset_id, label_names=["cat"]
        )
        transport.annotations.create.assert_called_once_with(
            parent_collection_id=collection.collection_id,
            annotations=[
                AnnotationCreate(
                    annotation_label_id=label.annotation_label_id,
                    annotation_type=AnnotationType.CLASSIFICATION,
                    parent_sample_id=image.sample_id,
                )
            ],
            collection_name="gt",
            covered_sample_ids=[],
        )

    @pytest.mark.usefixtures("both_transports")
    def test_delete_annotation(self, persistent_session: Session) -> None:
        collection = create_collection(session=persistent_session)
        image_table = create_image(
            session=persistent_session,
            collection_id=collection.collection_id,
        )
        image = to_image_sample(session=persistent_session, image=image_table)

        # Add an annotation.
        annotation_create = CreateClassification(
            class_name="cat",
            confidence=0.75,
        )
        image.add_annotation(annotation_create)

        # Verify it exists.
        annotations = image.annotations
        assert len(annotations) == 1
        annotation = annotations[0]

        # Delete it.
        image.delete_annotation(annotation)

        # Verify it's gone.
        assert len(image.annotations) == 0

    @pytest.mark.usefixtures("patch_collection")
    def test_add_annotations__marks_evaluation_run_stale(self) -> None:
        session = db_manager.persistent_session()
        collection = create_collection(session=session)
        image_table = create_image(
            session=session,
            collection_id=collection.collection_id,
        )
        image = to_image_sample(session=session, image=image_table)
        gt_collection = collection_resolver.create(
            session=session,
            collection=CollectionCreate(
                name="gt",
                sample_type=SampleType.ANNOTATION,
                parent_collection_id=collection.collection_id,
            ),
        )
        pred_collection = create_collection(
            session=session,
            sample_type=SampleType.ANNOTATION,
            parent_collection_id=collection.collection_id,
        )
        run = evaluation_run_resolver.create(
            session=session,
            evaluation_run_input=EvaluationRunCreate(
                name="run",
                gt_annotation_collection_id=gt_collection.collection_id,
                pred_annotation_collection_id=pred_collection.collection_id,
                dataset_id=collection.dataset_id,
                task_type=EvaluationTaskType.OBJECT_DETECTION,
            ),
        )
        assert run.stale_since is None

        image.add_annotations(
            [CreateClassification(class_name="cat")],
            annotation_source="gt",
        )

        refreshed = evaluation_run_resolver.get_by_id(session=session, evaluation_id=run.id)
        assert refreshed is not None
        assert refreshed.stale_since is not None

    @pytest.mark.usefixtures("patch_collection")
    def test_delete_annotation__marks_evaluation_run_stale(self) -> None:
        session = db_manager.persistent_session()
        collection = create_collection(session=session)
        image_table = create_image(
            session=session,
            collection_id=collection.collection_id,
        )
        image = to_image_sample(session=session, image=image_table)
        image.add_annotation(
            CreateClassification(class_name="cat"),
            annotation_source="gt",
        )
        gt_collection_id = collection_resolver.get_or_create_child_collection(
            session=session,
            collection_id=collection.collection_id,
            sample_type=SampleType.ANNOTATION,
            name="gt",
        )
        pred_collection = create_collection(
            session=session,
            sample_type=SampleType.ANNOTATION,
            parent_collection_id=collection.collection_id,
        )
        run = evaluation_run_resolver.create(
            session=session,
            evaluation_run_input=EvaluationRunCreate(
                name="run",
                gt_annotation_collection_id=gt_collection_id,
                pred_annotation_collection_id=pred_collection.collection_id,
                dataset_id=collection.dataset_id,
                task_type=EvaluationTaskType.OBJECT_DETECTION,
            ),
        )
        assert run.stale_since is None

        annotation = image.annotations[0]
        image.delete_annotation(annotation)

        refreshed = evaluation_run_resolver.get_by_id(session=session, evaluation_id=run.id)
        assert refreshed is not None
        assert refreshed.stale_since is not None
