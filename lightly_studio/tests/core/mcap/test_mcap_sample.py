from datetime import datetime, timezone
from typing import Any

import pytest
from sqlmodel import Session

from lightly_studio.core.mcap.mcap_sample import McapSample
from lightly_studio.database import db_manager
from lightly_studio.models.collection import SampleType
from lightly_studio.resolvers import mcap_resolver
from tests.helpers_resolvers import create_collection, create_mcap, to_sample


class TestMcapSample:
    def test_mcap_sample(self, db_session: Session) -> None:
        collection = create_collection(session=db_session, sample_type=SampleType.MCAP)
        collection_id = collection.collection_id

        mcap_table = create_mcap(
            session=db_session,
            collection_id=collection_id,
            channel_id=3,
            log_time_ns=100,
            capture_timestamp_ns=100,
            keyframe_log_time_ns=90,
        )

        sample = to_sample(session=db_session, row=mcap_table, sample_class=McapSample)
        assert sample.channel_id == 3
        assert sample.log_time_ns == 100
        assert sample.capture_timestamp_ns == 100
        assert sample.keyframe_log_time_ns == 90
        assert sample.collection_id == collection_id
        assert sample.sample_id == mcap_table.sample_id
        assert sample.created_at == mcap_table.created_at
        assert sample.updated_at == mcap_table.updated_at


@pytest.mark.usefixtures("patch_collection")
@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("channel_id", 4),
        ("log_time_ns", 200),
        ("capture_timestamp_ns", 300),
        ("keyframe_log_time_ns", None),
    ],
)
def test_set_field(field: str, value: Any) -> None:
    session = db_manager.persistent_session()
    collection = create_collection(session=session, sample_type=SampleType.MCAP)
    mcap_table = create_mcap(
        session=session,
        collection_id=collection.collection_id,
        channel_id=3,
        log_time_ns=100,
        capture_timestamp_ns=100,
        keyframe_log_time_ns=90,
    )
    sample = to_sample(session=session, row=mcap_table, sample_class=McapSample)

    setattr(sample, field, value)

    assert getattr(sample, field) == value
    session.expire_all()
    mcap_in_db = mcap_resolver.get_by_id(session=session, sample_id=sample.sample_id)
    assert mcap_in_db is not None
    assert getattr(mcap_in_db, field) == value


@pytest.mark.usefixtures("patch_collection")
@pytest.mark.parametrize("field", ["created_at", "updated_at"])
def test_set_field__timestamp(field: str) -> None:
    session = db_manager.persistent_session()
    collection = create_collection(session=session, sample_type=SampleType.MCAP)
    mcap_table = create_mcap(session=session, collection_id=collection.collection_id)
    sample = to_sample(session=session, row=mcap_table, sample_class=McapSample)
    # Noon in UTC has the same date in each time zone that the database can use.
    value = datetime(2026, 1, 2, 12, tzinfo=timezone.utc)

    setattr(sample, field, value)

    assert getattr(sample, field) == value
    session.expire_all()
    mcap_in_db = mcap_resolver.get_by_id(session=session, sample_id=sample.sample_id)
    assert mcap_in_db is not None
    assert getattr(mcap_in_db, field).date() == value.date()
