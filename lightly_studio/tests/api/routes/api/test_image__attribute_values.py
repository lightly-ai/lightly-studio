"""Tests for the attribute values in the image responses."""

from __future__ import annotations

from datetime import datetime, timezone

import sqlalchemy
from fastapi.testclient import TestClient
from pytest_mock import MockerFixture
from sqlmodel import Session

from lightly_studio.models.attribute import (
    AttributeOptionTable,
    AttributeTable,
    AttributeValueTable,
)
from tests.helpers_resolvers import (
    create_annotation,
    create_annotation_label,
    create_collection,
    create_image,
)


def test_image_details(db_session: Session, test_client: TestClient) -> None:
    dataset = create_collection(session=db_session)
    label = create_annotation_label(session=db_session, root_collection_id=dataset.collection_id)
    image = create_image(session=db_session, collection_id=dataset.collection_id)
    with_values = create_annotation(
        session=db_session,
        collection_id=dataset.collection_id,
        sample_id=image.sample_id,
        annotation_label_id=label.annotation_label_id,
    )
    without_values = create_annotation(
        session=db_session,
        collection_id=dataset.collection_id,
        sample_id=image.sample_id,
        annotation_label_id=label.annotation_label_id,
    )
    # `visibility` is created first, but inserted last.
    parked = AttributeTable(
        dataset_id=dataset.dataset_id,
        name="parked",
        created_at=datetime(2026, 1, 2, tzinfo=timezone.utc),
    )
    visibility = AttributeTable(
        dataset_id=dataset.dataset_id,
        name="visibility",
        created_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
    )
    db_session.add_all([parked, visibility])
    db_session.commit()
    yes = AttributeOptionTable(attribute_id=parked.attribute_id, name="yes", position=0)
    fair = AttributeOptionTable(attribute_id=visibility.attribute_id, name="fair", position=0)
    db_session.add_all([yes, fair])
    db_session.commit()
    db_session.add(
        AttributeValueTable(
            sample_id=with_values.sample_id,
            attribute_id=parked.attribute_id,
            attribute_option_id=yes.attribute_option_id,
        )
    )
    db_session.add(
        AttributeValueTable(
            sample_id=with_values.sample_id,
            attribute_id=visibility.attribute_id,
            attribute_option_id=fair.attribute_option_id,
        )
    )
    db_session.commit()

    response = test_client.get(f"/api/images/{image.sample_id}")

    values = {
        annotation["sample_id"]: annotation["attribute_values"]
        for annotation in response.json()["annotations"]
    }
    assert values == {
        str(with_values.sample_id): [
            {
                "attribute": {"attribute_id": str(visibility.attribute_id), "name": "visibility"},
                "option": {"attribute_option_id": str(fair.attribute_option_id), "name": "fair"},
                "source": "set",
            },
            {
                "attribute": {"attribute_id": str(parked.attribute_id), "name": "parked"},
                "option": {"attribute_option_id": str(yes.attribute_option_id), "name": "yes"},
                "source": "set",
            },
        ],
        str(without_values.sample_id): [],
    }
    assert {
        annotation["sample_id"]: annotation["attribute_values"]
        for annotation in response.json()["sample"]["annotations"]
    } == values


def test_image_details__dataset_without_attributes(
    db_session: Session, test_client: TestClient
) -> None:
    dataset = create_collection(session=db_session)
    label = create_annotation_label(session=db_session, root_collection_id=dataset.collection_id)
    image = create_image(session=db_session, collection_id=dataset.collection_id)
    create_annotation(
        session=db_session,
        collection_id=dataset.collection_id,
        sample_id=image.sample_id,
        annotation_label_id=label.annotation_label_id,
    )

    response = test_client.get(f"/api/images/{image.sample_id}")

    [annotation] = response.json()["annotations"]
    assert annotation["attribute_values"] == []


def test_image_details__no_annotations(db_session: Session, test_client: TestClient) -> None:
    dataset = create_collection(session=db_session)
    image = create_image(session=db_session, collection_id=dataset.collection_id)

    response = test_client.get(f"/api/images/{image.sample_id}")

    assert response.json()["annotations"] == []


def test_image_list__no_attribute_values(
    db_session: Session, test_client: TestClient, mocker: MockerFixture
) -> None:
    dataset = create_collection(session=db_session)
    label = create_annotation_label(session=db_session, root_collection_id=dataset.collection_id)
    image = create_image(session=db_session, collection_id=dataset.collection_id)
    create_annotation(
        session=db_session,
        collection_id=dataset.collection_id,
        sample_id=image.sample_id,
        annotation_label_id=label.annotation_label_id,
    )
    db_session.add(AttributeTable(dataset_id=dataset.dataset_id, name="parked"))
    db_session.commit()

    listener = mocker.Mock()
    engine = db_session.get_bind()
    sqlalchemy.event.listen(engine, "before_cursor_execute", listener)
    try:
        response = test_client.post(
            f"/api/collections/{dataset.collection_id}/images/list", json={}
        )
    finally:
        sqlalchemy.event.remove(engine, "before_cursor_execute", listener)

    # The third argument of the listener is the SQL statement.
    assert not [call for call in listener.call_args_list if "attribute" in call.args[2]]
    assert response.json()["data"][0]["annotations"][0]["attribute_values"] is None
