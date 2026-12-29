"""Tests for create_annotation service method."""

from __future__ import annotations

from uuid import UUID

import pytest
from pytest_mock import MockerFixture
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from lightly_studio.errors import CollectionMismatchError, NotFoundError
from lightly_studio.models.annotation.annotation_base import (
    AnnotationBaseTable,
    AnnotationType,
)
from lightly_studio.models.annotation.cuboid_3d import Cuboid3DCreate
from lightly_studio.models.annotation.object_track import ObjectTrackCreate, ObjectTrackTable
from lightly_studio.models.annotation_label import AnnotationLabelTable
from lightly_studio.models.attribute import (
    AttributeOptionTable,
    AttributeTable,
    AttributeValueCreate,
    AttributeValueTable,
)
from lightly_studio.models.collection import CollectionCreate, CollectionTable, SampleType
from lightly_studio.models.evaluation_run import EvaluationRunCreate, EvaluationTaskType
from lightly_studio.models.image import ImageTable
from lightly_studio.models.sample import SampleTable
from lightly_studio.resolvers import (
    attribute_value_resolver,
    collection_resolver,
    evaluation_run_resolver,
    object_track_resolver,
)
from lightly_studio.services import annotations_service, attribute_service
from lightly_studio.services.annotations_service.create_annotation import (
    AnnotationCreateParams,
    create_annotation,
)
from lightly_studio.write_recorder.action_type import ActionType
from lightly_studio.write_recorder.entity_type import EntityType
from tests.helpers_resolvers import create_annotation_label, create_collection, create_image
from tests.services.object_track_service import helpers as track_helpers
from tests.write_recorder.helpers import ListRecorder


def test_create_annotation_object_detection(
    db_session: Session,
    collection: CollectionTable,
    samples: list[ImageTable],
    annotation_labels: list[AnnotationLabelTable],
) -> None:
    """Test to create object detection annotation."""
    annotation = AnnotationCreateParams(
        annotation_label_id=annotation_labels[0].annotation_label_id,
        annotation_type=AnnotationType.OBJECT_DETECTION,
        collection_id=collection.collection_id,
        parent_sample_id=samples[0].sample_id,
        x=100,
        y=50,
        width=200,
        height=150,
    )
    result = create_annotation(session=db_session, annotation=annotation)

    # Verify the result
    assert isinstance(result, AnnotationBaseTable)
    assert result.annotation_label_id == annotation.annotation_label_id
    assert result.annotation_type == annotation.annotation_type
    assert result.sample.collection_id == collection.children[0].collection_id
    assert result.parent_sample_id == annotation.parent_sample_id
    assert result.object_detection_details is not None
    assert result.object_detection_details.x == annotation.x
    assert result.object_detection_details.y == annotation.y
    assert result.object_detection_details.width == annotation.width
    assert result.object_detection_details.height == annotation.height
    assert result.segmentation_details is None


def test_create_annotation_segmentation_mask(
    db_session: Session,
    collection: CollectionTable,
    samples: list[ImageTable],
    annotation_labels: list[AnnotationLabelTable],
) -> None:
    """Test to create segmentation mask annotation."""
    annotation = AnnotationCreateParams(
        annotation_label_id=annotation_labels[0].annotation_label_id,
        annotation_type=AnnotationType.SEGMENTATION_MASK,
        collection_id=collection.collection_id,
        parent_sample_id=samples[0].sample_id,
        x=101,
        y=51,
        width=201,
        height=152,
        segmentation_mask=[1, 0, 0, 1, 1, 0],
    )
    result = create_annotation(session=db_session, annotation=annotation)

    assert isinstance(result, AnnotationBaseTable)
    assert result.annotation_label_id == annotation.annotation_label_id
    assert result.annotation_type == annotation.annotation_type
    assert result.sample.collection_id == collection.children[0].collection_id
    assert result.parent_sample_id == annotation.parent_sample_id
    assert result.segmentation_details is not None
    assert result.segmentation_details.x == annotation.x
    assert result.segmentation_details.y == annotation.y
    assert result.segmentation_details.width == annotation.width
    assert result.segmentation_details.height == annotation.height
    assert result.segmentation_details.segmentation_mask == annotation.segmentation_mask
    assert result.object_detection_details is None


