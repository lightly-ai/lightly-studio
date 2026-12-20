from __future__ import annotations

from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from lightly_studio.api.routes.api.status import (
    HTTP_STATUS_BAD_REQUEST,
    HTTP_STATUS_CREATED,
    HTTP_STATUS_NO_CONTENT,
    HTTP_STATUS_NOT_FOUND,
    HTTP_STATUS_UNPROCESSABLE_ENTITY,
)
from lightly_studio.models.annotation.object_track import ObjectTrackCreate
from lightly_studio.models.collection import SampleType
from lightly_studio.resolvers import (
    annotation_collection_coverage_resolver,
    annotation_resolver,
    collection_resolver,
    object_track_resolver,
)
from tests.helpers_resolvers import (
    create_annotation,
    create_annotation_label,
    create_collection,
    create_image,
)
from tests.resolvers.mcap_group_sequence_resolver import helpers as mcap_helpers

MISSING_ID = UUID("00000000-0000-0000-0000-000000000001")


def test_v1_create_annotations(test_client: TestClient, db_session: Session) -> None:
    collection_id = create_collection(session=db_session).collection_id
    image = create_image(session=db_session, collection_id=collection_id)
    covered = create_image(session=db_session, collection_id=collection_id, file_path_abs="/b.png")
    label = create_annotation_label(session=db_session, root_collection_id=collection_id)
    annotation = {
        "annotation_label_id": str(label.annotation_label_id),
        "annotation_type": "object_detection",
        "parent_sample_id": str(image.sample_id),
        "x": 1,
        "y": 2,
        "width": 3,
        "height": 4,
    }
    body = {
        "annotations": [annotation],
        "collection_name": "predictions",
        "covered_sample_ids": [str(covered.sample_id)],
    }

    response = test_client.post(
        f"/api/v1/collections/{collection_id}/annotations:create", json=body
    )

    assert response.status_code == HTTP_STATUS_CREATED
    (annotation_id,) = response.json()["annotation_ids"]
    (created,) = annotation_resolver.get_by_ids(
        session=db_session, annotation_ids=[UUID(annotation_id)]
    )
    assert created.parent_sample_id == image.sample_id
    assert created.object_detection_details is not None
    assert created.object_detection_details.width == 3
    predictions_id = collection_resolver.get_by_name(
        session=db_session, name="predictions", parent_collection_id=collection_id
    )
    assert created.annotation_collection_id == predictions_id
    assert predictions_id is not None
    covered_sample_ids = annotation_collection_coverage_resolver.list_by_collection_id(
        session=db_session, annotation_collection_id=predictions_id
    )
    assert set(covered_sample_ids) == {image.sample_id, covered.sample_id}


def test_v1_create_annotations__ns_span_as_strings(
    test_client: TestClient, db_session: Session
) -> None:
    # A JSON number above 2**53 loses precision in a JavaScript client, so the client sends a
    # string.
    fixture = mcap_helpers.create_mcap_sequence(session=db_session)
    collection_id = fixture.sequence_collection.collection_id
    label = create_annotation_label(session=db_session, root_collection_id=collection_id)
    annotation = {
        "annotation_label_id": str(label.annotation_label_id),
        "annotation_type": "classification",
        "parent_sample_id": str(fixture.sample_id),
        "start_time_ns": "1700000000000000001",
        "end_time_ns": "1700000000500000000",
    }

    response = test_client.post(
        f"/api/v1/collections/{collection_id}/annotations:create",
        json={"annotations": [annotation]},
    )

    assert response.status_code == HTTP_STATUS_CREATED
    (annotation_id,) = response.json()["annotation_ids"]
    (created,) = annotation_resolver.get_by_ids(
        session=db_session, annotation_ids=[UUID(annotation_id)]
    )
    assert created.temporal_span_details is not None
    assert created.temporal_span_details.start_time_ns == 1_700_000_000_000_000_001
    assert created.temporal_span_details.end_time_ns == 1_700_000_000_500_000_000


@pytest.mark.parametrize(
    ("is_foreign_parent", "is_foreign_covered", "is_foreign_class"),
    [(True, False, False), (False, True, False), (False, False, True)],
    ids=["parent sample", "covered sample", "annotation class"],
)
def test_v1_create_annotations__not_in_collection(
    test_client: TestClient,
    db_session: Session,
    is_foreign_parent: bool,
    is_foreign_covered: bool,
    is_foreign_class: bool,
) -> None:
    collection_id = create_collection(session=db_session, collection_name="a").collection_id
    other_collection_id = create_collection(session=db_session, collection_name="b").collection_id
    image = create_image(session=db_session, collection_id=collection_id)
    other_image = create_image(session=db_session, collection_id=other_collection_id)
    label = create_annotation_label(session=db_session, root_collection_id=collection_id)
    other_label = create_annotation_label(
        session=db_session, root_collection_id=other_collection_id
    )
    parent = other_image if is_foreign_parent else image
    covered = other_image if is_foreign_covered else image
    annotation_class = other_label if is_foreign_class else label
    annotation = {
        "annotation_label_id": str(annotation_class.annotation_label_id),
        "annotation_type": "classification",
        "parent_sample_id": str(parent.sample_id),
    }
    body = {"annotations": [annotation], "covered_sample_ids": [str(covered.sample_id)]}

    response = test_client.post(
        f"/api/v1/collections/{collection_id}/annotations:create", json=body
    )

    assert response.status_code == HTTP_STATUS_BAD_REQUEST
    annotations = annotation_resolver.get_all_by_parent_sample_ids(
        session=db_session, parent_sample_ids=[image.sample_id, other_image.sample_id]
    )
    assert annotations == []


