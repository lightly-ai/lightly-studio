"""Tests for the attribute values in the annotation responses."""

from __future__ import annotations

import sqlalchemy
from fastapi.testclient import TestClient
from pytest_mock import MockerFixture
from sqlmodel import Session

from lightly_studio.models.attribute import (
    AttributeOptionTable,
    AttributeTable,
    AttributeValueTable,
)
from lightly_studio.models.collection import SampleType
from tests.helpers_resolvers import (
    create_annotation,
    create_annotation_label,
    create_collection,
    create_image,
)
from tests.resolvers.video.helpers import VideoStub, create_video_with_frames


def test_annotation_details(db_session: Session, test_client: TestClient) -> None:
    dataset = create_collection(session=db_session)
    label = create_annotation_label(session=db_session, root_collection_id=dataset.collection_id)
    image = create_image(session=db_session, collection_id=dataset.collection_id)
    annotation = create_annotation(
        session=db_session,
        collection_id=dataset.collection_id,
        sample_id=image.sample_id,
        annotation_label_id=label.annotation_label_id,
    )
    parked = AttributeTable(dataset_id=dataset.dataset_id, name="parked")
    db_session.add(parked)
    db_session.commit()
    yes = AttributeOptionTable(attribute_id=parked.attribute_id, name="yes", position=0)
    db_session.add(yes)
    db_session.commit()
    db_session.add(
        AttributeValueTable(
            sample_id=annotation.sample_id,
            attribute_id=parked.attribute_id,
            attribute_option_id=yes.attribute_option_id,
        )
    )
    db_session.commit()
    annotations_url = f"/api/collections/{dataset.collection_id}/annotations"

    response = test_client.get(f"{annotations_url}/{annotation.sample_id}")
    payload_response = test_client.get(f"{annotations_url}/payload/{annotation.sample_id}")

    expected_values = [
        {
            "attribute": {"attribute_id": str(parked.attribute_id), "name": "parked"},
            "option": {"attribute_option_id": str(yes.attribute_option_id), "name": "yes"},
            "source": "set",
        }
    ]
    assert response.json()["attribute_values"] == expected_values
    assert payload_response.json()["annotation"]["attribute_values"] == expected_values


def test_annotation_list__no_attribute_values(
    db_session: Session, test_client: TestClient, mocker: MockerFixture
) -> None:
    dataset = create_collection(session=db_session, sample_type=SampleType.VIDEO)
    label = create_annotation_label(session=db_session, root_collection_id=dataset.collection_id)
    # The video has 1 frame.
    video = create_video_with_frames(
        session=db_session,
        collection_id=dataset.collection_id,
        video=VideoStub(duration_s=1.0, fps=1.0),
    )
    annotation = create_annotation(
        session=db_session,
        collection_id=video.video_frames_collection_id,
        sample_id=video.frame_sample_ids[0],
        annotation_label_id=label.annotation_label_id,
    )
    db_session.add(AttributeTable(dataset_id=dataset.dataset_id, name="parked"))
    db_session.commit()
    annotations_url = f"/api/collections/{annotation.sample.collection_id}/annotations"

    listener = mocker.Mock()
    engine = db_session.get_bind()
    sqlalchemy.event.listen(engine, "before_cursor_execute", listener)
    try:
        annotations = test_client.get(annotations_url)
        payloads = test_client.post(
            f"{annotations_url}/payload", json={"pagination": {"offset": 0, "limit": 10}}
        )
    finally:
        sqlalchemy.event.remove(engine, "before_cursor_execute", listener)

    # The third argument of the listener is the SQL statement.
    assert not [call for call in listener.call_args_list if "attribute" in call.args[2]]
    assert annotations.json()["data"][0]["attribute_values"] is None
    assert payloads.json()["data"][0]["annotation"]["attribute_values"] is None
