from collections.abc import Generator

import pytest
from pytest_mock import MockerFixture
from sqlmodel import Session

from lightly_studio.core.dataset_query.image_sample_field import ImageSampleField
from lightly_studio.core.dataset_query.order_by import (
    OrderByEvaluationMetricField,
    OrderByExpression,
    OrderByField,
    OrderByMetadataField,
)
from lightly_studio.models.embedding_region import EmbeddingRegion, Point2D
from lightly_studio.models.workflow import SampleWorkflowView, WorkflowStatus
from lightly_studio.resolvers import embedding_region_resolver, image_resolver, metadata_resolver
from lightly_studio.resolvers.annotations.annotations_filter import AnnotationsFilter
from lightly_studio.resolvers.image_filter import ImageFilter
from lightly_studio.resolvers.sample_resolver.sample_filter import SampleFilter
from tests import helpers_resolvers, helpers_workflow
from tests.helpers_resolvers import AnnotationDetails
from tests.resolvers.evaluation_sample_metric_resolver.helpers import (
    SampleMetricStub,
    create_run,
    create_sample_metrics,
)


@pytest.fixture
def workflow_tables(db_session: Session) -> Generator[None, None, None]:
    with helpers_workflow.workflow_tables(session=db_session):
        yield


def test_get_adjacent_images__orders_by_path(db_session: Session) -> None:
    collection = helpers_resolvers.create_collection(session=db_session)
    collection_id = collection.collection_id

    image_a = helpers_resolvers.create_image(
        session=db_session,
        collection_id=collection_id,
        file_path_abs="/images/a.png",
    )
    image_b = helpers_resolvers.create_image(
        session=db_session,
        collection_id=collection_id,
        file_path_abs="/images/b.png",
    )
    image_c = helpers_resolvers.create_image(
        session=db_session,
        collection_id=collection_id,
        file_path_abs="/images/c.png",
    )

    result = image_resolver.get_adjacent_images(
        session=db_session,
        sample_id=image_b.sample_id,
        collection_id=collection_id,
    )

    assert result is not None
    assert result.previous_sample_id == image_a.sample_id
    assert result.sample_id == image_b.sample_id
    assert result.next_sample_id == image_c.sample_id
    assert result.current_sample_position == 2
    assert result.total_count == 3


def test_get_adjacent_images__respects_sample_ids(db_session: Session) -> None:
    collection = helpers_resolvers.create_collection(session=db_session)
    collection_id = collection.collection_id

    helpers_resolvers.create_image(
        session=db_session,
        collection_id=collection_id,
        file_path_abs="/images/a.png",
    )
    image_b = helpers_resolvers.create_image(
        session=db_session,
        collection_id=collection_id,
        file_path_abs="/images/b.png",
    )
    image_c = helpers_resolvers.create_image(
        session=db_session,
        collection_id=collection_id,
        file_path_abs="/images/c.png",
    )

    result = image_resolver.get_adjacent_images(
        session=db_session,
        sample_id=image_c.sample_id,
        collection_id=collection_id,
        filters=ImageFilter(
            sample_filter=SampleFilter(sample_ids=[image_b.sample_id, image_c.sample_id])
        ),
    )

    assert result is not None
    assert result.previous_sample_id == image_b.sample_id
    assert result.sample_id == image_c.sample_id
    assert result.next_sample_id is None
    assert result.current_sample_position == 2
    assert result.total_count == 2


