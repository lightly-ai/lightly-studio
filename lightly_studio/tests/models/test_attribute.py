from __future__ import annotations

from uuid import UUID

import pytest
from sqlalchemy import insert
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session

from lightly_studio.models.attribute import (
    AttributeOptionTable,
    AttributeTable,
    AttributeValueTable,
)
from tests.helpers_resolvers import (
    create_annotation,
    create_annotation_label,
    create_collection,
    create_image,
)


class TestAttributeTable:
    @pytest.mark.postgres_only
    def test_duplicate_name(self, db_session: Session) -> None:
        dataset = create_collection(session=db_session)
        db_session.add(AttributeTable(dataset_id=dataset.dataset_id, name="visibility"))
        db_session.commit()

        db_session.add(AttributeTable(dataset_id=dataset.dataset_id, name="visibility"))
        with pytest.raises(IntegrityError):
            db_session.commit()
        db_session.rollback()

    def test_same_name_in_other_dataset(self, db_session: Session) -> None:
        dataset = create_collection(session=db_session, collection_name="first")
        other_dataset = create_collection(session=db_session, collection_name="second")

        db_session.add(AttributeTable(dataset_id=dataset.dataset_id, name="visibility"))
        db_session.add(AttributeTable(dataset_id=other_dataset.dataset_id, name="visibility"))
        db_session.commit()


class TestAttributeOptionTable:
    @pytest.mark.postgres_only
    def test_duplicate_name(self, db_session: Session) -> None:
        dataset = create_collection(session=db_session)
        visibility = AttributeTable(dataset_id=dataset.dataset_id, name="visibility")
        db_session.add(visibility)
        db_session.commit()
        db_session.add(
            AttributeOptionTable(attribute_id=visibility.attribute_id, name="fair", position=0)
        )
        db_session.commit()

        db_session.add(
            AttributeOptionTable(attribute_id=visibility.attribute_id, name="fair", position=1)
        )
        with pytest.raises(IntegrityError):
            db_session.commit()
        db_session.rollback()

    def test_same_name_in_other_attribute(self, db_session: Session) -> None:
        dataset = create_collection(session=db_session)
        visibility = AttributeTable(dataset_id=dataset.dataset_id, name="visibility")
        quality = AttributeTable(dataset_id=dataset.dataset_id, name="quality")
        db_session.add(visibility)
        db_session.add(quality)
        db_session.commit()

        db_session.add(
            AttributeOptionTable(attribute_id=visibility.attribute_id, name="fair", position=0)
        )
        db_session.add(
            AttributeOptionTable(attribute_id=quality.attribute_id, name="fair", position=0)
        )
        db_session.commit()


class TestAttributeValueTable:
    def test_without_option(self, db_session: Session) -> None:
        dataset = create_collection(session=db_session)
        image = create_image(session=db_session, collection_id=dataset.collection_id)
        label = create_annotation_label(
            session=db_session, root_collection_id=dataset.collection_id
        )
        annotation = create_annotation(
            session=db_session,
            collection_id=dataset.collection_id,
            sample_id=image.sample_id,
            annotation_label_id=label.annotation_label_id,
        )
        visibility = AttributeTable(dataset_id=dataset.dataset_id, name="visibility")
        db_session.add(visibility)
        db_session.commit()

        with pytest.raises(IntegrityError):
            db_session.execute(
                insert(AttributeValueTable).values(
                    sample_id=annotation.sample_id,
                    attribute_id=visibility.attribute_id,
                    attribute_option_id=None,
                )
            )
        db_session.rollback()

    def test_option_does_not_exist(self, db_session: Session) -> None:
        dataset = create_collection(session=db_session)
        image = create_image(session=db_session, collection_id=dataset.collection_id)
        label = create_annotation_label(
            session=db_session, root_collection_id=dataset.collection_id
        )
        annotation = create_annotation(
            session=db_session,
            collection_id=dataset.collection_id,
            sample_id=image.sample_id,
            annotation_label_id=label.annotation_label_id,
        )
        visibility = AttributeTable(dataset_id=dataset.dataset_id, name="visibility")
        db_session.add(visibility)
        db_session.commit()

        db_session.add(
            AttributeValueTable(
                sample_id=annotation.sample_id,
                attribute_id=visibility.attribute_id,
                attribute_option_id=UUID(int=0),
            )
        )
        with pytest.raises(IntegrityError):
            db_session.commit()
        db_session.rollback()

    def test_option_of_other_attribute(self, db_session: Session) -> None:
        dataset = create_collection(session=db_session)
        image = create_image(session=db_session, collection_id=dataset.collection_id)
        label = create_annotation_label(
            session=db_session, root_collection_id=dataset.collection_id
        )
        annotation = create_annotation(
            session=db_session,
            collection_id=dataset.collection_id,
            sample_id=image.sample_id,
            annotation_label_id=label.annotation_label_id,
        )
        visibility = AttributeTable(dataset_id=dataset.dataset_id, name="visibility")
        parked = AttributeTable(dataset_id=dataset.dataset_id, name="parked")
        db_session.add(visibility)
        db_session.add(parked)
        db_session.commit()
        yes = AttributeOptionTable(attribute_id=parked.attribute_id, name="yes", position=0)
        db_session.add(yes)
        db_session.commit()

        db_session.add(
            AttributeValueTable(
                sample_id=annotation.sample_id,
                attribute_id=visibility.attribute_id,
                attribute_option_id=yes.attribute_option_id,
            )
        )
        with pytest.raises(IntegrityError):
            db_session.commit()
        db_session.rollback()

    def test_second_value_for_attribute(self, db_session: Session) -> None:
        dataset = create_collection(session=db_session)
        image = create_image(session=db_session, collection_id=dataset.collection_id)
        label = create_annotation_label(
            session=db_session, root_collection_id=dataset.collection_id
        )
        annotation = create_annotation(
            session=db_session,
            collection_id=dataset.collection_id,
            sample_id=image.sample_id,
            annotation_label_id=label.annotation_label_id,
        )
        visibility = AttributeTable(dataset_id=dataset.dataset_id, name="visibility")
        parked = AttributeTable(dataset_id=dataset.dataset_id, name="parked")
        db_session.add(visibility)
        db_session.add(parked)
        db_session.commit()
        yes = AttributeOptionTable(attribute_id=parked.attribute_id, name="yes", position=0)
        fair = AttributeOptionTable(attribute_id=visibility.attribute_id, name="fair", position=0)
        good = AttributeOptionTable(attribute_id=visibility.attribute_id, name="good", position=1)
        db_session.add(yes)
        db_session.add(fair)
        db_session.add(good)
        db_session.commit()
        # A value for another attribute on the same annotation is allowed.
        db_session.execute(
            insert(AttributeValueTable).values(
                sample_id=annotation.sample_id,
                attribute_id=parked.attribute_id,
                attribute_option_id=yes.attribute_option_id,
            )
        )
        db_session.execute(
            insert(AttributeValueTable).values(
                sample_id=annotation.sample_id,
                attribute_id=visibility.attribute_id,
                attribute_option_id=fair.attribute_option_id,
            )
        )
        db_session.commit()

        with pytest.raises(IntegrityError):
            db_session.execute(
                insert(AttributeValueTable).values(
                    sample_id=annotation.sample_id,
                    attribute_id=visibility.attribute_id,
                    attribute_option_id=good.attribute_option_id,
                )
            )
        db_session.rollback()