def test_create_annotation_classification(
    db_session: Session,
    collection: CollectionTable,
    samples: list[ImageTable],
    annotation_labels: list[AnnotationLabelTable],
) -> None:
    """Test to create classification annotation."""
    annotation = AnnotationCreateParams(
        annotation_label_id=annotation_labels[0].annotation_label_id,
        annotation_type=AnnotationType.CLASSIFICATION,
        collection_id=collection.collection_id,
        parent_sample_id=samples[0].sample_id,
    )
    result = create_annotation(session=db_session, annotation=annotation)

    assert isinstance(result, AnnotationBaseTable)
    assert result.annotation_label_id == annotation.annotation_label_id
    assert result.annotation_type == annotation.annotation_type
    assert result.sample.collection_id == collection.children[0].collection_id
    assert result.parent_sample_id == annotation.parent_sample_id
    assert result.segmentation_details is None
    assert result.object_detection_details is None


def test_create_annotation_cuboid_3d(
    db_session: Session,
    collection: CollectionTable,
    samples: list[ImageTable],
    annotation_labels: list[AnnotationLabelTable],
) -> None:
    """Test to create a cuboid_3d annotation."""
    annotation = AnnotationCreateParams(
        annotation_label_id=annotation_labels[0].annotation_label_id,
        annotation_type=AnnotationType.CUBOID_3D,
        collection_id=collection.collection_id,
        parent_sample_id=samples[0].sample_id,
        cuboid_3d=Cuboid3DCreate(
            frame_id="odom",
            px=1.0,
            py=0.0,
            pz=0.5,
            qx=0.0,
            qy=0.0,
            qz=0.0,
            qw=1.0,
            sx=2.0,
            sy=1.0,
            sz=1.5,
        ),
    )
    result = create_annotation(session=db_session, annotation=annotation)

    assert result.annotation_type == AnnotationType.CUBOID_3D
    assert result.annotation_label_id == annotation.annotation_label_id
    assert result.parent_sample_id == annotation.parent_sample_id
    assert result.cuboid_3d_details is not None
    assert result.cuboid_3d_details.frame_id == "odom"
    assert result.cuboid_3d_details.px == 1.0
    assert result.cuboid_3d_details.sx == 2.0
    assert result.cuboid_3d_details.interpolated is False
    assert result.object_detection_details is None
    assert result.segmentation_details is None


def test_create_annotation_cuboid_3d__with_object_track(
    db_session: Session,
    collection: CollectionTable,
    samples: list[ImageTable],
    annotation_labels: list[AnnotationLabelTable],
) -> None:
    (track_id,) = object_track_resolver.create_many(
        session=db_session,
        tracks=[ObjectTrackCreate(object_track_number=1, dataset_id=collection.dataset_id)],
    )
    annotation = AnnotationCreateParams(
        annotation_label_id=annotation_labels[0].annotation_label_id,
        annotation_type=AnnotationType.CUBOID_3D,
        collection_id=collection.collection_id,
        parent_sample_id=samples[0].sample_id,
        object_track_id=track_id,
        cuboid_3d=Cuboid3DCreate(
            frame_id="odom",
            px=1.0,
            py=0.0,
            pz=0.5,
            qx=0.0,
            qy=0.0,
            qz=0.0,
            qw=1.0,
            sx=2.0,
            sy=1.0,
            sz=1.5,
            interpolated=True,
        ),
    )
    result = create_annotation(session=db_session, annotation=annotation)

    assert result.object_track_id == track_id
    assert result.cuboid_3d_details is not None
    assert result.cuboid_3d_details.interpolated is True


