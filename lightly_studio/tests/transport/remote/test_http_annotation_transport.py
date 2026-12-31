from __future__ import annotations

import uuid

import httpx
import pytest
from fastapi.testclient import TestClient
from pytest_mock import MockerFixture
from sqlmodel import Session

from lightly_studio.errors import NotFoundError
from lightly_studio.models.annotation.annotation_base import (
    AnnotationCreate,
    AnnotationType,
    AnnotationWithAttributeValuesCreate,
)
from lightly_studio.models.annotation.annotation_requests import AnnotationBatchGetRequest
from lightly_studio.models.annotation.object_track import ObjectTrackCreate
from lightly_studio.models.attribute import (
    AttributeOptionTable,
    AttributeTable,
    AttributeValueCreate,
)
from lightly_studio.models.collection import SampleType
from lightly_studio.models.sequence import SampleSequenceLinkCreate
from lightly_studio.resolvers import (
    annotation_collection_coverage_resolver,
    annotation_resolver,
    attribute_value_resolver,
    collection_resolver,
    object_track_resolver,
    sequence_resolver,
)
from lightly_studio.resolvers.annotation_resolver.update_bounding_box import BoundingBoxCoordinates
from lightly_studio.transport.annotation_transport import AnnotationTransport
from lightly_studio.transport.remote import http_annotation_transport, http_requests
from lightly_studio.transport.remote.http_annotation_transport import HttpAnnotationTransport
from tests.helpers_resolvers import (
    create_annotation,
    create_annotation_label,
    create_collection,
    create_image,
)
from tests.resolvers.sequence_resolver import helpers as sequence_helpers


