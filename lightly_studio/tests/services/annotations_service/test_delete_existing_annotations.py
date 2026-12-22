from __future__ import annotations

from uuid import UUID

from sqlmodel import Session

from lightly_studio.resolvers import annotation_resolver, caption_resolver
from lightly_studio.services import annotations_service
from lightly_studio.write_recorder.action_type import ActionType
from lightly_studio.write_recorder.entity_type import EntityType
from tests.helpers_resolvers import (
    create_annotation,
    create_annotation_label,
    create_caption,
    create_collection,
    create_image,
)
from tests.write_recorder.helpers import ListRecorder


def test_delete_existing_annotations(db_session: Session, list_recorder: ListRecorder) -> None:
    collection_id = create_collection(session=db_session).collection_id
    image = create_image(session=db_session, collection_id=collection_id)
    label = create_annotation_label(session=db_session, root_collection_id=collection_id)
    annotation = create_annotation(
        session=db_session,
        collection_id=collection_id,
        sample_id=image.sample_id,
        annotation_label_id=label.annotation_label_id,
    )
    annotation_id = annotation.sample_id
    caption_id = create_caption(
        session=db_session,
        collection_id=annotation.annotation_collection_id,
        parent_sample_id=annotation_id,
    ).sample_id
    missing_id = UUID("00000000-0000-0000-0000-000000000001")

    deleted_count = annotations_service.delete_existing_annotations(
        session=db_session, annotation_ids=[annotation_id, missing_id]
    )

    assert deleted_count == 1
    assert annotation_resolver.get_by_ids(session=db_session, annotation_ids=[annotation_id]) == []
    assert caption_resolver.get_by_ids(session=db_session, sample_ids=[caption_id]) == []
    [action] = list_recorder.actions
    assert action.action_type == ActionType.ANNOTATION_DELETE
    assert action.deleted_ids == {
        EntityType.ANNOTATION: {annotation_id, missing_id},
        EntityType.CAPTION: {caption_id},
    }


def test_delete_existing_annotations__keeps_captions_of_other_samples(
    db_session: Session, list_recorder: ListRecorder
) -> None:
    collection_id = create_collection(session=db_session).collection_id
    image = create_image(session=db_session, collection_id=collection_id)
    caption_id = create_caption(
        session=db_session, collection_id=collection_id, parent_sample_id=image.sample_id
    ).sample_id

    annotations_service.delete_existing_annotations(
        session=db_session, annotation_ids=[image.sample_id]
    )

    assert len(caption_resolver.get_by_ids(session=db_session, sample_ids=[caption_id])) == 1
    [action] = list_recorder.actions
    assert EntityType.CAPTION not in action.deleted_ids
