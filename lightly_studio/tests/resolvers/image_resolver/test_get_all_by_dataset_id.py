from __future__ import annotations

from collections.abc import Generator
from uuid import UUID

import pytest
import sqlalchemy
from pydantic_core._pydantic_core import ValidationError
from sqlmodel import Session

from lightly_studio.api.routes.api.validators import Paginated
from lightly_studio.core.dataset_query.image_sample_field import ImageSampleField
from lightly_studio.core.dataset_query.order_by import (
    OrderByEvaluationMetricField,
    OrderByField,
    OrderByMetadataField,
)
from lightly_studio.models.embedding_region import EmbeddingRegion, Point2D
from lightly_studio.models.image import ImageTable
from lightly_studio.models.workflow import SampleWorkflowView, WorkflowStatus, batch_file_table
from lightly_studio.resolvers import (
    image_resolver,
    metadata_resolver,
    tag_resolver,
)
from lightly_studio.resolvers.annotations.annotations_filter import AnnotationsFilter
from lightly_studio.resolvers.image_filter import (
    FilterDimensions,
    ImageFilter,
)
from lightly_studio.resolvers.image_resolver.get_all_by_collection_id import (
    _coerce_order_value,
)
from lightly_studio.resolvers.sample_resolver.sample_filter import SampleFilter
from tests import helpers_workflow
from tests.helpers_resolvers import (
    AnnotationDetails,
    ImageStub,
    create_annotation_label,
    create_annotations,
    create_collection,
    create_embedding_model,
    create_image,
    create_images,
    create_sample_embedding,
    create_samples_with_embeddings,
    create_saved_plot,
    create_tag,
)
from tests.resolvers.evaluation_sample_metric_resolver.helpers import (
    SampleMetricStub,
    create_run,
    create_sample_metrics,
)


@pytest.fixture
def workflow_tables(db_session: Session) -> Generator[None, None, None]:
    with helpers_workflow.workflow_tables(session=db_session):
        yield


def test_get_all_by_collection_id(db_session: Session) -> None:
    collection = create_collection(session=db_session)
    collection_id = collection.collection_id

    # create samples out of order to verify ordering by file_path_abs
    create_image(
        session=db_session,
        collection_id=collection_id,
        file_path_abs="/path/to/sample2.png",
    )
    create_image(
        session=db_session,
        collection_id=collection_id,
        file_path_abs="/path/to/sample1.png",
    )

    # Act
    result = image_resolver.get_all_by_collection_id(
        session=db_session, collection_id=collection_id
    )

    # Assert
    assert len(result.samples) == 2
    assert result.total_count == 2
    assert result.samples[0].file_name == "sample1.png"
    assert result.samples[1].file_name == "sample2.png"


def test_get_all_by_collection_id__with_pagination(
    db_session: Session,
) -> None:
    # Arrange
    collection = create_collection(session=db_session)
    collection_id = collection.collection_id

    # Create sample data with known sample_ids to ensure consistent ordering
    images = []
    for i in range(5):  # Create 5 samples
        image = create_image(
            session=db_session,
            collection_id=collection_id,
            file_path_abs=f"/sample{i}.png",
            width=100 + i,
            height=100 + i,
        )
        images.append(image)

    # Sort samples by sample_id to match the expected order
    images.sort(key=lambda x: x.file_name)

    # Act - Get first 2 samples
    result_page_1 = image_resolver.get_all_by_collection_id(
        session=db_session, collection_id=collection_id, pagination=Paginated(offset=0, limit=2)
    )
    # Act - Get next 2 samples
    result_page_2 = image_resolver.get_all_by_collection_id(
        session=db_session, collection_id=collection_id, pagination=Paginated(offset=2, limit=2)
    )
    # Act - Get remaining samples
    result_page_3 = image_resolver.get_all_by_collection_id(
        session=db_session, collection_id=collection_id, pagination=Paginated(offset=4, limit=2)
    )

    # Assert - Check first page
    assert len(result_page_1.samples) == 2
    assert result_page_1.total_count == 5
    assert result_page_1.samples[0].file_name == images[0].file_name
    assert result_page_1.samples[1].file_name == images[1].file_name

    # Assert - Check second page
    assert len(result_page_2.samples) == 2
    assert result_page_2.total_count == 5
    assert result_page_2.samples[0].file_name == images[2].file_name
    assert result_page_2.samples[1].file_name == images[3].file_name

    # Assert - Check third page (should return 1 sample)
    assert len(result_page_3.samples) == 1
    assert result_page_3.total_count == 5
    assert result_page_3.samples[0].file_name == images[4].file_name

    # Assert - Check out of bounds (should return empty list)
    result_empty = image_resolver.get_all_by_collection_id(
        session=db_session, collection_id=collection_id, pagination=Paginated(offset=5, limit=2)
    )
    assert len(result_empty.samples) == 0
    assert result_empty.total_count == 5


def test_get_all_by_collection_id__empty_output(
    db_session: Session,
) -> None:
    # Arrange
    collection = create_collection(session=db_session)
    collection_id = collection.collection_id

    # Act
    result = image_resolver.get_all_by_collection_id(
        session=db_session, collection_id=collection_id
    )

    # Assert
    assert len(result.samples) == 0  # Should return an empty list
    assert result.total_count == 0


