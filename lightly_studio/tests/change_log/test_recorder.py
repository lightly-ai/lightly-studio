from __future__ import annotations

import contextvars
from uuid import UUID

import pytest
from pytest_mock import MockerFixture
from sqlmodel import Session

from lightly_studio.change_log import recorder
from lightly_studio.change_log.action_context import ActionContext, ChangeSource
from lightly_studio.change_log.recorder import (
    Change,
    ChangeEntityType,
    ChangeOp,
    EntityChange,
    NoRecorder,
)

_CHANGE = Change(
    action_type="annotation.update_geometry",
    collection_id=UUID("00000000-0000-0000-0000-000000000001"),
    entities=[
        EntityChange(
            entity_type=ChangeEntityType.ANNOTATION,
            entity_id=UUID("00000000-0000-0000-0000-000000000002"),
            owner_sample_id=UUID("00000000-0000-0000-0000-000000000003"),
            op=ChangeOp.UPDATE,
            before={"x": 1},
            after={"x": 2},
        )
    ],
)


class _ListRecorder:
    def __init__(self) -> None:
        self.calls: list[tuple[Session, Change]] = []

    @property
    def is_recording(self) -> bool:
        return True

    def record(self, session: Session, change: Change) -> None:
        self.calls.append((session, change))


class TestNoRecorder:
    def test_is_recording(self) -> None:
        assert NoRecorder().is_recording is False

    def test_record(self, mocker: MockerFixture) -> None:
        session = mocker.MagicMock(spec=Session)

        NoRecorder().record(session=session, change=_CHANGE)

        assert session.mock_calls == []


def test_get_recorder() -> None:
    list_recorder = _ListRecorder()
    context = ActionContext(source=ChangeSource.UI, actor_user_id=None, recorder=list_recorder)

    with context.activate():
        assert recorder.get_recorder() is list_recorder


def test_get_recorder__raises_without_context() -> None:
    empty_context = contextvars.Context()

    with pytest.raises(RuntimeError, match="No action context is set"):
        empty_context.run(recorder.get_recorder)
