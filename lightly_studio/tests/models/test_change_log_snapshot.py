from __future__ import annotations

from sqlmodel import Session

from lightly_studio.models.annotation.annotation_base import AnnotationType
from lightly_studio.models.change_log_snapshot import AnnotationSnapshot
from lightly_studio.resolvers import annotation_resolver
from tests.helpers_resolvers import (
    create_annotation,
    create_annotation_label,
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
            annotation_data={"x": 1, "y": 2, "width": 30, "height": 40},
        )

        snapshot = AnnotationSnapshot.from_table(
            annotation=annotation, collection_id=annotation.sample.collection_id
        )

        assert snapshot.to_json() == {
            "schema_version": 1,
            "sample_id": str(annotation.sample_id),
            "collection_id": str(annotation.sample.collection_id),
            "annotation_label_id": str(label.annotation_label_id),
            "annotation_type": "object_detection",
            "parent_sample_id": str(image.sample_id),
            "x": 1,
            "y": 2,
            "width": 30,
            "height": 40,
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
            polygons=[[(10.0, 10.0), (20.0, 10.0), (20.0, 20.0)]],
        )

        snapshot = AnnotationSnapshot.from_table(
            annotation=annotation, collection_id=annotation.sample.collection_id
        )

        assert snapshot.to_json()["polygons"] == [[[10.0, 10.0], [20.0, 10.0], [20.0, 20.0]]]

    def test_from_table__cuboid_3d(self, db_session: Session) -> None:
        collection_id, group_ids = create_groups(session=db_session)
        label = create_annotation_label(session=db_session, root_collection_id=collection_id)
        annotation_ids = annotation_resolver.create_many(
            session=db_session,
            parent_collection_id=collection_id,
            annotations=[
                cuboid_create(
                    parent_sample_id=group_ids[0],
                    annotation_label_id=label.annotation_label_id,
                    px=1.5,
                )
            ],
        )
        annotation = annotation_resolver.get_by_id(
            session=db_session, annotation_id=annotation_ids[0]
        )
        assert annotation is not None

        snapshot = AnnotationSnapshot.from_table(
            annotation=annotation, collection_id=annotation.sample.collection_id
        )

        assert snapshot.cuboid_3d is not None
        assert snapshot.cuboid_3d.px == 1.5
