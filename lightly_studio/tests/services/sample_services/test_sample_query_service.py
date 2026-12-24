from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import UUID, uuid4

import pytest
import sqlalchemy
from sqlmodel import Session

from lightly_studio.core.dataset_query.dataset_query import DatasetQuery
from lightly_studio.core.dataset_query.order_by import OrderByMetadataField
from lightly_studio.errors import QueryExprError
from lightly_studio.metadata.gps_coordinate import GPSCoordinate
from lightly_studio.models.annotation.annotation_base import AnnotationType
from lightly_studio.models.collection import SampleType
from lightly_studio.models.group import GroupTable
from lightly_studio.models.query_expr import (
    EqualityComparisonOperator,
    FieldRef,
    IntegerExpr,
    ObjectDetectionMatchExpr,
    OrdinalComparisonOperator,
    QueryExpr,
    StringExpr,
    TagsContainsExpr,
    VideoEventMatchExpr,
    VideoFrameMatchExpr,
)
from lightly_studio.models.sample import SampleTable
from lightly_studio.models.sample_query import (
    EvaluationMetricSortKey,
    GroupSampleRecord,
    ImageSampleRecord,
    MetadataRecord,
    SampleInclude,
    SamplePage,
    SampleQueryRequest,
    SortKey,
    VideoFrameSampleRecord,
    VideoSampleRecord,
)
from lightly_studio.models.sort_direction import SortDirection
from lightly_studio.resolvers import metadata_resolver, tag_resolver
from lightly_studio.services.sample_services import sample_query_cursor, sample_query_service
from tests.helpers_resolvers import (
    AnnotationDetails,
    create_annotation,
    create_annotation_label,
    create_annotations,
    create_caption,
    create_collection,
    create_groups,
    create_image,
    create_tag,
)
from tests.resolvers.evaluation_sample_metric_resolver.helpers import (
    SampleMetricStub,
    create_run,
    create_sample_metrics,
)
from tests.resolvers.video.helpers import (
    VideoStub,
    create_video,
    create_video_with_frames,
    create_video_with_sample_id,
)

WIDTH = FieldRef(table="image", name="width")
FILE_NAME = FieldRef(table="image", name="file_name")
SCORE = FieldRef(table="metadata", name="score")


def test_query_samples__filter_and_sort(db_session: Session) -> None:
    collection_id = create_collection(session=db_session).collection_id
    for path, width in [("/a.png", 10), ("/b.png", 30), ("/c.png", 20)]:
        create_image(
            session=db_session, collection_id=collection_id, file_path_abs=path, width=width
        )
    request = SampleQueryRequest(
        query_expr=QueryExpr(
            match_expr=IntegerExpr(field=WIDTH, operator=OrdinalComparisonOperator.GT, value=15)
        ),
        sort=[SortKey(field=WIDTH, direction=SortDirection.desc)],
    )

    page = sample_query_service.query_samples(
        session=db_session, collection_id=collection_id, request=request
    )

    assert [sample.file_name for sample in _image_records(page=page)] == ["b.png", "c.png"]
    assert page.samples[0].tags is None
    assert page.next_cursor is None


def test_query_samples__groups(db_session: Session) -> None:
    collection = create_collection(session=db_session, sample_type=SampleType.GROUP)
    # The insertion order and the sample ID order are not the order of creation time.
    for sample_id, day in ((2, 2), (1, 3), (3, 1)):
        created_at = datetime(2024, 1, day, tzinfo=timezone.utc)
        db_session.add(
            SampleTable(
                sample_id=UUID(int=sample_id),
                collection_id=collection.collection_id,
                created_at=created_at,
            )
        )
        db_session.add(GroupTable(sample_id=UUID(int=sample_id)))
    db_session.commit()
    request = SampleQueryRequest(limit=2)

    first = sample_query_service.query_samples(
        session=db_session, collection_id=collection.collection_id, request=request
    )
    sample_ids = _all_sample_ids(
        session=db_session, collection_id=collection.collection_id, request=request
    )

    assert first.sample_type == SampleType.GROUP
    assert all(isinstance(sample, GroupSampleRecord) for sample in first.samples)
    assert sample_ids == [UUID(int=3), UUID(int=2), UUID(int=1)]


def test_query_samples__videos(db_session: Session) -> None:
    collection_id = create_collection(
        session=db_session, sample_type=SampleType.VIDEO
    ).collection_id
    video = create_video(
        session=db_session,
        collection_id=collection_id,
        video=VideoStub(path="/a.mp4", width=100, height=50, duration_s=0.5, fps=10.0),
    )

    page = sample_query_service.query_samples(
        session=db_session,
        collection_id=collection_id,
        request=SampleQueryRequest(include=[SampleInclude.TAGS]),
    )

    assert page.sample_type == SampleType.VIDEO
    assert len(page.samples) == 1
    record = page.samples[0]
    assert isinstance(record, VideoSampleRecord)
    assert (record.sample_id, record.collection_id) == (video.sample_id, collection_id)
    assert (record.file_path_abs, record.width, record.height) == ("/a.mp4", 100, 50)
    assert (record.duration_s, record.fps) == (0.5, 10.0)
    assert record.tags == []