def test_get_adjacent_images__respects_embedding_region(
    db_session: Session, mocker: MockerFixture
) -> None:
    collection = helpers_resolvers.create_collection(session=db_session)
    collection_id = collection.collection_id

    image_a = helpers_resolvers.create_image(
        session=db_session,
        collection_id=collection_id,
        file_path_abs="/images/a.png",
    )
    helpers_resolvers.create_image(
        session=db_session,
        collection_id=collection_id,
        file_path_abs="/images/b.png",
    )
    image_c = helpers_resolvers.create_image(
        session=db_session,
        collection_id=collection_id,
        file_path_abs="/images/c.png",
    )
    mocker.patch.object(
        embedding_region_resolver,
        "get_sample_ids_in_region",
        return_value=[image_a.sample_id, image_c.sample_id],
    )

    result = image_resolver.get_adjacent_images(
        session=db_session,
        sample_id=image_c.sample_id,
        collection_id=collection_id,
        filters=ImageFilter(
            sample_filter=SampleFilter(
                embedding_region=EmbeddingRegion(
                    polygon=[Point2D(x=0, y=0), Point2D(x=1, y=0), Point2D(x=1, y=1)]
                )
            )
        ),
    )

    assert result is not None
    assert result.previous_sample_id == image_a.sample_id
    assert result.sample_id == image_c.sample_id
    assert result.next_sample_id is None
    assert result.current_sample_position == 2
    assert result.total_count == 2


def test_get_adjacent_images__respects_annotation_filter(db_session: Session) -> None:
    collection = helpers_resolvers.create_collection(session=db_session)
    collection_id = collection.collection_id

    dog_label = helpers_resolvers.create_annotation_label(
        session=db_session,
        root_collection_id=collection_id,
        label_name="dog",
    )
    cat_label = helpers_resolvers.create_annotation_label(
        session=db_session,
        root_collection_id=collection_id,
        label_name="cat",
    )

    image_a = helpers_resolvers.create_image(
        session=db_session,
        collection_id=collection_id,
        file_path_abs="/images/a.png",
    )
    image_b = helpers_resolvers.create_image(
        session=db_session,
        collection_id=collection_id,
        file_path_abs="/images/b.png",
    )
    image_c = helpers_resolvers.create_image(
        session=db_session,
        collection_id=collection_id,
        file_path_abs="/images/c.png",
    )

    helpers_resolvers.create_annotations(
        session=db_session,
        collection_id=collection_id,
        annotations=[
            AnnotationDetails(
                sample_id=image_a.sample_id,
                annotation_label_id=dog_label.annotation_label_id,
            ),
            AnnotationDetails(
                sample_id=image_b.sample_id,
                annotation_label_id=dog_label.annotation_label_id,
            ),
            AnnotationDetails(
                sample_id=image_c.sample_id,
                annotation_label_id=cat_label.annotation_label_id,
            ),
        ],
    )

    result = image_resolver.get_adjacent_images(
        session=db_session,
        sample_id=image_b.sample_id,
        collection_id=collection_id,
        filters=ImageFilter(
            sample_filter=SampleFilter(
                annotations_filter=AnnotationsFilter(
                    annotation_label_ids=[dog_label.annotation_label_id],
                ),
            )
        ),
    )

    assert result is not None
    assert result.previous_sample_id == image_a.sample_id
    assert result.sample_id == image_b.sample_id
    assert result.next_sample_id is None
    assert result.current_sample_position == 2
    assert result.total_count == 2


def test_get_adjacent_images__with_similarity(db_session: Session) -> None:
    collection = helpers_resolvers.create_collection(session=db_session)
    collection_id = collection.collection_id

    embedding_model = helpers_resolvers.create_embedding_model(
        session=db_session,
        collection_id=collection_id,
        embedding_model_name="embedding-for-adjacency",
        embedding_dimension=2,
        set_as_default=True,
    )

    image_a = helpers_resolvers.create_image(
        session=db_session,
        collection_id=collection_id,
        file_path_abs="/images/a.png",
    )
    image_b = helpers_resolvers.create_image(
        session=db_session,
        collection_id=collection_id,
        file_path_abs="/images/b.png",
    )
    image_c = helpers_resolvers.create_image(
        session=db_session,
        collection_id=collection_id,
        file_path_abs="/images/c.png",
    )

    helpers_resolvers.create_sample_embedding(
        session=db_session,
        sample_id=image_a.sample_id,
        embedding_model_id=embedding_model.embedding_model_id,
        embedding=[0.0, 1.0],
    )
    helpers_resolvers.create_sample_embedding(
        session=db_session,
        sample_id=image_b.sample_id,
        embedding_model_id=embedding_model.embedding_model_id,
        embedding=[0.5, 1.0],
    )
    helpers_resolvers.create_sample_embedding(
        session=db_session,
        sample_id=image_c.sample_id,
        embedding_model_id=embedding_model.embedding_model_id,
        embedding=[1.0, 1.0],
    )

    result = image_resolver.get_adjacent_images(
        session=db_session,
        sample_id=image_c.sample_id,
        collection_id=collection_id,
        text_embedding=[1.0, 1.0],
    )

    assert result is not None
    assert result.previous_sample_id is None
    assert result.sample_id == image_c.sample_id
    assert result.next_sample_id == image_b.sample_id
    assert result.current_sample_position == 1
    assert result.total_count == 3


