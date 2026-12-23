from __future__ import annotations

from uuid import uuid4

from pytest_mock import MockerFixture
from sqlmodel import Session, select

from lightly_studio.api.dependencies import sample_write_check
from lightly_studio.api.dependencies.authorization import Action
from lightly_studio.api.dependencies.sample_write_check import SampleWriteGuard
from lightly_studio.models.sample import SampleTable
from lightly_studio.resolvers import annotation_resolver, caption_resolver
from tests.api.sample_write_check.helpers import DenyAllSamples


def test_get_sample_write_check() -> None:
    assert sample_write_check.get_sample_write_check() is None


class TestSampleWriteGuard:
    def test_check__no_check_reads_nothing(
        self, db_session: Session, mocker: MockerFixture
    ) -> None:
        get_parent_sample_ids = mocker.spy(annotation_resolver, "get_parent_sample_ids")
        get_captions = mocker.spy(caption_resolver, "get_by_ids")
        guard = SampleWriteGuard(session=db_session, write_check=None)

        guard.check_samples(action=Action.TAG_WRITE, sample_ids=[uuid4()])
        guard.check_annotations(annotation_ids=[uuid4()])
        guard.check_captions(caption_ids=[uuid4()])

        get_parent_sample_ids.assert_not_called()
        get_captions.assert_not_called()

    def test_check__no_samples(self, db_session: Session) -> None:
        write_check = DenyAllSamples()
        guard = SampleWriteGuard(session=db_session, write_check=write_check)

        guard.check_samples(action=Action.TAG_WRITE, sample_ids=[])
        # The annotation does not exist, so the route answers that.
        guard.check_annotations(annotation_ids=[uuid4()])

        assert write_check.calls == []

    def test_check_query__no_samples(self, db_session: Session) -> None:
        write_check = DenyAllSamples()
        guard = SampleWriteGuard(session=db_session, write_check=write_check)

        checked_query = guard.check_query(
            action=Action.ANNOTATION_WRITE, sample_ids_query=select(SampleTable.sample_id)
        )

        assert db_session.exec(checked_query).all() == []
        assert write_check.calls == []
