from __future__ import annotations

from sqlmodel import Session

from lightly_studio.models.labeling_model import LabelingModelCreate
from lightly_studio.resolvers import labeling_model_resolver
from tests.helpers_resolvers import create_collection


def test_get_all_by_dataset_id(db_session: Session) -> None:
    collection = create_collection(session=db_session)
    other_collection = create_collection(session=db_session, collection_name="other")
    for dataset_id, model_id in [
        (collection.dataset_id, "b"),
        (collection.dataset_id, "a"),
        (other_collection.dataset_id, "c"),
    ]:
        labeling_model_resolver.set_remote(
            session=db_session,
            labeling_model=LabelingModelCreate(
                dataset_id=dataset_id, model_id=model_id, url="http://labeling.test"
            ),
        )

    stored = labeling_model_resolver.get_all_by_dataset_id(
        session=db_session, dataset_id=collection.dataset_id
    )

    assert [model.model_id for model in stored] == ["a", "b"]
