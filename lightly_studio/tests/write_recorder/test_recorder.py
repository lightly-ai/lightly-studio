from __future__ import annotations

import contextlib
import logging
from collections.abc import Iterator
from uuid import UUID

import pytest
from pytest_mock import MockerFixture
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session

from lightly_studio.models.collection import CollectionTable
from lightly_studio.write_recorder import recorder
from lightly_studio.write_recorder.action_type import ActionType
from lightly_studio.write_recorder.entity_type import EntityType
from lightly_studio.write_recorder.recorder import NoRecorder, RecordedWrites
from tests.helpers_resolvers import create_collection
from tests.write_recorder import helpers
from tests.write_recorder.helpers import ListRecorder

_UPDATED_ID = UUID("00000000-0000-0000-0000-000000000001")
_CREATED_ID = UUID("00000000-0000-0000-0000-000000000002")
_INNER_ID = UUID("00000000-0000-0000-0000-000000000003")
_DELETED_ID = UUID("00000000-0000-0000-0000-000000000004")


class TestNoRecorder:
    def test_record(self, mocker: MockerFixture) -> None:
        # A mock shows that the recorder does not use the session.
        session = mocker.MagicMock(spec=Session)

        with NoRecorder().record(
            session=session, action_type=ActionType.ANNOTATION_UPDATE_GEOMETRY
        ) as writes:
            writes.will_change(entity_type=EntityType.ANNOTATION, entity_ids=[_UPDATED_ID])
            writes.will_delete(entity_type=EntityType.ANNOTATION, entity_ids=[_UPDATED_ID])
            writes.did_create(entity_type=EntityType.ANNOTATION, entity_ids=[_UPDATED_ID])

        assert session.mock_calls == []

    def test_record__does_not_call_the_ids_function(self, mocker: MockerFixture) -> None:
        get_ids = mocker.MagicMock(return_value=[_UPDATED_ID])

        with NoRecorder().record(
            session=mocker.MagicMock(spec=Session), action_type=ActionType.ANNOTATION_DELETE
        ) as writes:
            writes.will_change(entity_type=EntityType.ANNOTATION, entity_ids=get_ids)
            writes.will_delete(entity_type=EntityType.ANNOTATION, entity_ids=get_ids)

        get_ids.assert_not_called()


def test_get_recorder(list_recorder: ListRecorder) -> None:
    assert recorder.get_recorder() is list_recorder


def test_get_recorder__default() -> None:
    assert isinstance(recorder.get_recorder(), NoRecorder)


def test_resolve_ids() -> None:
    assert recorder.resolve_ids(entity_ids=[_UPDATED_ID]) == [_UPDATED_ID]


def test_resolve_ids__calls_the_function() -> None:
    assert recorder.resolve_ids(entity_ids=lambda: [_UPDATED_ID]) == [_UPDATED_ID]


def test_record_writes(db_session: Session, list_recorder: ListRecorder) -> None:
    with recorder.record_writes(
        session=db_session, action_type=ActionType.ANNOTATION_UPDATE
    ) as writes:
        writes.will_change(entity_type=EntityType.ANNOTATION, entity_ids=[_UPDATED_ID])
        writes.will_delete(entity_type=EntityType.ANNOTATION, entity_ids=lambda: [_DELETED_ID])
        writes.did_create(entity_type=EntityType.ANNOTATION, entity_ids=[_CREATED_ID])

    [recorded] = list_recorder.actions
    assert recorded.session is db_session
    assert recorded.action_type == ActionType.ANNOTATION_UPDATE
    assert recorded.changed_ids == {EntityType.ANNOTATION: {_UPDATED_ID}}
    assert recorded.deleted_ids == {EntityType.ANNOTATION: {_DELETED_ID}}
    assert recorded.created_ids == {EntityType.ANNOTATION: {_CREATED_ID}}
    assert [call.method for call in recorded.calls] == ["will_change", "will_delete", "did_create"]


