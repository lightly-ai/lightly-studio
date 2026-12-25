from __future__ import annotations

from uuid import UUID

import pytest
from sqlmodel import Session

from lightly_studio.services import captions_service
from lightly_studio.write_recorder.action_type import ActionType
from lightly_studio.write_recorder.entity_type import EntityType
from tests.helpers_resolvers import create_caption, create_collection, create_image
from tests.write_recorder.helpers import ListRecorder


def test_update_caption(db_session: Session, list_recorder: ListRecorder) -> None:
    collection_id = create_collection(session=db_session).collection_id
    image = create_image(session=db_session, collection_id=collection_id)
    caption = create_caption(
        session=db_session,
        collection_id=collection_id,
        parent_sample_id=image.sample_id,
        text="a cat",
    )

    updated = captions_service.update_caption(
        session=db_session,
        caption_id=caption.sample_id,
        text="a dog",
        start_time_s=1.0,
        end_time_s=2.0,
    )

    assert updated.text == "a dog"
    assert updated.temporal_span_details is not None
    assert updated.temporal_span_details.start_time_s == 1.0
    assert updated.temporal_span_details.end_time_s == 2.0
    [action] = list_recorder.actions
    assert action.action_type == ActionType.CAPTION_UPDATE
    assert action.changed_ids == {EntityType.CAPTION: {updated.sample_id}}
    assert action.created_ids == {}


def test_update_caption__missing_caption_records_nothing(
    db_session: Session, list_recorder: ListRecorder
) -> None:
    with pytest.raises(ValueError, match="not found"):
        captions_service.update_caption(
            session=db_session,
            caption_id=UUID("00000000-0000-0000-0000-000000000001"),
            text="a dog",
            start_time_s=None,
            end_time_s=None,
        )

    assert list_recorder.actions == []