def test_get_adjacent_images__sort_by_file_name(db_session: Session) -> None:
    collection = helpers_resolvers.create_collection(session=db_session)
    collection_id = collection.collection_id

    # Insert in non-sorted order to verify sorting is applied
    image_b = helpers_resolvers.create_image(
        session=db_session,
        collection_id=collection_id,
        file_path_abs="/images/b.png",
    )
    image_a = helpers_resolvers.create_image(
        session=db_session,
        collection_id=collection_id,
        file_path_abs="/images/a.png",
    )
    image_c = helpers_resolvers.create_image(
        session=db_session,
        collection_id=collection_id,
        file_path_abs="/images/c.png",
    )

    # Sorted order is a, b, c — so image_b's previous is a, next is c
    result = image_resolver.get_adjacent_images(
        session=db_session,
        sample_id=image_b.sample_id,
        collection_id=collection_id,
        order_by=[OrderByField(ImageSampleField.file_name)],
    )

    assert result is not None
    assert result.previous_sample_id == image_a.sample_id
    assert result.sample_id == image_b.sample_id
    assert result.next_sample_id == image_c.sample_id


def test_get_adjacent_images__sort_by_file_name_desc(db_session: Session) -> None:
    collection = helpers_resolvers.create_collection(session=db_session)
    collection_id = collection.collection_id

    # Insert in non-sorted order to verify sorting is applied
    image_b = helpers_resolvers.create_image(
        session=db_session,
        collection_id=collection_id,
        file_path_abs="/images/b.png",
    )
    image_a = helpers_resolvers.create_image(
        session=db_session,
        collection_id=collection_id,
        file_path_abs="/images/a.png",
    )
    image_c = helpers_resolvers.create_image(
        session=db_session,
        collection_id=collection_id,
        file_path_abs="/images/c.png",
    )

    # Descending: sorted order is c, b, a — so image_b's previous is c, next is a
    result = image_resolver.get_adjacent_images(
        session=db_session,
        sample_id=image_b.sample_id,
        collection_id=collection_id,
        order_by=[OrderByField(ImageSampleField.file_name).desc()],
    )

    assert result is not None
    assert result.previous_sample_id == image_c.sample_id
    assert result.sample_id == image_b.sample_id
    assert result.next_sample_id == image_a.sample_id


def test_get_adjacent_images__sort_by_width_desc_with_duplicate_values(db_session: Session) -> None:
    collection = helpers_resolvers.create_collection(session=db_session)
    collection_id = collection.collection_id

    image_b = helpers_resolvers.create_image(
        session=db_session,
        collection_id=collection_id,
        file_path_abs="/images/b.png",
        width=1920,
    )
    image_a = helpers_resolvers.create_image(
        session=db_session,
        collection_id=collection_id,
        file_path_abs="/images/a.png",
        width=1920,
    )
    image_c = helpers_resolvers.create_image(
        session=db_session,
        collection_id=collection_id,
        file_path_abs="/images/c.png",
        width=1080,
    )

    # Both image_a and image_b have width=1920. The secondary tiebreaker is file_path_abs DESC
    # (matching the primary direction), so b.png comes before a.png.
    # Order: b.png (1920), a.png (1920), c.png (1080)
    result = image_resolver.get_adjacent_images(
        session=db_session,
        sample_id=image_a.sample_id,
        collection_id=collection_id,
        order_by=[OrderByField(ImageSampleField.width).desc()],
    )

    assert result is not None
    assert result.previous_sample_id == image_b.sample_id
    assert result.sample_id == image_a.sample_id
    assert result.next_sample_id == image_c.sample_id