def test_create_annotation_failure(
    db_session: Session,
    collection: CollectionTable,
    samples: list[ImageTable],
    annotation_labels: list[AnnotationLabelTable],
    mocker: MockerFixture,
) -> None:
    """Test create_annotation raises ValueError when creation fails."""
    # Mock the annotation_resolver.get_by_id to return None for failure simulation
    mock_get_by_id = mocker.patch("lightly_studio.resolvers.annotation_resolver.get_by_id")
    mock_get_by_id.return_value = None

    # Test that ValueError is raised
    with pytest.raises(ValueError, match="Failed to create annotation"):
        create_annotation(
            session=db_session,
            annotation=AnnotationCreateParams(
                annotation_label_id=annotation_labels[0].annotation_label_id,
                annotation_type=AnnotationType.CLASSIFICATION,
                collection_id=collection.collection_id,
                parent_sample_id=samples[0].sample_id,
            ),
        )


def test_create_annotation_with_collection_name(
    db_session: Session,
    collection: CollectionTable,
    samples: list[ImageTable],
    annotation_labels: list[AnnotationLabelTable],
) -> None:
    """Test to create annotation with a specific collection name."""
    collection_name = "prediction"
    annotation = AnnotationCreateParams(
        annotation_label_id=annotation_labels[0].annotation_label_id,
        annotation_type=AnnotationType.CLASSIFICATION,
        collection_id=collection.collection_id,
        parent_sample_id=samples[0].sample_id,
        annotation_collection_name=collection_name,
    )
    result = create_annotation(session=db_session, annotation=annotation)

    assert isinstance(result, AnnotationBaseTable)
    assert result.annotation_label_id == annotation.annotation_label_id
    assert result.annotation_type == annotation.annotation_type
    assert result.parent_sample_id == annotation.parent_sample_id

    # Verify that the annotation is in the correct collection
    created_collection = db_session.get(CollectionTable, result.sample.collection_id)
    assert created_collection is not None
    assert created_collection.name == collection_name
    assert created_collection.parent_collection_id == collection.collection_id


def test_create_annotation__rejects_temporal_span_on_image(
    db_session: Session,
    collection: CollectionTable,
    samples: list[ImageTable],
    annotation_labels: list[AnnotationLabelTable],
    list_recorder: ListRecorder,
) -> None:
    annotation = AnnotationCreateParams(
        annotation_label_id=annotation_labels[0].annotation_label_id,
        annotation_type=AnnotationType.CLASSIFICATION,
        collection_id=collection.collection_id,
        parent_sample_id=samples[0].sample_id,
        start_time_s=2.5,
        end_time_s=8.0,
    )
    with pytest.raises(ValueError, match="require a video or MCAP sequence parent"):
        create_annotation(session=db_session, annotation=annotation)

    assert list_recorder.actions == []


def test_create_annotation__marks_evaluation_run_stale(db_session: Session) -> None:
    image_collection = create_collection(session=db_session)
    image = create_image(session=db_session, collection_id=image_collection.collection_id)
    label = create_annotation_label(
        session=db_session,
        root_collection_id=image_collection.collection_id,
        label_name="cat",
    )
    gt_collection = collection_resolver.create(
        session=db_session,
        collection=CollectionCreate(
            name="gt",
            sample_type=SampleType.ANNOTATION,
            parent_collection_id=image_collection.collection_id,
        ),
    )
    pred_collection = create_collection(
        session=db_session,
        sample_type=SampleType.ANNOTATION,
        parent_collection_id=image_collection.collection_id,
    )
    run = evaluation_run_resolver.create(
        session=db_session,
        evaluation_run_input=EvaluationRunCreate(
            name="run",
            gt_annotation_collection_id=gt_collection.collection_id,
            pred_annotation_collection_id=pred_collection.collection_id,
            dataset_id=image_collection.dataset_id,
            task_type=EvaluationTaskType.OBJECT_DETECTION,
        ),
    )
    assert run.stale_since is None

    create_annotation(
        session=db_session,
        annotation=AnnotationCreateParams(
            annotation_label_id=label.annotation_label_id,
            annotation_type=AnnotationType.OBJECT_DETECTION,
            collection_id=image_collection.collection_id,
            parent_sample_id=image.sample_id,
            annotation_collection_name="gt",
            x=10,
            y=10,
            width=20,
            height=20,
        ),
    )

    refreshed = evaluation_run_resolver.get_by_id(session=db_session, evaluation_id=run.id)
    assert refreshed is not None
    assert refreshed.stale_since is not None