def test_get_all_by_collection_id__with_annotation_filtering(
    db_session: Session,
) -> None:
    collection = create_collection(session=db_session)
    collection_id = collection.collection_id

    # Create samples
    images = create_images(
        db_session=db_session,
        collection_id=collection_id,
        images=[
            ImageStub(path="sample1.png"),
            ImageStub(path="sample2.png"),
        ],
    )

    # Create labels
    dog_label = create_annotation_label(
        session=db_session,
        root_collection_id=collection_id,
        label_name="dog",
    )
    cat_label = create_annotation_label(
        session=db_session,
        root_collection_id=collection_id,
        label_name="cat",
    )

    # Add annotations: sample1 has dog, sample2 has cat
    create_annotations(
        session=db_session,
        collection_id=collection_id,
        annotations=[
            AnnotationDetails(
                sample_id=images[0].sample_id,
                annotation_label_id=dog_label.annotation_label_id,
                x=50,
                y=50,
                width=20,
                height=20,
            ),
            AnnotationDetails(
                sample_id=images[1].sample_id,
                annotation_label_id=cat_label.annotation_label_id,
                x=70,
                y=70,
                width=30,
                height=30,
            ),
        ],
    )

    # Test without filtering
    result = image_resolver.get_all_by_collection_id(
        session=db_session, collection_id=collection_id
    )
    assert len(result.samples) == 2
    assert result.total_count == 2

    # Test filtering by dog
    dog_result = image_resolver.get_all_by_collection_id(
        session=db_session,
        collection_id=collection_id,
        filters=ImageFilter(
            sample_filter=SampleFilter(
                annotations_filter=AnnotationsFilter(
                    annotation_label_ids=[dog_label.annotation_label_id]
                )
            )
        ),
    )
    assert len(dog_result.samples) == 1
    assert dog_result.total_count == 1
    assert dog_result.samples[0].file_name == "sample1.png"

    # Test filtering by cat
    cat_result = image_resolver.get_all_by_collection_id(
        session=db_session,
        collection_id=collection_id,
        filters=ImageFilter(
            sample_filter=SampleFilter(
                annotations_filter=AnnotationsFilter(
                    annotation_label_ids=[cat_label.annotation_label_id]
                )
            )
        ),
    )
    assert len(cat_result.samples) == 1
    assert cat_result.total_count == 1
    assert cat_result.samples[0].file_name == "sample2.png"

    # Test filtering by both
    all_result = image_resolver.get_all_by_collection_id(
        session=db_session,
        collection_id=collection_id,
        filters=ImageFilter(
            sample_filter=SampleFilter(
                annotation_label_ids=[
                    dog_label.annotation_label_id,
                    cat_label.annotation_label_id,
                ]
            )
        ),
    )
    assert len(all_result.samples) == 2
    assert all_result.total_count == 2


def test_get_all_by_collection_id__with_sample_ids(
    db_session: Session,
) -> None:
    collection = create_collection(session=db_session)
    collection_id = collection.collection_id

    # Create samples
    images = create_images(
        db_session=db_session,
        collection_id=collection_id,
        images=[
            ImageStub(path="sample1.png"),
            ImageStub(path="sample2.png"),
            ImageStub(path="sample3.png"),
        ],
    )
    sample_ids = [images[1].sample_id, images[2].sample_id]

    result = image_resolver.get_all_by_collection_id(
        session=db_session, collection_id=collection_id, sample_ids=sample_ids
    )
    # Assert all requested sample IDs are in the returned samples.
    returned_sample_ids = [sample.sample_id for sample in result.samples]
    assert len(result.samples) == len(sample_ids)
    assert result.total_count == len(sample_ids)
    assert all(sample_id in returned_sample_ids for sample_id in sample_ids)


def test_get_all_by_collection_id__with_dimension_filtering(
    db_session: Session,
) -> None:
    collection = create_collection(session=db_session)
    collection_id = collection.collection_id

    # Create samples with different dimensions
    create_images(
        db_session=db_session,
        collection_id=collection_id,
        images=[
            ImageStub(path="small.jpg", width=100, height=200),
            ImageStub(path="medium.jpg", width=800, height=600),
            ImageStub(path="large.jpg", width=1920, height=1080),
        ],
    )

    # Test width filtering
    result = image_resolver.get_all_by_collection_id(
        session=db_session,
        collection_id=collection_id,
        filters=ImageFilter(
            width=FilterDimensions(min=500),
        ),
    )
    assert len(result.samples) == 2
    assert result.total_count == 2
    assert all(s.width >= 500 for s in result.samples)

    # Test height filtering
    result = image_resolver.get_all_by_collection_id(
        session=db_session,
        collection_id=collection_id,
        filters=ImageFilter(
            height=FilterDimensions(max=700),
        ),
    )
    assert len(result.samples) == 2
    assert result.total_count == 2
    assert all(s.height <= 700 for s in result.samples)

    # Test combined filtering
    result = image_resolver.get_all_by_collection_id(
        session=db_session,
        collection_id=collection_id,
        filters=ImageFilter(
            width=FilterDimensions(min=500, max=1000),
            height=FilterDimensions(min=500),
        ),
    )
    assert len(result.samples) == 1
    assert result.total_count == 1
    assert result.samples[0].file_name == "medium.jpg"


def test_get_all_by_collection_id__with_tag_filtering(
    db_session: Session,
) -> None:
    collection = create_collection(session=db_session)
    collection_id = collection.collection_id
    tag_part1 = create_tag(
        session=db_session,
        collection_id=collection_id,
        tag_name="tag_1",
    )
    tag_part2 = create_tag(
        session=db_session,
        collection_id=collection_id,
        tag_name="tag_2",
    )

    total_samples = 10
    images = []
    for i in range(total_samples):
        image = create_image(
            session=db_session,
            collection_id=collection_id,
            file_path_abs=f"sample{i}.png",
        )
        images.append(image)

    # add first half to tag_1
    tag_resolver.add_sample_ids_to_tag_id(
        session=db_session,
        tag_id=tag_part1.tag_id,
        sample_ids=[sample.sample_id for i, sample in enumerate(images) if i < total_samples / 2],
    )

    # add second half to tag_1
    tag_resolver.add_sample_ids_to_tag_id(
        session=db_session,
        tag_id=tag_part2.tag_id,
        sample_ids=[sample.sample_id for i, sample in enumerate(images) if i >= total_samples / 2],
    )

    # Test filtering by tags
    result_part1 = image_resolver.get_all_by_collection_id(
        session=db_session,
        collection_id=collection_id,
        filters=ImageFilter(sample_filter=SampleFilter(tag_ids=[tag_part1.tag_id])),
    )
    assert len(result_part1.samples) == int(total_samples / 2)
    assert result_part1.total_count == int(total_samples / 2)
    assert result_part1.samples[0].file_path_abs == "sample0.png"

    result_part2 = image_resolver.get_all_by_collection_id(
        session=db_session,
        collection_id=collection_id,
        filters=ImageFilter(sample_filter=SampleFilter(tag_ids=[tag_part2.tag_id])),
    )
    assert len(result_part2.samples) == int(total_samples / 2)
    assert result_part2.total_count == int(total_samples / 2)
    assert result_part2.samples[0].file_path_abs == "sample5.png"

    # test filtering by both tags
    result_all = image_resolver.get_all_by_collection_id(
        session=db_session,
        collection_id=collection_id,
        filters=ImageFilter(
            sample_filter=SampleFilter(
                tag_ids=[
                    tag_part1.tag_id,
                    tag_part2.tag_id,
                ],
            )
        ),
    )
    assert len(result_all.samples) == int(total_samples)
    assert result_all.total_count == int(total_samples)


