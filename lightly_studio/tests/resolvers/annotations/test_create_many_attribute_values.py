from __future__ import annotations

from sqlmodel import Session

from lightly_studio.models.annotation.annotation_base import (
    AnnotationCreate,
    AnnotationType,
    AnnotationWithAttributeValuesCreate,
)
from lightly_studio.models.attribute import (
    AttributeOptionTable,
    AttributeTable,
    AttributeValueCreate,
)
from lightly_studio.resolvers import annotation_resolver, attribute_value_resolver
from tests.helpers_resolvers import create_annotation_label, create_collection, create_image


def test_create_many__attribute_values(db_session: Session) -> None:
    dataset = create_collection(session=db_session)
    image = create_image(session=db_session, collection_id=dataset.collection_id)
    label = create_annotation_label(session=db_session, root_collection_id=dataset.collection_id)
    parked = AttributeTable(dataset_id=dataset.dataset_id, name="parked")
    visibility = AttributeTable(dataset_id=dataset.dataset_id, name="visibility")
    db_session.add_all([parked, visibility])
    db_session.commit()
    yes = AttributeOptionTable(attribute_id=parked.attribute_id, name="yes", position=0)
    good = AttributeOptionTable(attribute_id=visibility.attribute_id, name="good", position=0)
    db_session.add_all([yes, good])
    db_session.commit()

    with_values_id, without_values_id = annotation_resolver.create_many(
        session=db_session,
        parent_collection_id=dataset.collection_id,
        annotations=[
            AnnotationWithAttributeValuesCreate(
                annotation_label_id=label.annotation_label_id,
                annotation_type=AnnotationType.CLASSIFICATION,
                parent_sample_id=image.sample_id,
                attribute_values=[
                    AttributeValueCreate(
                        attribute_id=parked.attribute_id,
                        attribute_option_id=yes.attribute_option_id,
                    ),
                    AttributeValueCreate(
                        attribute_id=visibility.attribute_id,
                        attribute_option_id=good.attribute_option_id,
                    ),
                ],
            ),
            AnnotationCreate(
                annotation_label_id=label.annotation_label_id,
                annotation_type=AnnotationType.CLASSIFICATION,
                parent_sample_id=image.sample_id,
            ),
        ],
    )

    values = attribute_value_resolver.get_by_sample_ids(
        session=db_session, sample_ids=[with_values_id, without_values_id]
    )
    assert {
        (value.sample_id, value.attribute_id): value.attribute_option_id for value in values
    } == {
        (with_values_id, parked.attribute_id): yes.attribute_option_id,
        (with_values_id, visibility.attribute_id): good.attribute_option_id,
    }
