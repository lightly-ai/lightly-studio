"""Tests for the MCAP sequence track quality route."""

from __future__ import annotations

from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from sqlmodel import Session

from lightly_studio.api.routes.api.status import HTTP_STATUS_NOT_FOUND, HTTP_STATUS_OK
from lightly_studio.resolvers import sequence_resolver
from tests.services.object_track_service import helpers

_SECONDS: list[int | None] = [0, 1_000_000_000, 2_000_000_000]


def test_get_track_quality(test_client: TestClient, db_session: Session) -> None:
    scene = helpers.create_scene(session=db_session)
    ticks = helpers.add_sequence(session=db_session, scene=scene, timestamps=_SECONDS)
    track = helpers.create_track(session=db_session, scene=scene, number=1)
    for tick_id, px in zip(ticks, [0.0, 1.0, 2.0]):
        helpers.add_cuboid(session=db_session, scene=scene, tick_id=tick_id, track=track, px=px)
    sequence_id = _sequence_id(session=db_session, tick_id=ticks[0])

    response = test_client.get(
        f"/datasets/{scene.dataset_id}/mcap-sequences/{sequence_id}/track-quality"
    )

    assert response.status_code == HTTP_STATUS_OK
    assert len(response.json()["tracks"]) == 1


def test_get_track_quality__not_found(test_client: TestClient) -> None:
    response = test_client.get(f"/datasets/{uuid4()}/mcap-sequences/{uuid4()}/track-quality")

    assert response.status_code == HTTP_STATUS_NOT_FOUND


def _sequence_id(session: Session, tick_id: UUID) -> UUID:
    link = sequence_resolver.get_links_by_sample_ids(session=session, sample_ids={tick_id})[tick_id]
    return link.sequence_sample_id