@pytest.mark.parametrize(
    "sort_field",
    [None, "file_name", "file_path_abs", "created_at", "width", "height", "duration_s", "fps"],
)
@pytest.mark.parametrize("direction", [SortDirection.asc, SortDirection.desc])
def test_query_samples__videos__pages(
    db_session: Session, sort_field: str | None, direction: SortDirection
) -> None:
    collection_id = create_collection(
        session=db_session, sample_type=SampleType.VIDEO
    ).collection_id
    # Two videos have the same values, and the FPS has no exact binary form.
    for path, width, duration_s, fps in [
        ("/c.mp4", 30, 1.0, 29.97),
        ("/a.mp4", 10, None, 0.1),
        ("/b.mp4", 10, None, 0.1),
        ("/d.mp4", 20, 0.3, 23.976),
    ]:
        create_video(
            session=db_session,
            collection_id=collection_id,
            video=VideoStub(path=path, width=width, height=width, duration_s=duration_s, fps=fps),
        )
    sort: list[SortKey | EvaluationMetricSortKey] = []
    if sort_field is not None:
        sort = [SortKey(field=FieldRef(table="video", name=sort_field), direction=direction)]
    request = SampleQueryRequest(sort=sort, limit=1)

    sample_ids = _all_sample_ids(session=db_session, collection_id=collection_id, request=request)

    assert len(sample_ids) == 4
    assert sample_ids == sample_query_service.get_sample_ids(
        session=db_session,
        collection_id=collection_id,
        sample_type=SampleType.VIDEO,
        request=request,
        limit=None,
    )


@pytest.mark.parametrize("sort_field", ["width", "duration_s", "fps"])
@pytest.mark.parametrize("direction", [SortDirection.asc, SortDirection.desc])
def test_query_samples__videos__sample_id_breaks_ties(
    db_session: Session, sort_field: str, direction: SortDirection
) -> None:
    collection_id = create_collection(
        session=db_session, sample_type=SampleType.VIDEO
    ).collection_id
    video_ids = [
        create_video(
            session=db_session, collection_id=collection_id, video=VideoStub(path=path)
        ).sample_id
        for path in ["/a.mp4", "/b.mp4", "/c.mp4"]
    ]
    sort_key = SortKey(field=FieldRef(table="video", name=sort_field), direction=direction)

    sample_ids = _all_sample_ids(
        session=db_session,
        collection_id=collection_id,
        request=SampleQueryRequest(sort=[sort_key], limit=1),
    )

    assert sample_ids == sorted(video_ids)


def test_query_samples__video_frames(db_session: Session) -> None:
    collection_id = create_collection(
        session=db_session, sample_type=SampleType.VIDEO
    ).collection_id
    video = create_video_with_frames(
        session=db_session,
        collection_id=collection_id,
        video=VideoStub(path="/a.mp4", width=100, height=50, duration_s=0.2, fps=10.0),
    )

    page = sample_query_service.query_samples(
        session=db_session,
        collection_id=video.video_frames_collection_id,
        request=SampleQueryRequest(include=[SampleInclude.TAGS]),
    )

    assert page.sample_type == SampleType.VIDEO_FRAME
    records = _video_frame_records(page=page)
    assert [(r.sample_id, r.frame_number) for r in records] == [
        (video.frame_sample_ids[0], 0),
        (video.frame_sample_ids[1], 1),
    ]
    assert records[0].collection_id == video.video_frames_collection_id
    assert records[0].tags == []
    parent = records[0].video
    assert (parent.sample_id, parent.collection_id) == (video.video_sample_id, collection_id)
    assert (parent.file_path_abs, parent.width, parent.height) == ("/a.mp4", 100, 50)


@pytest.mark.parametrize("limit", [1, 2, 3, 4])
def test_query_samples__video_frames__pages_of_two_videos(db_session: Session, limit: int) -> None:
    collection_id = create_collection(
        session=db_session, sample_type=SampleType.VIDEO
    ).collection_id
    # Each video has 3 frames. The insertion order is not the order of the paths.
    video_b = create_video_with_frames(
        session=db_session,
        collection_id=collection_id,
        video=VideoStub(path="/b.mp4", duration_s=0.3, fps=10.0),
    )
    video_a = create_video_with_frames(
        session=db_session,
        collection_id=collection_id,
        video=VideoStub(path="/a.mp4", duration_s=0.3, fps=10.0),
    )
    request = SampleQueryRequest(limit=limit)

    sample_ids = _all_sample_ids(
        session=db_session, collection_id=video_a.video_frames_collection_id, request=request
    )

    assert sample_ids == [*video_a.frame_sample_ids, *video_b.frame_sample_ids]
    assert sample_ids == sample_query_service.get_sample_ids(
        session=db_session,
        collection_id=video_a.video_frames_collection_id,
        sample_type=SampleType.VIDEO_FRAME,
        request=request,
        limit=None,
    )


