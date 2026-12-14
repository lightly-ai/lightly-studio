from __future__ import annotations

from sqlmodel import Session

from lightly_studio.models.annotation.annotation_base import AnnotationCreate, AnnotationType
from lightly_studio.models.change_log_snapshot import AnnotationSnapshot
from lightly_studio.models.collection import SampleType
from lightly_studio.resolvers import annotation_resolver
from tests.helpers_resolvers import (
    create_annotation,
    create_annotation_label,
    create_collection,
    create_groups,
    create_image,
    cuboid_create,
)
from tests.resolvers.video.helpers import VideoStub, create_video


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
            annotation_data={"x": 1, "y": 2, "width": 30, "height": 40, "confidence": 0.5},
        )

        snapshot = AnnotationSnapshot.from_table(
            annotation=annotation, collection_id=annotation.sample.collection_id
        )

        assert snapshot.to_json() == {
            "schema_version": 1,
            "sample_id": str(annotation.sample_id),
            "collection_id": str(annotation.sample.collection_id),
            "created_at": annotation.created_at.isoformat().replace("+00:00", "Z"),
            "annotation_label_id": str(label.annotation_label_id),
            "annotation_type": "object_detection",
            "confidence": 0.5,
            "parent_sample_id": str(image.sample_id),
            "x": 1,
            "y": 2,
            "width": 30,
            "height": 40,
        }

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
            annotation_data={"x": 1, "y": 2, "segmentation_mask": [0, 5, 10]},
        )

        snapshot = AnnotationSnapshot.from_table(
            annotation=annotation, collection_id=annotation.sample.collection_id
        )

        assert (snapshot.x, snapshot.y) == (1, 2)
        assert snapshot.segmentation_mask == [0, 5, 10]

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

    def test_from_table__temporal_span(self, db_session: Session) -> None:
        collection = create_collection(session=db_session, sample_type=SampleType.VIDEO)
        video = create_video(
            session=db_session, collection_id=collection.collection_id, video=VideoStub()
        )
        label = create_annotation_label(
            session=db_session, root_collection_id=collection.collection_id
        )
        annotation = create_annotation(
            session=db_session,
            collection_id=collection.collection_id,
            sample_id=video.sample_id,
            annotation_label_id=label.annotation_label_id,
            annotation_type=AnnotationType.CLASSIFICATION,
            annotation_data={"start_time_s": 1.5, "end_time_s": 4.0},
        )

        snapshot = AnnotationSnapshot.from_table(
            annotation=annotation, collection_id=annotation.sample.collection_id
        )

        assert (snapshot.start_time_s, snapshot.end_time_s) == (1.5, 4.0)

    def test_from_table__knows_each_field_of_annotation_create(self) -> None:
        # A new field of AnnotationCreate needs a line in `from_table`, then an entry here.
        assert set(AnnotationCreate.model_fields) == {
            "annotation_label_id",
            "annotation_type",
            "confidence",
            "parent_sample_id",
            "object_track_id",
            "x",
            "y",
            "width",
            "height",
            "segmentation_mask",
            "polygons",
            "start_time_s",
            "end_time_s",
            "cuboid_3d",
        }
