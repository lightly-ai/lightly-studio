from __future__ import annotations

from uuid import UUID

from fastapi.testclient import TestClient

from lightly_studio.api.routes.api.status import HTTP_STATUS_OK
from lightly_studio.write_recorder.action_type import ActionType
from lightly_studio.write_recorder.entity_type import EntityType
from tests.conftest import AnnotationsTestData
from tests.write_recorder.helpers import ListRecorder


def test_update_annotations_labels(
    collection_id: UUID,
    test_client: TestClient,
    annotations_test_data: AnnotationsTestData,
) -> None:
    annotation = annotations_test_data.annotations[1]
    annotation_id = annotation.sample_id
    label = annotations_test_data.annotation_labels[1]

    # Update the annotation class using the service
    response = test_client.put(
        f"/api/collections/{collection_id!s}/annotations",
        json=[
            {
                "annotation_id": str(annotation_id),
                "collection_id": str(collection_id),
                "label_name": label.annotation_label_name,
            }
        ],
    )

    assert response.status_code == HTTP_STATUS_OK
    result = response.json()
    assert result[0]["sample_id"] == str(annotation_id)
    assert result[0]["annotation_label_id"] == str(label.annotation_label_id)


def test_update_annotations_labels__names_the_annotation(
    collection_id: UUID,
    test_client: TestClient,
    annotations_test_data: AnnotationsTestData,
    list_recorder: ListRecorder,
) -> None:
    annotation_id = annotations_test_data.annotations[1].sample_id

    response = test_client.put(
        f"/api/collections/{collection_id!s}/annotations",
        json=[
            {
                "annotation_id": str(annotation_id),
                "collection_id": str(collection_id),
                "label_name": annotations_test_data.annotation_labels[1].annotation_label_name,
            }
        ],
    )

    assert response.status_code == HTTP_STATUS_OK
    [action] = list_recorder.actions
    assert action.action_type == ActionType.ANNOTATION_UPDATE_CLASS
    assert action.changed_ids == {EntityType.ANNOTATION: {annotation_id}}
