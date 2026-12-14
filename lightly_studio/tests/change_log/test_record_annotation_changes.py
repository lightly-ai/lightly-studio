from __future__ import annotations

import contextvars
from collections.abc import Iterator
from uuid import UUID

import pytest
from pytest_mock import MockerFixture
from sqlmodel import Session

from lightly_studio.change_log import recorder
from lightly_studio.change_log.action_context import ActionContext, ChangeSource
from tests.change_log.helpers import ListRecorder

_ACTION_TYPE = "annotation.update_geometry"
_UPDATED_ID = UUID("00000000-0000-0000-0000-000000000001")
_CREATED_ID = UUID("00000000-0000-0000-0000-000000000002")


@pytest.fixture
def list_recorder() -> Iterator[ListRecorder]:
    list_recorder = ListRecorder()
    context = ActionContext(source=ChangeSource.UI, actor_user_id=None, recorder=list_recorder)
    with context.activate():
        yield list_recorder


def test_record_annotation_changes(list_recorder: ListRecorder, mocker: MockerFixture) -> None:
    session = mocker.MagicMock(spec=Session)

    with recorder.record_annotation_changes(
        session=session, action_type=_ACTION_TYPE, annotation_ids=[_UPDATED_ID]
    ) as created:
        created.add(annotation_ids=[_CREATED_ID])

    [call] = list_recorder.calls
    assert call.session is session
    assert call.action_type == _ACTION_TYPE
    assert call.annotation_ids == [_UPDATED_ID]
    assert call.created_ids == {_CREATED_ID}


@pytest.mark.usefixtures("list_recorder")
def test_record_annotation_changes__nested_blocks_raise(mocker: MockerFixture) -> None:
    session = mocker.MagicMock(spec=Session)

    def nest_blocks() -> None:
        with (
            recorder.record_annotation_changes(session=session, action_type=_ACTION_TYPE),
            recorder.record_annotation_changes(session=session, action_type=_ACTION_TYPE),
        ):
            pass

    with pytest.raises(RuntimeError, match="Another block of record_annotation_changes"):
        nest_blocks()


def test_record_annotation_changes__blocks_one_after_another(
    list_recorder: ListRecorder, mocker: MockerFixture
) -> None:
    session = mocker.MagicMock(spec=Session)

    for _ in range(2):
        with recorder.record_annotation_changes(session=session, action_type=_ACTION_TYPE):
            pass

    assert len(list_recorder.calls) == 2


def test_record_annotation_changes__raises_without_context(mocker: MockerFixture) -> None:
    session = mocker.MagicMock(spec=Session)

    def enter_block() -> None:
        with recorder.record_annotation_changes(session=session, action_type=_ACTION_TYPE):
            pass

    with pytest.raises(RuntimeError, match="No action context is set"):
        contextvars.Context().run(enter_block)
