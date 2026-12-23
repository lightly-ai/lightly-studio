from __future__ import annotations

from uuid import uuid4

import pytest
from sqlmodel import Session

from lightly_studio.errors import ExportError
from lightly_studio.export import lightly_metadata
from lightly_studio.models.collection import SampleType
from tests.helpers_resolvers import create_collection


def test_lightly_metadata_record(db_session: Session) -> None:
    dataset_collection = create_collection(
        session=db_session, collection_name="perception", sample_type=SampleType.GROUP
    )
    group_collection = create_collection(
        session=db_session,
        collection_name="groups",
        parent_collection_id=dataset_collection.collection_id,
        sample_type=SampleType.GROUP,
    )
    annotation_collection = create_collection(
        session=db_session,
        collection_name="ground_truth",
        parent_collection_id=group_collection.collection_id,
        sample_type=SampleType.ANNOTATION,
    )

    record = lightly_metadata.lightly_metadata_record(
        session=db_session, annotation_collection_id=annotation_collection.collection_id
    )

    assert record == (
        "lightly_metadata",
        {
            "dataset_name": "perception",
            "dataset_id": str(dataset_collection.dataset_id),
            "annotation_source_name": "ground_truth",
            "annotation_source_id": str(annotation_collection.collection_id),
        },
    )


def test_lightly_metadata_record__annotation_source_not_found(db_session: Session) -> None:
    with pytest.raises(ExportError, match=r"Annotation source .* not found\."):
        lightly_metadata.lightly_metadata_record(
            session=db_session, annotation_collection_id=uuid4()
        )
