from __future__ import annotations

import contextlib
import contextvars
from collections.abc import Iterator
from uuid import UUID

import pytest
from sqlmodel import Session

from lightly_studio.change_log import changes
from lightly_studio.change_log.action_context import ActionContext, ChangeSource
from lightly_studio.change_log.action_type import ActionType
from lightly_studio.change_log.entity_type import EntityType
from lightly_studio.change_log.recorder import RecordedAction
from lightly_studio.models.collection import CollectionTable
from tests.change_log.helpers import ListRecorder
from tests.helpers_resolvers import create_collection

_UPDATED_ID = UUID("00000000-0000-0000-0000-000000000001")
_CREATED_ID = UUID("00000000-0000-0000-0000-000000000002")
_INNER_ID = UUID("00000000-0000-0000-0000-000000000003")


def test_record_action(db_session: Session, list_recorder: ListRecorder) -> None:
    with changes.record_action(
        session=db_session, action_type=ActionType.ANNOTATION_UPDATE
    ) as action:
        action.will_change(entity_type=EntityType.ANNOTATION, entity_ids=[_UPDATED_ID])
        action.did_create(entity_type=EntityType.ANNOTATION, entity_ids=[_CREATED_ID])

    [recorded] = list_recorder.actions
    assert recorded.session is db_session
    assert recorded.action_type == ActionType.ANNOTATION_UPDATE
    assert recorded.changed_ids == {EntityType.ANNOTATION: {_UPDATED_ID}}
    assert recorded.created_ids == {EntityType.ANNOTATION: {_CREATED_ID}}


def test_record_action__commits_what_the_recorder_adds(db_session: Session) -> None:
    collection = create_collection(session=db_session, collection_name="before")
    context = ActionContext(
        source=ChangeSource.UI,
        actor_user_id=None,
        recorder=_RenamingRecorder(collection=collection, new_name="after"),
    )

    with (
        context.activate(),
        changes.record_action(session=db_session, action_type=ActionType.ANNOTATION_CREATE),
    ):
        pass
    db_session.rollback()

    assert collection.name == "after"


def test_record_action__block_raises(db_session: Session, list_recorder: ListRecorder) -> None:
    with (
        pytest.raises(ValueError, match="write failed"),
        changes.record_action(session=db_session, action_type=ActionType.ANNOTATION_DELETE),
    ):
        raise ValueError("write failed")
    assert list_recorder.actions == []

    # The failed action is closed, so the next block starts a new one.
    with changes.record_action(session=db_session, action_type=ActionType.ANNOTATION_CREATE):
        pass
    assert [action.action_type for action in list_recorder.actions] == [
        ActionType.ANNOTATION_CREATE
    ]


def test_record_action__inner_block_joins_the_outer_one(
    db_session: Session, list_recorder: ListRecorder
) -> None:
    with changes.record_action(
        session=db_session, action_type=ActionType.ANNOTATION_UPDATE
    ) as outer:
        outer.will_change(entity_type=EntityType.ANNOTATION, entity_ids=[_UPDATED_ID])
        with changes.record_action(
            session=db_session, action_type=ActionType.ANNOTATION_CREATE
        ) as inner:
            inner.did_create(entity_type=EntityType.ANNOTATION, entity_ids=[_INNER_ID])
        assert list_recorder.actions == []

    [recorded] = list_recorder.actions
    assert recorded.action_type == ActionType.ANNOTATION_UPDATE
    assert recorded.changed_ids == {EntityType.ANNOTATION: {_UPDATED_ID}}
    assert recorded.created_ids == {EntityType.ANNOTATION: {_INNER_ID}}


def test_record_action__other_session_starts_its_own_action(
    db_session: Session, list_recorder: ListRecorder
) -> None:
    # A job that a block starts inherits its context, but has its own session.
    with (
        Session(db_session.get_bind()) as job_session,
        changes.record_action(session=db_session, action_type=ActionType.ANNOTATION_UPDATE),
        changes.record_action(session=job_session, action_type=ActionType.ANNOTATION_CREATE),
    ):
        pass

    assert [action.action_type for action in list_recorder.actions] == [
        ActionType.ANNOTATION_CREATE,
        ActionType.ANNOTATION_UPDATE,
    ]


def test_record_action__blocks_one_after_another(
    db_session: Session, list_recorder: ListRecorder
) -> None:
    with changes.record_action(session=db_session, action_type=ActionType.ANNOTATION_CREATE):
        pass
    with changes.record_action(session=db_session, action_type=ActionType.ANNOTATION_DELETE):
        pass

    assert [action.action_type for action in list_recorder.actions] == [
        ActionType.ANNOTATION_CREATE,
        ActionType.ANNOTATION_DELETE,
    ]


def test_record_action__raises_without_context(db_session: Session) -> None:
    def open_block() -> None:
        with changes.record_action(session=db_session, action_type=ActionType.ANNOTATION_CREATE):
            pass

    with pytest.raises(RuntimeError, match="No action context is set"):
        contextvars.Context().run(open_block)


class _RenamingRecorder:
    """Changes a row after the block, like a recorder that keeps its changes in a table."""

    def __init__(self, collection: CollectionTable, new_name: str) -> None:
        self._collection = collection
        self._new_name = new_name

    @contextlib.contextmanager
    def record_action(self, session: Session, action_type: ActionType) -> Iterator[RecordedAction]:
        with ListRecorder().record_action(session=session, action_type=action_type) as action:
            yield action
        self._collection.name = self._new_name
        session.add(self._collection)
