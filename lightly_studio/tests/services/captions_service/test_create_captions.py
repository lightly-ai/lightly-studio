from __future__ import annotations

from sqlmodel import Session

from lightly_studio.models.caption import CaptionCreate
from lightly_studio.resolvers import caption_resolver
from lightly_studio.services import captions_service
from lightly_studio.write_recorder.action_type import ActionType
from lightly_studio.write_recorder.entity_type import EntityType
from tests.helpers_resolvers import create_collection, create_image
from tests.write_recorder.helpers import ListRecorder


def test_create_captions(db_session: Session, list_recorder: ListRecorder) -> None:
    collection_id = create_collection(session=db_session).collection_id
    image = create_image(session=db_session, collection_id=collection_id)

    caption_ids = captions_service.create_captions(
        session=db_session,
        parent_collection_id=collection_id,
        captions=[
            CaptionCreate(parent_sample_id=image.sample_id, text="a cat"),
            CaptionCreate(parent_sample_id=image.sample_id, text="a dog"),
        ],
    )

    captions = caption_resolver.get_by_ids(session=db_session, sample_ids=caption_ids)
    assert [caption.text for caption in captions] == ["a cat", "a dog"]
    [action] = list_recorder.actions
    assert action.action_type == ActionType.CAPTION_CREATE
    assert action.changed_ids == {}
    assert action.created_ids == {EntityType.CAPTION: set(caption_ids)}


def test_create_captions__no_captions_records_nothing(
    db_session: Session, list_recorder: ListRecorder
) -> None:
    collection_id = create_collection(session=db_session).collection_id

    caption_ids = captions_service.create_captions(
        session=db_session, parent_collection_id=collection_id, captions=[]
    )

    assert caption_ids == []
    assert list_recorder.actions == []
