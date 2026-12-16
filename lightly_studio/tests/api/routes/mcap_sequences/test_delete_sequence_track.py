"""Tests for the MCAP sequence route that deletes an object track."""

from __future__ import annotations

import uuid

from fastapi.testclient import TestClient
from sqlmodel import Session

from lightly_studio.api.routes.api.status import HTTP_STATUS_NOT_FOUND, HTTP_STATUS_OK
from lightly_studio.services import recording_service
from tests.services.recording_service import test_extend_sequence_track as extend_track_tests


def test_delete_sequence_track(test_client: TestClient, db_session: Session) -> None:
    setup = extend_track_tests._create_track(session=db_session, tick_count=3, covered=[0, 1])

    response = test_client.delete(
        f"/datasets/{setup.fixture.sequence_collection.dataset_id}/mcap-sequences/"
        f"{setup.fixture.sample_id}/tracks/{setup.track_id}",
        params={"annotation_source_id": str(setup.source_id)},
    )

    assert response.status_code == HTTP_STATUS_OK
    assert response.json() == {"deleted_annotation_count": 2}
    tracks = recording_service.get_sequence_tracks(
        session=db_session,
        dataset_id=setup.fixture.sequence_collection.dataset_id,
        sequence_id=setup.fixture.sample_id,
    )
    assert tracks is not None
    assert tracks.tracks == []


def test_delete_sequence_track__wrong_dataset(test_client: TestClient, db_session: Session) -> None:
    setup = extend_track_tests._create_track(session=db_session, tick_count=3, covered=[0, 1])

    response = test_client.delete(
        f"/datasets/{uuid.uuid4()}/mcap-sequences/"
        f"{setup.fixture.sample_id}/tracks/{setup.track_id}",
        params={"annotation_source_id": str(setup.source_id)},
    )

    assert response.status_code == HTTP_STATUS_NOT_FOUND
    assert len(extend_track_tests._track_annotations(session=db_session, setup=setup)) == 2
