from __future__ import annotations

import contextvars
from uuid import UUID

import pytest
from pytest_mock import MockerFixture
from sqlmodel import Session

from lightly_studio.change_log import changes
from lightly_studio.change_log.action_type import AnnotationAction
from tests.change_log.helpers import ListRecorder

_UPDATED_ID = UUID("00000000-0000-0000-0000-000000000001")
_CREATED_ID = UUID("00000000-0000-0000-0000-000000000002")


def test_record_annotation_changes(list_recorder: ListRecorder, mocker: MockerFixture) -> None:
    session = mocker.MagicMock(spec=Session)

    with changes.record_annotation_changes(
        session=session,
        action_type=AnnotationAction.UPDATE_GEOMETRY,
        annotation_ids=[_UPDATED_ID],
    ) as created:
        created.add(annotation_ids=[_CREATED_ID])

    [block] = list_recorder.blocks
    assert block.session is session
    assert block.action_type == AnnotationAction.UPDATE_GEOMETRY
    assert block.annotation_ids == [_UPDATED_ID]
    assert block.created_ids == {_CREATED_ID}


def test_record_annotation_changes__block_raises(
    list_recorder: ListRecorder, mocker: MockerFixture
) -> None:
    session = mocker.MagicMock(spec=Session)

    def fail_in_block() -> None:
        with changes.record_annotation_changes(
            session=session, action_type=AnnotationAction.DELETE, annotation_ids=[_UPDATED_ID]
        ):
            raise ValueError("write failed")

    with pytest.raises(ValueError, match="write failed"):
        fail_in_block()
    assert list_recorder.blocks == []

    # The failed block is closed, so the next one works.
    with changes.record_annotation_changes(
        session=session, action_type=AnnotationAction.DELETE, annotation_ids=[_UPDATED_ID]
    ):
        pass
    assert len(list_recorder.blocks) == 1


@pytest.mark.usefixtures("list_recorder")
def test_record_annotation_changes__nested_blocks_raise(mocker: MockerFixture) -> None:
    session = mocker.MagicMock(spec=Session)

    def nest_blocks() -> None:
        with (
            changes.record_annotation_changes(
                session=session, action_type=AnnotationAction.CREATE, annotation_ids=[]
            ),
            changes.record_annotation_changes(
                session=session, action_type=AnnotationAction.CREATE, annotation_ids=[]
            ),
        ):
            pass

    with pytest.raises(RuntimeError, match="Another block of record_annotation_changes"):
        nest_blocks()


def test_record_annotation_changes__blocks_one_after_another(
    list_recorder: ListRecorder, mocker: MockerFixture
) -> None:
    session = mocker.MagicMock(spec=Session)

    for _ in range(2):
        with changes.record_annotation_changes(
            session=session, action_type=AnnotationAction.CREATE, annotation_ids=[]
        ):
            pass

    assert len(list_recorder.blocks) == 2


def test_record_annotation_changes__raises_without_context(mocker: MockerFixture) -> None:
    session = mocker.MagicMock(spec=Session)

    def enter_block() -> None:
        with changes.record_annotation_changes(
            session=session, action_type=AnnotationAction.CREATE, annotation_ids=[]
        ):
            pass

    with pytest.raises(RuntimeError, match="No action context is set"):
        contextvars.Context().run(enter_block)
