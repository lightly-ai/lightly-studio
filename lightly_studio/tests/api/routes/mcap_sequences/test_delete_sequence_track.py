"""Tests for the MCAP sequence route that deletes an object track."""

from __future__ import annotations

import contextlib
import uuid
from collections.abc import Iterator

from fastapi.testclient import TestClient
from sqlmodel import Session
from typing_extensions import override

from lightly_studio import action_context
from lightly_studio.action_context import ChangeSource
from lightly_studio.api.routes.api.status import HTTP_STATUS_NOT_FOUND, HTTP_STATUS_OK
from lightly_studio.services import recording_service
from lightly_studio.write_recorder.action_type import ActionType
from lightly_studio.write_recorder.recorder import RecordedWrites
from tests.services.recording_service import sequence_track_helpers
from tests.write_recorder import helpers as write_recorder_helpers


def test_delete_sequence_track(test_client: TestClient, db_session: Session) -> None:
    setup = sequence_track_helpers.create_track(session=db_session, tick_count=3, covered=[0, 1])

    response = test_client.delete(
        f"/datasets/{setup.fixture.sequence_collection.dataset_id}/mcap-sequences/"
        f"{setup.fixture.sample_id}/tracks/{setup.track_id}",
        params={"annotation_source_id": str(setup.source_id)},
    )

    assert response.status_code == HTTP_STATUS_OK
    assert response.json() == {"deleted_annotation_count": 2}
    tracks = recording_service.get_sequence_tracks(
        session=db_session,
        dataset_id=setup.fixture.sequence_collection.dataset_id,
        sequence_id=setup.fixture.sample_id,
    )
    assert tracks is not None
    assert tracks.tracks == []


def test_delete_sequence_track__sets_action_context(
    test_client: TestClient, db_session: Session
) -> None:
    setup = sequence_track_helpers.create_track(session=db_session, tick_count=3, covered=[0, 1])
    write_recorder = _ContextRecorder()

    with write_recorder_helpers.use_recorder(write_recorder=write_recorder):
        response = test_client.delete(
            f"/datasets/{setup.fixture.sequence_collection.dataset_id}/mcap-sequences/"
            f"{setup.fixture.sample_id}/tracks/{setup.track_id}",
            params={"annotation_source_id": str(setup.source_id)},
        )

    assert response.status_code == HTTP_STATUS_OK
    assert write_recorder.contexts
    assert {context.name for context in write_recorder.contexts} == {"delete_sequence_track"}
    assert {context.source for context in write_recorder.contexts} == {ChangeSource.UI}


def test_delete_sequence_track__wrong_dataset(test_client: TestClient, db_session: Session) -> None:
    setup = sequence_track_helpers.create_track(session=db_session, tick_count=3, covered=[0, 1])

    response = test_client.delete(
        f"/datasets/{uuid.uuid4()}/mcap-sequences/"
        f"{setup.fixture.sample_id}/tracks/{setup.track_id}",
        params={"annotation_source_id": str(setup.source_id)},
    )

    assert response.status_code == HTTP_STATUS_NOT_FOUND
    assert len(sequence_track_helpers.track_annotations(session=db_session, setup=setup)) == 2


class _ContextRecorder(write_recorder_helpers.ListRecorder):
    """Keeps the action context that each write block runs in."""

    def __init__(self) -> None:
        super().__init__()
        self.contexts: list[action_context.ActionContext] = []

    @override
    @contextlib.contextmanager
    def record(self, session: Session, action_type: ActionType) -> Iterator[RecordedWrites]:
        context = action_context.current_action_context()
        if context is not None:
            self.contexts.append(context)
        with super().record(session=session, action_type=action_type) as writes:
            yield writes
