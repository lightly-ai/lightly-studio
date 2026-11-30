from typing import cast

import pytest
from sqlmodel import Session

from lightly_studio.core.mcap.mcap_sample import McapSample
from lightly_studio.database import db_manager
from lightly_studio.models.collection import SampleType
from lightly_studio.models.mcap import McapTable
from lightly_studio.models.sample_query import McapSampleRecord
from lightly_studio.resolvers import mcap_resolver
from lightly_studio.services.sample_services import sample_records
from tests.helpers_resolvers import create_collection, create_mcap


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

        sample = _to_mcap_sample(session=db_session, mcap=mcap_table)
        assert sample.channel_id == 3
        assert sample.log_time_ns == 100
        assert sample.capture_timestamp_ns == 100
        assert sample.keyframe_log_time_ns == 90
        assert sample.collection_id == collection_id
        assert sample.sample_id == mcap_table.sample_id


@pytest.mark.usefixtures("patch_collection")
def test_set_field() -> None:
    session = db_manager.persistent_session()
    collection = create_collection(session=session, sample_type=SampleType.MCAP)
    mcap_table = create_mcap(
        session=session, collection_id=collection.collection_id, log_time_ns=100
    )
    sample = _to_mcap_sample(session=session, mcap=mcap_table)

    sample.log_time_ns = 200

    assert sample.log_time_ns == 200
    session.expire_all()
    mcap_in_db = mcap_resolver.get_by_id(session=session, sample_id=sample.sample_id)
    assert mcap_in_db is not None
    assert mcap_in_db.log_time_ns == 200


def _to_mcap_sample(session: Session, mcap: McapTable) -> McapSample:
    records = sample_records.to_records(session=session, rows=[mcap], include=[])
    return McapSample(record=cast(McapSampleRecord, records[0]))