def test_get_adjacent_images__returns_none_when_sample_not_in_filter(db_session: Session) -> None:
    collection = helpers_resolvers.create_collection(session=db_session)
    collection_1 = helpers_resolvers.create_collection(
        session=db_session, collection_name="collection_1"
    )

    image_a = helpers_resolvers.create_image(
        session=db_session,
        collection_id=collection.collection_id,
        file_path_abs="/images/a.png",
    )
    helpers_resolvers.create_image(
        session=db_session,
        collection_id=collection.collection_id,
        file_path_abs="/images/b.png",
    )

    # Use a filter that includes only samples from collection_1,
    # which does not include image_a.sample_id
    result = image_resolver.get_adjacent_images(
        session=db_session,
        sample_id=image_a.sample_id,
        collection_id=collection_1.collection_id,
    )

    assert result is None


def test_get_adjacent_images__sort_by_metadata_field(db_session: Session) -> None:
    collection = helpers_resolvers.create_collection(session=db_session)
    collection_id = collection.collection_id

    image_a = helpers_resolvers.create_image(
        session=db_session, collection_id=collection_id, file_path_abs="/images/a.png"
    )
    image_b = helpers_resolvers.create_image(
        session=db_session, collection_id=collection_id, file_path_abs="/images/b.png"
    )
    image_c = helpers_resolvers.create_image(
        session=db_session, collection_id=collection_id, file_path_abs="/images/c.png"
    )

    # score order: b(1) < c(2) < a(3), so sorted sequence is b, c, a
    metadata_resolver.bulk_update_metadata(
        db_session,
        [
            (image_a.sample_id, {"score": 3}),
            (image_b.sample_id, {"score": 1}),
            (image_c.sample_id, {"score": 2}),
        ],
    )

    result = image_resolver.get_adjacent_images(
        session=db_session,
        sample_id=image_c.sample_id,
        collection_id=collection_id,
        order_by=[OrderByMetadataField("score")],
    )

    assert result is not None
    assert result.previous_sample_id == image_b.sample_id
    assert result.sample_id == image_c.sample_id
    assert result.next_sample_id == image_a.sample_id


def test_get_adjacent_images__sort_by_numeric_metadata_field_without_cast(
    db_session: Session,
) -> None:
    """Numeric metadata sorts numerically without the caller declaring the type."""
    collection = helpers_resolvers.create_collection(session=db_session)
    collection_id = collection.collection_id

    image_a = helpers_resolvers.create_image(
        session=db_session, collection_id=collection_id, file_path_abs="/images/a.png"
    )
    image_b = helpers_resolvers.create_image(
        session=db_session, collection_id=collection_id, file_path_abs="/images/b.png"
    )
    image_c = helpers_resolvers.create_image(
        session=db_session, collection_id=collection_id, file_path_abs="/images/c.png"
    )

    # Numeric order: b(9) < c(10) < a(100). Lexicographically it would be c, a, b.
    metadata_resolver.bulk_update_metadata(
        db_session,
        [
            (image_a.sample_id, {"score": 100}),
            (image_b.sample_id, {"score": 9}),
            (image_c.sample_id, {"score": 10}),
        ],
    )

    result = image_resolver.get_adjacent_images(
        session=db_session,
        sample_id=image_c.sample_id,
        collection_id=collection_id,
        order_by=[OrderByMetadataField("score")],
    )

    assert result is not None
    assert result.previous_sample_id == image_b.sample_id
    assert result.sample_id == image_c.sample_id
    assert result.next_sample_id == image_a.sample_id