class TestHttpAnnotationTransport:
    def test_get_or_create_labels__in_batches(
        self, test_client: TestClient, db_session: Session, mocker: MockerFixture
    ) -> None:
        mocker.patch.object(http_annotation_transport, "MAX_LABEL_NAMES_PER_REQUEST", 1)
        collection = create_collection(session=db_session)
        cat = create_annotation_label(
            session=db_session, root_collection_id=collection.collection_id, label_name="cat"
        )
        transport: AnnotationTransport = HttpAnnotationTransport(client=test_client)
        post_spy = mocker.spy(http_requests, "post")

        labels = transport.get_or_create_labels(
            dataset_id=collection.dataset_id, label_names=["dog", "cat", "dog"]
        )

        assert [label.annotation_label_name for label in labels] == ["dog", "cat"]
        assert labels[1].annotation_label_id == cat.annotation_label_id
        assert [call.kwargs["body"]["label_names"] for call in post_spy.call_args_list] == [
            ["dog"],
            ["cat"],
        ]

    def test_get_by_sample_ids__in_batches(
        self, test_client: TestClient, db_session: Session, mocker: MockerFixture
    ) -> None:
        mocker.patch.object(http_annotation_transport, "MAX_SAMPLE_IDS_PER_REQUEST", 1)
        collection_id = create_collection(session=db_session).collection_id
        images = [
            create_image(session=db_session, collection_id=collection_id, file_path_abs=path)
            for path in ["/a.png", "/b.png"]
        ]
        label = create_annotation_label(session=db_session, root_collection_id=collection_id)
        for image in images:
            create_annotation(
                session=db_session,
                collection_id=collection_id,
                sample_id=image.sample_id,
                annotation_label_id=label.annotation_label_id,
            )
        image_ids = [image.sample_id for image in images]
        transport: AnnotationTransport = HttpAnnotationTransport(client=test_client)
        post_spy = mocker.spy(http_requests, "post")

        annotations = transport.get_by_sample_ids(sample_ids=[*image_ids, image_ids[0]])

        assert [annotation.parent_sample_id for annotation in annotations] == image_ids
        assert post_spy.call_count == 2

    def test_get_by_sample_ids_and_collection__in_batches(
        self, test_client: TestClient, db_session: Session, mocker: MockerFixture
    ) -> None:
        mocker.patch.object(http_annotation_transport, "MAX_SAMPLE_IDS_PER_REQUEST", 1)
        collection_id = create_collection(session=db_session).collection_id
        images = [
            create_image(session=db_session, collection_id=collection_id, file_path_abs=path)
            for path in ["/a.png", "/b.png"]
        ]
        label = create_annotation_label(session=db_session, root_collection_id=collection_id)
        for image in images:
            create_annotation(
                session=db_session,
                collection_id=collection_id,
                sample_id=image.sample_id,
                annotation_label_id=label.annotation_label_id,
                annotation_collection_name="ground_truth",
            )
        predictions = [
            create_annotation(
                session=db_session,
                collection_id=collection_id,
                sample_id=image.sample_id,
                annotation_label_id=label.annotation_label_id,
                annotation_collection_name="predictions",
            )
            for image in images
        ]
        transport: AnnotationTransport = HttpAnnotationTransport(client=test_client)
        post_spy = mocker.spy(http_requests, "post")

        annotations = transport.get_by_sample_ids_and_collection(
            sample_ids=[image.sample_id for image in images],
            annotation_collection_id=predictions[0].annotation_collection_id,
        )

        assert {annotation.sample_id for annotation in annotations} == {
            prediction.sample_id for prediction in predictions
        }
        assert post_spy.call_count == 2

    def test_get_by_sample_ids_and_collection__server_ignores_filter(
        self, test_client: TestClient, db_session: Session, mocker: MockerFixture
    ) -> None:
        collection_id = create_collection(session=db_session).collection_id
        image = create_image(session=db_session, collection_id=collection_id)
        label = create_annotation_label(session=db_session, root_collection_id=collection_id)
        ground_truth, prediction = [
            create_annotation(
                session=db_session,
                collection_id=collection_id,
                sample_id=image.sample_id,
                annotation_label_id=label.annotation_label_id,
                annotation_collection_name=name,
            )
            for name in ["ground_truth", "predictions"]
        ]
        # The request drops the filter, as an older server does.
        mocker.patch.object(
            http_annotation_transport,
            "AnnotationBatchGetRequest",
            side_effect=lambda parent_sample_ids, **_: AnnotationBatchGetRequest(
                parent_sample_ids=parent_sample_ids
            ),
        )
        transport: AnnotationTransport = HttpAnnotationTransport(client=test_client)
        assert ground_truth.annotation_collection_id != prediction.annotation_collection_id

        annotations = transport.get_by_sample_ids_and_collection(
            sample_ids=[image.sample_id],
            annotation_collection_id=prediction.annotation_collection_id,
        )

        assert [annotation.sample_id for annotation in annotations] == [prediction.sample_id]

    def test_get_covered_sequence_ids(self, test_client: TestClient, db_session: Session) -> None:
        covered_sequence_id, covered_group_ids = sequence_helpers.create_sequence_and_samples(
            session=db_session, sample_count=1
        )
        other_sequence_id, other_group_ids = sequence_helpers.create_sequence_and_samples(
            session=db_session, sample_count=1
        )
        for sequence_id, group_ids in [
            (covered_sequence_id, covered_group_ids),
            (other_sequence_id, other_group_ids),
        ]:
            sequence_resolver.add_samples(
                session=db_session,
                sequence_sample_id=sequence_id,
                links=[SampleSequenceLinkCreate(sample_id=group_ids[0], seq_number=0)],
            )
        source_id = create_collection(
            session=db_session, sample_type=SampleType.ANNOTATION
        ).collection_id
        annotation_collection_coverage_resolver.add_many(
            session=db_session,
            annotation_collection_id=source_id,
            parent_sample_ids=covered_group_ids,
        )
        transport: AnnotationTransport = HttpAnnotationTransport(client=test_client)

        sequence_ids = transport.get_covered_sequence_ids(annotation_collection_id=source_id)

        assert sequence_ids == [covered_sequence_id]

    def test_create__in_batches(
        self, test_client: TestClient, db_session: Session, mocker: MockerFixture
    ) -> None:
        mocker.patch.object(http_annotation_transport, "MAX_ANNOTATIONS_PER_REQUEST", 2)
        mocker.patch.object(http_annotation_transport, "MAX_SAMPLE_IDS_PER_REQUEST", 1)
        collection_id = create_collection(session=db_session).collection_id
        image = create_image(session=db_session, collection_id=collection_id)
        covered = create_image(
            session=db_session, collection_id=collection_id, file_path_abs="/b.png"
        )
        label = create_annotation_label(session=db_session, root_collection_id=collection_id)
        annotations = [
            AnnotationCreate(
                annotation_label_id=label.annotation_label_id,
                annotation_type=AnnotationType.CLASSIFICATION,
                parent_sample_id=image.sample_id,
                confidence=confidence,
            )
            for confidence in [0.1, 0.2, 0.3]
        ]
        transport: AnnotationTransport = HttpAnnotationTransport(client=test_client)
        post_spy = mocker.spy(http_requests, "post")

        annotation_ids = transport.create(
            parent_collection_id=collection_id,
            annotations=annotations,
            collection_name="predictions",
            covered_sample_ids=[image.sample_id, covered.sample_id],
        )

        created = annotation_resolver.get_by_ids(session=db_session, annotation_ids=annotation_ids)
        confidences = {annotation.sample_id: annotation.confidence for annotation in created}
        assert [confidences[annotation_id] for annotation_id in annotation_ids] == pytest.approx(
            [0.1, 0.2, 0.3]
        )
        assert [
            (len(call.kwargs["body"]["annotations"]), call.kwargs["body"]["covered_sample_ids"])
            for call in post_spy.call_args_list
        ] == [(2, [str(image.sample_id)]), (1, [str(covered.sample_id)])]
        predictions = collection_resolver.get_all_by_parent(
            session=db_session, parent_collection_id=collection_id, name="predictions"
        )
        assert len(predictions) == 1

    def test_create__attribute_values(self, test_client: TestClient, db_session: Session) -> None:
        collection = create_collection(session=db_session)
        image = create_image(session=db_session, collection_id=collection.collection_id)
        label = create_annotation_label(
            session=db_session, root_collection_id=collection.collection_id
        )
        parked = AttributeTable(dataset_id=collection.dataset_id, name="parked")
        db_session.add(parked)
        db_session.commit()
        yes = AttributeOptionTable(attribute_id=parked.attribute_id, name="yes", position=0)
        db_session.add(yes)
        db_session.commit()
        transport: AnnotationTransport = HttpAnnotationTransport(client=test_client)

        annotation_ids = transport.create(
            parent_collection_id=collection.collection_id,
            annotations=[
                AnnotationWithAttributeValuesCreate(
                    annotation_label_id=label.annotation_label_id,
                    annotation_type=AnnotationType.CLASSIFICATION,
                    parent_sample_id=image.sample_id,
                    attribute_values=[
                        AttributeValueCreate(
                            attribute_id=parked.attribute_id,
                            attribute_option_id=yes.attribute_option_id,
                        )
                    ],
                )
            ],
            collection_name=None,
            covered_sample_ids=[],
        )

        values = attribute_value_resolver.get_by_sample_ids(
            session=db_session, sample_ids=annotation_ids
        )
        assert [(value.sample_id, value.attribute_option_id) for value in values] == [
            (annotation_ids[0], yes.attribute_option_id)
        ]

    def test_create__no_annotations(
        self, test_client: TestClient, db_session: Session, mocker: MockerFixture
    ) -> None:
        collection_id = create_collection(session=db_session).collection_id
        transport: AnnotationTransport = HttpAnnotationTransport(client=test_client)
        post_spy = mocker.spy(http_requests, "post")

        annotation_ids = transport.create(
            parent_collection_id=collection_id,
            annotations=[],
            collection_name="predictions",
            covered_sample_ids=[],
        )

        assert annotation_ids == []
        post_spy.assert_called_once()
        predictions_id = collection_resolver.get_by_name(
            session=db_session, name="predictions", parent_collection_id=collection_id
        )
        assert predictions_id is not None

    def test_update_bounding_box__not_found(self, test_client: TestClient) -> None:
        transport: AnnotationTransport = HttpAnnotationTransport(client=test_client)

        with pytest.raises(ValueError, match=r"not found"):
            transport.update_bounding_box(
                annotation_id=uuid.uuid4(),
                bounding_box=BoundingBoxCoordinates(x=0, y=0, width=1, height=1),
            )

    def test_update_segmentation_mask__not_found(self, test_client: TestClient) -> None:
        transport: AnnotationTransport = HttpAnnotationTransport(client=test_client)

        with pytest.raises(ValueError, match=r"not found"):
            transport.update_segmentation_mask(annotation_id=uuid.uuid4(), segmentation_mask=[1])

    def test_update_polygons__not_found(self, test_client: TestClient) -> None:
        transport: AnnotationTransport = HttpAnnotationTransport(client=test_client)

        with pytest.raises(ValueError, match=r"not found"):
            transport.update_polygons(
                annotation_id=uuid.uuid4(), polygons=[[(0, 0), (4, 0), (4, 4)]]
            )

    def test_delete__in_batches(
        self, test_client: TestClient, db_session: Session, mocker: MockerFixture
    ) -> None:
        mocker.patch.object(http_annotation_transport, "MAX_ANNOTATIONS_PER_REQUEST", 1)
        collection_id = create_collection(session=db_session).collection_id
        image = create_image(session=db_session, collection_id=collection_id)
        label = create_annotation_label(session=db_session, root_collection_id=collection_id)
        annotation_ids = [
            create_annotation(
                session=db_session,
                collection_id=collection_id,
                sample_id=image.sample_id,
                annotation_label_id=label.annotation_label_id,
            ).sample_id
            for _ in range(2)
        ]
        transport: AnnotationTransport = HttpAnnotationTransport(client=test_client)
        post_spy = mocker.spy(http_requests, "post")

        transport.delete(annotation_ids=annotation_ids)

        assert (
            annotation_resolver.get_by_ids(session=db_session, annotation_ids=annotation_ids) == []
        )
        assert post_spy.call_count == 2

    def test_delete__repeated_id(
        self, test_client: TestClient, db_session: Session, mocker: MockerFixture
    ) -> None:
        mocker.patch.object(http_annotation_transport, "MAX_ANNOTATIONS_PER_REQUEST", 1)
        collection_id = create_collection(session=db_session).collection_id
        image = create_image(session=db_session, collection_id=collection_id)
        label = create_annotation_label(session=db_session, root_collection_id=collection_id)
        annotation_id = create_annotation(
            session=db_session,
            collection_id=collection_id,
            sample_id=image.sample_id,
            annotation_label_id=label.annotation_label_id,
        ).sample_id
        transport: AnnotationTransport = HttpAnnotationTransport(client=test_client)
        post_spy = mocker.spy(http_requests, "post")

        transport.delete(annotation_ids=[annotation_id, annotation_id])

        assert (
            annotation_resolver.get_by_ids(session=db_session, annotation_ids=[annotation_id]) == []
        )
        post_spy.assert_called_once()

    def test_delete__not_found(self, test_client: TestClient) -> None:
        transport: AnnotationTransport = HttpAnnotationTransport(client=test_client)

        with pytest.raises(httpx.HTTPStatusError):
            transport.delete(annotation_ids=[uuid.uuid4()])

    def test_delete_empty_object_tracks__in_batches(
        self, test_client: TestClient, db_session: Session, mocker: MockerFixture
    ) -> None:
        mocker.patch.object(http_annotation_transport, "MAX_OBJECT_TRACKS_PER_REQUEST", 1)
        dataset_id = create_collection(session=db_session).dataset_id
        (parent_id,) = object_track_resolver.create_many(
            session=db_session,
            tracks=[ObjectTrackCreate(object_track_number=1, dataset_id=dataset_id)],
        )
        child_id, empty_id = object_track_resolver.create_many(
            session=db_session,
            tracks=[
                ObjectTrackCreate(
                    object_track_number=2, dataset_id=dataset_id, parent_object_track_id=parent_id
                ),
                ObjectTrackCreate(object_track_number=3, dataset_id=dataset_id),
            ],
        )
        transport: AnnotationTransport = HttpAnnotationTransport(client=test_client)
        post_spy = mocker.spy(http_requests, "post")

        deleted_count = transport.delete_empty_object_tracks(
            object_track_ids=[child_id, empty_id, uuid.uuid4()]
        )

        assert deleted_count == 3
        assert post_spy.call_count == 3
        assert (
            object_track_resolver.get_all_by_dataset_id(session=db_session, dataset_id=dataset_id)
            == []
        )

    def test_get_free_object_track_numbers(
        self, test_client: TestClient, db_session: Session
    ) -> None:
        dataset_id = create_collection(session=db_session).dataset_id
        object_track_resolver.create_many(
            session=db_session,
            tracks=[ObjectTrackCreate(object_track_number=2, dataset_id=dataset_id)],
        )
        transport: AnnotationTransport = HttpAnnotationTransport(client=test_client)

        numbers = transport.get_free_object_track_numbers(dataset_id=dataset_id, count=3)

        assert numbers == [1, 3, 4]

    def test_get_free_object_track_numbers__dataset_not_found(
        self, test_client: TestClient
    ) -> None:
        transport: AnnotationTransport = HttpAnnotationTransport(client=test_client)

        with pytest.raises(NotFoundError, match="not found"):
            transport.get_free_object_track_numbers(dataset_id=uuid.uuid4(), count=1)

    def test_create_object_tracks__in_batches(
        self, test_client: TestClient, db_session: Session, mocker: MockerFixture
    ) -> None:
        mocker.patch.object(http_annotation_transport, "MAX_OBJECT_TRACKS_PER_REQUEST", 1)
        dataset_id = create_collection(session=db_session).dataset_id
        tracks = [
            ObjectTrackCreate(object_track_number=4, dataset_id=dataset_id, source_track_id=7),
            ObjectTrackCreate(object_track_number=9, dataset_id=dataset_id),
        ]
        transport: AnnotationTransport = HttpAnnotationTransport(client=test_client)
        post_spy = mocker.spy(http_requests, "post")

        track_ids = transport.create_object_tracks(tracks=tracks)

        assert post_spy.call_count == 2
        created = object_track_resolver.get_by_ids(session=db_session, object_track_ids=track_ids)
        track_by_id = {track.object_track_id: track for track in created}
        assert [
            (track_by_id[track_id].object_track_number, track_by_id[track_id].source_track_id)
            for track_id in track_ids
        ] == [(4, 7), (9, None)]

    def test_create_object_tracks__parent_not_in_dataset(
        self, test_client: TestClient, db_session: Session
    ) -> None:
        dataset_id = create_collection(session=db_session).dataset_id
        track = ObjectTrackCreate(
            object_track_number=1, dataset_id=dataset_id, parent_object_track_id=uuid.uuid4()
        )
        transport: AnnotationTransport = HttpAnnotationTransport(client=test_client)

        with pytest.raises(ValueError, match="Parent track"):
            transport.create_object_tracks(tracks=[track])