def test_record_writes__commits_what_the_recorder_adds(db_session: Session) -> None:
    collection = create_collection(session=db_session, collection_name="before")
    with (
        helpers.use_recorder(
            write_recorder=_RenamingRecorder(collection=collection, new_name="after")
        ),
        recorder.record_writes(session=db_session, action_type=ActionType.ANNOTATION_CREATE),
    ):
        pass
    db_session.rollback()

    assert collection.name == "after"


def test_record_writes__block_raises(
    db_session: Session, list_recorder: ListRecorder, mocker: MockerFixture
) -> None:
    commit = mocker.spy(db_session, "commit")
    with (
        pytest.raises(ValueError, match="write failed"),
        recorder.record_writes(session=db_session, action_type=ActionType.ANNOTATION_DELETE),
    ):
        raise ValueError("write failed")
    assert list_recorder.actions == []
    assert commit.call_count == 0

    # The failed block is closed, so the next block starts a new write block.
    with recorder.record_writes(session=db_session, action_type=ActionType.ANNOTATION_CREATE):
        pass
    assert [action.action_type for action in list_recorder.actions] == [
        ActionType.ANNOTATION_CREATE
    ]


def test_record_writes__pending_write_that_fails_raises(
    db_session: Session, list_recorder: ListRecorder, caplog: pytest.LogCaptureFixture
) -> None:
    collection = create_collection(session=db_session)
    duplicate = CollectionTable(
        collection_id=collection.collection_id,
        dataset_id=collection.dataset_id,
        name="duplicate",
        sample_type=collection.sample_type,
    )

    with (
        pytest.raises(IntegrityError),
        recorder.record_writes(session=db_session, action_type=ActionType.ANNOTATION_CREATE),
    ):
        # The session sends the row, which has a taken ID, only after the block.
        db_session.add(duplicate)

    db_session.rollback()
    assert list_recorder.actions == []
    assert caplog.records == []


@pytest.mark.usefixtures("failing_recorder")
def test_record_writes__recorder_raises_after_the_block(
    db_session: Session, caplog: pytest.LogCaptureFixture
) -> None:
    collection = create_collection(session=db_session, collection_name="before")
    with (
        caplog.at_level(logging.ERROR, logger="lightly_studio.write_recorder.recorder"),
        recorder.record_writes(session=db_session, action_type=ActionType.ANNOTATION_UPDATE),
    ):
        collection.name = "after"
        db_session.add(collection)
    db_session.rollback()

    assert collection.name == "after"
    assert [record.message for record in caplog.records] == [
        "The write recorder failed, so the write has no record."
    ]


def test_record_writes__joins_the_outer_block_with_the_same_session(
    db_session: Session, list_recorder: ListRecorder, mocker: MockerFixture
) -> None:
    commit = mocker.spy(db_session, "commit")
    with recorder.record_writes(
        session=db_session, action_type=ActionType.ANNOTATION_UPDATE
    ) as outer:
        outer.will_change(entity_type=EntityType.ANNOTATION, entity_ids=[_UPDATED_ID])
        with recorder.record_writes(
            session=db_session, action_type=ActionType.ANNOTATION_DELETE
        ) as inner:
            inner.will_change(entity_type=EntityType.ANNOTATION, entity_ids=[_INNER_ID])
        assert list_recorder.actions == []
        assert commit.call_count == 0

    [recorded] = list_recorder.actions
    assert recorded.action_type == ActionType.ANNOTATION_UPDATE
    assert recorded.changed_ids == {EntityType.ANNOTATION: {_UPDATED_ID, _INNER_ID}}


