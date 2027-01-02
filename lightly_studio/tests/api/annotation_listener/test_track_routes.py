"""Tests that the object track routes tell the annotation listener."""

from __future__ import annotations

from typing import Any

from fastapi.testclient import TestClient
from httpx import Response
from pytest_mock import MockerFixture
from sqlmodel import Session

from lightly_studio.api import app as app_module
from lightly_studio.api.routes.api.status import HTTP_STATUS_OK
from lightly_studio.database import db_manager
from lightly_studio.models.annotation.object_track import ObjectTrackCreate
from lightly_studio.resolvers import (
    annotation_resolver,
    collection_resolver,
    object_track_resolver,
)
from tests.api.annotation_listener import helpers
from tests.api.annotation_listener.helpers import FakeListener
from tests.services.recording_service import sequence_track_helpers, track_dimensions_helpers


def test_listener__set_parent_track(
    client: TestClient, db_session: Session, listener: FakeListener
) -> None:
    collection_id, image_id, annotation_id = helpers.create_box(session=db_session)
    collection = collection_resolver.get_by_id(session=db_session, collection_id=collection_id)
    assert collection is not None
    track_id, parent_track_id = object_track_resolver.create_many(
        session=db_session,
        tracks=[
            ObjectTrackCreate(object_track_number=1, dataset_id=collection.dataset_id),
            ObjectTrackCreate(object_track_number=2, dataset_id=collection.dataset_id),
        ],
    )
    object_track_resolver.add_annotation_to_object_track(
        session=db_session, annotation_id=annotation_id, object_track_id=track_id
    )

    response = client.patch(
        f"/api/datasets/{collection.dataset_id}/tracks/{track_id}",
        json={"parent_object_track_id": str(parent_track_id)},
    )

    assert response.status_code == HTTP_STATUS_OK
    assert listener.calls == [{image_id}]


def test_listener__set_parent_track__unchanged_parent(
    client: TestClient, db_session: Session, listener: FakeListener
) -> None:
    collection_id, _, annotation_id = helpers.create_box(session=db_session)
    collection = collection_resolver.get_by_id(session=db_session, collection_id=collection_id)
    assert collection is not None
    track_id = object_track_resolver.create_many(
        session=db_session,
        tracks=[ObjectTrackCreate(object_track_number=1, dataset_id=collection.dataset_id)],
    )[0]
    object_track_resolver.add_annotation_to_object_track(
        session=db_session, annotation_id=annotation_id, object_track_id=track_id
    )

    response = client.patch(
        f"/api/datasets/{collection.dataset_id}/tracks/{track_id}",
        json={"parent_object_track_id": None},
    )

    assert response.status_code == HTTP_STATUS_OK
    assert listener.calls == []


def test_listener__set_parent_track__descendant(
    client: TestClient, db_session: Session, listener: FakeListener
) -> None:
    collection_id, image_id, annotation_id = helpers.create_box(session=db_session)
    child_image_id, child_annotation_id = helpers.add_box(
        session=db_session, collection_id=collection_id, file_path_abs="/b.png", label_name="bird"
    )
    collection = collection_resolver.get_by_id(session=db_session, collection_id=collection_id)
    assert collection is not None
    track_id, parent_track_id = object_track_resolver.create_many(
        session=db_session,
        tracks=[
            ObjectTrackCreate(object_track_number=1, dataset_id=collection.dataset_id),
            ObjectTrackCreate(object_track_number=2, dataset_id=collection.dataset_id),
        ],
    )
    child_track_id = object_track_resolver.create_many(
        session=db_session,
        tracks=[
            ObjectTrackCreate(
                object_track_number=3,
                dataset_id=collection.dataset_id,
                parent_object_track_id=track_id,
            )
        ],
    )[0]
    object_track_resolver.add_annotation_to_object_track(
        session=db_session, annotation_id=annotation_id, object_track_id=track_id
    )
    object_track_resolver.add_annotation_to_object_track(
        session=db_session, annotation_id=child_annotation_id, object_track_id=child_track_id
    )

    response = client.patch(
        f"/api/datasets/{collection.dataset_id}/tracks/{track_id}",
        json={"parent_object_track_id": str(parent_track_id)},
    )

    assert response.status_code == HTTP_STATUS_OK
    # The update also moves the box of the child track to a replacement track.
    assert listener.calls == [{image_id, child_image_id}]


def test_listener__start_sequence_track(
    client: TestClient, db_session: Session, listener: FakeListener
) -> None:
    fixture, annotation_ids = sequence_track_helpers.create_sequence_with_cuboids(
        session=db_session
    )
    cuboid = annotation_resolver.get_by_id(session=db_session, annotation_id=annotation_ids[0])
    assert cuboid is not None
    tick_id = cuboid.parent_sample_id

    response = client.post(
        f"/datasets/{fixture.sequence_collection.dataset_id}/mcap-sequences/"
        f"{fixture.sample_id}/tracks",
        json={"annotation_id": str(annotation_ids[0])},
    )

    assert response.status_code == HTTP_STATUS_OK
    assert listener.calls == [{tick_id}]