def test_get_adjacent_images__sort_by_evaluation_metric(db_session: Session) -> None:
    collection = helpers_resolvers.create_collection(session=db_session)
    collection_id = collection.collection_id

    run = create_run(session=db_session, collection_id=collection_id)
    image_a = helpers_resolvers.create_image(session=db_session, collection_id=collection_id)
    image_b = helpers_resolvers.create_image(
        session=db_session, collection_id=collection_id, file_path_abs="/images/b.png"
    )
    image_c = helpers_resolvers.create_image(
        session=db_session, collection_id=collection_id, file_path_abs="/images/c.png"
    )

    # score order: b(1) < c(2) < a(3), so sorted sequence is b, c, a
    create_sample_metrics(
        session=db_session,
        run_id=run.id,
        sample_metrics=[
            SampleMetricStub(sample_id=image_a.sample_id, metrics={"score": 3.0}),
            SampleMetricStub(sample_id=image_b.sample_id, metrics={"score": 1.0}),
            SampleMetricStub(sample_id=image_c.sample_id, metrics={"score": 2.0}),
        ],
    )

    result = image_resolver.get_adjacent_images(
        session=db_session,
        sample_id=image_c.sample_id,
        collection_id=collection_id,
        order_by=[OrderByEvaluationMetricField("test_run", "score")],
    )

    assert result is not None
    assert result.previous_sample_id == image_b.sample_id
    assert result.sample_id == image_c.sample_id
    assert result.next_sample_id == image_a.sample_id


@pytest.mark.parametrize(
    "order_by",
    [
        None,
        # A metadata sort takes the window-function path.
        [OrderByMetadataField("score")],
    ],
)
@pytest.mark.usefixtures("workflow_tables")
def test_get_adjacent_images__respects_workflow_states(
    db_session: Session,
    order_by: list[OrderByExpression] | None,
) -> None:
    collection = helpers_resolvers.create_collection(session=db_session)
    collection_id = collection.collection_id
    images = [
        helpers_resolvers.create_image(
            session=db_session, collection_id=collection_id, file_path_abs=f"/images/{name}.png"
        )
        for name in ["a", "b", "c", "d", "e"]
    ]
    metadata_resolver.bulk_update_metadata(
        db_session, [(image.sample_id, {"score": index}) for index, image in enumerate(images)]
    )
    project_id = helpers_workflow.create_project(session=db_session, dataset_id=collection_id)
    helpers_workflow.add_batch_files(
        session=db_session,
        project_id=project_id,
        states={
            images[0].sample_id: "in_review",
            images[1].sample_id: "accepted",
            images[2].sample_id: "in_review",
            images[4].sample_id: "in_review",
        },
    )
    filters = ImageFilter(sample_filter=SampleFilter(workflow_states=[WorkflowStatus.IN_REVIEW]))

    result = image_resolver.get_adjacent_images(
        session=db_session,
        sample_id=images[2].sample_id,
        collection_id=collection_id,
        filters=filters,
        order_by=order_by,
    )

    assert result is not None
    assert result.previous_sample_id == images[0].sample_id
    assert result.next_sample_id == images[4].sample_id
    assert result.current_sample_position == 2
    assert result.total_count == 3


