from __future__ import annotations

from sqlmodel import Session

from lightly_studio.core.dataset_query.dataset_query import DatasetQuery
from lightly_studio.export import coco_captions, image_dataset_export
from tests.helpers_resolvers import (
    ImageStub,
    create_caption,
    create_collection,
    create_images,
)


def test_to_coco_captions_dict(
    persistent_session: Session,
) -> None:
    """Tests conversion to COCO captions format."""
    collection = create_collection(session=persistent_session)
    images = create_images(
        db_session=persistent_session,
        collection_id=collection.collection_id,
        images=[
            ImageStub(path="/path/image0.jpg", width=100, height=100),
            ImageStub(path="/path/image1.jpg", width=200, height=200),
        ],
    )

    # No captions for image0.jpg, two captions for image1.jpg
    create_caption(
        session=persistent_session,
        collection_id=collection.collection_id,
        parent_sample_id=images[1].sample_id,
        text="caption one",
    )
    create_caption(
        session=persistent_session,
        collection_id=collection.collection_id,
        parent_sample_id=images[1].sample_id,
        text="caption two",
    )

    # Call the function under test
    samples = DatasetQuery(dataset=collection)
    coco_dict = coco_captions.to_coco_captions_dict(
        session=persistent_session,
        samples=samples,
        sample_to_image=image_dataset_export.image_sample_to_image,
    )

    assert coco_dict == {
        "images": [
            {"id": 0, "file_name": "/path/image0.jpg", "width": 100, "height": 100},
            {"id": 1, "file_name": "/path/image1.jpg", "width": 200, "height": 200},
        ],
        "annotations": [
            {"id": 0, "image_id": 1, "caption": "caption one"},
            {"id": 1, "image_id": 1, "caption": "caption two"},
        ],
    }


def test_to_coco_captions_dict__empty(
    persistent_session: Session,
) -> None:
    """Tests conversion to COCO captions format when there are no captions."""
    collection = create_collection(session=persistent_session)

    # Call the function under test
    samples = DatasetQuery(dataset=collection)
    coco_dict = coco_captions.to_coco_captions_dict(
        session=persistent_session,
        samples=samples,
        sample_to_image=image_dataset_export.image_sample_to_image,
    )

    assert coco_dict == {"images": [], "annotations": []}