def test_get_all_by_collection_id_with_embedding_sort(
    db_session: Session,
) -> None:
    collection = create_collection(session=db_session)
    collection_id = collection.collection_id

    embedding_model = create_embedding_model(
        session=db_session,
        collection_id=collection_id,
        embedding_model_name="example_embedding_model",
        embedding_dimension=3,
        set_as_default=True,
    )
    # create samples
    image1 = create_image(
        session=db_session,
        collection_id=collection_id,
        file_path_abs="/path/to/sample1.png",
    )
    image2 = create_image(
        session=db_session,
        collection_id=collection_id,
        file_path_abs="/path/to/sample2.png",
    )
    image3 = create_image(
        session=db_session,
        collection_id=collection_id,
        file_path_abs="/path/to/sample3.png",
    )
    create_sample_embedding(
        session=db_session,
        sample_id=image1.sample_id,
        embedding=[1.0, 1.0, 1.0],
        embedding_model_id=embedding_model.embedding_model_id,
    )

    create_sample_embedding(
        session=db_session,
        sample_id=image2.sample_id,
        embedding=[-1.0, -1.0, -1.0],
        embedding_model_id=embedding_model.embedding_model_id,
    )

    create_sample_embedding(
        session=db_session,
        sample_id=image3.sample_id,
        embedding=[1.0, 1.0, 2.0],
        embedding_model_id=embedding_model.embedding_model_id,
    )
    # Retrieve Samples ordered by similarity to the provided embedding
    result = image_resolver.get_all_by_collection_id(
        session=db_session,
        collection_id=collection_id,
        text_embedding=[-1.0, -1.0, -1.0],
    )

    # Assert
    assert len(result.samples) == 3
    assert result.total_count == 3
    assert result.samples[0].sample_id == image2.sample_id
    assert result.samples[1].sample_id == image3.sample_id
    assert result.samples[2].sample_id == image1.sample_id
    # Verify similarity scores are returned and in descending order.
    assert result.similarity_scores is not None
    assert len(result.similarity_scores) == 3
    assert result.similarity_scores[0] == pytest.approx(1.0, abs=0.01)
    assert result.similarity_scores[0] >= result.similarity_scores[1]

    # Retrieve Samples ordered by similarity to the provided embedding
    result = image_resolver.get_all_by_collection_id(
        session=db_session,
        collection_id=collection_id,
        text_embedding=[1.0, 1.0, 1.0],
    )

    # Assert
    assert len(result.samples) == 3
    assert result.total_count == 3
    assert result.samples[0].sample_id == image1.sample_id
    assert result.samples[1].sample_id == image3.sample_id
    assert result.samples[2].sample_id == image2.sample_id


def test_get_all_by_collection_id__similarity_pagination_with_tied_distances(
    db_session: Session,
) -> None:
    """Pagination must not duplicate or skip samples when all distances are equal."""
    collection = create_collection(session=db_session)
    collection_id = collection.collection_id

    embedding_model = create_embedding_model(
        session=db_session,
        collection_id=collection_id,
        embedding_model_name="tied-embeddings-model",
        set_as_default=True,
        embedding_dimension=2,
    )
    image_a = create_image(
        session=db_session,
        collection_id=collection_id,
        file_path_abs="/images/a.png",
    )
    image_b = create_image(
        session=db_session,
        collection_id=collection_id,
        file_path_abs="/images/b.png",
    )
    image_c = create_image(
        session=db_session,
        collection_id=collection_id,
        file_path_abs="/images/c.png",
    )
    # Identical embeddings → all distances to the query are equal (tied).
    identical_embedding = [1.0, 0.0]
    create_sample_embedding(
        session=db_session,
        sample_id=image_a.sample_id,
        embedding_model_id=embedding_model.embedding_model_id,
        embedding=identical_embedding,
    )
    create_sample_embedding(
        session=db_session,
        sample_id=image_b.sample_id,
        embedding_model_id=embedding_model.embedding_model_id,
        embedding=identical_embedding,
    )
    create_sample_embedding(
        session=db_session,
        sample_id=image_c.sample_id,
        embedding_model_id=embedding_model.embedding_model_id,
        embedding=identical_embedding,
    )

    page1 = image_resolver.get_all_by_collection_id(
        session=db_session,
        collection_id=collection_id,
        text_embedding=[1.0, 0.0],
        pagination=Paginated(offset=0, limit=2),
    )
    page2 = image_resolver.get_all_by_collection_id(
        session=db_session,
        collection_id=collection_id,
        text_embedding=[1.0, 0.0],
        pagination=Paginated(offset=2, limit=2),
    )

    page1_ids = [s.sample_id for s in page1.samples]
    page2_ids = [s.sample_id for s in page2.samples]

    # No duplicates across pages.
    assert len(set(page1_ids) & set(page2_ids)) == 0
    # All three samples are covered exactly once.
    assert sorted(page1_ids + page2_ids) == sorted(
        [image_a.sample_id, image_b.sample_id, image_c.sample_id]
    )
    # file_path_abs tiebreaker → page 1 is a, b; page 2 is c.
    assert page1_ids == [image_a.sample_id, image_b.sample_id]
    assert page2_ids == [image_c.sample_id]

    prioritized = image_resolver.get_all_by_collection_id(
        session=db_session,
        collection_id=collection_id,
        text_embedding=[1.0, 0.0],
        pagination=Paginated(offset=0, limit=2),
        priority_sample_ids=[image_c.sample_id],
    )
    assert [sample.sample_id for sample in prioritized.samples] == [
        image_c.sample_id,
        image_a.sample_id,
    ]
    assert prioritized.total_count == 3
    assert prioritized.similarity_scores is not None


def test_get_all_by_collection_id__returns_total_count(db_session: Session) -> None:
    """Test that get_all_by_collection_id returns correct total_count with pagination."""
    collection = create_collection(session=db_session)
    collection_id = collection.collection_id

    # Create 5 samples.
    for i in range(5):
        create_image(
            session=db_session,
            collection_id=collection_id,
            file_path_abs=f"/path/to/sample{i}.png",
        )

    # Test total count without pagination (get all samples).
    result = image_resolver.get_all_by_collection_id(
        session=db_session, collection_id=collection_id, pagination=Paginated(offset=0, limit=10)
    )
    assert len(result.samples) == 5
    assert result.total_count == 5

    # Test pagination with offset - total_count should remain the same.
    result = image_resolver.get_all_by_collection_id(
        session=db_session, collection_id=collection_id, pagination=Paginated(offset=0, limit=2)
    )
    assert len(result.samples) == 2
    assert result.total_count == 5


