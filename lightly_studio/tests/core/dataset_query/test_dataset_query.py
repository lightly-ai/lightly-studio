from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timezone
from typing import Any
from uuid import UUID, uuid4

import pytest
import sqlmodel
from pytest_mock import MockerFixture
from sqlalchemy import event
from sqlmodel import Session

from lightly_studio.core.dataset_query.dataset_query import DatasetQuery
from lightly_studio.core.dataset_query.image_sample_field import ImageSampleField
from lightly_studio.core.dataset_query.order_by import OrderByField
from lightly_studio.core.group.group_sample import GroupSample
from lightly_studio.core.image.image_sample import ImageSample
from lightly_studio.core.sample import Sample
from lightly_studio.core.video.video_frame_sample import VideoFrameSample
from lightly_studio.core.video.video_sample import VideoSample
from lightly_studio.database import db_manager
from lightly_studio.models.collection import (
    CollectionTable,
    CollectionWithoutChildrenView,
    SampleType,
)
from lightly_studio.models.query_expr import (
    FieldRef,
    IntegerExpr,
    OrdinalComparisonOperator,
    QueryExpr,
)
from lightly_studio.models.sample import SampleTable
from lightly_studio.models.sample_query import ImageSampleRecord, SampleQueryRequest, SortKey
from lightly_studio.resolvers import collection_resolver, group_resolver, tag_resolver
from lightly_studio.services.sample_services import sample_records
from lightly_studio.transport import active_transport
from lightly_studio.transport.local import local_sample_transport
from lightly_studio.transport.local.local_annotation_transport import LocalAnnotationTransport
from lightly_studio.transport.local.local_sample_transport import LocalSampleTransport
from tests.helpers_resolvers import (
    create_annotation,
    create_annotation_label,
    create_collection,
    create_image,
    create_image_with_metadata,
    create_tag,
)
from tests.resolvers.video.helpers import VideoStub, create_video_with_frames

CREATED_AT = datetime(2024, 1, 1, tzinfo=timezone.utc)

pytestmark = pytest.mark.usefixtures("both_transports")