@pytest.mark.parametrize(
    "order_by",
    [
        None,
        [OrderByMetadataField("score")],
    ],
)
@pytest.mark.usefixtures("workflow_tables")
def test_get_adjacent_images__returns_neighbour_workflow(
    db_session: Session,
    order_by: list[OrderByExpression] | None,
) -> None:
    collection = helpers_resolvers.create_collection(session=db_session)
    collection_id = collection.collection_id
    images = [
        helpers_resolvers.create_image(
            session=db_session, collection_id=collection_id, file_path_abs=f"/images/{name}.png"
        )
        for name in ["a", "b", "c", "d"]
    ]
    metadata_resolver.bulk_update_metadata(
        db_session, [(image.sample_id, {"score": index}) for index, image in enumerate(images)]
    )
    project_id = helpers_workflow.create_project(session=db_session, dataset_id=collection_id)
    batch_a = helpers_workflow.add_batch_files(
        session=db_session, project_id=project_id, states={images[0].sample_id: "in_review"}
    )
    batch_b = helpers_workflow.add_batch_files(
        session=db_session,
        project_id=project_id,
        states={images[1].sample_id: "in_review", images[2].sample_id: "accepted"},
    )

    middle = image_resolver.get_adjacent_images(
        session=db_session,
        sample_id=images[1].sample_id,
        collection_id=collection_id,
        order_by=order_by,
    )
    last = image_resolver.get_adjacent_images(
        session=db_session,
        sample_id=images[3].sample_id,
        collection_id=collection_id,
        order_by=order_by,
    )

    assert middle is not None
    assert middle.previous_workflow == SampleWorkflowView(
        project_id=project_id, batch_id=batch_a, state=WorkflowStatus.IN_REVIEW
    )
    assert middle.next_workflow == SampleWorkflowView(
        project_id=project_id, batch_id=batch_b, state=WorkflowStatus.ACCEPTED
    )
    assert last is not None
    assert last.previous_workflow is not None
    assert last.previous_workflow.batch_id == batch_b
    assert last.next_workflow is None


@pytest.mark.usefixtures("workflow_tables")
def test_get_adjacent_images__no_neighbour_workflow_without_project(db_session: Session) -> None:
    collection = helpers_resolvers.create_collection(session=db_session)
    images = [
        helpers_resolvers.create_image(
            session=db_session,
            collection_id=collection.collection_id,
            file_path_abs=f"/images/{name}.png",
        )
        for name in ["a", "b", "c"]
    ]

    result = image_resolver.get_adjacent_images(
        session=db_session, sample_id=images[1].sample_id, collection_id=collection.collection_id
    )

    assert result is not None
    assert result.previous_workflow is None
    assert result.next_workflow is None


@pytest.mark.parametrize(
    ("order_by", "text_embedding"),
    [
        # Plain sort: keyset path.
        (None, None),
        # Joined sort: window path.
        ([OrderByMetadataField("score")], None),
        # Similarity: window path with the similarity join.
        (None, [1.0, 0.0]),
    ],
)
@pytest.mark.usefixtures("workflow_tables")
def test_get_adjacent_images__keeps_place_when_sample_left_the_filter(
    db_session: Session,
    order_by: list[OrderByExpression] | None,
    text_embedding: list[float] | None,
) -> None:
    """A reviewer accepted the open sample, so it no longer matches "In review".

    Prev/next still follow the filtered order from the sample's position, and the sample keeps
    its place in the position and total, as in the grid that has not reloaded yet.
    """
    collection = helpers_resolvers.create_collection(session=db_session)
    collection_id = collection.collection_id
    embedding_model = helpers_resolvers.create_embedding_model(
        session=db_session,
        collection_id=collection_id,
        embedding_model_name="embedding-for-adjacency",
        embedding_dimension=2,
        set_as_default=True,
    )
    images = [
        helpers_resolvers.create_image(
            session=db_session, collection_id=collection_id, file_path_abs=f"/images/{name}.png"
        )
        for name in ["a", "b", "c", "d", "e"]
    ]
    for index, image in enumerate(images):
        # The angle to [1, 0] grows with the index, so similarity order is a, b, c, d, e.
        helpers_resolvers.create_sample_embedding(
            session=db_session,
            sample_id=image.sample_id,
            embedding_model_id=embedding_model.embedding_model_id,
            embedding=[1.0, index * 0.5],
        )
    metadata_resolver.bulk_update_metadata(
        db_session, [(image.sample_id, {"score": index}) for index, image in enumerate(images)]
    )
    project_id = helpers_workflow.create_project(session=db_session, dataset_id=collection_id)
    helpers_workflow.add_batch_files(
        session=db_session,
        project_id=project_id,
        states={
            images[0].sample_id: "in_review",
            images[1].sample_id: "in_review",
            # The open sample, just accepted.
            images[2].sample_id: "accepted",
            images[3].sample_id: "accepted",
            images[4].sample_id: "in_review",
        },
    )

    result = image_resolver.get_adjacent_images(
        session=db_session,
        sample_id=images[2].sample_id,
        collection_id=collection_id,
        filters=ImageFilter(sample_filter=SampleFilter(workflow_states=[WorkflowStatus.IN_REVIEW])),
        text_embedding=text_embedding,
        order_by=order_by,
    )

    assert result is not None
    assert result.previous_sample_id == images[1].sample_id
    assert result.sample_id == images[2].sample_id
    assert result.next_sample_id == images[4].sample_id
    assert result.current_sample_position == 3
    assert result.total_count == 4
    assert result.next_workflow is not None
    assert result.next_workflow.state == WorkflowStatus.IN_REVIEW


