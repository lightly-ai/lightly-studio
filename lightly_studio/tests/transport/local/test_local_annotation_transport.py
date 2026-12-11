from __future__ import annotations

import uuid

import pytest

from lightly_studio.database import db_manager
from lightly_studio.errors import NotFoundError
from lightly_studio.models.annotation.annotation_base import AnnotationCreate, AnnotationType
from lightly_studio.models.annotation.object_track import ObjectTrackCreate
from lightly_studio.models.annotation.polygon import Polygons
from lightly_studio.models.collection import SampleType
from lightly_studio.models.sequence import SampleSequenceLinkCreate
from lightly_studio.resolvers import (
    annotation_collection_coverage_resolver,
    collection_resolver,
    object_track_resolver,
    sequence_resolver,
)
from lightly_studio.resolvers.annotation_resolver.update_bounding_box import BoundingBoxCoordinates
from lightly_studio.transport.annotation_transport import AnnotationTransport
from lightly_studio.transport.local.local_annotation_transport import LocalAnnotationTransport
from tests.helpers_resolvers import (
    create_annotation,
    create_annotation_label,
    create_collection,
    create_image,
)
from tests.resolvers.sequence_resolver import helpers as sequence_helpers


@pytest.mark.usefixtures("patch_collection")
class TestLocalAnnotationTransport:
    def test_get_or_create_labels(self) -> None:
        session = db_manager.persistent_session()
        collection = create_collection(session=session)
        cat = create_annotation_label(
            session=session, root_collection_id=collection.collection_id, label_name="cat"
        )
        transport: AnnotationTransport = LocalAnnotationTransport()

        labels = transport.get_or_create_labels(
            dataset_id=collection.dataset_id, label_names=["dog", "cat", "dog"]
        )

        assert [label.annotation_label_name for label in labels] == ["dog", "cat"]
        assert labels[1].annotation_label_id == cat.annotation_label_id

    def test_get_by_sample_ids(self) -> None:
        session = db_manager.persistent_session()
        collection_id = create_collection(session=session).collection_id
        annotated = create_image(session=session, collection_id=collection_id)
        other = create_image(session=session, collection_id=collection_id, file_path_abs="/b.png")
        label = create_annotation_label(session=session, root_collection_id=collection_id)
        annotation = create_annotation(
            session=session,
            collection_id=collection_id,
            sample_id=annotated.sample_id,
            annotation_label_id=label.annotation_label_id,
            annotation_type=AnnotationType.OBJECT_DETECTION,
        )
        create_annotation(
            session=session,
            collection_id=collection_id,
            sample_id=other.sample_id,
            annotation_label_id=label.annotation_label_id,
        )
        transport: AnnotationTransport = LocalAnnotationTransport()

        annotations = transport.get_by_sample_ids(sample_ids=[annotated.sample_id])

        assert [a.sample_id for a in annotations] == [annotation.sample_id]
        assert annotations[0].annotation_label.annotation_label_name == label.annotation_label_name
        assert annotations[0].object_detection_details is not None

    def test_get_by_sample_ids_and_collection(self) -> None:
        session = db_manager.persistent_session()
        collection_id = create_collection(session=session).collection_id
        image = create_image(session=session, collection_id=collection_id)
        label = create_annotation_label(session=session, root_collection_id=collection_id)
        annotations = [
            create_annotation(
                session=session,
                collection_id=collection_id,
                sample_id=image.sample_id,
                annotation_label_id=label.annotation_label_id,
                annotation_collection_name=name,
            )
            for name in ["gt", "predictions"]
        ]
        transport: AnnotationTransport = LocalAnnotationTransport()

        found = transport.get_by_sample_ids_and_collection(
            sample_ids=[image.sample_id],
            annotation_collection_id=annotations[0].sample.collection_id,
        )

        assert [a.sample_id for a in found] == [annotations[0].sample_id]

    def test_get_covered_sequence_ids(self) -> None:
        session = db_manager.persistent_session()
        sequence_id, group_ids = sequence_helpers.create_sequence_and_samples(
            session=session, sample_count=2
        )
        # Only the first group is in the sequence.
        sequence_resolver.add_samples(
            session=session,
            sequence_sample_id=sequence_id,
            links=[SampleSequenceLinkCreate(sample_id=group_ids[0], seq_number=0)],
        )
        annotation_collection_id = create_collection(
            session=session, sample_type=SampleType.ANNOTATION
        ).collection_id
        annotation_collection_coverage_resolver.add_many(
            session=session,
            annotation_collection_id=annotation_collection_id,
            parent_sample_ids=group_ids,
        )
        transport: AnnotationTransport = LocalAnnotationTransport()

        sequence_ids = transport.get_covered_sequence_ids(
            annotation_collection_id=annotation_collection_id
        )

        assert sequence_ids == [sequence_id]

    def test_create(self) -> None:
        session = db_manager.persistent_session()
        collection_id = create_collection(session=session).collection_id
        image = create_image(session=session, collection_id=collection_id)
        covered = create_image(session=session, collection_id=collection_id, file_path_abs="/b.png")
        label = create_annotation_label(session=session, root_collection_id=collection_id)
        transport: AnnotationTransport = LocalAnnotationTransport()

        annotation_ids = transport.create(
            parent_collection_id=collection_id,
            annotations=[
                AnnotationCreate(
                    annotation_label_id=label.annotation_label_id,
                    annotation_type=AnnotationType.CLASSIFICATION,
                    parent_sample_id=image.sample_id,
                )
            ],
            collection_name="gt",
            covered_sample_ids=[covered.sample_id],
        )

        annotations = transport.get_by_sample_ids(sample_ids=[image.sample_id])
        assert [a.sample_id for a in annotations] == annotation_ids
        assert annotations[0].annotation_type == AnnotationType.CLASSIFICATION
        gt_collection_id = collection_resolver.get_by_name(
            session=session, name="gt", parent_collection_id=collection_id
        )
        assert gt_collection_id is not None
        covered_sample_ids = annotation_collection_coverage_resolver.list_by_collection_id(
            session=session, annotation_collection_id=gt_collection_id
        )
        assert set(covered_sample_ids) == {image.sample_id, covered.sample_id}

    def test_update_bounding_box(self) -> None:
        image_id, annotation_id = _create_annotated_image(
            annotation_type=AnnotationType.OBJECT_DETECTION
        )
        transport: AnnotationTransport = LocalAnnotationTransport()

        transport.update_bounding_box(
            annotation_id=annotation_id,
            bounding_box=BoundingBoxCoordinates(x=1, y=2, width=3, height=4),
        )

        (annotation,) = transport.get_by_sample_ids(sample_ids=[image_id])
        box = annotation.object_detection_details
        assert box is not None
        assert (box.x, box.y, box.width, box.height) == (1, 2, 3, 4)

    def test_update_segmentation_mask(self) -> None:
        image_id, annotation_id = _create_annotated_image(
            annotation_type=AnnotationType.SEGMENTATION_MASK
        )
        transport: AnnotationTransport = LocalAnnotationTransport()

        transport.update_segmentation_mask(annotation_id=annotation_id, segmentation_mask=[2, 3])

        (annotation,) = transport.get_by_sample_ids(sample_ids=[image_id])
        assert annotation.segmentation_details is not None
        assert annotation.segmentation_details.segmentation_mask == [2, 3]

    def test_update_polygons(self) -> None:
        image_id, annotation_id = _create_annotated_image(
            annotation_type=AnnotationType.POLYGON, polygons=[[(0, 0), (4, 0), (4, 4)]]
        )
        transport: AnnotationTransport = LocalAnnotationTransport()

        transport.update_polygons(annotation_id=annotation_id, polygons=[[(0, 0), (9, 0), (9, 7)]])

        (annotation,) = transport.get_by_sample_ids(sample_ids=[image_id])
        assert annotation.polygon_details is not None
        assert annotation.polygon_details.polygons == [[(0, 0), (9, 0), (9, 7)]]
        assert annotation.polygon_details.width == 9

    def test_delete(self) -> None:
        session = db_manager.persistent_session()
        collection_id = create_collection(session=session).collection_id
        image = create_image(session=session, collection_id=collection_id)
        label = create_annotation_label(session=session, root_collection_id=collection_id)
        annotation = create_annotation(
            session=session,
            collection_id=collection_id,
            sample_id=image.sample_id,
            annotation_label_id=label.annotation_label_id,
        )
        transport: AnnotationTransport = LocalAnnotationTransport()

        # An unknown ID stops the delete before it deletes the known annotation.
        with pytest.raises(NotFoundError, match=r"not found"):
            transport.delete(annotation_ids=[annotation.sample_id, uuid.uuid4()])
        assert len(transport.get_by_sample_ids(sample_ids=[image.sample_id])) == 1

        transport.delete(annotation_ids=[annotation.sample_id])
        assert transport.get_by_sample_ids(sample_ids=[image.sample_id]) == []

    def test_delete_annotation_source(self) -> None:
        session = db_manager.persistent_session()
        collection_id = create_collection(session=session).collection_id
        image = create_image(session=session, collection_id=collection_id)
        label = create_annotation_label(session=session, root_collection_id=collection_id)
        annotation = create_annotation(
            session=session,
            collection_id=collection_id,
            sample_id=image.sample_id,
            annotation_label_id=label.annotation_label_id,
            annotation_collection_name="predictions",
        )
        source_id = annotation.annotation_collection_id
        transport: AnnotationTransport = LocalAnnotationTransport()

        deleted_count = transport.delete_annotation_source(
            dataset_collection_id=collection_id, annotation_source_id=source_id
        )

        assert deleted_count == 1
        assert transport.get_by_sample_ids(sample_ids=[image.sample_id]) == []
        assert collection_resolver.get_by_id(session=session, collection_id=source_id) is None

    def test_delete_empty_object_tracks(self) -> None:
        session = db_manager.persistent_session()
        dataset_id = create_collection(session=session).dataset_id
        track_ids = object_track_resolver.create_many(
            session=session,
            tracks=[ObjectTrackCreate(object_track_number=1, dataset_id=dataset_id)],
        )
        transport: AnnotationTransport = LocalAnnotationTransport()

        deleted_count = transport.delete_empty_object_tracks(
            object_track_ids=[track_ids[0], uuid.uuid4()]
        )

        assert deleted_count == 1
        assert (
            object_track_resolver.get_by_id(session=session, object_track_id=track_ids[0]) is None
        )

    def test_get_free_object_track_numbers(self) -> None:
        session = db_manager.persistent_session()
        dataset_id = create_collection(session=session).dataset_id
        object_track_resolver.create_many(
            session=session,
            tracks=[ObjectTrackCreate(object_track_number=2, dataset_id=dataset_id)],
        )
        transport: AnnotationTransport = LocalAnnotationTransport()

        numbers = transport.get_free_object_track_numbers(dataset_id=dataset_id, count=2)

        assert numbers == [1, 3]

    def test_create_object_tracks(self) -> None:
        session = db_manager.persistent_session()
        dataset_id = create_collection(session=session).dataset_id
        transport: AnnotationTransport = LocalAnnotationTransport()

        track_ids = transport.create_object_tracks(
            tracks=[
                ObjectTrackCreate(object_track_number=7, dataset_id=dataset_id),
                ObjectTrackCreate(object_track_number=3, dataset_id=dataset_id),
            ]
        )

        tracks = [
            object_track_resolver.get_by_id(session=session, object_track_id=track_id)
            for track_id in track_ids
        ]
        assert [track.object_track_number for track in tracks if track is not None] == [7, 3]


def _create_annotated_image(
    annotation_type: AnnotationType, polygons: Polygons | None = None
) -> tuple[uuid.UUID, uuid.UUID]:
    session = db_manager.persistent_session()
    collection_id = create_collection(session=session).collection_id
    image = create_image(session=session, collection_id=collection_id)
    label = create_annotation_label(session=session, root_collection_id=collection_id)
    annotation = create_annotation(
        session=session,
        collection_id=collection_id,
        sample_id=image.sample_id,
        annotation_label_id=label.annotation_label_id,
        annotation_type=annotation_type,
        polygons=polygons,
    )
    return image.sample_id, annotation.sample_id