@pytest.mark.parametrize(
    "sort_field", ["frame_number", "frame_timestamp_s", "frame_timestamp_pts", "rotation_deg"]
)
@pytest.mark.parametrize("direction", [SortDirection.asc, SortDirection.desc])
def test_query_samples__video_frames__sorted_pages(
    db_session: Session, sort_field: str, direction: SortDirection
) -> None:
    collection_id = create_collection(
        session=db_session, sample_type=SampleType.VIDEO
    ).collection_id
    # Each video has 3 frames. A timestamp of 1/3 second has no exact binary form.
    for path in ["/a.mp4", "/b.mp4"]:
        video = create_video_with_frames(
            session=db_session,
            collection_id=collection_id,
            video=VideoStub(path=path, duration_s=1.0, fps=3.0),
        )
    sort_key = SortKey(field=FieldRef(table="video_frame", name=sort_field), direction=direction)
    request = SampleQueryRequest(sort=[sort_key], limit=1)

    sample_ids = _all_sample_ids(
        session=db_session, collection_id=video.video_frames_collection_id, request=request
    )

    assert len(sample_ids) == 6
    assert sample_ids == sample_query_service.get_sample_ids(
        session=db_session,
        collection_id=video.video_frames_collection_id,
        sample_type=SampleType.VIDEO_FRAME,
        request=request,
        limit=None,
    )


def test_query_samples__video_frames__parent_video_filter(db_session: Session) -> None:
    collection_id = create_collection(
        session=db_session, sample_type=SampleType.VIDEO
    ).collection_id
    # Each video has 3 frames.
    create_video_with_frames(
        session=db_session,
        collection_id=collection_id,
        video=VideoStub(path="/a.mp4", duration_s=0.3, fps=10.0),
    )
    video_b = create_video_with_frames(
        session=db_session,
        collection_id=collection_id,
        video=VideoStub(path="/b.mp4", duration_s=0.3, fps=10.0),
    )
    parent_path = FieldRef(table="parent_video", name="file_path_abs")
    path_filter = StringExpr(
        field=parent_path, operator=EqualityComparisonOperator.EQ, value="/b.mp4"
    )

    sample_ids = _all_sample_ids(
        session=db_session,
        collection_id=video_b.video_frames_collection_id,
        request=SampleQueryRequest(query_expr=QueryExpr(match_expr=path_filter), limit=2),
    )

    assert sample_ids == video_b.frame_sample_ids


def test_query_samples__video_frames__loads_parent_videos_once(db_session: Session) -> None:
    collection_id = create_collection(
        session=db_session, sample_type=SampleType.VIDEO
    ).collection_id
    # Each video has 1 frame.
    for path in ["/a.mp4", "/b.mp4", "/c.mp4"]:
        video = create_video_with_frames(
            session=db_session,
            collection_id=collection_id,
            video=VideoStub(path=path, duration_s=0.1, fps=10.0),
        )
    frames_collection_id = video.video_frames_collection_id

    one_video = _count_query_statements(
        session=db_session, collection_id=frames_collection_id, limit=1
    )
    three_videos = _count_query_statements(
        session=db_session, collection_id=frames_collection_id, limit=3
    )

    assert one_video == three_videos


def test_query_samples__annotation_filter(db_session: Session) -> None:
    collection_id = create_collection(session=db_session).collection_id
    create_image(session=db_session, collection_id=collection_id)
    subexpr = _width_filter(table="object_detection")
    request = SampleQueryRequest(
        query_expr=QueryExpr(match_expr=ObjectDetectionMatchExpr(subexpr=subexpr))
    )

    page = sample_query_service.query_samples(
        session=db_session, collection_id=collection_id, request=request
    )

    assert page.samples == []


@pytest.mark.parametrize("table", ["video", "object_detection"])
def test_query_samples__filter_field_of_other_table__raises(
    db_session: Session, table: str
) -> None:
    collection_id = create_collection(session=db_session).collection_id
    request = SampleQueryRequest(query_expr=QueryExpr(match_expr=_width_filter(table=table)))

    with pytest.raises(QueryExprError, match="not valid here"):
        sample_query_service.query_samples(
            session=db_session, collection_id=collection_id, request=request
        )


@pytest.mark.parametrize("sort", [[], [SortKey(field=WIDTH)]])
def test_query_samples__pages(
    db_session: Session, sort: list[SortKey | EvaluationMetricSortKey]
) -> None:
    collection_id = create_collection(session=db_session).collection_id
    for path in ["/a.png", "/b.png", "/c.png", "/d.png", "/e.png"]:
        create_image(session=db_session, collection_id=collection_id, file_path_abs=path, width=7)
    request = SampleQueryRequest(sort=sort, limit=2)

    sample_ids = []
    while True:
        page = sample_query_service.query_samples(
            session=db_session, collection_id=collection_id, request=request
        )
        sample_ids += [sample.sample_id for sample in page.samples]
        if page.next_cursor is None:
            break
        request = request.model_copy(update={"cursor": page.next_cursor})

    assert len(sample_ids) == 5
    assert len(set(sample_ids)) == 5


