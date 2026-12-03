"""Tests for the change log snapshots."""

from uuid import uuid4

import pytest
from sqlmodel import Session

from lightly_studio.models.annotation.annotation_base import AnnotationType
from lightly_studio.models.change_log_snapshot import AnnotationSnapshot, CaptionSnapshot
from lightly_studio.resolvers import annotation_resolver
from tests.helpers_resolvers import (
    create_annotation,
    create_annotation_label,
    create_caption,
    create_collection,
    create_groups,
    create_image,
    cuboid_create,
)


class TestAnnotationSnapshot:
    def test_from_table__object_detection(self, db_session: Session) -> None:
        collection = create_collection(session=db_session)
        image = create_image(session=db_session, collection_id=collection.collection_id)
        label = create_annotation_label(
            session=db_session, root_collection_id=collection.collection_id
        )
        annotation = create_annotation(
            session=db_session,
            collection_id=collection.collection_id,
            sample_id=image.sample_id,
            annotation_label_id=label.annotation_label_id,
            annotation_data={"x": 50, "y": 60, "width": 20, "height": 30},
        )
        collection_id = uuid4()
        tag_id = uuid4()

        snapshot = AnnotationSnapshot.from_table(
            annotation=annotation, collection_id=collection_id, tag_ids=[tag_id]
        )

        assert snapshot.to_json() == {
            "schema_version": 1,
            "sample_id": str(annotation.sample_id),
            "collection_id": str(collection_id),
            "tag_ids": [str(tag_id)],
            "annotation_label_id": str(label.annotation_label_id),
            "annotation_type": "object_detection",
            "parent_sample_id": str(image.sample_id),
            "x": 50,
            "y": 60,
            "width": 20,
            "height": 30,
        }

    def test_from_table__polygon(self, db_session: Session) -> None:
        collection = create_collection(session=db_session)
        image = create_image(session=db_session, collection_id=collection.collection_id)
        label = create_annotation_label(
            session=db_session, root_collection_id=collection.collection_id
        )
        annotation = create_annotation(
            session=db_session,
            collection_id=collection.collection_id,
            sample_id=image.sample_id,
            annotation_label_id=label.annotation_label_id,
            annotation_type=AnnotationType.POLYGON,
            polygons=[[(10.0, 10.0), (40.0, 10.0), (40.0, 30.0)]],
        )

        snapshot = AnnotationSnapshot.from_table(
            annotation=annotation, collection_id=uuid4(), tag_ids=[]
        )

        snapshot_json = snapshot.to_json()
        assert snapshot_json["polygons"] == [[[10.0, 10.0], [40.0, 10.0], [40.0, 30.0]]]
        assert snapshot_json["x"] == 10
        assert snapshot_json["width"] == 30

    def test_from_table__segmentation_mask(self, db_session: Session) -> None:
        collection = create_collection(session=db_session)
        image = create_image(session=db_session, collection_id=collection.collection_id)
        label = create_annotation_label(
            session=db_session, root_collection_id=collection.collection_id
        )
        annotation = create_annotation(
            session=db_session,
            collection_id=collection.collection_id,
            sample_id=image.sample_id,
            annotation_label_id=label.annotation_label_id,
            annotation_type=AnnotationType.SEGMENTATION_MASK,
            annotation_data={"segmentation_mask": [0, 5, 3, 2]},
        )

        snapshot = AnnotationSnapshot.from_table(
            annotation=annotation, collection_id=uuid4(), tag_ids=[]
        )

        assert snapshot.to_json()["segmentation_mask"] == [0, 5, 3, 2]

    def test_from_table__cuboid_3d(self, db_session: Session) -> None:
        parent_collection_id, group_ids = create_groups(session=db_session)
        label = create_annotation_label(session=db_session, root_collection_id=parent_collection_id)
        annotation_ids = annotation_resolver.create_many(
            session=db_session,
            parent_collection_id=parent_collection_id,
            annotations=[
                cuboid_create(
                    parent_sample_id=group_ids[0], annotation_label_id=label.annotation_label_id
                )
            ],
        )
        annotation = annotation_resolver.get_by_id(
            session=db_session, annotation_id=annotation_ids[0]
        )
        assert annotation is not None

        snapshot = AnnotationSnapshot.from_table(
            annotation=annotation, collection_id=uuid4(), tag_ids=[]
        )

        cuboid_json = snapshot.to_json()["cuboid_3d"]
        assert cuboid_json["frame_id"] == "odom"
        assert cuboid_json["px"] == pytest.approx(1.0)
        assert cuboid_json["sx"] == pytest.approx(2.0)
        assert cuboid_json["interpolated"] is False


class TestCaptionSnapshot:
    def test_from_table(self, db_session: Session) -> None:
        collection = create_collection(session=db_session)
        image = create_image(session=db_session, collection_id=collection.collection_id)
        caption = create_caption(
            session=db_session,
            collection_id=collection.collection_id,
            parent_sample_id=image.sample_id,
            text="a red car",
        )
        collection_id = uuid4()

        snapshot = CaptionSnapshot.from_table(caption=caption, collection_id=collection_id)

        assert snapshot.to_json() == {
            "schema_version": 1,
            "sample_id": str(caption.sample_id),
            "collection_id": str(collection_id),
            "parent_sample_id": str(image.sample_id),
            "text": "a red car",
        }
