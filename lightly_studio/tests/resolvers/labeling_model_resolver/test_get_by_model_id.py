from __future__ import annotations

from sqlmodel import Session

from lightly_studio.resolvers import labeling_model_resolver
from tests.helpers_resolvers import create_collection


def test_get_by_model_id__unknown(db_session: Session) -> None:
    collection = create_collection(session=db_session)

    assert (
        labeling_model_resolver.get_by_model_id(
            session=db_session, dataset_id=collection.dataset_id, model_id="car-detector"
        )
        is None
    )