def test_query_samples__include_tags(db_session: Session) -> None:
    collection_id = create_collection(session=db_session).collection_id
    tagged = create_image(session=db_session, collection_id=collection_id, file_path_abs="/a.png")
    create_image(session=db_session, collection_id=collection_id, file_path_abs="/b.png")
    for name in ["b", "a"]:
        tag = create_tag(session=db_session, collection_id=collection_id, tag_name=name)
        tag_resolver.add_sample_ids_to_tag_id(
            session=db_session, tag_id=tag.tag_id, sample_ids=[tagged.sample_id]
        )
    request = SampleQueryRequest(include=[SampleInclude.TAGS])

    page = sample_query_service.query_samples(
        session=db_session, collection_id=collection_id, request=request
    )

    assert {s.file_name: s.tags for s in _image_records(page=page)} == {
        "a.png": ["a", "b"],
        "b.png": [],
    }


def test_query_samples__include_metadata(db_session: Session) -> None:
    collection_id = create_collection(session=db_session).collection_id
    image = create_image(session=db_session, collection_id=collection_id, file_path_abs="/a.png")
    create_image(session=db_session, collection_id=collection_id, file_path_abs="/b.png")
    metadata_resolver.bulk_update_metadata(
        session=db_session,
        sample_metadata=[(image.sample_id, {"score": 3, "gps": GPSCoordinate(lat=1.5, lon=2.5)})],
    )
    request = SampleQueryRequest(include=[SampleInclude.METADATA])

    page = sample_query_service.query_samples(
        session=db_session, collection_id=collection_id, request=request
    )

    assert {s.file_name: s.metadata for s in _image_records(page=page)} == {
        "a.png": MetadataRecord(
            data={"score": 3, "gps": {"lat": 1.5, "lon": 2.5}},
            metadata_schema={"score": "integer", "gps": "gps_coordinate"},
        ),
        "b.png": MetadataRecord(data={}, metadata_schema={}),
    }
    assert page.samples[0].tags is None


def test_query_samples__include_metadata__copies_values(db_session: Session) -> None:
    collection_id = create_collection(session=db_session).collection_id
    image = create_image(session=db_session, collection_id=collection_id)
    metadata_resolver.bulk_update_metadata(
        session=db_session,
        sample_metadata=[(image.sample_id, {"gps": GPSCoordinate(lat=1.5, lon=2.5)})],
    )
    # The session keeps a row only while a reference to it exists.
    [row] = metadata_resolver.get_by_sample_ids(session=db_session, sample_ids=[image.sample_id])
    request = SampleQueryRequest(include=[SampleInclude.METADATA])
    page = sample_query_service.query_samples(
        session=db_session, collection_id=collection_id, request=request
    )
    metadata = page.samples[0].metadata
    assert metadata is not None

    metadata.data["gps"]["lat"] = 0.0
    metadata.metadata_schema["gps"] = "string"

    assert row.data == {"gps": {"lat": 1.5, "lon": 2.5}}
    assert row.metadata_schema == {"gps": "gps_coordinate"}


def test_query_samples__include_captions(db_session: Session) -> None:
    collection_id = create_collection(session=db_session).collection_id
    image = create_image(session=db_session, collection_id=collection_id, file_path_abs="/a.png")
    create_image(session=db_session, collection_id=collection_id, file_path_abs="/b.png")
    for text in ["a cat", "a dog"]:
        create_caption(
            session=db_session,
            collection_id=collection_id,
            parent_sample_id=image.sample_id,
            text=text,
        )
    request = SampleQueryRequest(include=[SampleInclude.CAPTIONS])

    page = sample_query_service.query_samples(
        session=db_session, collection_id=collection_id, request=request
    )

    texts = {
        s.file_name: None if s.captions is None else sorted(c.text for c in s.captions)
        for s in _image_records(page=page)
    }
    assert texts == {"a.png": ["a cat", "a dog"], "b.png": []}


def test_query_samples__include_annotations(db_session: Session) -> None:
    collection_id = create_collection(session=db_session).collection_id
    image = create_image(session=db_session, collection_id=collection_id, file_path_abs="/a.png")
    create_image(session=db_session, collection_id=collection_id, file_path_abs="/b.png")
    label = create_annotation_label(
        session=db_session, root_collection_id=collection_id, label_name="cat"
    )
    create_annotation(
        session=db_session,
        collection_id=collection_id,
        sample_id=image.sample_id,
        annotation_label_id=label.annotation_label_id,
        annotation_data={"x": 1, "y": 2, "width": 3, "height": 4},
    )
    request = SampleQueryRequest(include=[SampleInclude.ANNOTATIONS])

    page = sample_query_service.query_samples(
        session=db_session, collection_id=collection_id, request=request
    )

    annotations = {s.file_name: s.annotations for s in _image_records(page=page)}
    assert annotations["b.png"] == []
    [annotation] = annotations["a.png"] or []
    assert annotation.annotation_label.annotation_label_name == "cat"
    assert annotation.object_detection_details is not None
    assert annotation.object_detection_details.width == 3


def test_include_loaders__cover_all_include_values() -> None:
    include_values = {include.value for include in SampleInclude}

    assert set(sample_query_service._INCLUDE_LOADERS) == set(SampleInclude)
    assert include_values <= set(ImageSampleRecord.model_fields)