class TestDatasetQuery:
    def test_init__session(self, persistent_session: Session) -> None:
        collection = create_collection(session=persistent_session)

        with pytest.warns(DeprecationWarning, match="session argument of DatasetQuery"):
            DatasetQuery(dataset=collection, session=persistent_session)

    @pytest.mark.remote_unsupported(reason="The transport cannot filter by sample IDs.")
    def test_filter_by_sample_ids__filters_samples(self, persistent_session: Session) -> None:
        dataset = create_collection(session=persistent_session)
        image1 = create_image(
            session=persistent_session,
            collection_id=dataset.collection_id,
            file_path_abs="/path/to/sample1.jpg",
        )
        create_image(
            session=persistent_session,
            collection_id=dataset.collection_id,
            file_path_abs="/path/to/sample2.jpg",
        )

        subquery = sqlmodel.select(SampleTable.sample_id).where(
            SampleTable.sample_id == image1.sample_id
        )
        query = DatasetQuery(dataset=dataset)
        with pytest.warns(DeprecationWarning, match="filter_by_sample_ids is deprecated"):
            result = query.filter_by_sample_ids(subquery).to_list()

        assert len(result) == 1
        assert result[0].sample_id == image1.sample_id

    @pytest.mark.filterwarnings("ignore:filter_by_sample_ids is deprecated:DeprecationWarning")
    def test_filter_by_sample_ids__called_twice__raises(self, persistent_session: Session) -> None:
        collection = create_collection(session=persistent_session)
        query = DatasetQuery(dataset=collection)
        subquery = sqlmodel.select(SampleTable.sample_id)

        query.filter_by_sample_ids(subquery)

        with pytest.raises(ValueError, match="filter_by_sample_ids\\(\\) can only be called once"):
            query.filter_by_sample_ids(subquery)

    def test_to_list__default_ordering_by_created_at(self, persistent_session: Session) -> None:
        """Test that samples are ordered by created_at when no explicit ordering is specified."""
        # Arrange
        dataset = create_collection(session=persistent_session)

        # Create newer sample first (to ensure db insertion order != created_at order)
        newer_image = create_image(
            session=persistent_session,
            collection_id=dataset.collection_id,
            file_path_abs="/path/to/newer.jpg",
            width=200,
            height=200,
        )
        # Update created_at to be newer
        newer_image.created_at = datetime(2024, 1, 2, 14, 0, 0, tzinfo=timezone.utc)
        persistent_session.add(newer_image)
        persistent_session.commit()
        persistent_session.refresh(newer_image)

        # Create older sample second
        older_image = create_image(
            session=persistent_session,
            collection_id=dataset.collection_id,
            file_path_abs="/path/to/older.jpg",
            width=100,
            height=100,
        )
        # Update created_at to be older
        older_image.created_at = datetime(2023, 12, 31, 10, 0, 0, tzinfo=timezone.utc)
        persistent_session.add(older_image)
        persistent_session.commit()
        persistent_session.refresh(older_image)

        # Act - execute query without any explicit ordering
        query = DatasetQuery(dataset=dataset)
        result_samples = query.to_list()

        # Assert - samples should be ordered by created_at in ascending order
        assert len(result_samples) == 2
        assert result_samples[0].created_at < result_samples[1].created_at
        assert result_samples[0].sample_id == older_image.sample_id
        assert result_samples[1].sample_id == newer_image.sample_id

    def test_to_list__all_operations_combined(self, persistent_session: Session) -> None:
        """Test all operations combined."""
        # Arrange
        dataset = create_collection(session=persistent_session)
        create_image(
            session=persistent_session,
            collection_id=dataset.collection_id,
            file_path_abs="/path/to/zebra.jpg",
            width=100,
            height=100,
        )
        create_image(
            session=persistent_session,
            collection_id=dataset.collection_id,
            file_path_abs="/path/to/alpha.jpg",
            width=150,
            height=150,
        )
        create_image(
            session=persistent_session,
            collection_id=dataset.collection_id,
            file_path_abs="/path/to/beta.jpg",
            width=300,  # This will be filtered out
            height=300,
        )

        # Act
        query = DatasetQuery(dataset=dataset)
        result_samples = (
            query.match(ImageSampleField.width < 200)
            .order_by(OrderByField(ImageSampleField.file_name).desc())
            .slice(offset=0, limit=3)
            .to_list()
        )

        # Assert
        assert len(result_samples) == 2
        # Should be ordered reverse alphabetically: zebra.jpg, alpha.jpg
        assert result_samples[0].file_name == "zebra.jpg"
        assert result_samples[1].file_name == "alpha.jpg"

    def test_iter(self, persistent_session: Session) -> None:
        """Test that iterating over DatasetQuery yields samples correctly."""
        # Arrange
        dataset = create_collection(session=persistent_session)
        image1 = create_image(
            session=persistent_session,
            collection_id=dataset.collection_id,
            file_path_abs="/path/to/sample1.png",
        )
        image2 = create_image(
            session=persistent_session,
            collection_id=dataset.collection_id,
            file_path_abs="/path/to/sample2.png",
        )

        # Act
        query = DatasetQuery(dataset=dataset)

        # Assert
        it = iter(query)
        assert next(it).sample_id == image1.sample_id
        assert next(it).sample_id == image2.sample_id
        with pytest.raises(StopIteration):
            next(it)

    @pytest.mark.local_only
    def test_iter__sql_query_through_transport(self, mocker: MockerFixture) -> None:
        record = ImageSampleRecord(
            sample_id=uuid4(),
            collection_id=uuid4(),
            created_at=CREATED_AT,
            updated_at=CREATED_AT,
            file_name="a.png",
            file_path_abs="/a.png",
            width=20,
            height=10,
        )
        transport = mocker.MagicMock()
        transport.samples.iter_sql_records.return_value = iter([[record]])
        transport.samples.get_sql_sample_ids.return_value = [record.sample_id]
        mocker.patch.object(active_transport._active, "transport", transport)
        mocker.patch.object(active_transport, "is_remote", return_value=False)
        mocker.patch.object(db_manager, "persistent_session", side_effect=AssertionError)
        collection = CollectionWithoutChildrenView(
            name="images",
            sample_type=SampleType.IMAGE,
            collection_id=record.collection_id,
            dataset_id=record.collection_id,
            created_at=CREATED_AT,
            updated_at=CREATED_AT,
        )
        # The transport cannot send a filter by sample IDs, so the query uses SQL.
        with pytest.warns(DeprecationWarning, match="filter_by_sample_ids"):
            query = DatasetQuery(dataset=collection).filter_by_sample_ids(
                sqlmodel.select(SampleTable.sample_id)
            )

        file_names = [sample.file_name for sample in query]
        sample_ids = list(query.iter_sample_ids())

        assert file_names == ["a.png"]
        assert sample_ids == [record.sample_id]
        sql_query = transport.samples.iter_sql_records.call_args.kwargs["query"]
        assert sql_query == transport.samples.get_sql_sample_ids.call_args.kwargs["query"]
        assert sql_query.sample_ids is not None

    @pytest.mark.parametrize(
        ("sample_type", "sample_class"),
        [
            (SampleType.IMAGE, ImageSample),
            (SampleType.VIDEO, VideoSample),
            (SampleType.VIDEO_FRAME, VideoFrameSample),
            (SampleType.GROUP, GroupSample),
        ],
    )
    @pytest.mark.local_only
    def test_iter__each_sample_type_through_local_transport(
        self,
        persistent_session: Session,
        mocker: MockerFixture,
        sample_type: SampleType,
        sample_class: type[Sample],
    ) -> None:
        collections = _create_one_sample_of_each_type(session=persistent_session)
        collection, sample_id = collections[sample_type]
        spy_iter_sql_records = mocker.spy(LocalSampleTransport, "iter_sql_records")

        samples = list(DatasetQuery(dataset=collection, sample_class=sample_class))

        assert [sample.sample_id for sample in samples] == [sample_id]
        assert all(isinstance(sample, sample_class) for sample in samples)
        assert spy_iter_sql_records.call_args.kwargs["sample_type"] == sample_type

    @pytest.mark.parametrize(
        ("sample_type", "sample_class"),
        [
            (SampleType.IMAGE, ImageSample),
            (SampleType.VIDEO, VideoSample),
            (SampleType.VIDEO_FRAME, VideoFrameSample),
            (SampleType.GROUP, GroupSample),
        ],
    )
    def test_iter__each_sample_type(
        self, persistent_session: Session, sample_type: SampleType, sample_class: type[Sample]
    ) -> None:
        collections = _create_one_sample_of_each_type(session=persistent_session)
        collection, sample_id = collections[sample_type]

        samples = list(DatasetQuery(dataset=collection, sample_class=sample_class))

        assert [sample.sample_id for sample in samples] == [sample_id]
        assert all(isinstance(sample, sample_class) for sample in samples)

    def test_iter__loads_included_data_per_page(self, persistent_session: Session) -> None:
        # Two and four images fit in one page, so both need the same number of statements.
        statements_for_two = _count_iter_statements(session=persistent_session, image_count=2)
        statements_for_four = _count_iter_statements(session=persistent_session, image_count=4)

        assert statements_for_two == statements_for_four

    @pytest.mark.local_only
    def test_iter__loads_parent_videos_per_page(self, persistent_session: Session) -> None:
        # Two and four frames fit in one page, so both need the same number of statements.
        statements_for_two = _count_frame_iter_statements(session=persistent_session, video_count=2)
        statements_for_four = _count_frame_iter_statements(
            session=persistent_session, video_count=4
        )

        assert statements_for_two == statements_for_four

    def test_iter__pages_keep_order_and_slice(
        self, persistent_session: Session, mocker: MockerFixture
    ) -> None:
        mocker.patch.object(local_sample_transport, "DEFAULT_PAGE_SIZE", 2)
        collection = create_collection(session=persistent_session)
        for width in [50, 10, 70, 30, 60, 20, 40]:
            create_image(
                session=persistent_session,
                collection_id=collection.collection_id,
                file_path_abs=f"/{width}.png",
                width=width,
            )
        query = DatasetQuery(dataset=collection)

        samples = query.order_by(OrderByField(ImageSampleField.width))[1:6].to_list()

        assert [sample.width for sample in samples] == [20, 30, 40, 50, 60]

    @pytest.mark.local_only
    def test_iter__loads_annotations_of_a_page_with_one_request(
        self, persistent_session: Session, mocker: MockerFixture
    ) -> None:
        mocker.patch.object(local_sample_transport, "DEFAULT_PAGE_SIZE", 2)
        collection = create_collection(session=persistent_session)
        image_ids = _create_images_with_annotations(
            session=persistent_session,
            collection_id=collection.collection_id,
            annotation_counts=[2, 0, 1],
        )
        spy_get_annotations = mocker.spy(LocalAnnotationTransport, "get_by_sample_ids")

        samples = list(DatasetQuery(dataset=collection))
        annotation_counts = {sample.sample_id: len(sample.annotations) for sample in samples}

        assert annotation_counts == {image_ids[0]: 2, image_ids[1]: 0, image_ids[2]: 1}
        requested_sample_ids = [
            call.kwargs["sample_ids"] for call in spy_get_annotations.call_args_list
        ]
        assert requested_sample_ids == [
            [samples[0].sample_id, samples[1].sample_id],
            [samples[2].sample_id],
        ]

    def test_iter__annotations_not_read(
        self, persistent_session: Session, mocker: MockerFixture
    ) -> None:
        collection = create_collection(session=persistent_session)
        _create_images_with_annotations(
            session=persistent_session,
            collection_id=collection.collection_id,
            annotation_counts=[1],
        )
        spy_get_annotations = mocker.spy(LocalAnnotationTransport, "get_by_sample_ids")

        file_names = [sample.file_name for sample in DatasetQuery(dataset=collection)]

        assert len(file_names) == 1
        spy_get_annotations.assert_not_called()

    def test_iter_sample_ids(self, persistent_session: Session, mocker: MockerFixture) -> None:
        dataset = create_collection(session=persistent_session)
        image = create_image(session=persistent_session, collection_id=dataset.collection_id)
        spy_to_records = mocker.spy(sample_records, "to_records")

        sample_ids = list(DatasetQuery(dataset=dataset).iter_sample_ids())

        assert sample_ids == [image.sample_id]
        spy_to_records.assert_not_called()

    def test_export_request(self, persistent_session: Session) -> None:
        collection = create_collection(session=persistent_session)
        query = DatasetQuery(dataset=collection)
        query.match(ImageSampleField.width > 10).order_by(OrderByField(ImageSampleField.width))
        query.slice(offset=2, limit=10)

        assert query.build_export_request() == SampleQueryRequest(
            query_expr=QueryExpr(
                match_expr=IntegerExpr(
                    field=FieldRef(table="image", name="width"),
                    operator=OrdinalComparisonOperator.GT,
                    value=10,
                )
            ),
            sort=[SortKey(field=FieldRef(table="image", name="width"))],
            offset=2,
        )
        assert query.slice_limit == 10

    @pytest.mark.remote_unsupported(reason="The transport cannot filter by sample IDs.")
    @pytest.mark.filterwarnings("ignore:filter_by_sample_ids is deprecated:DeprecationWarning")
    def test_export_request__sample_ids(self, persistent_session: Session) -> None:
        collection = create_collection(session=persistent_session)
        query = DatasetQuery(dataset=collection)
        query.filter_by_sample_ids(sqlmodel.select(SampleTable.sample_id))

        assert query.build_export_request() is None

    def test_evaluation_request(self, persistent_session: Session) -> None:
        collection = create_collection(session=persistent_session)
        query = DatasetQuery(dataset=collection)
        query.order_by(OrderByField(ImageSampleField.width)).slice(offset=2, limit=10)

        assert query.build_evaluation_request() == SampleQueryRequest(
            sort=[SortKey(field=FieldRef(table="image", name="width"))], offset=2
        )

    def test_evaluation_request__no_slice(self, persistent_session: Session) -> None:
        collection = create_collection(session=persistent_session)
        query = DatasetQuery(dataset=collection)
        query.order_by(OrderByField(ImageSampleField.width))

        assert query.build_evaluation_request() == SampleQueryRequest()


