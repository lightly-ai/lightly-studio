from __future__ import annotations

from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from lightly_studio.api.app import app
from lightly_studio.api.dependencies import authorization
from lightly_studio.api.routes.api.status import (
    HTTP_STATUS_BAD_REQUEST,
    HTTP_STATUS_CONFLICT,
    HTTP_STATUS_CREATED,
    HTTP_STATUS_FORBIDDEN,
    HTTP_STATUS_NOT_FOUND,
    HTTP_STATUS_OK,
)
from lightly_studio.models.annotation.annotation_base import AnnotationBaseTable
from lightly_studio.models.caption import CaptionTable
from lightly_studio.resolvers import annotation_resolver, caption_resolver
from tests.api.dependencies import helpers
from tests.helpers_resolvers import (
    ImageStub,
    create_annotation,
    create_annotation_label,
    create_caption,
    create_collection,
    create_image,
    create_images,
)


@pytest.mark.postgres_only  # Deep copying is enterprise-only (PostgreSQL-backed).
def test_deep_copy__success(test_client: TestClient, db_session: Session) -> None:
    """Test successful deep copy of a collection."""
    collection = create_collection(session=db_session, collection_name="original")
    image = create_image(session=db_session, collection_id=collection.collection_id)
    label = create_annotation_label(session=db_session, root_collection_id=collection.collection_id)
    annotation = create_annotation(
        session=db_session,
        collection_id=collection.collection_id,
        sample_id=image.sample_id,
        annotation_label_id=label.annotation_label_id,
    )
    caption = create_caption(
        session=db_session,
        collection_id=collection.collection_id,
        parent_sample_id=image.sample_id,
        text="a cat",
    )

    response = test_client.post(
        f"/api/collections/{collection.collection_id}/deep-copy",
        json={"copy_name": "copied"},
    )

    assert response.status_code == HTTP_STATUS_CREATED
    response_data = response.json()
    assert "collection_id" in response_data
    # Verify the new collection ID is different
    assert response_data["collection_id"] != str(collection.collection_id)
    # The copy has its own annotation and caption.
    annotation_ids = db_session.exec(select(AnnotationBaseTable.sample_id)).all()
    assert len(annotation_ids) == 2
    assert annotation.sample_id in annotation_ids
    caption_texts = db_session.exec(select(CaptionTable.text)).all()
    assert caption_texts == ["a cat", "a cat"]
    assert caption_resolver.get_by_ids(session=db_session, sample_ids=[caption.sample_id])


def test_deep_copy__not_found(test_client: TestClient) -> None:
    """Test deep copy returns 404 for non-existent collection."""
    non_existent_id = uuid4()

    response = test_client.post(
        f"/api/collections/{non_existent_id}/deep-copy",
        json={"copy_name": "copied"},
    )

    assert response.status_code == HTTP_STATUS_NOT_FOUND
    assert response.json()["detail"] == f"Collection with ID {non_existent_id} not found."


def test_deep_copy__name_conflict(test_client: TestClient, db_session: Session) -> None:
    """Test deep copy returns 409 when name already exists."""
    create_collection(session=db_session, collection_name="original")
    create_collection(session=db_session, collection_name="existing_name")

    original = create_collection(session=db_session, collection_name="to_copy")

    response = test_client.post(
        f"/api/collections/{original.collection_id}/deep-copy",
        json={"copy_name": "existing_name"},
    )

    assert response.status_code == HTTP_STATUS_CONFLICT
    assert response.json()["detail"] == "A collection with name 'existing_name' already exists."


def test_deep_copy__not_root_collection(test_client: TestClient, db_session: Session) -> None:
    """Test deep_copy returns 400 for non-root collections."""
    root = create_collection(session=db_session, collection_name="root")
    child = create_collection(
        session=db_session,
        collection_name="child",
        parent_collection_id=root.collection_id,
    )

    response = test_client.post(
        f"/api/collections/{child.collection_id}/deep-copy",
        json={"copy_name": "existing_name"},
    )

    assert response.status_code == HTTP_STATUS_BAD_REQUEST
    assert response.json()["error"] == "Only root collections can be deep copied."


@pytest.mark.postgres_only  # Deleting a dataset is enterprise-only (PostgreSQL-backed).
def test_delete_dataset__success(test_client: TestClient, db_session: Session) -> None:
    """Test successful deletion of a dataset and all related data."""
    collection_id = create_collection(session=db_session, collection_name="to_delete").collection_id
    images = create_images(
        db_session=db_session,
        collection_id=collection_id,
        images=[ImageStub(path="/a.png"), ImageStub(path="/b.png")],
    )
    label = create_annotation_label(session=db_session, root_collection_id=collection_id)
    annotation_id = create_annotation(
        session=db_session,
        collection_id=collection_id,
        sample_id=images[0].sample_id,
        annotation_label_id=label.annotation_label_id,
    ).sample_id
    caption_id = create_caption(
        session=db_session, collection_id=collection_id, parent_sample_id=images[0].sample_id
    ).sample_id

    response = test_client.delete(f"/api/collections/{collection_id}/delete-dataset")

    assert response.status_code == HTTP_STATUS_OK
    assert response.json() == {"status": "deleted"}

    # Verify the collection is deleted
    response = test_client.get(f"/api/collections/{collection_id}")
    assert response.status_code == HTTP_STATUS_NOT_FOUND
    assert annotation_resolver.get_by_id(session=db_session, annotation_id=annotation_id) is None
    assert caption_resolver.get_by_ids(session=db_session, sample_ids=[caption_id]) == []


def test_delete_dataset__forbidden(test_client: TestClient, db_session: Session) -> None:
    """Deleting a dataset needs the dataset.delete action. The policy decides."""
    collection_id = create_collection(session=db_session, collection_name="kept").collection_id
    app.dependency_overrides[authorization.get_policy] = helpers.get_deny_all_policy

    response = test_client.delete(f"/api/collections/{collection_id}/delete-dataset")

    assert response.status_code == HTTP_STATUS_FORBIDDEN
    assert response.json() == {"error": "The action 'dataset.delete' is not allowed."}


def test_delete_dataset__not_found(test_client: TestClient) -> None:
    """Test delete_dataset returns 404 for non-existent collection."""
    non_existent_id = uuid4()

    response = test_client.delete(f"/api/collections/{non_existent_id}/delete-dataset")

    assert response.status_code == HTTP_STATUS_NOT_FOUND
    assert response.json()["detail"] == f"Collection with ID {non_existent_id} not found."


def test_delete_dataset__not_root_collection(test_client: TestClient, db_session: Session) -> None:
    """Test delete_dataset returns 400 for non-root collections."""
    root = create_collection(session=db_session, collection_name="root")
    child = create_collection(
        session=db_session,
        collection_name="child",
        parent_collection_id=root.collection_id,
    )

    response = test_client.delete(f"/api/collections/{child.collection_id}/delete-dataset")

    assert response.status_code == HTTP_STATUS_BAD_REQUEST
    assert response.json()["error"] == "Only root collections can be deleted."
