"""Tests for the MCAP sequence route that starts an object track."""

from __future__ import annotations

import uuid

from fastapi.testclient import TestClient
from sqlmodel import Session

from lightly_studio.api.routes.api.status import HTTP_STATUS_NOT_FOUND, HTTP_STATUS_OK
from lightly_studio.resolvers import annotation_resolver
from tests.services.recording_service import sequence_track_helpers


def test_start_sequence_track(test_client: TestClient, db_session: Session) -> None:
    fixture, annotation_ids = sequence_track_helpers.create_sequence_with_cuboids(
        session=db_session
    )
    dataset_id = fixture.sequence_collection.dataset_id

    response = test_client.post(
        f"/datasets/{dataset_id}/mcap-sequences/{fixture.sample_id}/tracks",
        json={"annotation_id": str(annotation_ids[0])},
    )

    assert response.status_code == HTTP_STATUS_OK
    body = response.json()
    assert body["object_track_number"] == 1
    assert body["dataset_id"] == str(dataset_id)
    annotation = annotation_resolver.get_by_id(session=db_session, annotation_id=annotation_ids[0])
    assert annotation is not None
    assert str(annotation.object_track_id) == body["object_track_id"]


def test_start_sequence_track__wrong_dataset(test_client: TestClient, db_session: Session) -> None:
    fixture, annotation_ids = sequence_track_helpers.create_sequence_with_cuboids(
        session=db_session
    )

    response = test_client.post(
        f"/datasets/{uuid.uuid4()}/mcap-sequences/{fixture.sample_id}/tracks",
        json={"annotation_id": str(annotation_ids[0])},
    )

    assert response.status_code == HTTP_STATUS_NOT_FOUND
    annotation = annotation_resolver.get_by_id(session=db_session, annotation_id=annotation_ids[0])
    assert annotation is not None
    assert annotation.object_track_id is None