def test_get_all_by_collection_id__with_filters_returns_total_count(db_session: Session) -> None:
    """Test that get_all_by_collection_id returns correct total_count with filtered results."""
    collection = create_collection(session=db_session)
    collection_id = collection.collection_id

    # Create samples with different dimensions
    create_image(
        session=db_session,
        collection_id=collection_id,
        file_path_abs="/path/to/small1.png",
        width=100,
        height=100,
    )
    create_image(
        session=db_session,
        collection_id=collection_id,
        file_path_abs="/path/to/small2.png",
        width=150,
        height=150,
    )
    create_image(
        session=db_session,
        collection_id=collection_id,
        file_path_abs="/path/to/large1.png",
        width=1000,
        height=1000,
    )
    create_image(
        session=db_session,
        collection_id=collection_id,
        file_path_abs="/path/to/large2.png",
        width=1200,
        height=1200,
    )

    # Test with dimension filtering - should match 2 small samples.
    result = image_resolver.get_all_by_collection_id(
        session=db_session,
        collection_id=collection_id,
        filters=ImageFilter(
            width=FilterDimensions(max=200),
        ),
        pagination=Paginated(offset=0, limit=1),
    )

    assert len(result.samples) == 1
    assert result.total_count == 2
    assert result.samples[0].width <= 200


def test_get_all_by_collection_id__limit(
    db_session: Session,
) -> None:
    collection = create_collection(session=db_session)
    collection_id = collection.collection_id

    # Create 20 samples.
    for i in range(20):
        create_image(
            session=db_session,
            collection_id=collection_id,
            file_path_abs=f"/path/to/sample{i}.png",
        )

    # Retrieve all samples.
    samples = image_resolver.get_all_by_collection_id(
        session=db_session,
        collection_id=collection_id,
    ).samples
    assert len(samples) == 20

    # Retrieve 10 samples.
    samples = image_resolver.get_all_by_collection_id(
        session=db_session,
        collection_id=collection_id,
        pagination=Paginated(offset=0, limit=10),
    ).samples
    assert len(samples) == 10

    # Retrieve 1 sample.
    samples = image_resolver.get_all_by_collection_id(
        session=db_session,
        collection_id=collection_id,
        pagination=Paginated(offset=0, limit=1),
    ).samples
    assert len(samples) == 1

    # Retrieve 0 samples.
    with pytest.raises(ValidationError, match="Input should be greater than 0"):
        samples = image_resolver.get_all_by_collection_id(
            session=db_session,
            collection_id=collection_id,
            pagination=Paginated(offset=0, limit=0),
        ).samples

    # Retrieve 100 samples (more than available).
    samples = image_resolver.get_all_by_collection_id(
        session=db_session,
        collection_id=collection_id,
        pagination=Paginated(offset=0, limit=100),
    ).samples
    assert len(samples) == 20

    # Retrieve -1 samples.
    with pytest.raises(ValidationError, match="Input should be greater than 0"):
        image_resolver.get_all_by_collection_id(
            session=db_session,
            collection_id=collection_id,
            pagination=Paginated(offset=0, limit=-1),
        )


def test_get_all_by_collection_id__filters_by_sample_ids(db_session: Session) -> None:
    """Selecting explicit sample IDs should restrict the result set."""
    collection = create_collection(session=db_session)
    collection_id = collection.collection_id

    created_images = create_images(
        db_session=db_session,
        collection_id=collection_id,
        images=[
            ImageStub(path="sample_0.png"),
            ImageStub(path="sample_1.png"),
            ImageStub(path="sample_2.png"),
            ImageStub(path="sample_3.png"),
        ],
    )

    selected_sample_ids = [
        created_images[0].sample_id,
        created_images[2].sample_id,
    ]

    filtered_result = image_resolver.get_all_by_collection_id(
        session=db_session,
        collection_id=collection_id,
        filters=ImageFilter(sample_filter=SampleFilter(sample_ids=selected_sample_ids)),
    )

    result_sample_ids = [sample.sample_id for sample in filtered_result.samples]
    assert result_sample_ids == selected_sample_ids
    assert filtered_result.total_count == len(selected_sample_ids)


def test_get_all_by_collection_id__sort_by_file_name_asc(db_session: Session) -> None:
    collection = create_collection(session=db_session)
    collection_id = collection.collection_id

    create_image(session=db_session, collection_id=collection_id, file_path_abs="/images/c.png")
    create_image(session=db_session, collection_id=collection_id, file_path_abs="/images/a.png")
    create_image(session=db_session, collection_id=collection_id, file_path_abs="/images/b.png")

    result = image_resolver.get_all_by_collection_id(
        session=db_session,
        collection_id=collection_id,
        order_by=[OrderByField(ImageSampleField.file_name)],
    )

    assert [s.file_name for s in result.samples] == ["a.png", "b.png", "c.png"]


def test_get_all_by_collection_id__sort_by_file_name_desc(db_session: Session) -> None:
    collection = create_collection(session=db_session)
    collection_id = collection.collection_id

    create_image(session=db_session, collection_id=collection_id, file_path_abs="/images/c.png")
    create_image(session=db_session, collection_id=collection_id, file_path_abs="/images/a.png")
    create_image(session=db_session, collection_id=collection_id, file_path_abs="/images/b.png")

    result = image_resolver.get_all_by_collection_id(
        session=db_session,
        collection_id=collection_id,
        order_by=[OrderByField(ImageSampleField.file_name).desc()],
    )

    assert [s.file_name for s in result.samples] == ["c.png", "b.png", "a.png"]


def test_get_all_by_collection_id__sort_by_metadata_field_asc(db_session: Session) -> None:
    collection = create_collection(session=db_session)
    collection_id = collection.collection_id

    image_a = create_image(
        session=db_session, collection_id=collection_id, file_path_abs="/images/a.png"
    )
    image_b = create_image(
        session=db_session, collection_id=collection_id, file_path_abs="/images/b.png"
    )
    image_c = create_image(
        session=db_session, collection_id=collection_id, file_path_abs="/images/c.png"
    )

    metadata_resolver.bulk_update_metadata(
        db_session,
        [
            (image_a.sample_id, {"score": 3}),
            (image_b.sample_id, {"score": 1}),
            (image_c.sample_id, {"score": 2}),
        ],
    )

    result = image_resolver.get_all_by_collection_id(
        session=db_session,
        collection_id=collection_id,
        order_by=[OrderByMetadataField("score")],
    )

    assert [s.file_name for s in result.samples] == ["b.png", "c.png", "a.png"]
    assert result.order_values == [1.0, 2.0, 3.0]


