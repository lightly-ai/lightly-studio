"""Tests for annotation filtering functionality."""

from __future__ import annotations

import uuid
from uuid import UUID

import pytest
from pytest_mock import MockerFixture
from sqlmodel import Session, col, select
from sqlmodel.sql.expression import SelectOfScalar

from lightly_studio.api.routes.api.validators import Paginated
from lightly_studio.models.annotation.annotation_base import (
    AnnotationBaseTable,
    AnnotationCreate,
    AnnotationType,
)
from lightly_studio.models.image import ImageTable
from lightly_studio.models.sample import SampleTable
from lightly_studio.resolvers import annotation_resolver
from lightly_studio.resolvers import annotation_resolver as annotations_resolver
from lightly_studio.resolvers.annotations.annotations_filter import (
    AnnotationsFilter,
)
from lightly_studio.resolvers.region_sample_ids_filter import RegionSampleIdsFilter
from tests.helpers_resolvers import (
    AnnotationDetails,
    ImageStub,
    create_annotation_label,
    create_annotations,
    create_collection,
    create_image,
    create_images,
    create_tag,
    explain_query,
)


def test_build_sample_ids_query__unfiltered_joins_sample_once() -> None:
    """An empty filter must not add the predicate-only aliased ``sample`` join."""
    query = AnnotationsFilter().build_sample_ids_query(collection_id=uuid.uuid4())

    assert _count_sample_joins(query) == 1


def test_build_sample_ids_query__filtered_joins_sample_for_predicates() -> None:
    """A filter with predicates still joins ``sample`` to apply them."""
    query = AnnotationsFilter(
        annotation_types=[AnnotationType.OBJECT_DETECTION]
    ).build_sample_ids_query(collection_id=uuid.uuid4())

    assert _count_sample_joins(query) == 2


@pytest.fixture
def filter_test_data(
    db_session: Session,
) -> tuple[AnnotationBaseTable, AnnotationBaseTable]:
    """Create test data for filter tests."""
    # Create collections
    collection1 = create_collection(session=db_session)
    collection2 = create_collection(session=db_session, collection_name="collection2")

    # Create samples
    image1 = create_image(
        session=db_session,
        collection_id=collection1.collection_id,
        file_path_abs="/path/to/sample1.png",
    )
    image2 = create_image(
        session=db_session,
        collection_id=collection2.collection_id,
        file_path_abs="/path/to/sample2.png",
    )

    # Create labels
    label1 = create_annotation_label(
        session=db_session, root_collection_id=collection1.collection_id, label_name="label1"
    )
    label2 = create_annotation_label(
        session=db_session, root_collection_id=collection2.collection_id, label_name="label2"
    )

    # Create tags
    tag1 = create_tag(session=db_session, collection_id=collection1.collection_id, tag_name="tag1")
    tag2 = create_tag(session=db_session, collection_id=collection2.collection_id, tag_name="tag2")

    # Create annotations for collection1
    annotation1_id = annotation_resolver.create_many(
        session=db_session,
        parent_collection_id=collection1.collection_id,
        annotations=[
            AnnotationCreate(
                annotation_label_id=label1.annotation_label_id,
                parent_sample_id=image1.sample_id,
                annotation_type=AnnotationType.OBJECT_DETECTION,
                x=0,
                y=0,
                width=100,
                height=100,
            )
        ],
    )[0]
    # Create annotations for collection2
    annotation2_id = annotation_resolver.create_many(
        session=db_session,
        parent_collection_id=collection2.collection_id,
        annotations=[
            AnnotationCreate(
                annotation_label_id=label2.annotation_label_id,
                parent_sample_id=image2.sample_id,
                annotation_type=AnnotationType.SEGMENTATION_MASK,
                segmentation_mask=[1, 2, 3, 4, 5],
                x=0,
                y=0,
                width=100,
                height=100,
            ),
        ],
    )[0]
    annotation1 = annotation_resolver.get_by_id(session=db_session, annotation_id=annotation1_id)
    assert annotation1
    annotation2 = annotation_resolver.get_by_id(session=db_session, annotation_id=annotation2_id)
    assert annotation2

    # Add tags to annotations
    annotation1.sample.tags.append(tag1)
    annotation2.sample.tags.append(tag2)
    db_session.commit()

    return annotation1, annotation2


