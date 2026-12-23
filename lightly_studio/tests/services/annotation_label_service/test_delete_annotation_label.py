from __future__ import annotations

from uuid import UUID

import pytest
from sqlmodel import Session

from lightly_studio.errors import NotFoundError
from lightly_studio.resolvers import annotation_label_resolver, annotation_resolver
from lightly_studio.services import annotation_label_service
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


def test_delete_annotation_label(db_session: Session, list_recorder: ListRecorder) -> None:
    collection_id = create_collection(session=db_session).collection_id
    image = create_image(session=db_session, collection_id=collection_id)
    cat_id = create_annotation_label(
        session=db_session, root_collection_id=collection_id, label_name="cat"
    ).annotation_label_id
    dog_id = create_annotation_label(
        session=db_session, root_collection_id=collection_id, label_name="dog"
    ).annotation_label_id
    cat = create_annotation(
        session=db_session,
        collection_id=collection_id,
        sample_id=image.sample_id,
        annotation_label_id=cat_id,
    )
    dog = create_annotation(
        session=db_session,
        collection_id=collection_id,
        sample_id=image.sample_id,
        annotation_label_id=dog_id,
    )
    cat_annotation_id, dog_annotation_id = cat.sample_id, dog.sample_id
    caption_id = create_caption(
        session=db_session,
        collection_id=cat.annotation_collection_id,
        parent_sample_id=cat_annotation_id,
    ).sample_id

    annotation_label_service.delete_annotation_label(session=db_session, label_id=cat_id)

    assert annotation_label_resolver.get_by_id(session=db_session, label_id=cat_id) is None
    remaining = annotation_resolver.get_all(session=db_session).annotations
    assert [annotation.sample_id for annotation in remaining] == [dog_annotation_id]
    [action] = list_recorder.actions
    assert action.action_type == ActionType.ANNOTATION_DELETE_CLASS
    assert action.deleted_ids == {
        EntityType.ANNOTATION: {cat_annotation_id},
        EntityType.CAPTION: {caption_id},
    }


def test_delete_annotation_label__missing_label_records_nothing(
    db_session: Session, list_recorder: ListRecorder
) -> None:
    with pytest.raises(NotFoundError, match=r"Annotation class 0{8}-.* not found\."):
        annotation_label_service.delete_annotation_label(
            session=db_session, label_id=UUID("00000000-0000-0000-0000-000000000001")
        )

    assert list_recorder.actions == []