def _create_images_with_annotations(
    session: Session, collection_id: UUID, annotation_counts: list[int]
) -> list[UUID]:
    """Create one image for each count, with that number of annotations."""
    label = create_annotation_label(session=session, root_collection_id=collection_id)
    image_ids = []
    for index, annotation_count in enumerate(annotation_counts):
        image = create_image(
            session=session, collection_id=collection_id, file_path_abs=f"/image_{index}.png"
        )
        for _ in range(annotation_count):
            create_annotation(
                session=session,
                collection_id=collection_id,
                sample_id=image.sample_id,
                annotation_label_id=label.annotation_label_id,
            )
        image_ids.append(image.sample_id)
    return image_ids


def _create_one_sample_of_each_type(
    session: Session,
) -> dict[SampleType, tuple[CollectionTable, UUID]]:
    """Create a collection with one sample for each sample type of a dataset query."""
    image_collection = create_collection(session=session, collection_name="images")
    image = create_image(session=session, collection_id=image_collection.collection_id)
    video_collection = create_collection(
        session=session, collection_name="videos", sample_type=SampleType.VIDEO
    )
    video = create_video_with_frames(
        session=session,
        collection_id=video_collection.collection_id,
        video=VideoStub(path="/video.mp4", duration_s=1.0, fps=1.0),
    )
    frame_collection = collection_resolver.get_by_id(
        session=session, collection_id=video.video_frames_collection_id
    )
    assert frame_collection is not None
    group_collection = create_collection(
        session=session, collection_name="groups", sample_type=SampleType.GROUP
    )
    components = collection_resolver.create_group_components(
        session=session,
        parent_collection_id=group_collection.collection_id,
        components=[("img", SampleType.IMAGE)],
    )
    group_image = create_image(
        session=session, collection_id=components["img"].collection_id, file_path_abs="/g.png"
    )
    group_id = group_resolver.create_many(
        session=session,
        collection_id=group_collection.collection_id,
        groups=[{group_image.sample_id}],
    )[0]
    return {
        SampleType.IMAGE: (image_collection, image.sample_id),
        SampleType.VIDEO: (video_collection, video.video_sample_id),
        SampleType.VIDEO_FRAME: (frame_collection, video.frame_sample_ids[0]),
        SampleType.GROUP: (group_collection, group_id),
    }