def test_record_writes__joins_the_outer_block_across_another_session(
    db_session: Session, list_recorder: ListRecorder, mocker: MockerFixture
) -> None:
    other_session = mocker.MagicMock(spec=Session)
    commit = mocker.spy(db_session, "commit")
    with recorder.record_writes(
        session=db_session, action_type=ActionType.ANNOTATION_UPDATE
    ) as outer:
        with recorder.record_writes(session=other_session, action_type=ActionType.CAPTION_UPDATE):
            with recorder.record_writes(
                session=db_session, action_type=ActionType.ANNOTATION_DELETE
            ) as inner:
                assert inner is outer
            assert commit.call_count == 0
        assert [action.action_type for action in list_recorder.actions] == [
            ActionType.CAPTION_UPDATE
        ]

    assert [action.action_type for action in list_recorder.actions] == [
        ActionType.CAPTION_UPDATE,
        ActionType.ANNOTATION_UPDATE,
    ]


def test_record_writes__joined_block_that_commits_keeps_the_outer_block(
    db_session: Session, list_recorder: ListRecorder
) -> None:
    collection = create_collection(session=db_session, collection_name="before")
    with recorder.record_writes(
        session=db_session, action_type=ActionType.ANNOTATION_UPDATE
    ) as outer:
        outer.will_change(entity_type=EntityType.ANNOTATION, entity_ids=[_UPDATED_ID])
        with recorder.record_writes(
            session=db_session, action_type=ActionType.ANNOTATION_DELETE
        ) as inner:
            inner.will_change(entity_type=EntityType.ANNOTATION, entity_ids=[_INNER_ID])
            collection.name = "after"
            db_session.add(collection)
            # A resolver commits inside the joined block.
            db_session.commit()
        assert list_recorder.actions == []
        outer.will_change(entity_type=EntityType.ANNOTATION, entity_ids=[_CREATED_ID])

    [recorded] = list_recorder.actions
    assert recorded.action_type == ActionType.ANNOTATION_UPDATE
    assert recorded.changed_ids == {EntityType.ANNOTATION: {_UPDATED_ID, _INNER_ID, _CREATED_ID}}
    db_session.rollback()
    assert collection.name == "after"


def test_record_writes__other_session_starts_its_own_block(
    db_session: Session, list_recorder: ListRecorder
) -> None:
    # A job that a block starts inherits its context, but has its own session.
    with (
        Session(db_session.get_bind()) as job_session,
        recorder.record_writes(session=db_session, action_type=ActionType.ANNOTATION_UPDATE),
        recorder.record_writes(session=job_session, action_type=ActionType.ANNOTATION_CREATE),
    ):
        pass

    assert [action.action_type for action in list_recorder.actions] == [
        ActionType.ANNOTATION_CREATE,
        ActionType.ANNOTATION_UPDATE,
    ]


def test_record_writes__blocks_one_after_another(
    db_session: Session, list_recorder: ListRecorder
) -> None:
    with recorder.record_writes(session=db_session, action_type=ActionType.ANNOTATION_CREATE):
        pass
    with recorder.record_writes(session=db_session, action_type=ActionType.ANNOTATION_DELETE):
        pass

    assert [action.action_type for action in list_recorder.actions] == [
        ActionType.ANNOTATION_CREATE,
        ActionType.ANNOTATION_DELETE,
    ]


def test_record_writes__without_recorder_runs_the_block(db_session: Session) -> None:
    collection = create_collection(session=db_session, collection_name="before")

    with (
        helpers.use_recorder(write_recorder=NoRecorder()),
        recorder.record_writes(
            session=db_session, action_type=ActionType.ANNOTATION_UPDATE
        ) as writes,
    ):
        writes.will_change(entity_type=EntityType.ANNOTATION, entity_ids=[_UPDATED_ID])
        collection.name = "after"
        db_session.add(collection)
    db_session.rollback()

    assert collection.name == "after"


class _RenamingRecorder:
    """Changes a row after the block, like a recorder that keeps its changes in a table."""

    def __init__(self, collection: CollectionTable, new_name: str) -> None:
        self._collection = collection
        self._new_name = new_name

    @contextlib.contextmanager
    def record(self, session: Session, action_type: ActionType) -> Iterator[RecordedWrites]:
        with ListRecorder().record(session=session, action_type=action_type) as writes:
            yield writes
        self._collection.name = self._new_name
        session.add(self._collection)