@pytest.mark.parametrize("is_missing", [False, True], ids=["other dataset", "missing"])
def test_v1_create_annotations__object_track_not_in_dataset(
    test_client: TestClient, db_session: Session, is_missing: bool
) -> None:
    collection_id = create_collection(session=db_session, collection_name="a").collection_id
    other_dataset_id = create_collection(session=db_session, collection_name="b").dataset_id
    image = create_image(session=db_session, collection_id=collection_id)
    label = create_annotation_label(session=db_session, root_collection_id=collection_id)
    (other_track_id,) = object_track_resolver.create_many(
        session=db_session,
        tracks=[ObjectTrackCreate(object_track_number=1, dataset_id=other_dataset_id)],
    )
    annotation = {
        "annotation_label_id": str(label.annotation_label_id),
        "annotation_type": "classification",
        "parent_sample_id": str(image.sample_id),
        "object_track_id": str(MISSING_ID if is_missing else other_track_id),
    }

    response = test_client.post(
        f"/api/v1/collections/{collection_id}/annotations:create",
        json={"annotations": [annotation]},
    )

    assert response.status_code == HTTP_STATUS_BAD_REQUEST
    annotations = annotation_resolver.get_all_by_parent_sample_ids(
        session=db_session, parent_sample_ids=[image.sample_id]
    )
    assert annotations == []


def test_v1_create_annotations__source_name_of_other_sample_type(
    test_client: TestClient, db_session: Session
) -> None:
    collection_id = create_collection(session=db_session).collection_id
    image = create_image(session=db_session, collection_id=collection_id)
    label = create_annotation_label(session=db_session, root_collection_id=collection_id)
    collection_resolver.get_or_create_child_collection(
        session=db_session,
        collection_id=collection_id,
        sample_type=SampleType.VIDEO_FRAME,
        name="frames",
    )
    annotation = {
        "annotation_label_id": str(label.annotation_label_id),
        "annotation_type": "classification",
        "parent_sample_id": str(image.sample_id),
    }

    response = test_client.post(
        f"/api/v1/collections/{collection_id}/annotations:create",
        json={"annotations": [annotation], "collection_name": "frames"},
    )

    assert response.status_code == HTTP_STATUS_BAD_REQUEST
    annotations = annotation_resolver.get_all_by_parent_sample_ids(
        session=db_session, parent_sample_ids=[image.sample_id]
    )
    assert annotations == []


def test_v1_create_annotations__collection_not_found(test_client: TestClient) -> None:
    response = test_client.post(
        f"/api/v1/collections/{MISSING_ID}/annotations:create", json={"annotations": []}
    )

    assert response.status_code == HTTP_STATUS_NOT_FOUND


def test_v1_create_annotations__too_many_annotations(test_client: TestClient) -> None:
    annotation = {
        "annotation_label_id": str(MISSING_ID),
        "annotation_type": "classification",
        "parent_sample_id": str(MISSING_ID),
    }

    response = test_client.post(
        f"/api/v1/collections/{MISSING_ID}/annotations:create",
        json={"annotations": [annotation] * 1001},
    )

    assert response.status_code == HTTP_STATUS_UNPROCESSABLE_ENTITY


def test_v1_delete_annotations(test_client: TestClient, db_session: Session) -> None:
    collection_id = create_collection(session=db_session).collection_id
    image = create_image(session=db_session, collection_id=collection_id)
    label = create_annotation_label(session=db_session, root_collection_id=collection_id)
    annotation_id = create_annotation(
        session=db_session,
        collection_id=collection_id,
        sample_id=image.sample_id,
        annotation_label_id=label.annotation_label_id,
    ).sample_id
    url = "/api/v1/annotations:delete"

    missing = test_client.post(url, json={"annotation_ids": [str(annotation_id), str(MISSING_ID)]})
    remaining = annotation_resolver.get_by_ids(session=db_session, annotation_ids=[annotation_id])
    deleted = test_client.post(url, json={"annotation_ids": [str(annotation_id)]})

    assert missing.status_code == HTTP_STATUS_NOT_FOUND
    assert len(remaining) == 1
    assert deleted.status_code == HTTP_STATUS_NO_CONTENT
    assert annotation_resolver.get_by_ids(session=db_session, annotation_ids=[annotation_id]) == []


def test_v1_delete_annotations__no_ids(test_client: TestClient) -> None:
    response = test_client.post("/api/v1/annotations:delete", json={"annotation_ids": []})

    assert response.status_code == HTTP_STATUS_UNPROCESSABLE_ENTITY
