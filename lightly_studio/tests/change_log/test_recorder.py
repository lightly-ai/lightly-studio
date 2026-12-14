from __future__ import annotations

from uuid import UUID

from pytest_mock import MockerFixture
from sqlmodel import Session

from lightly_studio.change_log.action_type import AnnotationAction
from lightly_studio.change_log.recorder import CreatedAnnotations, NoRecorder

_ANNOTATION_ID = UUID("00000000-0000-0000-0000-000000000001")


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
            action_type=AnnotationAction.UPDATE_GEOMETRY,
            annotation_ids=[_ANNOTATION_ID],
        ) as created:
            created.add(annotation_ids=[_ANNOTATION_ID])

        assert session.mock_calls == []
