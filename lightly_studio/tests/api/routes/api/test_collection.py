from __future__ import annotations

from fastapi.testclient import TestClient
from sqlmodel import Session

from lightly_studio.api.routes.api.status import (
    HTTP_STATUS_CONFLICT,
    HTTP_STATUS_NOT_FOUND,
    HTTP_STATUS_OK,
)
from lightly_studio.models.collection import SampleType
from lightly_studio.resolvers import annotation_resolver, collection_resolver
from tests.helpers_resolvers import (
    ImageStub,
    create_collection,
    create_embedding_model,
    create_image,
    create_images,
    create_source_annotations,
)


def test_read_collections(test_client: TestClient, db_session: Session) -> None:
    client = test_client
    collection_id = create_collection(
        session=db_session, collection_name="example_collection"
    ).collection_id

    response = client.get("/api/collections")
    assert response.status_code == HTTP_STATUS_OK

    collections = response.json()
    assert len(collections) == 1
    collection = collections[0]
    assert collection["collection_id"] == str(collection_id)
    assert collection["name"] == "example_collection"


def test_read_collection(test_client: TestClient, db_session: Session) -> None:
    client = test_client
    collection_id = create_collection(
        session=db_session, collection_name="example_collection"
    ).collection_id

    response = client.get(f"/api/collections/{collection_id}")
    assert response.status_code == HTTP_STATUS_OK

    collection = response.json()
    assert collection["collection_id"] == str(collection_id)
    assert collection["name"] == "example_collection"


def test_update_collection(test_client: TestClient, db_session: Session) -> None:
    client = test_client
    collection_id = create_collection(
        session=db_session, collection_name="example_collection"
    ).collection_id

    # Update the collection
    updated_data = {
        "name": "updated_collection",
        "sample_type": "image",
    }

    response = client.put(f"/api/collections/{collection_id}", json=updated_data)
    assert response.status_code == HTTP_STATUS_OK

    collection = response.json()
    assert collection["name"] == "updated_collection"


def test_delete_collection(test_client: TestClient, db_session: Session) -> None:
    client = test_client
    collection_id = create_collection(
        session=db_session, collection_name="example_collection"
    ).collection_id

    # Delete the collection
    response = client.delete(f"/api/collections/{collection_id}")
    assert response.status_code == HTTP_STATUS_OK
    assert response.json() == {"status": "deleted"}

    # Verify the collection is deleted
    response = client.get(f"/api/collections/{collection_id}")
    assert response.status_code == HTTP_STATUS_NOT_FOUND


def test_delete_collection__with_annotations_is_rejected(
    test_client: TestClient, db_session: Session
) -> None:
    # The foreign key of the annotations rejects the delete of their collection.
    collection = create_collection(session=db_session)
    image = create_image(session=db_session, collection_id=collection.collection_id)
    [annotation] = create_source_annotations(
        session=db_session, image=image, source_name="predictions", count=1
    )
    annotation_id = annotation.sample_id

    response = test_client.delete(f"/api/collections/{annotation.annotation_collection_id}")

    assert response.status_code == HTTP_STATUS_CONFLICT
    db_session.rollback()
    assert annotation_resolver.get_by_id(session=db_session, annotation_id=annotation_id)


def test_delete_collection__with_group_component_definition(
    test_client: TestClient, db_session: Session
) -> None:
    client = test_client
    group = create_collection(
        session=db_session, collection_name="group", sample_type=SampleType.GROUP
    )
    components = collection_resolver.create_group_components(
        session=db_session,
        parent_collection_id=group.collection_id,
        components=[("front_camera", SampleType.IMAGE)],
    )
    component_collection_id = components["front_camera"].collection_id

    response = client.delete(f"/api/collections/{component_collection_id}")
    assert response.status_code == HTTP_STATUS_OK
    assert response.json() == {"status": "deleted"}

    response = client.get(f"/api/collections/{component_collection_id}")
    assert response.status_code == HTTP_STATUS_NOT_FOUND


def test_read_root_collection(test_client: TestClient, db_session: Session) -> None:
    client = test_client
    collection_id = create_collection(
        session=db_session, collection_name="example_collection"
    ).collection_id
    create_collection(
        session=db_session, collection_name="child", parent_collection_id=collection_id
    )

    response = client.get(f"/api/collections/{collection_id}/dataset")
    assert response.status_code == HTTP_STATUS_OK

    collection = response.json()
    assert collection["collection_id"] == str(collection_id)
    assert collection["name"] == "example_collection"


