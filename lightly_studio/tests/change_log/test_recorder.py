from __future__ import annotations

from uuid import UUID

from pytest_mock import MockerFixture
from sqlmodel import Session

from lightly_studio.change_log.action_type import ActionType
from lightly_studio.change_log.entity_type import EntityType
from lightly_studio.change_log.recorder import NoRecorder

_ANNOTATION_ID = UUID("00000000-0000-0000-0000-000000000001")


class TestNoRecorder:
    def test_record_action(self, mocker: MockerFixture) -> None:
        # A mock shows that the recorder does not use the session.
        session = mocker.MagicMock(spec=Session)

        with NoRecorder().record_action(
            session=session, action_type=ActionType.ANNOTATION_UPDATE_GEOMETRY
        ) as action:
            action.will_change(entity_type=EntityType.ANNOTATION, entity_ids=[_ANNOTATION_ID])
            action.did_create(entity_type=EntityType.ANNOTATION, entity_ids=[_ANNOTATION_ID])

        assert session.mock_calls == []
