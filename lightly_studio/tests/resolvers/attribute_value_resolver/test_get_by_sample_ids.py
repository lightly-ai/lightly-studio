from __future__ import annotations

from sqlmodel import Session

from lightly_studio.models.attribute import (
    AttributeOptionTable,
    AttributeTable,
    AttributeValueTable,
)
from lightly_studio.resolvers import attribute_value_resolver
from tests.helpers_resolvers import create_collection, create_image


def test_get_by_sample_ids(db_session: Session) -> None:
    dataset = create_collection(session=db_session)
    # The table takes any sample, so images are enough here.
    first = create_image(
        session=db_session, collection_id=dataset.collection_id, file_path_abs="/first.png"
    )
    second = create_image(
        session=db_session, collection_id=dataset.collection_id, file_path_abs="/second.png"
    )
    without_value = create_image(
        session=db_session, collection_id=dataset.collection_id, file_path_abs="/third.png"
    )
    parked = AttributeTable(dataset_id=dataset.dataset_id, name="parked")
    db_session.add(parked)
    db_session.commit()
    yes = AttributeOptionTable(attribute_id=parked.attribute_id, name="yes", position=0)
    db_session.add(yes)
    db_session.commit()
    db_session.add(
        AttributeValueTable(
            sample_id=first.sample_id,
            attribute_id=parked.attribute_id,
            attribute_option_id=yes.attribute_option_id,
        )
    )
    db_session.add(
        AttributeValueTable(
            sample_id=second.sample_id,
            attribute_id=parked.attribute_id,
            attribute_option_id=yes.attribute_option_id,
        )
    )
    db_session.commit()

    [value] = attribute_value_resolver.get_by_sample_ids(
        session=db_session, sample_ids=[first.sample_id, without_value.sample_id]
    )

    assert value.sample_id == first.sample_id
    assert value.attribute_option_id == yes.attribute_option_id


def test_get_by_sample_ids__no_samples(db_session: Session) -> None:
    assert attribute_value_resolver.get_by_sample_ids(session=db_session, sample_ids=[]) == []
