from __future__ import annotations

from sqlmodel import Session

from lightly_studio.models.annotation.annotation_base import AnnotationView
from lightly_studio.models.attribute import (
    AttributeOptionTable,
    AttributeOptionView,
    AttributeTable,
    AttributeValueSource,
    AttributeValueTable,
    AttributeValueView,
    AttributeView,
)
from lightly_studio.services import attribute_service
from tests.helpers_resolvers import (
    create_annotation,
    create_annotation_label,
    create_collection,
    create_image,
)


def test_add_values_to_views__annotations_of_different_datasets(db_session: Session) -> None:
    # An older record can have a source of another dataset than its parent sample.
    dataset = create_collection(session=db_session, collection_name="a")
    other_dataset = create_collection(session=db_session, collection_name="b")
    image = create_image(session=db_session, collection_id=dataset.collection_id)
    label = create_annotation_label(
        session=db_session, root_collection_id=dataset.collection_id, label_name="car"
    )
    annotation = create_annotation(
        session=db_session,
        collection_id=dataset.collection_id,
        sample_id=image.sample_id,
        annotation_label_id=label.annotation_label_id,
    )
    foreign_annotation = create_annotation(
        session=db_session,
        collection_id=other_dataset.collection_id,
        sample_id=image.sample_id,
        annotation_label_id=label.annotation_label_id,
    )
    visibility = AttributeTable(dataset_id=dataset.dataset_id, name="visibility")
    db_session.add(visibility)
    db_session.commit()
    good = AttributeOptionTable(attribute_id=visibility.attribute_id, name="good", position=0)
    db_session.add(good)
    db_session.commit()
    db_session.add(
        AttributeValueTable(
            sample_id=annotation.sample_id,
            attribute_id=visibility.attribute_id,
            attribute_option_id=good.attribute_option_id,
        )
    )
    db_session.commit()

    foreign_view, view = attribute_service.add_values_to_views(
        session=db_session,
        annotations=[
            AnnotationView.from_annotation_table(annotation=foreign_annotation),
            AnnotationView.from_annotation_table(annotation=annotation),
        ],
    )

    assert foreign_view.attribute_values == []
    assert view.attribute_values == [
        AttributeValueView(
            attribute=AttributeView(attribute_id=visibility.attribute_id, name="visibility"),
            option=AttributeOptionView(attribute_option_id=good.attribute_option_id, name="good"),
            source=AttributeValueSource.SET,
        )
    ]