def test_filter_by_collection(
    db_session: Session,
    filter_test_data: tuple[AnnotationBaseTable, AnnotationBaseTable],
) -> None:
    """Test filtering annotations by collection."""
    annotation1, _ = filter_test_data

    # Test filtering by collection
    collection_filter = AnnotationsFilter(collection_ids=[annotation1.sample.collection_id])
    filtered_annotations = annotations_resolver.get_all(
        session=db_session, filters=collection_filter
    ).annotations
    assert len(filtered_annotations) == 1
    assert filtered_annotations[0].sample.collection_id == annotation1.sample.collection_id


def test_filter_by_label(
    db_session: Session,
    filter_test_data: tuple[AnnotationBaseTable, AnnotationBaseTable],
) -> None:
    """Test filtering annotations by label."""
    annotation1, _ = filter_test_data

    # Test filtering by label
    label_filter = AnnotationsFilter(annotation_label_ids=[annotation1.annotation_label_id])
    filtered_annotations = annotations_resolver.get_all(
        session=db_session, filters=label_filter
    ).annotations
    assert len(filtered_annotations) == 1
    assert filtered_annotations[0].annotation_label_id == annotation1.annotation_label_id


def test_filter_by_tag(
    db_session: Session,
    filter_test_data: tuple[AnnotationBaseTable, AnnotationBaseTable],
) -> None:
    """Test filtering annotations by tag."""
    annotation1, _ = filter_test_data

    # Test filtering by tag
    tag_filter = AnnotationsFilter(tag_ids=[annotation1.sample.tags[0].tag_id])
    filtered_annotations = annotations_resolver.get_all(
        session=db_session, filters=tag_filter
    ).annotations
    assert len(filtered_annotations) == 1
    assert filtered_annotations[0].sample_id == annotation1.sample_id


def test_pagination(
    db_session: Session,
    filter_test_data: tuple[AnnotationBaseTable, AnnotationBaseTable],  # noqa: ARG001
) -> None:
    """Test pagination of annotations."""
    # Test pagination
    pagination = Paginated(offset=0, limit=1)
    paginated_annotations = annotations_resolver.get_all(
        session=db_session, pagination=pagination
    ).annotations
    assert len(paginated_annotations) == 1


def test_combined_filters(
    db_session: Session,
    filter_test_data: tuple[AnnotationBaseTable, AnnotationBaseTable],
) -> None:
    """Test combining multiple filters."""
    annotation1, _ = filter_test_data

    # Test combined filters
    combined_filter = AnnotationsFilter(
        collection_ids=[annotation1.sample.collection_id],
        annotation_label_ids=[annotation1.annotation_label_id],
        annotation_tag_ids=[annotation1.sample.tags[0].tag_id],
    )
    filtered_annotations = annotations_resolver.get_all(
        session=db_session, filters=combined_filter
    ).annotations
    assert len(filtered_annotations) == 1
    assert filtered_annotations[0].sample_id == annotation1.sample_id


def test_filter_delegates_region_filtering_to_mixin(
    db_session: Session,
    filter_test_data: tuple[AnnotationBaseTable, AnnotationBaseTable],
    mocker: MockerFixture,
) -> None:
    """``apply`` must delegate region filtering to the shared mixin and propagate its result.

    It passes the aliased annotation-sample id column; the branch semantics themselves
    are covered by the mixin's own tests in tests/resolvers/test_region_sample_ids_filter.py.
    """
    annotation1, _ = filter_test_data
    spy = mocker.spy(RegionSampleIdsFilter, "_apply_region_sample_ids_filter")

    region_filter = AnnotationsFilter(region_sample_ids=[annotation1.sample_id])
    filtered_annotations = annotations_resolver.get_all(
        session=db_session, filters=region_filter
    ).annotations

    # ``get_all`` issues both a count and a data query, so ``apply`` (and the delegation)
    # runs more than once; every call must pass the annotation-sample id column.
    assert spy.called
    assert all(call.kwargs["sample_id_column"].key == "sample_id" for call in spy.call_args_list)
    assert len(filtered_annotations) == 1
    assert filtered_annotations[0].sample_id == annotation1.sample_id


