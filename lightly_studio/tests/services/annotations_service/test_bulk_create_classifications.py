from __future__ import annotations

from sqlmodel import Session, select

from lightly_studio.models.sample import SampleTable
from lightly_studio.services import annotations_service
from lightly_studio.write_recorder.action_type import ActionType
from lightly_studio.write_recorder.entity_type import EntityType
from tests.helpers_resolvers import ImageStub, create_collection, create_images
from tests.write_recorder.helpers import ListRecorder


def test_bulk_create_classifications(db_session: Session, list_recorder: ListRecorder) -> None:
    collection_id = create_collection(session=db_session).collection_id
    create_images(
        db_session=db_session,
        collection_id=collection_id,
        images=[ImageStub(path="a.png"), ImageStub(path="b.png")],
    )

    result = annotations_service.bulk_create_classifications(
        session=db_session,
        parent_collection_id=collection_id,
        parent_sample_ids_query=select(SampleTable.sample_id).where(
            SampleTable.collection_id == collection_id
        ),
        class_name="dog",
        annotation_collection_name="gt",
    )

    assert result.created_count == 2
    [action] = list_recorder.actions
    assert action.action_type == ActionType.ANNOTATION_CREATE
    assert action.created_ids == {EntityType.ANNOTATION: set(result.created_annotation_ids)}
