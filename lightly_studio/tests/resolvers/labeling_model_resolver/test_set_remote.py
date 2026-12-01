from __future__ import annotations

from sqlmodel import Session

from lightly_studio.models.labeling_model import LabelingModelCreate
from lightly_studio.resolvers import labeling_model_resolver
from tests.helpers_resolvers import create_collection


def test_set_remote(db_session: Session) -> None:
    collection = create_collection(session=db_session)

    saved = labeling_model_resolver.set_remote(
        session=db_session,
        labeling_model=LabelingModelCreate(
            dataset_id=collection.dataset_id,
            model_id="car-detector",
            url="http://labeling.test",
            api_key="secret",
        ),
    )

    stored = labeling_model_resolver.get_by_model_id(
        session=db_session, dataset_id=collection.dataset_id, model_id="car-detector"
    )
    assert stored is not None
    assert stored.labeling_model_id == saved.labeling_model_id
    assert stored.url == "http://labeling.test"
    assert stored.api_key == "secret"
    assert "secret" not in repr(stored)


def test_set_remote__same_model_id_updates(db_session: Session) -> None:
    collection = create_collection(session=db_session)
    first = labeling_model_resolver.set_remote(
        session=db_session,
        labeling_model=LabelingModelCreate(
            dataset_id=collection.dataset_id,
            model_id="car-detector",
            url="http://old.test",
            api_key="old",
        ),
    )

    second = labeling_model_resolver.set_remote(
        session=db_session,
        labeling_model=LabelingModelCreate(
            dataset_id=collection.dataset_id,
            model_id="car-detector",
            url="http://new.test",
            api_key=None,
        ),
    )

    assert second.labeling_model_id == first.labeling_model_id
    stored = labeling_model_resolver.get_all_by_dataset_id(
        session=db_session, dataset_id=collection.dataset_id
    )
    assert [(model.url, model.api_key) for model in stored] == [("http://new.test", None)]