def test_create_annotation__create_new_track_and_object_track_id_raises(
    db_session: Session,
    collection: CollectionTable,
    samples: list[ImageTable],
    annotation_labels: list[AnnotationLabelTable],
) -> None:
    """Setting both create_new_track and object_track_id is invalid."""
    with pytest.raises(ValueError, match="Cannot set both create_new_track and object_track_id"):
        create_annotation(
            session=db_session,
            annotation=AnnotationCreateParams(
                annotation_label_id=annotation_labels[0].annotation_label_id,
                annotation_type=AnnotationType.OBJECT_DETECTION,
                collection_id=collection.collection_id,
                parent_sample_id=samples[0].sample_id,
                create_new_track=True,
                object_track_id=samples[0].sample_id,
                x=0,
                y=0,
                width=10,
                height=10,
            ),
        )


def test_create_annotation__create_new_track_collection_not_found(
    db_session: Session,
    samples: list[ImageTable],
    annotation_labels: list[AnnotationLabelTable],
) -> None:
    """create_new_track raises when the collection does not exist."""
    fake_collection_id = UUID("00000000-0000-0000-0000-000000000099")
    with pytest.raises(ValueError, match="not found"):
        create_annotation(
            session=db_session,
            annotation=AnnotationCreateParams(
                annotation_label_id=annotation_labels[0].annotation_label_id,
                annotation_type=AnnotationType.OBJECT_DETECTION,
                collection_id=fake_collection_id,
                parent_sample_id=samples[0].sample_id,
                create_new_track=True,
                x=0,
                y=0,
                width=10,
                height=10,
            ),
        )


def test_create_annotation__object_track_id_not_found(
    db_session: Session,
    collection: CollectionTable,
    samples: list[ImageTable],
    annotation_labels: list[AnnotationLabelTable],
) -> None:
    """Supplying a non-existent object_track_id raises ValueError."""
    fake_track_id = UUID("00000000-0000-0000-0000-000000000099")
    with pytest.raises(ValueError, match="not found"):
        create_annotation(
            session=db_session,
            annotation=AnnotationCreateParams(
                annotation_label_id=annotation_labels[0].annotation_label_id,
                annotation_type=AnnotationType.OBJECT_DETECTION,
                collection_id=collection.collection_id,
                parent_sample_id=samples[0].sample_id,
                object_track_id=fake_track_id,
                x=0,
                y=0,
                width=10,
                height=10,
            ),
        )


def test_create_annotation__object_track_id_wrong_dataset(
    db_session: Session,
) -> None:
    """Supplying an object_track_id from another dataset raises ValueError."""
    collection_a = create_collection(session=db_session)
    collection_b = create_collection(session=db_session)
    image = create_image(session=db_session, collection_id=collection_b.collection_id)
    label = create_annotation_label(
        session=db_session,
        root_collection_id=collection_b.collection_id,
        label_name="car",
    )
    track_ids = object_track_resolver.create_many(
        session=db_session,
        tracks=[ObjectTrackCreate(object_track_number=1, dataset_id=collection_a.dataset_id)],
    )
    with pytest.raises(ValueError, match="different dataset"):
        create_annotation(
            session=db_session,
            annotation=AnnotationCreateParams(
                annotation_label_id=label.annotation_label_id,
                annotation_type=AnnotationType.OBJECT_DETECTION,
                collection_id=collection_b.collection_id,
                parent_sample_id=image.sample_id,
                object_track_id=track_ids[0],
                x=0,
                y=0,
                width=10,
                height=10,
            ),
        )


