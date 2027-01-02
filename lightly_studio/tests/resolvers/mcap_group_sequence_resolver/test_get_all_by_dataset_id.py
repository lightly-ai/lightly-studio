"""Tests for listing indexed recordings of a dataset."""

from datetime import datetime, timezone
from uuid import UUID

from sqlmodel import Session, insert

from lightly_studio.models.collection import CollectionTable, SampleType
from lightly_studio.models.mcap_group_sequence import McapGroupSequenceTable
from lightly_studio.models.recording import RecordingFormat
from lightly_studio.models.sample import SampleTable
from lightly_studio.models.sequence import SequenceTable
from lightly_studio.resolvers import mcap_group_sequence_resolver, recording_resolver
from tests.helpers_resolvers import create_collection

SEQ_ID_A = UUID("00000000-0000-0000-0000-000000000001")
SEQ_ID_B = UUID("00000000-0000-0000-0000-000000000002")


def test_get_all_by_dataset_id(db_session: Session) -> None:
    collection = create_collection(session=db_session, sample_type=SampleType.SEQUENCE)
    recording_id = recording_resolver.create(
        session=db_session,
        dataset_id=collection.dataset_id,
        uri="/bags/drive_001.mcap",
        format_=RecordingFormat.MCAP,
    )
    sample_id = mcap_group_sequence_resolver.create(
        session=db_session,
        collection_id=collection.collection_id,
        recording_id=recording_id,
    )
    other = create_collection(session=db_session, sample_type=SampleType.SEQUENCE)
    other_recording_id = recording_resolver.create(
        session=db_session,
        dataset_id=other.dataset_id,
        uri="/bags/other.mcap",
        format_=RecordingFormat.MCAP,
    )
    mcap_group_sequence_resolver.create(
        session=db_session,
        collection_id=other.collection_id,
        recording_id=other_recording_id,
    )

    rows = mcap_group_sequence_resolver.get_all_by_dataset_id(
        session=db_session, dataset_id=collection.dataset_id
    )

    assert len(rows) == 1
    assert rows[0].sample_id == sample_id
    assert rows[0].recording_id == recording_id
    assert rows[0].uri == "/bags/drive_001.mcap"


def test_get_all_by_dataset_id__ordered_by_created_at(db_session: Session) -> None:
    collection = create_collection(session=db_session, sample_type=SampleType.SEQUENCE)
    _create_sequences(
        session=db_session,
        collection=collection,
        created_at_by_sample_id={
            SEQ_ID_A: datetime(2026, 1, 2, tzinfo=timezone.utc),
            SEQ_ID_B: datetime(2026, 1, 1, tzinfo=timezone.utc),
        },
    )

    rows = mcap_group_sequence_resolver.get_all_by_dataset_id(
        session=db_session, dataset_id=collection.dataset_id
    )

    assert [row.sample_id for row in rows] == [SEQ_ID_B, SEQ_ID_A]


def test_get_all_by_dataset_id__tied_created_at_ordered_by_sample_id(db_session: Session) -> None:
    collection = create_collection(session=db_session, sample_type=SampleType.SEQUENCE)
    fixed_time = datetime(2026, 1, 1, tzinfo=timezone.utc)
    _create_sequences(
        session=db_session,
        collection=collection,
        created_at_by_sample_id={SEQ_ID_B: fixed_time, SEQ_ID_A: fixed_time},
    )

    rows = mcap_group_sequence_resolver.get_all_by_dataset_id(
        session=db_session, dataset_id=collection.dataset_id
    )

    assert [row.sample_id for row in rows] == [SEQ_ID_A, SEQ_ID_B]


def _create_sequences(
    session: Session,
    collection: CollectionTable,
    created_at_by_sample_id: dict[UUID, datetime],
) -> None:
    """Creates MCAP sequences with fixed IDs and creation times in one recording."""
    recording_id = recording_resolver.create(
        session=session,
        dataset_id=collection.dataset_id,
        uri="/bags/drive.mcap",
        format_=RecordingFormat.MCAP,
    )
    session.execute(
        insert(SampleTable).values(
            [
                {
                    "sample_id": sample_id,
                    "collection_id": collection.collection_id,
                    "created_at": created_at,
                    "updated_at": created_at,
                }
                for sample_id, created_at in created_at_by_sample_id.items()
            ]
        )
    )
    session.bulk_save_objects(
        [SequenceTable(sample_id=sample_id) for sample_id in created_at_by_sample_id]
    )
    session.bulk_save_objects(
        [
            McapGroupSequenceTable(sample_id=sample_id, recording_id=recording_id)
            for sample_id in created_at_by_sample_id
        ]
    )
    session.commit()