def test_listener__extend_sequence_track(
    client: TestClient, db_session: Session, listener: FakeListener
) -> None:
    setup = sequence_track_helpers.create_track(session=db_session, tick_count=3, covered=[0, 1])

    response = client.post(
        f"/datasets/{setup.fixture.sequence_collection.dataset_id}/mcap-sequences/"
        f"{setup.fixture.sample_id}/tracks/{setup.track_id}/extend",
        json={
            "annotation_source_id": str(setup.source_id),
            "start_seq_number": 1,
            "end_seq_number": 2,
        },
    )

    assert response.status_code == HTTP_STATUS_OK
    # The tick 0 cuboid is deleted, the tick 2 cuboid is created.
    assert listener.calls == [set(helpers.tick_ids(session=db_session, setup=setup))]


def test_listener__delete_sequence_track(
    client: TestClient, db_session: Session, listener: FakeListener
) -> None:
    setup = sequence_track_helpers.create_track(session=db_session, tick_count=3, covered=[0, 1])
    tick_ids = helpers.tick_ids(session=db_session, setup=setup)

    response = client.delete(
        f"/datasets/{setup.fixture.sequence_collection.dataset_id}/mcap-sequences/"
        f"{setup.fixture.sample_id}/tracks/{setup.track_id}",
        params={"annotation_source_id": str(setup.source_id)},
    )

    assert response.status_code == HTTP_STATUS_OK
    assert listener.calls == [{tick_ids[0], tick_ids[1]}]


def test_listener__apply_track_dimensions(
    client: TestClient, db_session: Session, listener: FakeListener
) -> None:
    setup = track_dimensions_helpers.create_track(session=db_session)

    response = _apply_track_dimensions(client=client, setup=setup)

    assert response.status_code == HTTP_STATUS_OK
    # The source cuboid of tick 4 keeps its size, tick 3 has no cuboid.
    assert listener.calls == [set(setup.ticks[:3])]


def test_listener__apply_track_dimensions__unchanged(
    client: TestClient, db_session: Session, listener: FakeListener
) -> None:
    setup = track_dimensions_helpers.create_track(session=db_session)
    _apply_track_dimensions(client=client, setup=setup)
    listener.calls.clear()

    response = _apply_track_dimensions(client=client, setup=setup)

    assert response.status_code == HTTP_STATUS_OK
    assert listener.calls == []


def test_listener__restore_track_cuboids(
    client: TestClient, db_session: Session, listener: FakeListener
) -> None:
    setup = track_dimensions_helpers.create_track(session=db_session)
    applied = _apply_track_dimensions(client=client, setup=setup).json()
    listener.calls.clear()

    response = _restore_track_cuboids(client=client, setup=setup, cuboids=applied["before"])

    assert response.status_code == HTTP_STATUS_OK
    # Tick 3 has no cuboid.
    assert listener.calls == [{setup.ticks[0], setup.ticks[1], setup.ticks[2], setup.ticks[4]}]


def test_listener__restore_track_cuboids__nothing_restored(
    client: TestClient, db_session: Session, listener: FakeListener
) -> None:
    setup = track_dimensions_helpers.create_track(session=db_session)

    response = _restore_track_cuboids(client=client, setup=setup, cuboids=[])

    assert response.status_code == HTTP_STATUS_OK
    assert listener.calls == []


def test_default_listener__extend_and_delete_sequence_track_read_no_ticks(
    db_session: Session, mocker: MockerFixture
) -> None:
    app = app_module.create_app()
    app.dependency_overrides[db_manager._session_dependency] = lambda: db_session
    client = TestClient(app)
    setup = sequence_track_helpers.create_track(session=db_session, tick_count=3, covered=[0, 1])
    get_tick_ids = mocker.spy(annotation_resolver, "get_parent_sample_ids_by_object_track_id")
    track_url = (
        f"/datasets/{setup.fixture.sequence_collection.dataset_id}/mcap-sequences/"
        f"{setup.fixture.sample_id}/tracks/{setup.track_id}"
    )

    extended = client.post(
        f"{track_url}/extend",
        json={
            "annotation_source_id": str(setup.source_id),
            "start_seq_number": 1,
            "end_seq_number": 2,
        },
    )
    deleted = client.delete(track_url, params={"annotation_source_id": str(setup.source_id)})

    assert extended.status_code == HTTP_STATUS_OK
    assert deleted.status_code == HTTP_STATUS_OK
    get_tick_ids.assert_not_called()


def _apply_track_dimensions(
    client: TestClient, setup: track_dimensions_helpers.TrackSetup
) -> Response:
    """Applies the size of the tick 4 cuboid to the track of `setup`."""
    response: Response = client.post(
        f"{_track_url(setup=setup)}/apply-dimensions",
        json={
            "source_annotation_id": str(setup.annotation_ids[4]),
            "annotation_source_id": str(setup.source_id),
        },
    )
    return response


def _restore_track_cuboids(
    client: TestClient, setup: track_dimensions_helpers.TrackSetup, cuboids: list[Any]
) -> Response:
    """Writes the cuboid snapshots `cuboids` back to the track of `setup`."""
    response: Response = client.post(
        f"{_track_url(setup=setup)}/restore-cuboids",
        json={"annotation_source_id": str(setup.source_id), "cuboids": cuboids},
    )
    return response


def _track_url(setup: track_dimensions_helpers.TrackSetup) -> str:
    return (
        f"/datasets/{setup.scene.dataset_id}/mcap-sequences/{setup.sequence_id}"
        f"/tracks/{setup.track.object_track_id}"
    )
