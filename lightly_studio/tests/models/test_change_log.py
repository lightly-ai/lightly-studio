"""Tests for the change log tables."""

import uuid

from sqlmodel import Session, select

from lightly_studio.models.change_log import (
    ChangeActionTable,
    ChangeEntityType,
    ChangeOp,
    ChangeRecordTable,
    ChangeSource,
)
from tests.helpers_resolvers import create_collection, create_image


def test_change_record__round_trip(db_session: Session) -> None:
    collection = create_collection(session=db_session)
    image = create_image(session=db_session, collection_id=collection.collection_id)
    action = ChangeActionTable(
        source=ChangeSource.UI,
        action_type="annotation.update_geometry",
        actor_email="ana@example.com",
    )
    db_session.add(action)
    db_session.add(
        ChangeRecordTable(
            action_id=action.action_id,
            created_at=action.created_at,
            owner_sample_id=image.sample_id,
            entity_type=ChangeEntityType.ANNOTATION,
            entity_id=uuid.uuid4(),
            op=ChangeOp.UPDATE,
            before={"x": 1},
            after={"x": 2},
        )
    )
    db_session.commit()
    db_session.expunge_all()

    stored_action = db_session.exec(select(ChangeActionTable)).one()
    stored_record = db_session.exec(select(ChangeRecordTable)).one()
    assert stored_action.source == ChangeSource.UI
    assert stored_action.actor_email == "ana@example.com"
    assert stored_action.group_id is None
    assert stored_record.action_id == stored_action.action_id
    assert stored_record.op == ChangeOp.UPDATE
    assert stored_record.before == {"x": 1}
    assert stored_record.after == {"x": 2}
    assert stored_record.frame_index is None