def test_get_all_by_collection_id__sort_by_numeric_metadata_field_without_cast(
    db_session: Session,
) -> None:
    """Numeric metadata sorts numerically without the caller declaring the type.

    Values are chosen to straddle a digit boundary, where lexicographic ordering
    would put "10" and "100" before "9".
    """
    collection = create_collection(session=db_session)
    collection_id = collection.collection_id

    image_a = create_image(
        session=db_session, collection_id=collection_id, file_path_abs="/images/a.png"
    )
    image_b = create_image(
        session=db_session, collection_id=collection_id, file_path_abs="/images/b.png"
    )
    image_c = create_image(
        session=db_session, collection_id=collection_id, file_path_abs="/images/c.png"
    )

    metadata_resolver.bulk_update_metadata(
        db_session,
        [
            (image_a.sample_id, {"score": 100}),
            (image_b.sample_id, {"score": 9}),
            (image_c.sample_id, {"score": 10}),
        ],
    )

    result = image_resolver.get_all_by_collection_id(
        session=db_session,
        collection_id=collection_id,
        order_by=[OrderByMetadataField("score")],
    )

    assert [s.file_name for s in result.samples] == ["b.png", "c.png", "a.png"]
    assert result.order_values == [9.0, 10.0, 100.0]


def test_get_all_by_collection_id__sort_by_string_metadata_field_without_cast(
    db_session: Session,
) -> None:
    """String metadata keeps lexicographic ordering."""
    collection = create_collection(session=db_session)
    collection_id = collection.collection_id

    image_a = create_image(
        session=db_session, collection_id=collection_id, file_path_abs="/images/a.png"
    )
    image_b = create_image(
        session=db_session, collection_id=collection_id, file_path_abs="/images/b.png"
    )
    image_c = create_image(
        session=db_session, collection_id=collection_id, file_path_abs="/images/c.png"
    )

    metadata_resolver.bulk_update_metadata(
        db_session,
        [
            (image_a.sample_id, {"label": "cat"}),
            (image_b.sample_id, {"label": "ant"}),
            (image_c.sample_id, {"label": "bee"}),
        ],
    )

    result = image_resolver.get_all_by_collection_id(
        session=db_session,
        collection_id=collection_id,
        order_by=[OrderByMetadataField("label")],
    )

    assert [s.file_name for s in result.samples] == ["b.png", "c.png", "a.png"]


def test_get_all_by_collection_id__sort_by_width_asc(db_session: Session) -> None:
    collection = create_collection(session=db_session)
    collection_id = collection.collection_id

    create_image(session=db_session, collection_id=collection_id, file_path_abs="/a.png", width=300)
    create_image(session=db_session, collection_id=collection_id, file_path_abs="/b.png", width=100)
    create_image(session=db_session, collection_id=collection_id, file_path_abs="/c.png", width=200)

    result = image_resolver.get_all_by_collection_id(
        session=db_session,
        collection_id=collection_id,
        order_by=[OrderByField(ImageSampleField.width)],
    )

    assert [s.width for s in result.samples] == [100, 200, 300]
    assert result.order_values == [100.0, 200.0, 300.0]


def test_get_all_by_collection_id__sort_by_evaluation_metric_asc(db_session: Session) -> None:
    collection = create_collection(session=db_session)
    collection_id = collection.collection_id

    run = create_run(session=db_session, collection_id=collection_id)
    image_a = create_image(session=db_session, collection_id=collection_id)
    image_b = create_image(
        session=db_session, collection_id=collection_id, file_path_abs="/images/b.png"
    )
    image_c = create_image(
        session=db_session, collection_id=collection_id, file_path_abs="/images/c.png"
    )

    # score order: b(1) < c(2) < a(3), so ascending sorted sequence is b, c, a
    create_sample_metrics(
        session=db_session,
        run_id=run.id,
        sample_metrics=[
            SampleMetricStub(sample_id=image_a.sample_id, metrics={"score": 3.0}),
            SampleMetricStub(sample_id=image_b.sample_id, metrics={"score": 1.0}),
            SampleMetricStub(sample_id=image_c.sample_id, metrics={"score": 2.0}),
        ],
    )

    result = image_resolver.get_all_by_collection_id(
        session=db_session,
        collection_id=collection_id,
        order_by=[OrderByEvaluationMetricField("test_run", "score")],
    )

    assert [s.sample_id for s in result.samples] == [
        image_b.sample_id,
        image_c.sample_id,
        image_a.sample_id,
    ]
    assert result.order_values == [1.0, 2.0, 3.0]


def test_get_all_by_collection_id__sort_by_evaluation_metric_desc(db_session: Session) -> None:
    collection = create_collection(session=db_session)
    collection_id = collection.collection_id

    run = create_run(session=db_session, collection_id=collection_id)
    image_a = create_image(session=db_session, collection_id=collection_id)
    [image_b, image_c] = create_images(
        db_session=db_session,
        collection_id=collection_id,
        images=[ImageStub(path="/images/b.png"), ImageStub(path="/images/c.png")],
    )

    # score order: b(1) < c(2) < a(3), so descending sorted sequence is a, c, b
    create_sample_metrics(
        session=db_session,
        run_id=run.id,
        sample_metrics=[
            SampleMetricStub(sample_id=image_a.sample_id, metrics={"score": 3.0}),
            SampleMetricStub(sample_id=image_b.sample_id, metrics={"score": 1.0}),
            SampleMetricStub(sample_id=image_c.sample_id, metrics={"score": 2.0}),
        ],
    )

    result = image_resolver.get_all_by_collection_id(
        session=db_session,
        collection_id=collection_id,
        order_by=[OrderByEvaluationMetricField("test_run", "score").desc()],
    )

    assert [s.sample_id for s in result.samples] == [
        image_a.sample_id,
        image_c.sample_id,
        image_b.sample_id,
    ]
    assert result.order_values == [3.0, 2.0, 1.0]