def test_query_samples__cursor_of_other_sort__raises(db_session: Session) -> None:
    collection_id = create_collection(session=db_session).collection_id
    for path in ["/a.png", "/b.png"]:
        create_image(session=db_session, collection_id=collection_id, file_path_abs=path)
    page = sample_query_service.query_samples(
        session=db_session, collection_id=collection_id, request=SampleQueryRequest(limit=1)
    )
    request = SampleQueryRequest(sort=[SortKey(field=WIDTH)], cursor=page.next_cursor)

    with pytest.raises(ValueError, match="different query"):
        sample_query_service.query_samples(
            session=db_session, collection_id=collection_id, request=request
        )


def test_query_samples__offset_only_on_first_page(db_session: Session) -> None:
    collection_id = create_collection(session=db_session).collection_id
    for path in ["/a.png", "/b.png", "/c.png", "/d.png"]:
        create_image(session=db_session, collection_id=collection_id, file_path_abs=path)
    request = SampleQueryRequest(sort=[SortKey(field=FILE_NAME)], limit=1, offset=1)

    first = sample_query_service.query_samples(
        session=db_session, collection_id=collection_id, request=request
    )
    second = sample_query_service.query_samples(
        session=db_session,
        collection_id=collection_id,
        request=request.model_copy(update={"cursor": first.next_cursor}),
    )

    assert [sample.file_name for sample in _image_records(page=first)] == ["b.png"]
    assert [sample.file_name for sample in _image_records(page=second)] == ["c.png"]


@pytest.mark.parametrize(
    "after",
    [
        [None, "00000000-0000-0000-0000-000000000001"],
        ["7", "00000000-0000-0000-0000-000000000001"],
        [7, 123],
    ],
)
def test_query_samples__cursor_values_not_valid__raises(
    db_session: Session, after: list[object]
) -> None:
    collection_id = create_collection(session=db_session).collection_id
    request = SampleQueryRequest(sort=[SortKey(field=WIDTH)])
    query_hash = sample_query_cursor.query_hash(collection_id=collection_id, request=request)
    cursor = sample_query_cursor.encode(query_hash=query_hash, after=after)

    with pytest.raises(ValueError, match="not valid"):
        sample_query_service.query_samples(
            session=db_session,
            collection_id=collection_id,
            request=request.model_copy(update={"cursor": cursor}),
        )


def test_query_samples__cursor_number_too_large__raises(db_session: Session) -> None:
    collection_id = create_collection(
        session=db_session, sample_type=SampleType.VIDEO
    ).collection_id
    request = SampleQueryRequest(sort=[SortKey(field=FieldRef(table="video", name="fps"))])
    query_hash = sample_query_cursor.query_hash(collection_id=collection_id, request=request)
    cursor = sample_query_cursor.encode(
        query_hash=query_hash, after=[10**309, "00000000-0000-0000-0000-000000000001"]
    )

    with pytest.raises(ValueError, match="not valid"):
        sample_query_service.query_samples(
            session=db_session,
            collection_id=collection_id,
            request=request.model_copy(update={"cursor": cursor}),
        )


def test_query_samples__unknown_sort_field__raises(db_session: Session) -> None:
    collection_id = create_collection(session=db_session).collection_id
    request = SampleQueryRequest(sort=[SortKey(field=FieldRef(table="video", name="fps"))])

    with pytest.raises(QueryExprError):
        sample_query_service.query_samples(
            session=db_session, collection_id=collection_id, request=request
        )


@pytest.mark.parametrize("direction", [SortDirection.asc, SortDirection.desc])
def test_query_samples__metadata_sort__pages_in_order_of_sql_path(
    persistent_session: Session, direction: SortDirection
) -> None:
    collection = create_collection(session=persistent_session)
    images = [
        create_image(
            session=persistent_session, collection_id=collection.collection_id, file_path_abs=p
        )
        for p in ["/a.png", "/b.png", "/c.png", "/d.png", "/e.png"]
    ]
    metadata_resolver.bulk_update_metadata(
        session=persistent_session,
        sample_metadata=[
            (images[0].sample_id, {"score": 3}),
            (images[1].sample_id, {"score": 10}),
            (images[2].sample_id, {"score": 3}),
            (images[3].sample_id, {"other": 1}),
        ],
    )
    order_by = OrderByMetadataField(field_name="score")
    sql_query = DatasetQuery(dataset=collection).order_by(
        order_by.asc() if direction == SortDirection.asc else order_by.desc()
    )
    request = SampleQueryRequest(sort=[SortKey(field=SCORE, direction=direction)], limit=2)

    sample_ids = _all_sample_ids(
        session=persistent_session, collection_id=collection.collection_id, request=request
    )

    assert sample_ids == [sample.sample_id for sample in sql_query]