@pytest.mark.parametrize("order_by", [None, [OrderByMetadataField("score")]])
@pytest.mark.usefixtures("workflow_tables")
def test_get_adjacent_images__sample_outside_filter_at_the_edges(
    db_session: Session,
    order_by: list[OrderByExpression] | None,
) -> None:
    collection = helpers_resolvers.create_collection(session=db_session)
    collection_id = collection.collection_id
    images = [
        helpers_resolvers.create_image(
            session=db_session, collection_id=collection_id, file_path_abs=f"/images/{name}.png"
        )
        for name in ["a", "b", "c"]
    ]
    metadata_resolver.bulk_update_metadata(
        db_session, [(image.sample_id, {"score": index}) for index, image in enumerate(images)]
    )
    project_id = helpers_workflow.create_project(session=db_session, dataset_id=collection_id)
    helpers_workflow.add_batch_files(
        session=db_session,
        project_id=project_id,
        states={
            images[0].sample_id: "rework",
            images[1].sample_id: "in_review",
            images[2].sample_id: "accepted",
        },
    )
    filters = ImageFilter(sample_filter=SampleFilter(workflow_states=[WorkflowStatus.IN_REVIEW]))

    first = image_resolver.get_adjacent_images(
        session=db_session,
        sample_id=images[0].sample_id,
        collection_id=collection_id,
        filters=filters,
        order_by=order_by,
    )
    last = image_resolver.get_adjacent_images(
        session=db_session,
        sample_id=images[2].sample_id,
        collection_id=collection_id,
        filters=filters,
        order_by=order_by,
    )

    assert first is not None
    assert (first.previous_sample_id, first.next_sample_id) == (None, images[1].sample_id)
    assert (first.current_sample_position, first.total_count) == (1, 2)
    assert last is not None
    assert (last.previous_sample_id, last.next_sample_id) == (images[1].sample_id, None)
    assert (last.current_sample_position, last.total_count) == (2, 2)


@pytest.mark.parametrize("order_by", [None, [OrderByMetadataField("score")]])
def test_get_adjacent_images__sample_of_another_collection_with_filter(
    db_session: Session,
    order_by: list[OrderByExpression] | None,
) -> None:
    collection = helpers_resolvers.create_collection(session=db_session)
    other = helpers_resolvers.create_collection(session=db_session, collection_name="other")
    image = helpers_resolvers.create_image(
        session=db_session, collection_id=collection.collection_id, file_path_abs="/images/a.png"
    )
    helpers_resolvers.create_image(
        session=db_session, collection_id=other.collection_id, file_path_abs="/images/b.png"
    )

    result = image_resolver.get_adjacent_images(
        session=db_session,
        sample_id=image.sample_id,
        collection_id=other.collection_id,
        filters=ImageFilter(sample_filter=SampleFilter(sample_ids=[image.sample_id])),
        order_by=order_by,
    )

    assert result is None