def test_get_all_by_collection_id__sort_by_two_evaluation_metrics(db_session: Session) -> None:
    # Each OrderByEvaluationMetricField owns per-instance table aliases, so both joins must be
    # applied; the second metric breaks ties left by the first. order_values reflects the primary.
    collection = create_collection(session=db_session)
    collection_id = collection.collection_id

    run = create_run(session=db_session, collection_id=collection_id)
    image_a = create_image(session=db_session, collection_id=collection_id)
    image_b = create_image(
        session=db_session, collection_id=collection_id, file_path_abs="/images/b.png"
    )
    image_c = create_image(
        session=db_session, collection_id=collection_id, file_path_abs="/images/c.png"
    )

    # score ties a and b at 1.0; rank breaks the tie so b precedes a.
    create_sample_metrics(
        session=db_session,
        run_id=run.id,
        sample_metrics=[
            SampleMetricStub(sample_id=image_a.sample_id, metrics={"score": 1.0, "rank": 2.0}),
            SampleMetricStub(sample_id=image_b.sample_id, metrics={"score": 1.0, "rank": 1.0}),
            SampleMetricStub(sample_id=image_c.sample_id, metrics={"score": 2.0, "rank": 3.0}),
        ],
    )

    result = image_resolver.get_all_by_collection_id(
        session=db_session,
        collection_id=collection_id,
        order_by=[
            OrderByEvaluationMetricField("test_run", "score"),
            OrderByEvaluationMetricField("test_run", "rank"),
        ],
    )

    assert [s.sample_id for s in result.samples] == [
        image_b.sample_id,
        image_a.sample_id,
        image_c.sample_id,
    ]
    assert result.order_values == [1.0, 1.0, 2.0]


def test_get_all_by_collection_id__sort_by_height_asc_is_reverse_of_desc(
    db_session: Session,
) -> None:
    collection = create_collection(session=db_session)
    collection_id = collection.collection_id

    # Two images share the same height (200) to test tiebreaker behaviour.
    create_image(
        session=db_session, collection_id=collection_id, file_path_abs="/c.png", height=300
    )
    create_image(
        session=db_session, collection_id=collection_id, file_path_abs="/a.png", height=200
    )
    create_image(
        session=db_session, collection_id=collection_id, file_path_abs="/b.png", height=200
    )
    create_image(
        session=db_session, collection_id=collection_id, file_path_abs="/d.png", height=100
    )

    result_asc = image_resolver.get_all_by_collection_id(
        session=db_session,
        collection_id=collection_id,
        order_by=[OrderByField(ImageSampleField.height)],
    )
    result_desc = image_resolver.get_all_by_collection_id(
        session=db_session,
        collection_id=collection_id,
        order_by=[OrderByField(ImageSampleField.height).desc()],
    )

    asc_paths = [s.file_path_abs for s in result_asc.samples]
    desc_paths = [s.file_path_abs for s in result_desc.samples]

    assert asc_paths == list(reversed(desc_paths))
    assert result_asc.order_values == [100.0, 200.0, 200.0, 300.0]
    assert result_desc.order_values == [300.0, 200.0, 200.0, 100.0]


def _square(x_min: float, y_min: float, x_max: float, y_max: float) -> EmbeddingRegion:
    return EmbeddingRegion(
        polygon=[
            Point2D(x=x_min, y=y_min),
            Point2D(x=x_max, y=y_min),
            Point2D(x=x_max, y=y_max),
            Point2D(x=x_min, y=y_max),
        ]
    )


def _setup_collection_with_2d_coordinates(
    session: Session,
    coordinates: list[tuple[float, float]],
) -> tuple[UUID, list[ImageTable]]:
    """Create a collection whose samples have the given cached 2D projection coordinates.

    Returns the collection id and the created images in the same order as ``coordinates``.
    """
    collection = create_collection(session=session)
    collection_id = collection.collection_id
    embedding_model = create_embedding_model(
        session=session,
        collection_id=collection_id,
        embedding_dimension=3,
        set_as_default=True,
    )
    images = create_samples_with_embeddings(
        session=session,
        collection_id=collection_id,
        embedding_model_id=embedding_model.embedding_model_id,
        images_and_embeddings=[
            (ImageStub(path=f"sample_{index}.png"), [float(index) + 0.1, 0.2, 0.3])
            for index in range(len(coordinates))
        ],
    )
    coordinates_by_sample = {
        image.sample_id: coordinate for image, coordinate in zip(images, coordinates)
    }
    # Seed the cached 2D projection so the region resolver reads deterministic coordinates
    # instead of recomputing them.
    create_saved_plot(
        session=session,
        collection_id=collection_id,
        embedding_model_id=embedding_model.embedding_model_id,
        coordinates=coordinates_by_sample,
    )
    return collection_id, images


def test_get_all_by_collection_id__with_embedding_region_filter(db_session: Session) -> None:
    """A region filter returns only the samples whose 2D coordinates fall inside the polygon."""
    collection_id, images = _setup_collection_with_2d_coordinates(
        session=db_session,
        coordinates=[(1.0, 1.0), (5.0, 5.0), (100.0, 100.0)],
    )

    result = image_resolver.get_all_by_collection_id(
        session=db_session,
        collection_id=collection_id,
        filters=ImageFilter(
            sample_filter=SampleFilter(
                embedding_region=_square(x_min=0, y_min=0, x_max=10, y_max=10),
            )
        ),
    )

    # Only the first two samples sit inside the square; the far-away one is excluded.
    assert {sample.sample_id for sample in result.samples} == {
        images[0].sample_id,
        images[1].sample_id,
    }
    assert result.total_count == 2


def test_get_all_by_collection_id__with_empty_embedding_region_filter(db_session: Session) -> None:
    """A region enclosing no points matches nothing (rather than everything)."""
    collection_id, _images = _setup_collection_with_2d_coordinates(
        session=db_session,
        coordinates=[(1.0, 1.0), (5.0, 5.0)],
    )

    result = image_resolver.get_all_by_collection_id(
        session=db_session,
        collection_id=collection_id,
        filters=ImageFilter(
            sample_filter=SampleFilter(
                embedding_region=_square(x_min=50, y_min=50, x_max=60, y_max=60),
            )
        ),
    )

    assert result.samples == []
    assert result.total_count == 0