def test_query_samples__evaluation_metric_sort(db_session: Session) -> None:
    collection_id = create_collection(session=db_session).collection_id
    low, high, missing = (
        create_image(session=db_session, collection_id=collection_id, file_path_abs=path)
        for path in ["/low.png", "/high.png", "/missing.png"]
    )
    run = create_run(session=db_session, collection_id=collection_id, name="run")
    create_sample_metrics(
        session=db_session,
        run_id=run.id,
        sample_metrics=[
            SampleMetricStub(sample_id=low.sample_id, metrics={"miou": 0.2}),
            SampleMetricStub(sample_id=high.sample_id, metrics={"miou": 0.8}),
        ],
    )
    sort_key = EvaluationMetricSortKey(
        run_name="run", metric_name="miou", direction=SortDirection.desc
    )
    request = SampleQueryRequest(sort=[sort_key], limit=1, offset=1)

    sample_ids = _all_sample_ids(session=db_session, collection_id=collection_id, request=request)

    assert sample_ids == [low.sample_id, missing.sample_id]


def test_query_samples__offset_paging_with_unknown_sort_field__raises(db_session: Session) -> None:
    collection_id = create_collection(session=db_session).collection_id
    request = SampleQueryRequest(
        sort=[SortKey(field=SCORE), SortKey(field=FieldRef(table="video", name="fps"))]
    )

    with pytest.raises(QueryExprError, match=r"Unknown sort field: video\.fps"):
        sample_query_service.query_samples(
            session=db_session, collection_id=collection_id, request=request
        )


def test_get_sample_ids(db_session: Session) -> None:
    collection_id = create_collection(session=db_session).collection_id
    images = [
        create_image(session=db_session, collection_id=collection_id, file_path_abs=p, width=w)
        for p, w in [("/a.png", 10), ("/b.png", 40), ("/c.png", 30), ("/d.png", 20)]
    ]
    request = SampleQueryRequest(
        query_expr=QueryExpr(
            match_expr=IntegerExpr(field=WIDTH, operator=OrdinalComparisonOperator.GT, value=15)
        ),
        sort=[SortKey(field=WIDTH, direction=SortDirection.desc)],
        offset=1,
    )

    sample_ids = sample_query_service.get_sample_ids(
        session=db_session,
        collection_id=collection_id,
        sample_type=SampleType.IMAGE,
        request=request,
        limit=1,
    )

    assert sample_ids == [images[2].sample_id]


def test_get_sample_ids__videos(db_session: Session) -> None:
    collection_id = create_collection(
        session=db_session, sample_type=SampleType.VIDEO
    ).collection_id
    videos = [
        create_video(
            session=db_session, collection_id=collection_id, video=VideoStub(path=p, width=w)
        )
        for p, w in [("/a.mp4", 100), ("/b.mp4", 300), ("/c.mp4", 200)]
    ]
    video_width = FieldRef(table="video", name="width")
    request = SampleQueryRequest(
        query_expr=QueryExpr(
            match_expr=IntegerExpr(
                field=video_width, operator=OrdinalComparisonOperator.GT, value=150
            )
        ),
        sort=[SortKey(field=video_width, direction=SortDirection.desc)],
    )

    sample_ids = sample_query_service.get_sample_ids(
        session=db_session,
        collection_id=collection_id,
        sample_type=SampleType.VIDEO,
        request=request,
        limit=None,
    )

    assert sample_ids == [videos[1].sample_id, videos[2].sample_id]


def test_get_sample_ids__videos__default_order(db_session: Session) -> None:
    collection_id = create_collection(
        session=db_session, sample_type=SampleType.VIDEO
    ).collection_id
    # The insertion order and the sample ID order are not the order of creation time.
    for sample_id, day in ((2, 2), (1, 3), (3, 1)):
        create_video_with_sample_id(
            session=db_session,
            collection_id=collection_id,
            sample_id=UUID(int=sample_id),
            created_at=datetime(2024, 1, day, tzinfo=timezone.utc),
        )

    sample_ids = sample_query_service.get_sample_ids(
        session=db_session,
        collection_id=collection_id,
        sample_type=SampleType.VIDEO,
        request=SampleQueryRequest(),
        limit=None,
    )

    assert sample_ids == [UUID(int=3), UUID(int=2), UUID(int=1)]


def test_get_sample_ids__videos__frame_filter(db_session: Session) -> None:
    collection_id = create_collection(
        session=db_session, sample_type=SampleType.VIDEO
    ).collection_id
    # The videos have 1 and 5 frames.
    create_video_with_frames(
        session=db_session,
        collection_id=collection_id,
        video=VideoStub(path="/a.mp4", duration_s=0.1, fps=10.0),
    )
    long_video = create_video_with_frames(
        session=db_session,
        collection_id=collection_id,
        video=VideoStub(path="/b.mp4", duration_s=0.5, fps=10.0),
    )
    frame_number = FieldRef(table="video_frame", name="frame_number")
    request = SampleQueryRequest(
        query_expr=QueryExpr(
            match_expr=VideoFrameMatchExpr(
                subexpr=IntegerExpr(
                    field=frame_number, operator=OrdinalComparisonOperator.GTE, value=3
                )
            )
        )
    )

    sample_ids = sample_query_service.get_sample_ids(
        session=db_session,
        collection_id=collection_id,
        sample_type=SampleType.VIDEO,
        request=request,
        limit=None,
    )

    assert sample_ids == [long_video.video_sample_id]


