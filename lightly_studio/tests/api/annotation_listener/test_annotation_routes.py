"""Tests that the annotation routes tell the annotation listener."""

from __future__ import annotations

from collections.abc import Collection
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from sqlmodel import Session

from lightly_studio.api import app as app_module
from lightly_studio.api.replaceable import Replaceable
from lightly_studio.api.routes.api.status import (
    HTTP_STATUS_BAD_REQUEST,
    HTTP_STATUS_CREATED,
    HTTP_STATUS_NO_CONTENT,
    HTTP_STATUS_OK,
)
from lightly_studio.database import db_manager
from lightly_studio.models.annotation.annotation_base import AnnotationType
from lightly_studio.resolvers import annotation_resolver
from tests.api.annotation_listener import helpers
from tests.api.annotation_listener.helpers import FakeListener
from tests.helpers_resolvers import (
    create_annotation_label,
    create_collection,
    create_image,
)
from tests.services.recording_service import sequence_track_helpers


class _FailingListener:
    def annotations_changed(self, session: Session, sample_ids: Collection[UUID]) -> None:  # noqa: ARG002
        raise ValueError("listener failed")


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
    _, image_id, annotation_id = helpers.create_box(session=db_session)

    response = client.post(
        f"/api/v1/annotations/{annotation_id}:updateBoundingBox",
        json={"x": 1, "y": 2, "width": 3, "height": 4},
    )

    assert response.status_code == HTTP_STATUS_NO_CONTENT
    assert listener.calls == [{image_id}]


def test_listener__change_class_put(
    client: TestClient, db_session: Session, listener: FakeListener
) -> None:
    collection_id, image_id, annotation_id = helpers.create_box(session=db_session)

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
    collection_id, image_id, annotation_id = helpers.create_box(session=db_session)
    other_image_id, other_annotation_id = helpers.add_box(
        session=db_session, collection_id=collection_id, file_path_abs="/b.png", label_name="bird"
    )
    helpers.add_to_new_track(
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


def test_listener__change_class_put__then_move_to_new_track(
    client: TestClient, db_session: Session, listener: FakeListener
) -> None:
    collection_id, image_id, annotation_id = helpers.create_box(session=db_session)
    other_image_id, other_annotation_id = helpers.add_box(
        session=db_session, collection_id=collection_id, file_path_abs="/b.png", label_name="bird"
    )
    helpers.add_to_new_track(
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
            },
            {
                "annotation_id": str(annotation_id),
                "collection_id": str(collection_id),
                "create_new_track": True,
            },
        ],
    )

    assert response.status_code == HTTP_STATUS_OK
    # The class change still applies to the previous track of the moved box.
    assert listener.calls == [{image_id, other_image_id}]


def test_listener__change_class_put__move_into_track_and_out(
    client: TestClient, db_session: Session, listener: FakeListener
) -> None:
    collection_id, image_id, annotation_id = helpers.create_box(session=db_session)
    track_image_id, track_annotation_id = helpers.add_box(
        session=db_session, collection_id=collection_id, file_path_abs="/b.png", label_name="bird"
    )
    track_id = helpers.add_to_new_track(
        session=db_session, collection_id=collection_id, annotation_ids=[track_annotation_id]
    )

    response = client.put(
        f"/api/collections/{collection_id}/annotations",
        json=[
            {
                "annotation_id": str(annotation_id),
                "collection_id": str(collection_id),
                "label_name": "dog",
                "object_track_id": str(track_id),
            },
            {
                "annotation_id": str(annotation_id),
                "collection_id": str(collection_id),
                "object_track_id": None,
            },
        ],
    )

    assert response.status_code == HTTP_STATUS_OK
    # The class change applies to the track that the box entered and left.
    assert listener.calls == [{image_id, track_image_id}]


def test_listener__delete_v1(
    client: TestClient, db_session: Session, listener: FakeListener
) -> None:
    _, image_id, annotation_id = helpers.create_box(session=db_session)

    response = client.post(
        "/api/v1/annotations:delete", json={"annotation_ids": [str(annotation_id)]}
    )

    assert response.status_code == HTTP_STATUS_NO_CONTENT
    assert listener.calls == [{image_id}]


def test_listener__delete(client: TestClient, db_session: Session, listener: FakeListener) -> None:
    collection_id, image_id, annotation_id = helpers.create_box(session=db_session)

    response = client.delete(f"/api/collections/{collection_id}/annotations/{annotation_id}")

    assert response.status_code == HTTP_STATUS_OK
    assert listener.calls == [{image_id}]


def test_listener__delete__listener_error(db_session: Session) -> None:
    collection_id, _, annotation_id = helpers.create_box(session=db_session)
    app = app_module.create_app(replace=Replaceable(get_annotation_listener=_FailingListener))
    app.dependency_overrides[db_manager._session_dependency] = lambda: db_session
    client = TestClient(app)

    response = client.delete(f"/api/collections/{collection_id}/annotations/{annotation_id}")

    # The app gives status 400 for a `ValueError`, the route gives 404 for a missing annotation.
    assert response.status_code == HTTP_STATUS_BAD_REQUEST


def test_listener__failed_update_put(
    client: TestClient, db_session: Session, listener: FakeListener
) -> None:
    collection_id, _, annotation_id = helpers.create_box(session=db_session)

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
            "cuboid_3d": helpers.CUBOID,
        },
    )

    assert response.status_code == HTTP_STATUS_OK
    assert listener.calls == [{cuboid.parent_sample_id}]


def test_listener__create_cuboid__interpolated_tick(
    client: TestClient, db_session: Session, listener: FakeListener
) -> None:
    setup = sequence_track_helpers.create_track(session=db_session, tick_count=3, covered=[0])
    tick_ids = helpers.tick_ids(session=db_session, setup=setup)
    label_id = helpers.track_label_id(session=db_session, track_id=setup.track_id)

    response = client.post(
        f"/api/collections/{setup.fixture.group_collection.collection_id}/annotations",
        json={
            "annotation_label_id": str(label_id),
            "annotation_type": AnnotationType.CUBOID_3D,
            "annotation_collection_name": "ground_truth",
            "parent_sample_id": str(tick_ids[2]),
            "object_track_id": str(setup.track_id),
            "cuboid_3d": helpers.CUBOID,
        },
    )

    assert response.status_code == HTTP_STATUS_OK
    # The new cuboid on tick 2 interpolates a cuboid on tick 1.
    assert listener.calls == [set(tick_ids)]


def test_listener__bulk_relabel_two_samples(
    client: TestClient, db_session: Session, listener: FakeListener
) -> None:
    collection_id, image_id, annotation_id = helpers.create_box(session=db_session)
    other_image_id, other_annotation_id = helpers.add_box(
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
    collection_id, image_id, annotation_id = helpers.create_box(session=db_session)
    other_image_id, other_annotation_id = helpers.add_box(
        session=db_session, collection_id=collection_id, file_path_abs="/b.png", label_name="bird"
    )
    helpers.add_to_new_track(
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
    collection_id, image_id, annotation_id = helpers.create_box(session=db_session)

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