def test_get_all_by_collection_id__embedding_region_combined_with_dimension_filter(
    db_session: Session,
) -> None:
    """A region filter and a dimension filter intersect: both must hold for a sample to match."""
    collection = create_collection(session=db_session)
    collection_id = collection.collection_id
    embedding_model = create_embedding_model(
        session=db_session,
        collection_id=collection_id,
        embedding_dimension=3,
        set_as_default=True,
    )
    # Two samples fall inside the region below, but only one also satisfies the width filter.
    images = create_samples_with_embeddings(
        session=db_session,
        collection_id=collection_id,
        images_and_embeddings=[
            (ImageStub(path="inside_wide.png", width=800), [0.1, 0.2, 0.3]),
            (ImageStub(path="inside_narrow.png", width=100), [1.1, 0.2, 0.3]),
            (ImageStub(path="outside_wide.png", width=800), [2.1, 0.2, 0.3]),
        ],
        embedding_model_id=embedding_model.embedding_model_id,
    )
    coordinates = {
        images[0].sample_id: (1.0, 1.0),  # inside region, wide
        images[1].sample_id: (2.0, 2.0),  # inside region, narrow
        images[2].sample_id: (100.0, 100.0),  # outside region, wide
    }

    create_saved_plot(
        session=db_session,
        collection_id=collection_id,
        embedding_model_id=embedding_model.embedding_model_id,
        coordinates=coordinates,
    )

    result = image_resolver.get_all_by_collection_id(
        session=db_session,
        collection_id=collection_id,
        filters=ImageFilter(
            sample_filter=SampleFilter(
                embedding_region=_square(x_min=0, y_min=0, x_max=10, y_max=10),
            ),
            width=FilterDimensions(min=500),
        ),
    )

    # inside_narrow is inside the region but too narrow; outside_wide is wide but outside.
    assert [sample.sample_id for sample in result.samples] == [images[0].sample_id]
    assert result.total_count == 1


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, None),
        (True, None),
        (False, None),
        (1, 1.0),
        (1.5, 1.5),
        ("text", None),
    ],
)
def test_coerce_order_value(value: object, expected: float | None) -> None:
    assert _coerce_order_value(value) == expected


def test_get_all_by_collection_id__sort_by_large_numeric_metadata(db_session: Session) -> None:
    """Large values must keep full precision when sorting.

    These collapse to the same value in single precision, and the raw-value
    tiebreaker would then order them lexicographically, i.e. backwards.
    """
    collection = create_collection(session=db_session)
    collection_id = collection.collection_id

    image_a = create_image(
        session=db_session, collection_id=collection_id, file_path_abs="/images/a.png"
    )
    image_b = create_image(
        session=db_session, collection_id=collection_id, file_path_abs="/images/b.png"
    )

    metadata_resolver.bulk_update_metadata(
        db_session,
        [
            (image_a.sample_id, {"timestamp_ms": 10000000000001}),
            (image_b.sample_id, {"timestamp_ms": 9999999999999}),
        ],
    )

    result = image_resolver.get_all_by_collection_id(
        session=db_session,
        collection_id=collection_id,
        order_by=[OrderByMetadataField("timestamp_ms")],
    )

    assert [s.file_name for s in result.samples] == ["b.png", "a.png"]
    assert result.order_values == [9999999999999.0, 10000000000001.0]


def test_get_all_by_collection_id__sort_by_metadata_key_containing_a_dot(
    db_session: Session,
) -> None:
    """A key containing a dot must not be mistaken for a path into a nested object.

    ``a.b`` is a numerical key in its own right while ``a`` holds a nested string at
    ``b``. Reading the type and the value with different syntaxes would declare the
    field numerical and then hand ``"hello"`` to the cast, failing the query.
    """
    collection = create_collection(session=db_session)
    collection_id = collection.collection_id

    image_a = create_image(
        session=db_session, collection_id=collection_id, file_path_abs="/images/a.png"
    )
    image_b = create_image(
        session=db_session, collection_id=collection_id, file_path_abs="/images/b.png"
    )

    metadata_resolver.bulk_update_metadata(
        db_session,
        [
            (image_a.sample_id, {"a.b": 5, "a": {"b": "hello"}}),
            (image_b.sample_id, {"a.b": 3, "a": {"b": "world"}}),
        ],
    )

    result = image_resolver.get_all_by_collection_id(
        session=db_session,
        collection_id=collection_id,
        order_by=[OrderByMetadataField("a.b")],
    )

    assert len(result.samples) == 2


def test_get_all_by_collection_id__sort_by_metadata_places_missing_values_last(
    db_session: Session,
) -> None:
    """Samples without a value sort last in both directions, on either backend."""
    collection = create_collection(session=db_session)
    collection_id = collection.collection_id

    image_a = create_image(
        session=db_session, collection_id=collection_id, file_path_abs="/images/a.png"
    )
    image_b = create_image(
        session=db_session, collection_id=collection_id, file_path_abs="/images/b.png"
    )
    create_image(session=db_session, collection_id=collection_id, file_path_abs="/images/c.png")

    metadata_resolver.bulk_update_metadata(
        db_session,
        [
            (image_a.sample_id, {"score": 9}),
            (image_b.sample_id, {"score": 100}),
        ],
    )

    ascending = image_resolver.get_all_by_collection_id(
        session=db_session,
        collection_id=collection_id,
        order_by=[OrderByMetadataField("score")],
    )
    descending = image_resolver.get_all_by_collection_id(
        session=db_session,
        collection_id=collection_id,
        order_by=[OrderByMetadataField("score").desc()],
    )

    assert [s.file_name for s in ascending.samples] == ["a.png", "b.png", "c.png"]
    assert [s.file_name for s in descending.samples] == ["b.png", "a.png", "c.png"]


@pytest.mark.usefixtures("workflow_tables")
def test_get_all_by_collection_id__workflow_states(
    db_session: Session,
) -> None:
    collection_id = create_collection(session=db_session).collection_id
    images = create_images(
        db_session=db_session,
        collection_id=collection_id,
        images=[ImageStub(path="a.png"), ImageStub(path="b.png"), ImageStub(path="c.png")],
    )
    project_id = helpers_workflow.create_project(session=db_session, dataset_id=collection_id)
    helpers_workflow.add_batch_files(
        session=db_session,
        project_id=project_id,
        states={images[0].sample_id: "accepted", images[1].sample_id: "in_progress"},
    )
    filters = ImageFilter(
        sample_filter=SampleFilter(
            workflow_states=[WorkflowStatus.ACCEPTED, WorkflowStatus.NOT_IN_WORKFLOW]
        )
    )

    result = image_resolver.get_all_by_collection_id(
        session=db_session, collection_id=collection_id, filters=filters
    )

    assert [image.sample_id for image in result.samples] == [
        images[0].sample_id,
        images[2].sample_id,
    ]
    assert result.total_count == 2