def test_read_collection_hierarchy(test_client: TestClient, db_session: Session) -> None:
    """Test collection hierarchy retrieval.

    - A (root)
      - B
        - C
      - D
    """
    client = test_client
    ds_a_id = create_collection(session=db_session, collection_name="root_collection").collection_id
    ds_b_id = create_collection(
        session=db_session, collection_name="child_B", parent_collection_id=ds_a_id
    ).collection_id
    ds_c_id = create_collection(
        session=db_session, collection_name="child_C", parent_collection_id=ds_b_id
    ).collection_id
    ds_d_id = create_collection(
        session=db_session, collection_name="child_D", parent_collection_id=ds_a_id
    ).collection_id
    response = client.get(f"/api/collections/{ds_a_id}/hierarchy")
    assert response.status_code == HTTP_STATUS_OK

    collections = response.json()
    assert len(collections) == 4
    assert collections[0]["collection_id"] == str(ds_a_id)
    assert collections[0]["name"] == "root_collection"
    assert collections[1]["collection_id"] == str(ds_b_id)
    assert collections[1]["name"] == "child_B"
    assert collections[2]["collection_id"] == str(ds_c_id)
    assert collections[2]["name"] == "child_C"
    assert collections[3]["collection_id"] == str(ds_d_id)
    assert collections[3]["name"] == "child_D"


def test_read_collection_hierarchy__multiple_root_collections(
    test_client: TestClient, db_session: Session
) -> None:
    client = test_client
    collection_1_id = create_collection(
        session=db_session, collection_name="example_collection"
    ).collection_id
    collection_2_id = create_collection(
        session=db_session, collection_name="example_collection_2"
    ).collection_id

    response = client.get(f"/api/collections/{collection_1_id}/hierarchy")
    assert response.status_code == HTTP_STATUS_OK
    collections = response.json()
    assert collections[0]["collection_id"] == str(collection_1_id)

    response = client.get(f"/api/collections/{collection_2_id}/hierarchy")
    assert response.status_code == HTTP_STATUS_OK
    collections = response.json()
    assert collections[0]["collection_id"] == str(collection_2_id)


def test_read_collections_overview(test_client: TestClient, db_session: Session) -> None:
    """Test dashboard endpoint returns root collections with correct sample counts."""
    client = test_client

    # Create two root collections.
    collection_with_samples = create_collection(
        session=db_session, collection_name="collection_with_samples", sample_type=SampleType.IMAGE
    )
    collection_without_samples = create_collection(
        session=db_session,
        collection_name="collection_without_samples",
        sample_type=SampleType.VIDEO,
    )

    # Add samples to only one collection.
    create_images(
        db_session=db_session,
        collection_id=collection_with_samples.collection_id,
        images=[ImageStub(path="/path/to/image1.jpg"), ImageStub(path="/path/to/image2.jpg")],
    )

    # Call endpoint and assert length.
    response = client.get("/api/collections/overview")
    assert response.status_code == HTTP_STATUS_OK

    collections_resp = response.json()
    assert len(collections_resp) == 2

    # Verify collection with samples.
    ds_with_samples_resp = next(
        d
        for d in collections_resp
        if d["collection_id"] == str(collection_with_samples.collection_id)
    )
    assert ds_with_samples_resp["total_sample_count"] == 2
    assert ds_with_samples_resp["name"] == "collection_with_samples"
    assert ds_with_samples_resp["sample_type"] == "image"

    # Verify collection without samples.
    ds_without_samples_resp = next(
        d
        for d in collections_resp
        if d["collection_id"] == str(collection_without_samples.collection_id)
    )
    assert ds_without_samples_resp["total_sample_count"] == 0
    assert ds_without_samples_resp["name"] == "collection_without_samples"
    assert ds_without_samples_resp["sample_type"] == "video"


def test_has_embeddings(
    test_client: TestClient,
    db_session: Session,
) -> None:
    col_id = create_collection(session=db_session).collection_id

    # Without a default embedding model, the collection has no embeddings.
    response = test_client.get(f"/api/collections/{col_id!s}/has_embeddings")
    assert response.status_code == HTTP_STATUS_OK
    assert response.json() is False

    # Registering a default embedding model reports the collection has embeddings.
    create_embedding_model(session=db_session, collection_id=col_id, set_as_default=True)

    response = test_client.get(f"/api/collections/{col_id!s}/has_embeddings")
    assert response.status_code == HTTP_STATUS_OK
    assert response.json() is True