def test_get_sample_ids__videos__event_filter(db_session: Session) -> None:
    collection_id = create_collection(
        session=db_session, sample_type=SampleType.VIDEO
    ).collection_id
    run_video = create_video(
        session=db_session, collection_id=collection_id, video=VideoStub(path="/a.mp4")
    )
    create_video(session=db_session, collection_id=collection_id, video=VideoStub(path="/b.mp4"))
    run_label = create_annotation_label(
        session=db_session, root_collection_id=collection_id, label_name="run"
    )
    create_annotations(
        session=db_session,
        collection_id=collection_id,
        annotations=[
            AnnotationDetails(
                sample_id=run_video.sample_id,
                annotation_label_id=run_label.annotation_label_id,
                annotation_type=AnnotationType.CLASSIFICATION,
                start_time_s=1,
                end_time_s=2,
            )
        ],
    )
    request = SampleQueryRequest(
        query_expr=QueryExpr(
            match_expr=VideoEventMatchExpr(
                subexpr=StringExpr(
                    field=FieldRef(table="event", name="class_name"),
                    operator=EqualityComparisonOperator.EQ,
                    value="run",
                )
            )
        )
    )

    sample_ids = sample_query_service.get_sample_ids(
        session=db_session,
        collection_id=collection_id,
        sample_type=SampleType.VIDEO,
        request=request,
        limit=None,
    )

    assert sample_ids == [run_video.sample_id]


def test_get_sample_ids__video_frames__default_order(db_session: Session) -> None:
    collection_id = create_collection(
        session=db_session, sample_type=SampleType.VIDEO
    ).collection_id
    # The videos have 2 frames each. The default order is by video path, then frame number.
    video_b = create_video_with_frames(
        session=db_session,
        collection_id=collection_id,
        video=VideoStub(path="/b.mp4", duration_s=0.2, fps=10.0),
    )
    video_a = create_video_with_frames(
        session=db_session,
        collection_id=collection_id,
        video=VideoStub(path="/a.mp4", duration_s=0.2, fps=10.0),
    )

    sample_ids = sample_query_service.get_sample_ids(
        session=db_session,
        collection_id=video_a.video_frames_collection_id,
        sample_type=SampleType.VIDEO_FRAME,
        request=SampleQueryRequest(offset=1),
        limit=2,
    )

    assert sample_ids == [video_a.frame_sample_ids[1], video_b.frame_sample_ids[0]]


def test_get_sample_ids__video_frames__parent_video_filter(db_session: Session) -> None:
    collection_id = create_collection(
        session=db_session, sample_type=SampleType.VIDEO
    ).collection_id
    create_video_with_frames(
        session=db_session,
        collection_id=collection_id,
        video=VideoStub(path="/a.mp4", width=100, duration_s=0.1, fps=10.0),
    )
    wide_video = create_video_with_frames(
        session=db_session,
        collection_id=collection_id,
        video=VideoStub(path="/b.mp4", width=300, duration_s=0.1, fps=10.0),
    )
    parent_width = FieldRef(table="parent_video", name="width")
    request = SampleQueryRequest(
        query_expr=QueryExpr(
            match_expr=IntegerExpr(
                field=parent_width, operator=OrdinalComparisonOperator.GT, value=200
            )
        )
    )

    sample_ids = sample_query_service.get_sample_ids(
        session=db_session,
        collection_id=wide_video.video_frames_collection_id,
        sample_type=SampleType.VIDEO_FRAME,
        request=request,
        limit=None,
    )

    assert sample_ids == wide_video.frame_sample_ids


def test_get_sample_ids__groups__default_order(db_session: Session) -> None:
    collection_id = create_collection(
        session=db_session, sample_type=SampleType.GROUP
    ).collection_id
    # Groups 4, 3 and 2 have the same creation time, so the sample ID decides their order.
    for sample_id, day in ((4, 2), (3, 2), (2, 2), (1, 3), (5, 1)):
        db_session.add(
            SampleTable(
                sample_id=UUID(int=sample_id),
                collection_id=collection_id,
                created_at=datetime(2024, 1, day, tzinfo=timezone.utc),
            )
        )
        db_session.add(GroupTable(sample_id=UUID(int=sample_id)))
    db_session.commit()

    sample_ids = sample_query_service.get_sample_ids(
        session=db_session,
        collection_id=collection_id,
        sample_type=SampleType.GROUP,
        request=SampleQueryRequest(offset=1),
        limit=3,
    )

    assert sample_ids == [UUID(int=2), UUID(int=3), UUID(int=4)]


def test_get_sample_ids__groups__tag_filter(db_session: Session) -> None:
    collection_id, group_ids = create_groups(session=db_session, count=2)
    tag = create_tag(session=db_session, collection_id=collection_id, tag_name="good")
    tag_resolver.add_sample_ids_to_tag_id(
        session=db_session, tag_id=tag.tag_id, sample_ids=[group_ids[1]]
    )
    has_tag = TagsContainsExpr(field=FieldRef(table="group", name="tags"), tag_name="good")

    sample_ids = sample_query_service.get_sample_ids(
        session=db_session,
        collection_id=collection_id,
        sample_type=SampleType.GROUP,
        request=SampleQueryRequest(query_expr=QueryExpr(match_expr=has_tag)),
        limit=None,
    )

    assert sample_ids == [group_ids[1]]