def _count_iter_statements(session: Session, image_count: int) -> int:
    """Count the statements of a loop that reads the tags, metadata and captions of images."""
    collection = create_collection(session=session, collection_name=f"images_{image_count}")
    tag = create_tag(session=session, collection_id=collection.collection_id)
    images = [
        create_image_with_metadata(
            session=session,
            collection_id=collection.collection_id,
            metadata={"key": index},
            file_path_abs=f"/image_{index}.png",
        )
        for index in range(image_count)
    ]
    tag_resolver.add_sample_ids_to_tag_id(
        session=session, tag_id=tag.tag_id, sample_ids=[image.sample_id for image in images]
    )

    def read_samples() -> None:
        for sample in DatasetQuery(dataset=collection):
            assert sample.tags == {tag.name}
            assert sample.metadata["key"] is not None
            assert sample.captions == []

    return _count_statements(session=session, read_samples=read_samples)


def _count_frame_iter_statements(session: Session, video_count: int) -> int:
    """Count the statements of a loop that reads the parent videos of frames, one per video."""
    collection = create_collection(
        session=session, collection_name=f"videos_{video_count}", sample_type=SampleType.VIDEO
    )
    videos = [
        create_video_with_frames(
            session=session,
            collection_id=collection.collection_id,
            video=VideoStub(path=f"/video_{index}.mp4", duration_s=1.0, fps=1.0),
        )
        for index in range(video_count)
    ]
    frame_collection = collection_resolver.get_by_id(
        session=session, collection_id=videos[0].video_frames_collection_id
    )
    assert frame_collection is not None

    def read_samples() -> None:
        query = DatasetQuery(dataset=frame_collection, sample_class=VideoFrameSample)
        file_paths = {frame.parent_video.file_path_abs for frame in query}
        assert len(file_paths) == video_count

    return _count_statements(session=session, read_samples=read_samples)


def _count_statements(session: Session, read_samples: Callable[[], None]) -> int:
    statements: list[str] = []

    def record_statement(*args: Any) -> None:
        # The arguments are (conn, cursor, statement, parameters, context, executemany).
        statements.append(args[2])

    engine = session.get_bind()
    event.listen(engine, "before_cursor_execute", record_statement)
    try:
        read_samples()
    finally:
        event.remove(engine, "before_cursor_execute", record_statement)
    return len(statements)