def test_create_annotation__parent_sample_of_other_dataset(db_session: Session) -> None:
    collection_a = create_collection(session=db_session, collection_name="a")
    collection_b = create_collection(session=db_session, collection_name="b")
    image_a = create_image(session=db_session, collection_id=collection_a.collection_id)
    label_b = create_annotation_label(
        session=db_session, root_collection_id=collection_b.collection_id
    )
    visibility_b = AttributeTable(dataset_id=collection_b.dataset_id, name="visibility")
    db_session.add(visibility_b)
    db_session.commit()
    good_b = AttributeOptionTable(attribute_id=visibility_b.attribute_id, name="good", position=0)
    db_session.add(good_b)
    db_session.commit()

    with pytest.raises(CollectionMismatchError, match="different dataset"):
        create_annotation(
            session=db_session,
            annotation=AnnotationCreateParams(
                annotation_label_id=label_b.annotation_label_id,
                annotation_type=AnnotationType.CLASSIFICATION,
                collection_id=collection_b.collection_id,
                parent_sample_id=image_a.sample_id,
                attribute_values=[
                    AttributeValueCreate(
                        attribute_id=visibility_b.attribute_id,
                        attribute_option_id=good_b.attribute_option_id,
                    )
                ],
            ),
        )

    assert db_session.exec(select(AnnotationBaseTable)).all() == []


def test_create_annotation__parent_sample_not_found(
    db_session: Session,
    collection: CollectionTable,
    annotation_labels: list[AnnotationLabelTable],
) -> None:
    with pytest.raises(NotFoundError, match="does not exist"):
        create_annotation(
            session=db_session,
            annotation=AnnotationCreateParams(
                annotation_label_id=annotation_labels[0].annotation_label_id,
                annotation_type=AnnotationType.CLASSIFICATION,
                collection_id=collection.collection_id,
                parent_sample_id=UUID(int=1),
            ),
        )


def test_create_annotation__cuboid_3d_track_has_cuboid_on_group_raises(
    db_session: Session,
    collection: CollectionTable,
    samples: list[ImageTable],
    annotation_labels: list[AnnotationLabelTable],
) -> None:
    """An object track has at most one cuboid on each group."""
    (track_id,) = object_track_resolver.create_many(
        session=db_session,
        tracks=[ObjectTrackCreate(object_track_number=1, dataset_id=collection.dataset_id)],
    )
    cuboid = AnnotationCreateParams(
        annotation_label_id=annotation_labels[0].annotation_label_id,
        annotation_type=AnnotationType.CUBOID_3D,
        collection_id=collection.collection_id,
        parent_sample_id=samples[0].sample_id,
        object_track_id=track_id,
        cuboid_3d=Cuboid3DCreate(
            frame_id="odom",
            px=1.0,
            py=0.0,
            pz=0.5,
            qx=0.0,
            qy=0.0,
            qz=0.0,
            qw=1.0,
            sx=2.0,
            sy=1.0,
            sz=1.5,
        ),
    )
    create_annotation(session=db_session, annotation=cuboid)

    with pytest.raises(ValueError, match="already exists on this group"):
        create_annotation(session=db_session, annotation=cuboid)


@pytest.mark.parametrize(
    ("annotation_type", "error"),
    [
        (AnnotationType.OBJECT_DETECTION, "Missing x or y"),
        (AnnotationType.CUBOID_3D, "cuboid_3d is required"),
    ],
)
def test_create_annotation__failed_annotation_does_not_commit_new_track(
    db_session: Session,
    collection: CollectionTable,
    samples: list[ImageTable],
    annotation_type: AnnotationType,
    error: str,
) -> None:
    """A rejected annotation leaves no new object track, even after a later commit."""
    annotation_label = create_annotation_label(
        session=db_session, root_collection_id=collection.collection_id, label_name="car"
    )
    with pytest.raises(ValueError, match=error):
        create_annotation(
            session=db_session,
            annotation=AnnotationCreateParams(
                annotation_label_id=annotation_label.annotation_label_id,
                annotation_type=annotation_type,
                collection_id=collection.collection_id,
                parent_sample_id=samples[0].sample_id,
                create_new_track=True,
            ),
        )

    db_session.commit()
    tracks = object_track_resolver.get_all_by_dataset_id(
        session=db_session, dataset_id=collection.dataset_id
    )
    assert tracks == []