def test_get_sample_ids__filter_field_of_other_table__raises(db_session: Session) -> None:
    collection_id = create_collection(
        session=db_session, sample_type=SampleType.VIDEO
    ).collection_id
    request = SampleQueryRequest(query_expr=QueryExpr(match_expr=_width_filter(table="image")))

    with pytest.raises(QueryExprError, match=r"The field image\.width is not valid here\."):
        sample_query_service.get_sample_ids(
            session=db_session,
            collection_id=collection_id,
            sample_type=SampleType.VIDEO,
            request=request,
            limit=None,
        )


def test_get_sample_ids__sort_field_of_other_table__raises(db_session: Session) -> None:
    collection_id = create_collection(
        session=db_session, sample_type=SampleType.VIDEO
    ).collection_id
    request = SampleQueryRequest(sort=[SortKey(field=WIDTH)])

    with pytest.raises(QueryExprError, match=r"Unknown sort field: image\.width"):
        sample_query_service.get_sample_ids(
            session=db_session,
            collection_id=collection_id,
            sample_type=SampleType.VIDEO,
            request=request,
            limit=None,
        )


def test_get_sample_ids__unsupported_sample_type(db_session: Session) -> None:
    collection_id = create_collection(
        session=db_session, sample_type=SampleType.ANNOTATION
    ).collection_id

    with pytest.raises(
        ValueError, match=r"^The sample query does not support samples of type annotation\.$"
    ):
        sample_query_service.get_sample_ids(
            session=db_session,
            collection_id=collection_id,
            sample_type=SampleType.ANNOTATION,
            request=SampleQueryRequest(),
            limit=None,
        )


def test_check_image_collection(db_session: Session) -> None:
    collection_id = create_collection(session=db_session).collection_id

    sample_query_service.check_image_collection(session=db_session, collection_id=collection_id)


def test_check_image_collection__video_collection(db_session: Session) -> None:
    collection_id = create_collection(
        session=db_session, sample_type=SampleType.VIDEO
    ).collection_id

    with pytest.raises(ValueError, match=rf"^Collection {collection_id} is not an image"):
        sample_query_service.check_image_collection(session=db_session, collection_id=collection_id)


def test_check_image_collection__unknown_collection(db_session: Session) -> None:
    collection_id = uuid4()

    with pytest.raises(ValueError, match=rf"^Collection {collection_id} is not an image"):
        sample_query_service.check_image_collection(session=db_session, collection_id=collection_id)


def test_get_images(db_session: Session) -> None:
    collection_id = create_collection(session=db_session).collection_id
    create_image(session=db_session, collection_id=collection_id, file_path_abs="/a.png")
    db_session.expire_all()

    images = sample_query_service.get_images(
        session=db_session, collection_id=collection_id, request=SampleQueryRequest(), limit=None
    )

    assert [image.file_path_abs for image in images] == ["/a.png"]
    assert "sample" in vars(images[0])


def _all_sample_ids(
    session: Session, collection_id: UUID, request: SampleQueryRequest
) -> list[UUID]:
    sample_ids = []
    while True:
        page = sample_query_service.query_samples(
            session=session, collection_id=collection_id, request=request
        )
        sample_ids += [sample.sample_id for sample in page.samples]
        if page.next_cursor is None:
            return sample_ids
        request = request.model_copy(update={"cursor": page.next_cursor, "offset": 0})


def _count_query_statements(session: Session, collection_id: UUID, limit: int) -> int:
    """Count the SQL statements of one page, with no rows in the session at the start."""
    statements: list[str] = []

    def listener(_conn: Any, _cursor: Any, statement: str, *_args: Any) -> None:
        statements.append(statement)

    session.expunge_all()
    engine = session.get_bind()
    sqlalchemy.event.listen(engine, "before_cursor_execute", listener)
    try:
        page = sample_query_service.query_samples(
            session=session, collection_id=collection_id, request=SampleQueryRequest(limit=limit)
        )
    finally:
        sqlalchemy.event.remove(engine, "before_cursor_execute", listener)
    assert len(page.samples) == limit
    return len(statements)


def _video_frame_records(page: SamplePage) -> list[VideoFrameSampleRecord]:
    records = [sample for sample in page.samples if isinstance(sample, VideoFrameSampleRecord)]
    assert len(records) == len(page.samples)
    return records


def _image_records(page: SamplePage) -> list[ImageSampleRecord]:
    records = [sample for sample in page.samples if isinstance(sample, ImageSampleRecord)]
    assert len(records) == len(page.samples)
    return records


def _width_filter(table: str) -> IntegerExpr:
    width = FieldRef(table=table, name="width")
    return IntegerExpr(field=width, operator=OrdinalComparisonOperator.GT, value=1)
