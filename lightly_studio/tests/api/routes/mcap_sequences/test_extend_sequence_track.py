"""Tests for the MCAP sequence route that sets the extent of an object track."""

from __future__ import annotations

import uuid

from fastapi.testclient import TestClient
from sqlmodel import Session

from lightly_studio.api.routes.api.status import (
    HTTP_STATUS_BAD_REQUEST,
    HTTP_STATUS_NOT_FOUND,
    HTTP_STATUS_OK,
)
from tests.services.recording_service import test_extend_sequence_track as extend_track_tests


def test_extend_sequence_track(test_client: TestClient, db_session: Session) -> None:
    setup = extend_track_tests._create_track(session=db_session, tick_count=4, covered=[1])

    response = test_client.post(
        f"/datasets/{setup.fixture.sequence_collection.dataset_id}/mcap-sequences/"
        f"{setup.fixture.sample_id}/tracks/{setup.track_id}/extend",
        json={
            "annotation_source_id": str(setup.source_id),
            "start_seq_number": 0,
            "end_seq_number": 3,
        },
    )

    assert response.status_code == HTTP_STATUS_OK
    assert response.json() == {"created_seq_numbers": [0, 2, 3]}
    annotations = extend_track_tests._track_annotations(session=db_session, setup=setup)
    assert [a.seq_number for a in annotations] == [0, 1, 2, 3]


def test_extend_sequence_track__invalid_range(test_client: TestClient, db_session: Session) -> None:
    setup = extend_track_tests._create_track(session=db_session, tick_count=3, covered=[1])

    response = test_client.post(
        f"/datasets/{setup.fixture.sequence_collection.dataset_id}/mcap-sequences/"
        f"{setup.fixture.sample_id}/tracks/{setup.track_id}/extend",
        json={
            "annotation_source_id": str(setup.source_id),
            "start_seq_number": 2,
            "end_seq_number": 1,
        },
    )

    assert response.status_code == HTTP_STATUS_BAD_REQUEST
    annotations = extend_track_tests._track_annotations(session=db_session, setup=setup)
    assert [a.seq_number for a in annotations] == [1]


def test_extend_sequence_track__wrong_dataset(test_client: TestClient, db_session: Session) -> None:
    setup = extend_track_tests._create_track(session=db_session, tick_count=3, covered=[1])

    response = test_client.post(
        f"/datasets/{uuid.uuid4()}/mcap-sequences/"
        f"{setup.fixture.sample_id}/tracks/{setup.track_id}/extend",
        json={
            "annotation_source_id": str(setup.source_id),
            "start_seq_number": 0,
            "end_seq_number": 2,
        },
    )

    assert response.status_code == HTTP_STATUS_NOT_FOUND
    annotations = extend_track_tests._track_annotations(session=db_session, setup=setup)
    assert [a.seq_number for a in annotations] == [1]