def test_create_annotation__failed_attribute_value_leaves_no_annotation(
    db_session: Session,
    collection: CollectionTable,
    samples: list[ImageTable],
    annotation_labels: list[AnnotationLabelTable],
    mocker: MockerFixture,
) -> None:
    visibility = AttributeTable(dataset_id=collection.dataset_id, name="visibility")
    db_session.add(visibility)
    db_session.commit()
    (track_id,) = object_track_resolver.create_many(
        session=db_session,
        tracks=[ObjectTrackCreate(object_track_number=1, dataset_id=collection.dataset_id)],
    )
    annotation = AnnotationCreateParams(
        annotation_label_id=annotation_labels[0].annotation_label_id,
        annotation_type=AnnotationType.CUBOID_3D,
        collection_id=collection.collection_id,
        parent_sample_id=samples[0].sample_id,
        object_track_id=track_id,
        cuboid_3d=Cuboid3DCreate(
            frame_id="odom",
            px=1.0,
            py=0.0,
            pz=0.5,
            qx=0.0,
            qy=0.0,
            qz=0.0,
            qw=1.0,
            sx=2.0,
            sy=1.0,
            sz=1.5,
        ),
        attribute_values=[
            AttributeValueCreate(
                attribute_id=visibility.attribute_id,
                attribute_option_id=UUID(int=1),
            )
        ],
    )
    # Another request can delete the option after the validation.
    mocker.patch.object(attribute_service, "validate_values")
    sample_ids_before = set(db_session.exec(select(SampleTable.sample_id)).all())

    with pytest.raises(IntegrityError):
        create_annotation(session=db_session, annotation=annotation)

    assert db_session.exec(select(AnnotationBaseTable)).all() == []
    assert db_session.exec(select(AttributeValueTable)).all() == []
    assert set(db_session.exec(select(SampleTable.sample_id)).all()) == sample_ids_before


def test_create_annotation__cuboid_on_track_interpolates_track(db_session: Session) -> None:
    scene = track_helpers.create_scene(session=db_session)
    ticks = track_helpers.add_sequence(session=db_session, scene=scene, timestamps=[0, 10, 20])
    track = track_helpers.create_track(session=db_session, scene=scene, number=1)
    track_helpers.add_cuboid(
        session=db_session, scene=scene, tick_id=ticks[0], track=track, px=0.0, source="gt"
    )

    create_annotation(
        session=db_session,
        annotation=_cuboid_on_track(scene=scene, tick_id=ticks[2], track=track, px=10.0),
    )

    by_tick = track_helpers.cuboids_by_tick(session=db_session, track=track)
    assert track_helpers.px_of(by_tick[ticks[1]][0]) == pytest.approx(5.0)


