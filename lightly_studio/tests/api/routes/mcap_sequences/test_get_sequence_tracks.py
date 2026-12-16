"""Tests for the MCAP sequence route that lists object tracks."""

from __future__ import annotations

import uuid

from fastapi.testclient import TestClient
from sqlmodel import Session

from lightly_studio.api.routes.api.status import HTTP_STATUS_NOT_FOUND, HTTP_STATUS_OK
from tests.services.recording_service import test_extend_sequence_track as extend_track_tests


def test_get_sequence_tracks(test_client: TestClient, db_session: Session) -> None:
    setup = extend_track_tests._create_track(session=db_session, tick_count=3, covered=[0, 2])

    response = test_client.get(
        f"/datasets/{setup.fixture.sequence_collection.dataset_id}/mcap-sequences/"
        f"{setup.fixture.sample_id}/tracks",
        params={"annotation_source_id": str(setup.source_id)},
    )

    assert response.status_code == HTTP_STATUS_OK
    tracks = response.json()["tracks"]
    assert [track["object_track_id"] for track in tracks] == [str(setup.track_id)]
    assert [annotation["seq_number"] for annotation in tracks[0]["annotations"]] == [0, 2]


def test_get_sequence_tracks__wrong_dataset(test_client: TestClient, db_session: Session) -> None:
    setup = extend_track_tests._create_track(session=db_session, tick_count=1, covered=[0])

    response = test_client.get(
        f"/datasets/{uuid.uuid4()}/mcap-sequences/{setup.fixture.sample_id}/tracks"
    )

    assert response.status_code == HTTP_STATUS_NOT_FOUND
