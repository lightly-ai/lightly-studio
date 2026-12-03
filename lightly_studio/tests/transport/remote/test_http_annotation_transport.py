from __future__ import annotations

import uuid

import httpx
import pytest
from fastapi.testclient import TestClient
from pytest_mock import MockerFixture
from sqlmodel import Session

from lightly_studio.resolvers.annotation_resolver.update_bounding_box import BoundingBoxCoordinates
from lightly_studio.transport.annotation_transport import AnnotationTransport
from lightly_studio.transport.remote import http_annotation_transport, http_requests
from lightly_studio.transport.remote.http_annotation_transport import HttpAnnotationTransport
from tests.helpers_resolvers import create_annotation_label, create_collection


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

    def test_get_by_sample_ids(self) -> None:
        transport: AnnotationTransport = HttpAnnotationTransport(client=httpx.Client())

        with pytest.raises(NotImplementedError):
            transport.get_by_sample_ids(sample_ids=[uuid.uuid4()])

    def test_get_by_sample_ids_and_collection(self) -> None:
        transport: AnnotationTransport = HttpAnnotationTransport(client=httpx.Client())

        with pytest.raises(NotImplementedError):
            transport.get_by_sample_ids_and_collection(
                sample_ids=[uuid.uuid4()], annotation_collection_id=uuid.uuid4()
            )

    def test_get_covered_sequence_ids(self) -> None:
        transport: AnnotationTransport = HttpAnnotationTransport(client=httpx.Client())

        with pytest.raises(NotImplementedError, match="Finding labeled sequences"):
            transport.get_covered_sequence_ids(annotation_collection_id=uuid.uuid4())

    def test_create(self) -> None:
        transport: AnnotationTransport = HttpAnnotationTransport(client=httpx.Client())

        with pytest.raises(NotImplementedError):
            transport.create(
                parent_collection_id=uuid.uuid4(),
                annotations=[],
                collection_name=None,
                covered_sample_ids=[],
            )

    def test_update_bounding_box(self) -> None:
        transport: AnnotationTransport = HttpAnnotationTransport(client=httpx.Client())

        with pytest.raises(NotImplementedError):
            transport.update_bounding_box(
                annotation_id=uuid.uuid4(),
                bounding_box=BoundingBoxCoordinates(x=0, y=0, width=1, height=1),
            )

    def test_update_segmentation_mask(self) -> None:
        transport: AnnotationTransport = HttpAnnotationTransport(client=httpx.Client())

        with pytest.raises(NotImplementedError):
            transport.update_segmentation_mask(annotation_id=uuid.uuid4(), segmentation_mask=[1])

    def test_update_polygons(self) -> None:
        transport: AnnotationTransport = HttpAnnotationTransport(client=httpx.Client())

        with pytest.raises(NotImplementedError):
            transport.update_polygons(annotation_id=uuid.uuid4(), polygons=[])

    def test_delete(self) -> None:
        transport: AnnotationTransport = HttpAnnotationTransport(client=httpx.Client())

        with pytest.raises(NotImplementedError):
            transport.delete(annotation_ids=[uuid.uuid4()])

    def test_delete_empty_object_tracks(self) -> None:
        transport: AnnotationTransport = HttpAnnotationTransport(client=httpx.Client())

        with pytest.raises(NotImplementedError):
            transport.delete_empty_object_tracks(object_track_ids=[uuid.uuid4()])

    def test_get_free_object_track_numbers(self) -> None:
        transport: AnnotationTransport = HttpAnnotationTransport(client=httpx.Client())

        with pytest.raises(NotImplementedError):
            transport.get_free_object_track_numbers(dataset_id=uuid.uuid4(), count=1)

    def test_create_object_tracks(self) -> None:
        transport: AnnotationTransport = HttpAnnotationTransport(client=httpx.Client())

        with pytest.raises(NotImplementedError):
            transport.create_object_tracks(tracks=[])