@pytest.mark.parametrize(
    ("label_names", "expected_paths"),
    [
        ([], ["unannotated.png"]),
        (["car"], ["car.png", "unannotated.png"]),
    ],
)
def test_apply_to_parent_sample_query__include_unannotated_samples(
    db_session: Session, label_names: list[str], expected_paths: list[str]
) -> None:
    collection = create_collection(session=db_session)
    images = create_images(
        db_session=db_session,
        collection_id=collection.collection_id,
        images=[
            ImageStub(path="car.png"),
            ImageStub(path="dog.png"),
            ImageStub(path="unannotated.png"),
        ],
    )
    labels = {
        name: create_annotation_label(
            session=db_session, root_collection_id=collection.collection_id, label_name=name
        )
        for name in ["car", "dog"]
    }
    create_annotations(
        session=db_session,
        collection_id=collection.collection_id,
        annotations=[
            AnnotationDetails(
                sample_id=images[0].sample_id, annotation_label_id=labels["car"].annotation_label_id
            ),
            AnnotationDetails(
                sample_id=images[1].sample_id, annotation_label_id=labels["dog"].annotation_label_id
            ),
        ],
    )

    annotations_filter = AnnotationsFilter(
        annotation_label_ids=[labels[name].annotation_label_id for name in label_names],
        include_unannotated_samples=True,
    )

    assert (
        _filter_image_paths(
            session=db_session,
            annotations_filter=annotations_filter,
            collection_id=collection.collection_id,
        )
        == expected_paths
    )


def test_apply_to_parent_sample_query__include_unannotated_samples_in_sources(
    db_session: Session,
) -> None:
    collection = create_collection(session=db_session)
    images = create_images(
        db_session=db_session,
        collection_id=collection.collection_id,
        images=[ImageStub(path="in_source_a.png"), ImageStub(path="in_source_b.png")],
    )
    car_label = create_annotation_label(
        session=db_session, root_collection_id=collection.collection_id, label_name="car"
    )
    source_a = create_annotations(
        session=db_session,
        collection_id=collection.collection_id,
        annotations=[
            AnnotationDetails(
                sample_id=images[0].sample_id, annotation_label_id=car_label.annotation_label_id
            )
        ],
        collection_name="source_a",
    )
    create_annotations(
        session=db_session,
        collection_id=collection.collection_id,
        annotations=[
            AnnotationDetails(
                sample_id=images[1].sample_id, annotation_label_id=car_label.annotation_label_id
            )
        ],
        collection_name="source_b",
    )

    annotations_filter = AnnotationsFilter(
        collection_ids=[source_a[0].annotation_collection_id],
        include_unannotated_samples=True,
    )

    assert _filter_image_paths(
        session=db_session,
        annotations_filter=annotations_filter,
        collection_id=collection.collection_id,
    ) == ["in_source_b.png"]


@pytest.mark.postgres_only
@pytest.mark.parametrize("with_sources", [False, True])
def test_apply_to_parent_sample_query__include_unannotated_samples__plans_anti_join(
    db_session: Session, with_sources: bool
) -> None:
    # NOT IN (SELECT parent_sample_id ...) is never planned as an anti-join. When the
    # annotation ids don't fit in work_mem, Postgres rescans them for every sample.
    collection = create_collection(session=db_session)
    query = (
        select(ImageTable)
        .join(ImageTable.sample)
        .where(col(SampleTable.collection_id) == collection.collection_id)
    )
    annotations_filter = AnnotationsFilter(
        collection_ids=[uuid.uuid4()] if with_sources else None,
        include_unannotated_samples=True,
    )
    query = annotations_filter.apply_to_parent_sample_query(
        query=query, sample_id_column=col(ImageTable.sample_id)
    )

    plan = explain_query(session=db_session, query=query)

    assert "Anti Join" in plan
    assert "SubPlan" not in plan


def _filter_image_paths(
    session: Session, annotations_filter: AnnotationsFilter, collection_id: UUID
) -> list[str]:
    query = (
        select(ImageTable)
        .join(ImageTable.sample)
        .where(col(SampleTable.collection_id) == collection_id)
    )
    query = annotations_filter.apply_to_parent_sample_query(
        query=query, sample_id_column=col(ImageTable.sample_id)
    )
    return sorted(image.file_name for image in session.exec(query).all())


def _count_sample_joins(query: SelectOfScalar[UUID]) -> int:
    """Count how many times ``sample`` is joined in the compiled query."""
    sql = str(query.compile(compile_kwargs={"literal_binds": True})).lower()
    return sql.count("join sample")
