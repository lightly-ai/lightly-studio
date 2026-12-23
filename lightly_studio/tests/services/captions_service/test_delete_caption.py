from __future__ import annotations

from uuid import UUID

import pytest
from sqlmodel import Session

from lightly_studio.errors import NotFoundError
from lightly_studio.resolvers import caption_resolver
from lightly_studio.services import captions_service
from lightly_studio.write_recorder.action_type import ActionType
from lightly_studio.write_recorder.entity_type import EntityType
from tests.helpers_resolvers import create_caption, create_collection, create_image
from tests.write_recorder.helpers import ListRecorder


def test_delete_caption(db_session: Session, list_recorder: ListRecorder) -> None:
    collection_id = create_collection(session=db_session).collection_id
    image = create_image(session=db_session, collection_id=collection_id)
    caption_id = create_caption(
        session=db_session, collection_id=collection_id, parent_sample_id=image.sample_id
    ).sample_id

    captions_service.delete_caption(session=db_session, caption_id=caption_id)

    assert caption_resolver.get_by_ids(session=db_session, sample_ids=[caption_id]) == []
    [action] = list_recorder.actions
    assert action.action_type == ActionType.CAPTION_DELETE
    assert action.deleted_ids == {EntityType.CAPTION: {caption_id}}


def test_delete_caption__missing_caption_records_nothing(
    db_session: Session, list_recorder: ListRecorder
) -> None:
    with pytest.raises(NotFoundError, match="not found"):
        captions_service.delete_caption(
            session=db_session, caption_id=UUID("00000000-0000-0000-0000-000000000001")
        )

    assert list_recorder.actions == []
