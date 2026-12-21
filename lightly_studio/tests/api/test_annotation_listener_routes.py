"""Tests that the routes that write annotations tell the annotation listener."""

from __future__ import annotations

from collections.abc import Callable, Collection
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.dependencies.models import Dependant
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from pytest_mock import MockerFixture
from sqlmodel import Session, col, select

from lightly_studio.api import app as app_module
from lightly_studio.api.dependencies import annotation_listener, authorization
from lightly_studio.api.dependencies.authorization import Action
from lightly_studio.api.replaceable import Replaceable
from lightly_studio.api.routes.api.status import (
    HTTP_STATUS_BAD_REQUEST,
    HTTP_STATUS_CREATED,
    HTTP_STATUS_NO_CONTENT,
    HTTP_STATUS_NOT_FOUND,
    HTTP_STATUS_OK,
)
from lightly_studio.database import db_manager
from lightly_studio.models.annotation.annotation_base import AnnotationBaseTable, AnnotationType
from lightly_studio.models.annotation.object_track import ObjectTrackCreate
from lightly_studio.models.sequence import SampleSequenceLinkTable
from lightly_studio.resolvers import (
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
from tests.services.recording_service import sequence_track_helpers

# The routes that check `Action.ANNOTATION_WRITE` but never write annotations, so they never
# have a sample to tell the listener about.
_ROUTES_WITHOUT_ANNOTATION_WRITES = {
    # Assisted labeling returns previews and saves nothing.
    "POST /api/annotate/interactive",
    "POST /api/annotate/instances",
    "POST /api/annotate/models/predict",
    # Creates object tracks, which have no annotations yet.
    "POST /api/v1/object_tracks:create",
    # Deletes only object tracks that have no annotations.
    "POST /api/v1/object_tracks:deleteEmpty",
}

_CUBOID = {
    "frame_id": "odom",
    "px": 1.0,
    "py": 0.0,
    "pz": 0.5,
    "qx": 0.0,
    "qy": 0.0,
    "qz": 0.0,
    "qw": 1.0,
    "sx": 2.0,
    "sy": 1.0,
    "sz": 1.5,
}


class FakeListener:
    """Records the sample ids of each call."""

    def __init__(self) -> None:
        self.calls: list[set[UUID]] = []

    def annotations_changed(self, session: Session, sample_ids: Collection[UUID]) -> None:  # noqa: ARG002
        self.calls.append(set(sample_ids))


@pytest.fixture
def listener() -> FakeListener:
    return FakeListener()


@pytest.fixture
def client(db_session: Session, listener: FakeListener) -> TestClient:
    app = app_module.create_app(replace=Replaceable(get_annotation_listener=lambda: listener))
    app.dependency_overrides[db_manager._session_dependency] = lambda: db_session
    return TestClient(app)


def test_every_annotation_write_route_depends_on_the_listener() -> None:
    app = app_module.create_app()
    write_routes = {
        f"{method} {route.path}": route
        for route in app.routes
        if isinstance(route, APIRoute) and _checks_annotation_write(dependant=route.dependant)
        for method in route.methods
    }

    without_listener = {
        name
        for name, route in write_routes.items()
        if annotation_listener.get_annotation_listener not in _calls(dependant=route.dependant)
    }

    assert without_listener == _ROUTES_WITHOUT_ANNOTATION_WRITES
    # Guards the walk itself: the app has many annotation write routes.
    assert len(write_routes) > len(_ROUTES_WITHOUT_ANNOTATION_WRITES)


def test_listener__create_box(
    client: TestClient, db_session: Session, listener: FakeListener
) -> None:
    collection_id = create_collection(session=db_session).collection_id
    image = create_image(session=db_session, collection_id=collection_id)
    label = create_annotation_label(session=db_session, root_collection_id=collection_id)

    response = client.post(
        f"/api/collections/{collection_id}/annotations",
        json={
            "annotation_label_id": str(label.annotation_label_id),
            "annotation_type": AnnotationType.OBJECT_DETECTION,
            "parent_sample_id": str(image.sample_id),
            "x": 1,
            "y": 2,
            "width": 3,
            "height": 4,
        },
    )

    assert response.status_code == HTTP_STATUS_OK
    assert listener.calls == [{image.sample_id}]


def test_listener__create_v1(
    client: TestClient, db_session: Session, listener: FakeListener
) -> None:
    collection_id = create_collection(session=db_session).collection_id
    image = create_image(session=db_session, collection_id=collection_id)
    covered = create_image(session=db_session, collection_id=collection_id, file_path_abs="/b.png")
    label = create_annotation_label(session=db_session, root_collection_id=collection_id)

    response = client.post(
        f"/api/v1/collections/{collection_id}/annotations:create",
        json={
            "annotations": [
                {
                    "annotation_label_id": str(label.annotation_label_id),
                    "annotation_type": "object_detection",
                    "parent_sample_id": str(image.sample_id),
                    "x": 1,
                    "y": 2,
                    "width": 3,
                    "height": 4,
                }
            ],
            "covered_sample_ids": [str(covered.sample_id)],
        },
    )

    assert response.status_code == HTTP_STATUS_CREATED
    # A covered sample without a new annotation is not a parent of a written annotation.
    assert listener.calls == [{image.sample_id}]


def test_listener__update_box_v1(
    client: TestClient, db_session: Session, listener: FakeListener
) -> None:
    _, image_id, annotation_id = _create_box(session=db_session)

    response = client.post(
        f"/api/v1/annotations/{annotation_id}:updateBoundingBox",
        json={"x": 1, "y": 2, "width": 3, "height": 4},
    )

    assert response.status_code == HTTP_STATUS_NO_CONTENT
    assert listener.calls == [{image_id}]


def test_listener__change_class_put(
    client: TestClient, db_session: Session, listener: FakeListener
) -> None:
    collection_id, image_id, annotation_id = _create_box(session=db_session)

    response = client.put(
        f"/api/collections/{collection_id}/annotations",
        json=[
            {
                "annotation_id": str(annotation_id),
                "collection_id": str(collection_id),
                "label_name": "dog",
            }
        ],
    )

    assert response.status_code == HTTP_STATUS_OK
    assert listener.calls == [{image_id}]


def test_listener__change_class_put__track_sibling(
    client: TestClient, db_session: Session, listener: FakeListener
) -> None:
    collection_id, image_id, annotation_id = _create_box(session=db_session)
    other_image_id, other_annotation_id = _add_box(
        session=db_session, collection_id=collection_id, file_path_abs="/b.png", label_name="bird"
    )
    _add_to_new_track(
        session=db_session,
        collection_id=collection_id,
        annotation_ids=[annotation_id, other_annotation_id],
    )

    response = client.put(
        f"/api/collections/{collection_id}/annotations",
        json=[
            {
                "annotation_id": str(annotation_id),
                "collection_id": str(collection_id),
                "label_name": "dog",
            }
        ],
    )

    assert response.status_code == HTTP_STATUS_OK
    # The class change of the track also changes the box of the other image.
    assert listener.calls == [{image_id, other_image_id}]


def test_listener__delete_v1(
    client: TestClient, db_session: Session, listener: FakeListener
) -> None:
    _, image_id, annotation_id = _create_box(session=db_session)

    response = client.post(
        "/api/v1/annotations:delete", json={"annotation_ids": [str(annotation_id)]}
    )

    assert response.status_code == HTTP_STATUS_NO_CONTENT
    assert listener.calls == [{image_id}]


def test_listener__delete(client: TestClient, db_session: Session, listener: FakeListener) -> None:
    collection_id, image_id, annotation_id = _create_box(session=db_session)

    response = client.delete(f"/api/collections/{collection_id}/annotations/{annotation_id}")

    assert response.status_code == HTTP_STATUS_OK
    assert listener.calls == [{image_id}]


def test_listener__failed_update_put(
    client: TestClient, db_session: Session, listener: FakeListener
) -> None:
    collection_id, _, annotation_id = _create_box(session=db_session)

    # An update without a changed field fails for an existing annotation.
    response = client.put(
        f"/api/collections/{collection_id}/annotations",
        json=[{"annotation_id": str(annotation_id), "collection_id": str(collection_id)}],
    )

    assert response.status_code == HTTP_STATUS_BAD_REQUEST
    assert listener.calls == []


def test_listener__create_cuboid(
    client: TestClient, db_session: Session, listener: FakeListener
) -> None:
    fixture, annotation_ids = sequence_track_helpers.create_sequence_with_cuboids(
        session=db_session
    )
    cuboid = annotation_resolver.get_by_id(session=db_session, annotation_id=annotation_ids[0])
    assert cuboid is not None

    response = client.post(
        f"/api/collections/{fixture.group_collection.collection_id}/annotations",
        json={
            "annotation_label_id": str(cuboid.annotation_label_id),
            "annotation_type": AnnotationType.CUBOID_3D,
            "parent_sample_id": str(cuboid.parent_sample_id),
            "cuboid_3d": _CUBOID,
        },
    )

    assert response.status_code == HTTP_STATUS_OK
    assert listener.calls == [{cuboid.parent_sample_id}]


def test_listener__create_cuboid__interpolated_tick(
    client: TestClient, db_session: Session, listener: FakeListener
) -> None:
    setup = sequence_track_helpers.create_track(session=db_session, tick_count=3, covered=[0])
    tick_ids = _tick_ids(session=db_session, setup=setup)
    label_id = _track_label_id(session=db_session, track_id=setup.track_id)

    response = client.post(
        f"/api/collections/{setup.fixture.group_collection.collection_id}/annotations",
        json={
            "annotation_label_id": str(label_id),
            "annotation_type": AnnotationType.CUBOID_3D,
            "annotation_collection_name": "ground_truth",
            "parent_sample_id": str(tick_ids[2]),
            "object_track_id": str(setup.track_id),
            "cuboid_3d": _CUBOID,
        },
    )

    assert response.status_code == HTTP_STATUS_OK
    # The new cuboid on tick 2 interpolates a cuboid on tick 1.
    assert listener.calls == [set(tick_ids)]


def test_listener__bulk_relabel_two_samples(
    client: TestClient, db_session: Session, listener: FakeListener
) -> None:
    collection_id, image_id, annotation_id = _create_box(session=db_session)
    other_image_id, other_annotation_id = _add_box(
        session=db_session, collection_id=collection_id, file_path_abs="/b.png", label_name="bird"
    )

    response = client.post(
        f"/api/collections/{collection_id}/annotations/bulk_relabel",
        json={
            "annotation_ids": [str(annotation_id), str(other_annotation_id)],
            "label_name": "dog",
        },
    )

    assert response.status_code == HTTP_STATUS_OK
    assert listener.calls == [{image_id, other_image_id}]


def test_listener__bulk_relabel__track_sibling(
    client: TestClient, db_session: Session, listener: FakeListener
) -> None:
    collection_id, image_id, annotation_id = _create_box(session=db_session)
    other_image_id, other_annotation_id = _add_box(
        session=db_session, collection_id=collection_id, file_path_abs="/b.png", label_name="bird"
    )
    _add_to_new_track(
        session=db_session,
        collection_id=collection_id,
        annotation_ids=[annotation_id, other_annotation_id],
    )

    response = client.post(
        f"/api/collections/{collection_id}/annotations/bulk_relabel",
        json={"annotation_ids": [str(annotation_id)], "label_name": "dog"},
    )

    assert response.status_code == HTTP_STATUS_OK
    assert listener.calls == [{image_id, other_image_id}]


def test_listener__bulk_delete(
    client: TestClient, db_session: Session, listener: FakeListener
) -> None:
    collection_id, image_id, annotation_id = _create_box(session=db_session)

    response = client.post(
        f"/api/collections/{collection_id}/annotations/bulk_delete",
        json={"annotation_ids": [str(annotation_id), str(uuid4())]},
    )

    assert response.status_code == HTTP_STATUS_OK
    assert listener.calls == [{image_id}]


def test_listener__bulk_create_classifications(
    client: TestClient, db_session: Session, listener: FakeListener
) -> None:
    collection_id = create_collection(session=db_session).collection_id
    image = create_image(session=db_session, collection_id=collection_id)

    response = client.post(
        f"/api/collections/{collection_id}/annotations/classifications/bulk_create",
        json={"sample_ids": [str(image.sample_id)], "class_name": "cat"},
    )

    assert response.status_code == HTTP_STATUS_CREATED
    assert listener.calls == [{image.sample_id}]


def test_listener__bulk_create_classifications__nothing_created(
    client: TestClient, db_session: Session, listener: FakeListener
) -> None:
    collection_id = create_collection(session=db_session).collection_id

    response = client.post(
        f"/api/collections/{collection_id}/annotations/classifications/bulk_create",
        json={"sample_ids": [str(uuid4())], "class_name": "cat"},
    )

    assert response.status_code == HTTP_STATUS_CREATED
    assert listener.calls == []


def test_listener__set_parent_track(
    client: TestClient, db_session: Session, listener: FakeListener
) -> None:
    collection_id, image_id, annotation_id = _create_box(session=db_session)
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


def test_listener__set_parent_track__descendant(
    client: TestClient, db_session: Session, listener: FakeListener
) -> None:
    collection_id, image_id, annotation_id = _create_box(session=db_session)
    child_image_id, child_annotation_id = _add_box(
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
    assert listener.calls == [set(_tick_ids(session=db_session, setup=setup))]


def test_listener__delete_sequence_track(
    client: TestClient, db_session: Session, listener: FakeListener
) -> None:
    setup = sequence_track_helpers.create_track(session=db_session, tick_count=3, covered=[0, 1])
    tick_ids = _tick_ids(session=db_session, setup=setup)

    response = client.delete(
        f"/datasets/{setup.fixture.sequence_collection.dataset_id}/mcap-sequences/"
        f"{setup.fixture.sample_id}/tracks/{setup.track_id}",
        params={"annotation_source_id": str(setup.source_id)},
    )

    assert response.status_code == HTTP_STATUS_OK
    assert listener.calls == [{tick_ids[0], tick_ids[1]}]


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


def test_listener__not_called_on_failed_write(
    client: TestClient, db_session: Session, listener: FakeListener
) -> None:
    _, _, annotation_id = _create_box(session=db_session)

    # The unknown ID fails the delete, which then deletes nothing.
    response = client.post(
        "/api/v1/annotations:delete", json={"annotation_ids": [str(annotation_id), str(uuid4())]}
    )

    assert response.status_code == HTTP_STATUS_NOT_FOUND
    assert listener.calls == []
    assert annotation_resolver.get_by_id(session=db_session, annotation_id=annotation_id)


def test_listener__tag_write_not_called(
    client: TestClient, db_session: Session, listener: FakeListener
) -> None:
    collection_id = create_collection(session=db_session).collection_id
    image = create_image(session=db_session, collection_id=collection_id)

    response = client.post(
        f"/api/v1/collections/{collection_id}/tags:add",
        json={"tag_name": "cat", "sample_ids": [str(image.sample_id)]},
    )

    assert response.status_code == HTTP_STATUS_NO_CONTENT
    assert listener.calls == []


def _create_box(session: Session) -> tuple[UUID, UUID, UUID]:
    """Creates an image collection with one boxed image. Returns the collection, image, box ids."""
    collection_id = create_collection(session=session).collection_id
    image_id, annotation_id = _add_box(session=session, collection_id=collection_id)
    return collection_id, image_id, annotation_id


def _add_box(
    session: Session, collection_id: UUID, file_path_abs: str = "/a.png", label_name: str = "cat"
) -> tuple[UUID, UUID]:
    """Adds an image with one box of a new class. Returns the image and box ids."""
    image = create_image(session=session, collection_id=collection_id, file_path_abs=file_path_abs)
    label = create_annotation_label(
        session=session, root_collection_id=collection_id, label_name=label_name
    )
    annotation = create_annotation(
        session=session,
        collection_id=collection_id,
        sample_id=image.sample_id,
        annotation_label_id=label.annotation_label_id,
    )
    return image.sample_id, annotation.sample_id


def _add_to_new_track(session: Session, collection_id: UUID, annotation_ids: list[UUID]) -> None:
    """Adds the annotations to a new object track."""
    collection = collection_resolver.get_by_id(session=session, collection_id=collection_id)
    assert collection is not None
    track_id = object_track_resolver.create_many(
        session=session,
        tracks=[ObjectTrackCreate(object_track_number=1, dataset_id=collection.dataset_id)],
    )[0]
    for annotation_id in annotation_ids:
        object_track_resolver.add_annotation_to_object_track(
            session=session, annotation_id=annotation_id, object_track_id=track_id
        )


def _track_label_id(session: Session, track_id: UUID) -> UUID:
    """Returns the annotation class of the annotations of the track."""
    return session.exec(
        select(AnnotationBaseTable.annotation_label_id).where(
            col(AnnotationBaseTable.object_track_id) == track_id
        )
    ).one()


def _tick_ids(session: Session, setup: sequence_track_helpers.TrackSetup) -> list[UUID]:
    """Returns the sample ids of the ticks of the sequence, by tick number."""
    return list(
        session.exec(
            select(SampleSequenceLinkTable.sample_id)
            .where(SampleSequenceLinkTable.sequence_sample_id == setup.fixture.sample_id)
            .order_by(col(SampleSequenceLinkTable.seq_number))
        ).all()
    )


def _checks_annotation_write(dependant: Dependant) -> bool:
    """Returns True if `dependant` checks `Action.ANNOTATION_WRITE`, also indirectly."""
    for sub_dependant in dependant.dependencies:
        call = sub_dependant.call
        if (
            call is not None
            and getattr(call, "__module__", None) == authorization.__name__
            and call.__qualname__.startswith(f"{authorization.require.__name__}.<locals>.")
            and getattr(call, "action", None) == Action.ANNOTATION_WRITE
        ):
            return True
        if _checks_annotation_write(dependant=sub_dependant):
            return True
    return False


def _calls(dependant: Dependant) -> set[Callable[..., Any]]:
    """Returns the dependency functions of `dependant`, also indirect ones."""
    calls: set[Callable[..., Any]] = set()
    for sub_dependant in dependant.dependencies:
        if sub_dependant.call is not None:
            calls.add(sub_dependant.call)
        calls |= _calls(dependant=sub_dependant)
    return calls