def test_create_annotation__undone_delete_keeps_values_of_interpolated_cuboids(
    db_session: Session,
) -> None:
    scene = track_helpers.create_scene(session=db_session)
    ticks = track_helpers.add_sequence(
        session=db_session, scene=scene, timestamps=[0, 10, 20, 30, 40]
    )
    track = track_helpers.create_track(session=db_session, scene=scene, number=1)
    first_id = track_helpers.add_cuboid(
        session=db_session, scene=scene, tick_id=ticks[0], track=track
    )
    manual_id = track_helpers.add_cuboid(
        session=db_session, scene=scene, tick_id=ticks[2], track=track
    )
    interpolated_id = track_helpers.add_cuboid(
        session=db_session, scene=scene, tick_id=ticks[3], track=track, interpolated=True
    )
    track_helpers.add_cuboid(session=db_session, scene=scene, tick_id=ticks[4], track=track)
    visibility = AttributeTable(dataset_id=scene.dataset_id, name="visibility")
    db_session.add(visibility)
    db_session.flush()
    fair = AttributeOptionTable(attribute_id=visibility.attribute_id, name="fair", position=0)
    good = AttributeOptionTable(attribute_id=visibility.attribute_id, name="good", position=1)
    db_session.add_all([fair, good])
    db_session.flush()
    db_session.add_all(
        [
            AttributeValueTable(
                sample_id=first_id,
                attribute_id=visibility.attribute_id,
                attribute_option_id=fair.attribute_option_id,
            ),
            AttributeValueTable(
                sample_id=interpolated_id,
                attribute_id=visibility.attribute_id,
                attribute_option_id=good.attribute_option_id,
            ),
        ]
    )
    db_session.commit()

    annotations_service.delete_annotation(session=db_session, annotation_id=manual_id)
    create_annotation(
        session=db_session,
        annotation=_cuboid_on_track(scene=scene, tick_id=ticks[2], track=track, px=0.0),
    )

    [recreated] = track_helpers.cuboids_by_tick(session=db_session, track=track)[ticks[3]]
    assert recreated.sample_id != interpolated_id
    [value] = attribute_value_resolver.get_by_sample_ids(
        session=db_session, sample_ids=[recreated.sample_id]
    )
    assert value.attribute_option_id == good.attribute_option_id


@pytest.mark.usefixtures("failing_recorder")
def test_create_annotation__failed_recorder_keeps_the_track_interpolated(
    db_session: Session,
) -> None:
    scene = track_helpers.create_scene(session=db_session)
    ticks = track_helpers.add_sequence(session=db_session, scene=scene, timestamps=[0, 10, 20])
    track = track_helpers.create_track(session=db_session, scene=scene, number=1)
    track_helpers.add_cuboid(
        session=db_session, scene=scene, tick_id=ticks[0], track=track, px=0.0, source="gt"
    )

    create_annotation(
        session=db_session,
        annotation=_cuboid_on_track(scene=scene, tick_id=ticks[2], track=track, px=10.0),
    )

    by_tick = track_helpers.cuboids_by_tick(session=db_session, track=track)
    assert track_helpers.px_of(by_tick[ticks[1]][0]) == pytest.approx(5.0)


def test_create_annotation__records_create(
    db_session: Session,
    collection: CollectionTable,
    samples: list[ImageTable],
    annotation_labels: list[AnnotationLabelTable],
    list_recorder: ListRecorder,
) -> None:
    annotation = create_annotation(
        session=db_session,
        annotation=AnnotationCreateParams(
            annotation_label_id=annotation_labels[0].annotation_label_id,
            annotation_type=AnnotationType.OBJECT_DETECTION,
            collection_id=collection.collection_id,
            parent_sample_id=samples[0].sample_id,
            x=100,
            y=50,
            width=200,
            height=150,
        ),
    )

    [action] = list_recorder.actions
    assert action.action_type == ActionType.ANNOTATION_CREATE
    assert action.changed_ids == {}
    assert action.created_ids == {EntityType.ANNOTATION: {annotation.sample_id}}


def _cuboid_on_track(
    scene: track_helpers.Scene, tick_id: UUID, track: ObjectTrackTable, px: float
) -> AnnotationCreateParams:
    return AnnotationCreateParams(
        annotation_label_id=scene.label_id,
        annotation_type=AnnotationType.CUBOID_3D,
        annotation_collection_name="gt",
        collection_id=scene.group_collection_id,
        parent_sample_id=tick_id,
        object_track_id=track.object_track_id,
        cuboid_3d=Cuboid3DCreate(
            frame_id="odom",
            px=px,
            py=0.0,
            pz=0.0,
            qx=0.0,
            qy=0.0,
            qz=0.0,
            qw=1.0,
            sx=4.0,
            sy=2.0,
            sz=1.5,
        ),
    )
