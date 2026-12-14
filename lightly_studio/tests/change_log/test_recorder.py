from __future__ import annotations

from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from uuid import UUID

from pytest_mock import MockerFixture
from sqlmodel import Session
from typing_extensions import override

from lightly_studio.change_log import recorder
from lightly_studio.change_log.recorder import ChangeRecorder, CreatedAnnotations, NoRecorder

_ANNOTATION_ID = UUID("00000000-0000-0000-0000-000000000001")


class _ListRecorder(ChangeRecorder):
    def __init__(self) -> None:
        self.calls: list[tuple[str, Sequence[UUID]]] = []

    @override
    @contextmanager
    def track_annotations(
        self, session: Session, action_type: str, annotation_ids: Sequence[UUID]
    ) -> Iterator[CreatedAnnotations]:
        self.calls.append((action_type, annotation_ids))
        yield CreatedAnnotations()


class TestCreatedAnnotations:
    def test_add(self) -> None:
        created = CreatedAnnotations()

        created.add(annotation_ids=[_ANNOTATION_ID])
        created.add(annotation_ids=[_ANNOTATION_ID])

        assert created.annotation_ids == {_ANNOTATION_ID}


class TestNoRecorder:
    def test_track_annotations(self, mocker: MockerFixture) -> None:
        session = mocker.MagicMock(spec=Session)

        with NoRecorder().track_annotations(
            session=session,
            action_type="annotation.update_geometry",
            annotation_ids=[_ANNOTATION_ID],
        ) as created:
            created.add(annotation_ids=[_ANNOTATION_ID])

        assert session.mock_calls == []


def test_set_recorder(mocker: MockerFixture) -> None:
    # Restores the recorder of the process after the test.
    mocker.patch.object(recorder._process_recorder, "recorder", NoRecorder())
    list_recorder = _ListRecorder()

    recorder.set_recorder(recorder=list_recorder)
    with recorder.get_recorder().track_annotations(
        session=mocker.MagicMock(spec=Session),
        action_type="annotation.update_geometry",
        annotation_ids=[_ANNOTATION_ID],
    ):
        pass

    assert list_recorder.calls == [("annotation.update_geometry", [_ANNOTATION_ID])]


def test_get_recorder() -> None:
    assert isinstance(recorder.get_recorder(), NoRecorder)
