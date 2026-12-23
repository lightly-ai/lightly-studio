from __future__ import annotations

from uuid import UUID

import pytest
from sqlmodel import Session

from lightly_studio.resolvers import caption_resolver
from lightly_studio.services import captions_service
from lightly_studio.write_recorder.action_type import ActionType
from lightly_studio.write_recorder.entity_type import EntityType
from tests.helpers_resolvers import create_caption, create_collection, create_image
from tests.write_recorder.helpers import ListRecorder


def test_delete_captions(db_session: Session, list_recorder: ListRecorder) -> None:
    collection_id = create_collection(session=db_session).collection_id
    image = create_image(session=db_session, collection_id=collection_id)
    first_id = create_caption(
        session=db_session, collection_id=collection_id, parent_sample_id=image.sample_id
    ).sample_id
    second_id = create_caption(
        session=db_session, collection_id=collection_id, parent_sample_id=image.sample_id
    ).sample_id

    captions_service.delete_captions(session=db_session, caption_ids=[first_id, second_id])

    assert caption_resolver.get_by_ids(session=db_session, sample_ids=[first_id, second_id]) == []
    [action] = list_recorder.actions
    assert action.action_type == ActionType.CAPTION_DELETE
    assert action.deleted_ids == {EntityType.CAPTION: {first_id, second_id}}


def test_delete_captions__missing_caption_deletes_none(
    db_session: Session, list_recorder: ListRecorder
) -> None:
    collection_id = create_collection(session=db_session).collection_id
    image = create_image(session=db_session, collection_id=collection_id)
    caption_id = create_caption(
        session=db_session, collection_id=collection_id, parent_sample_id=image.sample_id
    ).sample_id
    missing_id = "00000000-0000-0000-0000-000000000001"

    with pytest.raises(ValueError, match=rf"Captions not found: \['{missing_id}'\]"):
        captions_service.delete_captions(
            session=db_session,
            caption_ids=[caption_id, UUID(missing_id)],
        )

    assert len(caption_resolver.get_by_ids(session=db_session, sample_ids=[caption_id])) == 1
    assert list_recorder.actions == []


def test_delete_captions__many_missing_captions_lists_ten(db_session: Session) -> None:
    missing_ids = [UUID(int=number) for number in range(12)]

    with pytest.raises(ValueError, match="12 missing in total") as error:
        captions_service.delete_captions(session=db_session, caption_ids=missing_ids)

    listed_ids = [str(missing_id) for missing_id in missing_ids[:10]]
    assert str(error.value) == f"Captions not found: {listed_ids} (12 missing in total)."


def test_delete_captions__no_captions_records_nothing(
    db_session: Session, list_recorder: ListRecorder
) -> None:
    captions_service.delete_captions(session=db_session, caption_ids=[])

    assert list_recorder.actions == []
