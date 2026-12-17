"""Test metadata resolver bulk set metadata."""

from collections.abc import Mapping
from typing import Any
from uuid import UUID

from sqlmodel import Session, select

from lightly_studio.models.metadata import SampleMetadataTable
from lightly_studio.resolvers import (
    metadata_resolver,
)
from tests.helpers_resolvers import (
    create_collection,
    create_image,
)


def test_bulk_update_metadata(
    db_session: Session,
) -> None:
    collection = create_collection(session=db_session)
    collection_id = collection.collection_id
    # Create samples.
    sample1 = create_image(
        session=db_session,
        collection_id=collection_id,
        file_path_abs="/path/to/sample1.png",
    ).sample
    sample2 = create_image(
        session=db_session,
        collection_id=collection_id,
        file_path_abs="/path/to/sample2.png",
    ).sample
    # Prepare metadata for all samples
    sample_metadata: list[tuple[UUID, Mapping[str, Any]]] = []
    sample_metadata.append(
        (
            sample1.sample_id,
            {
                "temperature": 25,
                "location": "city",
            },
        )
    )
    sample_metadata.append(
        (
            sample2.sample_id,
            {
                "temperature": 30,
                "location": "rural",
            },
        )
    )

    # Bulk insert metadata
    metadata_resolver.bulk_update_metadata(db_session, sample_metadata)

    assert sample1["location"] == "city"
    assert sample2["location"] == "rural"


def test_bulk_update_metadata__duplicate_sample_id(db_session: Session) -> None:
    collection_id = create_collection(session=db_session).collection_id
    sample_id = create_image(session=db_session, collection_id=collection_id).sample_id

    metadata_resolver.bulk_update_metadata(
        session=db_session,
        sample_metadata=[(sample_id, {"location": "city"}), (sample_id, {"temperature": 25})],
    )

    rows = db_session.exec(
        select(SampleMetadataTable).where(SampleMetadataTable.sample_id == sample_id)
    ).all()
    assert len(rows) == 1
    assert rows[0].get_value(key="location") == "city"
    assert rows[0].get_value(key="temperature") == 25


def test_bulk_update_metadata__existing_metadata(
    db_session: Session,
) -> None:
    collection = create_collection(session=db_session)
    collection_id = collection.collection_id
    # Create samples.
    sample = create_image(
        session=db_session,
        collection_id=collection_id,
        file_path_abs="/path/to/sample.png",
    ).sample
    # Prepare metadata for all samples
    sample_metadata: list[tuple[UUID, Mapping[str, Any]]] = [
        (
            sample.sample_id,
            {
                "location": "city",
            },
        )
    ]

    # Bulk insert metadata
    metadata_resolver.bulk_update_metadata(db_session, sample_metadata)

    assert sample["location"] == "city"

    # Test updating existing metadata.
    sample_metadata_update: list[tuple[UUID, Mapping[str, Any]]] = [
        (
            sample.sample_id,
            {
                "temperature": 25,
            },
        ),
    ]

    # Bulk update metadata.
    metadata_resolver.bulk_update_metadata(db_session, sample_metadata_update)

    # Verify old keys still exist.
    assert sample["location"] == "city"

    # Verify new keys were added.
    assert sample["temperature"] == 25

    # Verify no duplicate rows were created (should only be 1 metadata row per sample).
    metadata_count_sample = len(
        db_session.exec(
            select(SampleMetadataTable).where(SampleMetadataTable.sample_id == sample.sample_id)
        ).all()
    )
    assert metadata_count_sample == 1


def test_bulk_update_metadata__overwrite_existing_metadata(
    db_session: Session,
) -> None:
    collection = create_collection(session=db_session)
    collection_id = collection.collection_id
    # Create samples.
    sample = create_image(
        session=db_session,
        collection_id=collection_id,
        file_path_abs="/path/to/sample.png",
    ).sample
    # Prepare metadata for all samples
    sample_metadata: list[tuple[UUID, Mapping[str, Any]]] = [
        (
            sample.sample_id,
            {
                "temperature": 25,
            },
        ),
    ]

    # Bulk insert metadata
    metadata_resolver.bulk_update_metadata(db_session, sample_metadata)

    assert sample["temperature"] == 25

    # Test updating existing metadata.
    sample_metadata_update: list[tuple[UUID, Mapping[str, Any]]] = [
        (
            sample.sample_id,
            {
                "temperature": 15,
            },
        ),
    ]

    # Bulk update metadata.
    metadata_resolver.bulk_update_metadata(db_session, sample_metadata_update)

    # Verify metadata was overwritten.
    assert sample["temperature"] == 15

    # Verify no duplicate rows were created (should only be 1 metadata row per sample).
    metadata_count_sample1 = len(
        db_session.exec(
            select(SampleMetadataTable).where(SampleMetadataTable.sample_id == sample.sample_id)
        ).all()
    )
    assert metadata_count_sample1 == 1
