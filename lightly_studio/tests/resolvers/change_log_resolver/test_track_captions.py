from __future__ import annotations

from sqlmodel import Session

from lightly_studio.models.change_log import ChangeEntityType, ChangeOp
from lightly_studio.resolvers import change_log_resolver
from tests.helpers_resolvers import (
    create_caption,
    create_collection,
    create_image,
    get_change_history,
)


def test_track_captions__records_update(db_session: Session) -> None:
    collection = create_collection(session=db_session)
    image = create_image(session=db_session, collection_id=collection.collection_id)
    caption = create_caption(
        session=db_session,
        collection_id=collection.collection_id,
        parent_sample_id=image.sample_id,
        text="a",
    )

    with change_log_resolver.track_captions(
        session=db_session, action_type="test.edit", caption_ids=[caption.sample_id]
    ):
        caption.text = "b"
        db_session.add(caption)
        db_session.flush()

    [history] = get_change_history(
        session=db_session, owner_sample_id=image.sample_id, action_type="test.edit"
    )
    [record] = history.records
    assert record.entity_type == ChangeEntityType.CAPTION
    assert record.op == ChangeOp.UPDATE
    assert record.before is not None
    assert record.after is not None
    assert record.before["text"] == "a"
    assert record.after["text"] == "b"