def _create_batched_images(db_session: Session) -> tuple[UUID, UUID, list[ImageTable]]:
    """Create a dataset with 3 images; a.png and b.png are batched, c.png is not."""
    collection_id = create_collection(session=db_session).collection_id
    images = create_images(
        db_session=db_session,
        collection_id=collection_id,
        images=[ImageStub(path="a.png"), ImageStub(path="b.png"), ImageStub(path="c.png")],
    )
    project_id = helpers_workflow.create_project(session=db_session, dataset_id=collection_id)
    helpers_workflow.add_batch_files(
        session=db_session,
        project_id=project_id,
        states={images[0].sample_id: "in_review", images[1].sample_id: "accepted"},
    )
    return collection_id, project_id, images


def _batch_id(db_session: Session, sample_id: UUID) -> UUID:
    return db_session.execute(
        sqlalchemy.select(batch_file_table.c.batch_id).where(
            batch_file_table.c.sample_id == sample_id
        )
    ).scalar_one()


@pytest.mark.usefixtures("workflow_tables")
def test_get_all_by_collection_id__workflow(db_session: Session) -> None:
    collection_id, project_id, images = _create_batched_images(db_session=db_session)

    result = image_resolver.get_all_by_collection_id(
        session=db_session, collection_id=collection_id
    )

    assert [image.sample_id for image in result.samples] == [i.sample_id for i in images]
    assert result.workflows == [
        SampleWorkflowView(
            project_id=project_id,
            batch_id=_batch_id(db_session=db_session, sample_id=images[0].sample_id),
            state=WorkflowStatus.IN_REVIEW,
        ),
        SampleWorkflowView(
            project_id=project_id,
            batch_id=_batch_id(db_session=db_session, sample_id=images[1].sample_id),
            state=WorkflowStatus.ACCEPTED,
        ),
        None,
    ]


@pytest.mark.usefixtures("workflow_tables")
def test_get_all_by_collection_id__workflow_with_filter_and_pagination(
    db_session: Session,
) -> None:
    collection_id, _, images = _create_batched_images(db_session=db_session)
    filters = ImageFilter(
        sample_filter=SampleFilter(
            workflow_states=[WorkflowStatus.ACCEPTED, WorkflowStatus.NOT_IN_WORKFLOW]
        )
    )

    result = image_resolver.get_all_by_collection_id(
        session=db_session,
        collection_id=collection_id,
        filters=filters,
        pagination=Paginated(offset=0, limit=1),
    )

    assert [image.sample_id for image in result.samples] == [images[1].sample_id]
    assert result.workflows is not None
    assert [w.state if w else None for w in result.workflows] == [WorkflowStatus.ACCEPTED]


@pytest.mark.usefixtures("workflow_tables")
def test_get_all_by_collection_id__workflow_with_similarity(db_session: Session) -> None:
    collection_id, _, images = _create_batched_images(db_session=db_session)
    embedding_model = create_embedding_model(
        session=db_session, collection_id=collection_id, embedding_dimension=2, set_as_default=True
    )
    for image, embedding in zip(images, [[1.0, 0.0], [0.0, 1.0], [-1.0, 0.0]]):
        create_sample_embedding(
            session=db_session,
            sample_id=image.sample_id,
            embedding=embedding,
            embedding_model_id=embedding_model.embedding_model_id,
        )

    result = image_resolver.get_all_by_collection_id(
        session=db_session, collection_id=collection_id, text_embedding=[-1.0, 0.0]
    )

    assert [image.sample_id for image in result.samples] == [
        images[2].sample_id,
        images[1].sample_id,
        images[0].sample_id,
    ]
    assert result.workflows is not None
    assert [w.state if w else None for w in result.workflows] == [
        None,
        WorkflowStatus.ACCEPTED,
        WorkflowStatus.IN_REVIEW,
    ]


@pytest.mark.usefixtures("workflow_tables")
def test_get_all_by_collection_id__workflow_no_project(db_session: Session) -> None:
    collection_id = create_collection(session=db_session).collection_id
    create_images(
        db_session=db_session,
        collection_id=collection_id,
        images=[ImageStub(path="a.png"), ImageStub(path="b.png")],
    )
    statements: list[str] = []

    def listener(*args: object) -> None:
        statements.append(str(args[2]))

    engine = db_session.get_bind()
    sqlalchemy.event.listen(engine, "before_cursor_execute", listener)
    try:
        result = image_resolver.get_all_by_collection_id(
            session=db_session, collection_id=collection_id
        )
    finally:
        sqlalchemy.event.remove(engine, "before_cursor_execute", listener)

    assert result.workflows == [None, None]
    assert not any("batch_file" in statement for statement in statements)


def test_get_all_by_collection_id__workflow_no_workflow_tables(db_session: Session) -> None:
    collection_id = create_collection(session=db_session).collection_id
    create_images(
        db_session=db_session, collection_id=collection_id, images=[ImageStub(path="a.png")]
    )

    result = image_resolver.get_all_by_collection_id(
        session=db_session, collection_id=collection_id
    )

    assert result.workflows == [None]


@pytest.mark.usefixtures("workflow_tables")
def test_get_all_by_collection_id__workflow_reads_only_the_page(db_session: Session) -> None:
    # The batch lookup runs on the page's samples only. Joined into the sorted, paged query,
    # Postgres joins every sample of the collection before the sort (ticket 06: +37 ms at
    # offset 20,000 on 100k samples).
    collection_id, _, _ = _create_batched_images(db_session=db_session)
    statements: list[str] = []

    def listener(*args: object) -> None:
        statements.append(str(args[2]))

    engine = db_session.get_bind()
    sqlalchemy.event.listen(engine, "before_cursor_execute", listener)
    try:
        result = image_resolver.get_all_by_collection_id(
            session=db_session,
            collection_id=collection_id,
            pagination=Paginated(offset=1, limit=1),
        )
    finally:
        sqlalchemy.event.remove(engine, "before_cursor_execute", listener)

    batch_file_statements = [s for s in statements if "batch_file" in s]
    assert len(batch_file_statements) == 1
    assert "OFFSET" not in batch_file_statements[0]
    assert "ORDER BY" not in batch_file_statements[0]
    assert result.workflows is not None
    assert len(result.workflows) == 1
