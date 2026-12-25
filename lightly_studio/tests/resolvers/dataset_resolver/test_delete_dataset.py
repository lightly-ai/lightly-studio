"""Tests for delete_dataset resolver."""

import uuid
from pathlib import Path

import pytest
from pytest_mock import MockerFixture
from sqlmodel import Session, col, select

from lightly_studio.models.annotation.annotation_base import AnnotationCreate, AnnotationType
from lightly_studio.models.annotation.object_track import ObjectTrackCreate
from lightly_studio.models.annotation.polygon import PolygonAnnotationTable
from lightly_studio.models.attribute import (
    AttributeOptionTable,
    AttributeTable,
    AttributeValueTable,
)
from lightly_studio.models.collection import SampleType
from lightly_studio.models.evaluation_annotation_metric import EvaluationAnnotationMetricCreate
from lightly_studio.models.evaluation_class_metric import EvaluationClassMetricCreate
from lightly_studio.models.evaluation_run import EvaluationRunCreate, EvaluationTaskType
from lightly_studio.models.evaluation_sample_metric import EvaluationSampleMetricCreate
from lightly_studio.models.group_component_definition import GroupComponentDefinitionTable
from lightly_studio.models.labeling_model import LabelingModelCreate
from lightly_studio.models.mcap_group_component_definition import (
    McapDataType,
    McapGroupComponentDefinitionTable,
)
from lightly_studio.models.mcap_group_sequence import McapGroupSequenceTable
from lightly_studio.models.recording import RecordingFormat
from lightly_studio.models.sample import SampleCreate
from lightly_studio.models.sensor_calibration import SensorCalibrationTable
from lightly_studio.models.sequence import SampleSequenceLinkTable, SequenceTable
from lightly_studio.models.static_transform import StaticTransformTable
from lightly_studio.models.temporal_span import TemporalSpanTable
from lightly_studio.resolvers import (
    annotation_label_resolver,
    annotation_resolver,
    collection_embedding_model_resolver,
    collection_resolver,
    dataset_resolver,
    evaluation_annotation_metric_resolver,
    evaluation_class_metric_resolver,
    evaluation_run_resolver,
    evaluation_sample_metric_resolver,
    export_job_resolver,
    labeling_model_resolver,
    mcap_group_sequence_resolver,
    metadata_resolver,
    object_track_resolver,
    recording_resolver,
    sample_embedding_resolver,
    sample_resolver,
    tag_resolver,
)
from tests.helpers_resolvers import (
    AnnotationDetails,
    create_annotation,
    create_annotation_label,
    create_annotations,
    create_collection,
    create_embedding_model,
    create_image,
    create_sample_embedding,
    create_tag,
)
from tests.resolvers.evaluation_sample_metric_resolver import (
    helpers as evaluation_sample_metric_helpers,
)
from tests.resolvers.evaluation_sample_metric_resolver.helpers import (
    TruePositiveMetricStub,
    create_annotation_metrics,
)
from tests.resolvers.mcap_group_sequence_resolver import helpers as mcap_helpers
from tests.resolvers.video.helpers import VideoStub, create_video_with_frames

# Deleting a dataset is enterprise-only and PostgreSQL-backed; skip on the default DuckDB run.
pytestmark = pytest.mark.postgres_only


def test_delete_dataset__empty_collection(db_session: Session) -> None:
    # Arrange
    dataset = create_collection(session=db_session, collection_name="to_delete")
    collection_id = dataset.collection_id  # Capture before delete

    # Act
    dataset_resolver.delete_dataset(
        session=db_session,
        dataset_id=dataset.dataset_id,
    )

    # Assert - collection deleted
    assert collection_resolver.get_by_id(session=db_session, collection_id=collection_id) is None


def test_delete_dataset__with_parent_object_track(db_session: Session) -> None:
    dataset = create_collection(session=db_session, collection_name="to_delete")
    parent_id, child_id = object_track_resolver.create_many(
        session=db_session,
        tracks=[
            ObjectTrackCreate(object_track_number=1, dataset_id=dataset.dataset_id),
            ObjectTrackCreate(
                object_track_number=2,
                dataset_id=dataset.dataset_id,
                parent_object_track_id=None,
            ),
        ],
    )
    child = object_track_resolver.get_by_id(session=db_session, object_track_id=child_id)
    assert child is not None
    child.parent_object_track_id = parent_id
    db_session.add(child)
    db_session.commit()

    dataset_id = dataset.dataset_id  # Capture before delete

    dataset_resolver.delete_dataset(session=db_session, dataset_id=dataset_id)

    assert not object_track_resolver.get_all_by_dataset_id(
        session=db_session,
        dataset_id=dataset_id,
    )


def test_delete_dataset__with_recordings(db_session: Session) -> None:
    # Arrange
    dataset = create_collection(session=db_session, collection_name="to_delete")
    recording_id = recording_resolver.create(
        session=db_session,
        dataset_id=dataset.dataset_id,
        uri="/data/to_delete.mcap",
        format_=RecordingFormat.MCAP,
    )

    # Act
    dataset_resolver.delete_dataset(
        session=db_session,
        dataset_id=dataset.dataset_id,
    )

    # Assert - recording deleted along with the dataset
    assert recording_resolver.get_by_id(session=db_session, recording_id=recording_id) is None


def test_delete_dataset__with_images_and_annotations(db_session: Session) -> None:
    # Arrange
    dataset = create_collection(session=db_session, collection_name="to_delete")
    collection_id = dataset.collection_id  # Capture before delete
    img = create_image(session=db_session, collection_id=collection_id, file_path_abs="/a.png")
    label = create_annotation_label(
        session=db_session, root_collection_id=collection_id, label_name="cat"
    )
    label_id = label.annotation_label_id  # Capture before delete
    create_annotations(
        session=db_session,
        collection_id=collection_id,
        annotations=[
            AnnotationDetails(
                sample_id=img.sample_id,
                annotation_label_id=label_id,
                annotation_type=AnnotationType.OBJECT_DETECTION,
            )
        ],
    )
    root = collection_resolver.get_by_id(session=db_session, collection_id=collection_id)
    assert root is not None
    child_collection_id = root.children[0].collection_id

    # Act
    dataset_resolver.delete_dataset(
        session=db_session,
        dataset_id=dataset.dataset_id,
    )

    # Assert - collection, annotations, and labels deleted
    assert collection_resolver.get_by_id(session=db_session, collection_id=collection_id) is None
    assert (
        collection_resolver.get_by_id(session=db_session, collection_id=child_collection_id) is None
    )
    assert annotation_label_resolver.get_by_id(session=db_session, label_id=label_id) is None


def test_delete_dataset__with_polygon_annotations(db_session: Session) -> None:
    dataset = create_collection(session=db_session, collection_name="to_delete")
    image = create_image(
        session=db_session, collection_id=dataset.collection_id, file_path_abs="/a.png"
    )
    label = create_annotation_label(
        session=db_session, root_collection_id=dataset.collection_id, label_name="cat"
    )
    create_annotation(
        session=db_session,
        collection_id=dataset.collection_id,
        sample_id=image.sample_id,
        annotation_label_id=label.annotation_label_id,
        annotation_type=AnnotationType.POLYGON,
        polygons=[[(0.0, 0.0), (2.0, 0.0), (2.0, 2.0)]],
    )
    other_dataset = create_collection(session=db_session, collection_name="other")
    other_image = create_image(
        session=db_session, collection_id=other_dataset.collection_id, file_path_abs="/b.png"
    )
    other_label = create_annotation_label(
        session=db_session, root_collection_id=other_dataset.collection_id, label_name="dog"
    )
    other_annotation = create_annotation(
        session=db_session,
        collection_id=other_dataset.collection_id,
        sample_id=other_image.sample_id,
        annotation_label_id=other_label.annotation_label_id,
        annotation_type=AnnotationType.POLYGON,
        polygons=[[(0.0, 0.0), (3.0, 0.0), (3.0, 3.0)]],
    )
    other_annotation_id = other_annotation.sample_id  # Capture before delete

    dataset_resolver.delete_dataset(session=db_session, dataset_id=dataset.dataset_id)

    remaining = db_session.exec(select(PolygonAnnotationTable)).all()
    assert [row.sample_id for row in remaining] == [other_annotation_id]


def test_delete_dataset__with_video_and_frames(db_session: Session) -> None:
    # Arrange
    root_collection_id = create_collection(
        session=db_session, collection_name="root_dataset", sample_type=SampleType.VIDEO
    ).collection_id
    create_video_with_frames(
        session=db_session,
        collection_id=root_collection_id,
        video=VideoStub(path="/path/to/sample1.mp4"),
    )
    # Refetch root after adding frames.
    root = collection_resolver.get_by_id(session=db_session, collection_id=root_collection_id)
    assert root is not None
    child_collection_id = root.children[0].collection_id  # Capture before delete

    # Act
    dataset_resolver.delete_dataset(
        session=db_session,
        dataset_id=root.dataset_id,
    )

    # Assert - entire hierarchy deleted
    assert (
        collection_resolver.get_by_id(session=db_session, collection_id=root_collection_id) is None
    )
    assert (
        collection_resolver.get_by_id(session=db_session, collection_id=child_collection_id) is None
    )


def test_delete_dataset__with_metadata(db_session: Session) -> None:
    # Arrange
    dataset = create_collection(session=db_session, collection_name="to_delete")
    collection_id = dataset.collection_id  # Capture before delete
    img = create_image(session=db_session, collection_id=collection_id, file_path_abs="/test.png")
    sample_id = img.sample_id  # Capture before delete
    img.sample["temperature"] = 25
    img.sample["location"] = "city"

    # Act
    dataset_resolver.delete_dataset(
        session=db_session,
        dataset_id=dataset.dataset_id,
    )

    # Assert - collection and metadata deleted
    assert collection_resolver.get_by_id(session=db_session, collection_id=collection_id) is None
    assert metadata_resolver.get_by_sample_id(session=db_session, sample_id=sample_id) is None


def test_delete_dataset__with_embeddings(db_session: Session) -> None:
    # Arrange
    dataset = create_collection(session=db_session, collection_name="to_delete")
    collection_id = dataset.collection_id  # Capture before delete
    img = create_image(session=db_session, collection_id=collection_id, file_path_abs="/a.png")

    embedding_model = create_embedding_model(
        session=db_session,
        collection_id=collection_id,
        embedding_model_name="test_model",
        embedding_dimension=512,
    )
    embedding_model_id = embedding_model.embedding_model_id  # Capture before delete
    create_sample_embedding(
        session=db_session,
        sample_id=img.sample_id,
        embedding_model_id=embedding_model_id,
        embedding=[1.0, 2.0, 3.0],
    )

    # Act
    dataset_resolver.delete_dataset(
        session=db_session,
        dataset_id=dataset.dataset_id,
    )

    # Assert - collection deleted, embeddings deleted
    assert collection_resolver.get_by_id(session=db_session, collection_id=collection_id) is None
    embeddings = sample_embedding_resolver.get_all_by_collection_id(
        session=db_session,
        collection_id=collection_id,
        embedding_model_id=embedding_model_id,
    )
    assert len(embeddings) == 0


def test_delete_dataset__with_default_embedding_space(db_session: Session) -> None:
    # Arrange
    dataset = create_collection(session=db_session, collection_name="to_delete")
    collection_id = dataset.collection_id  # Capture before delete
    create_embedding_model(
        session=db_session,
        collection_id=collection_id,
        embedding_model_name="test_model",
        embedding_dimension=512,
        set_as_default=True,
    )

    # Act
    dataset_resolver.delete_dataset(
        session=db_session,
        dataset_id=dataset.dataset_id,
    )

    # Assert - collection and its default embedding space deleted
    assert collection_resolver.get_by_id(session=db_session, collection_id=collection_id) is None
    assert (
        collection_embedding_model_resolver.get_default_by_collection_id(
            session=db_session, collection_id=collection_id
        )
        is None
    )


def test_delete_dataset__with_group_component_definitions(db_session: Session) -> None:
    # Arrange
    dataset = create_collection(
        session=db_session, collection_name="to_delete", sample_type=SampleType.GROUP
    )
    collection_id = dataset.collection_id  # Capture before delete
    dataset_id = dataset.dataset_id  # Capture before delete
    components = collection_resolver.create_group_components(
        session=db_session,
        parent_collection_id=collection_id,
        components=[("front_camera", SampleType.IMAGE)],
    )
    component_collection_id = components["front_camera"].collection_id  # Capture before delete

    # Act
    dataset_resolver.delete_dataset(
        session=db_session,
        dataset_id=dataset_id,
    )

    # Assert - collection, its component, and the component definition are all deleted
    assert collection_resolver.get_by_id(session=db_session, collection_id=collection_id) is None
    assert (
        collection_resolver.get_by_id(session=db_session, collection_id=component_collection_id)
        is None
    )
    assert db_session.get(GroupComponentDefinitionTable, component_collection_id) is None


def test_delete_dataset__with_mcap_group_component_definitions(db_session: Session) -> None:
    # Arrange
    dataset = create_collection(
        session=db_session, collection_name="to_delete", sample_type=SampleType.GROUP
    )
    collection_id = dataset.collection_id
    dataset_id = dataset.dataset_id
    components = collection_resolver.create_group_components(
        session=db_session,
        parent_collection_id=collection_id,
        components=[
            ("image", SampleType.MCAP),
            ("point_cloud", SampleType.MCAP),
        ],
    )
    image_id = components["image"].collection_id
    point_cloud_id = components["point_cloud"].collection_id
    db_session.add(
        McapGroupComponentDefinitionTable(
            collection_id=image_id,
            mcap_data_type=McapDataType.VIDEO_FRAME,
            channel_id=3,
        )
    )
    db_session.add(
        McapGroupComponentDefinitionTable(
            collection_id=point_cloud_id,
            mcap_data_type=McapDataType.POINT_CLOUD,
            channel_id=5,
        )
    )
    db_session.commit()

    # Act
    dataset_resolver.delete_dataset(
        session=db_session,
        dataset_id=dataset_id,
    )

    # Assert
    assert collection_resolver.get_by_id(session=db_session, collection_id=collection_id) is None
    assert collection_resolver.get_by_id(session=db_session, collection_id=image_id) is None
    assert db_session.get(GroupComponentDefinitionTable, image_id) is None
    assert db_session.get(McapGroupComponentDefinitionTable, image_id) is None
    assert db_session.get(McapGroupComponentDefinitionTable, point_cloud_id) is None


def test_delete_dataset__with_sequences(db_session: Session) -> None:
    # Arrange
    collection = create_collection(session=db_session, sample_type=SampleType.SEQUENCE)
    recording_id = recording_resolver.create(
        session=db_session,
        dataset_id=collection.dataset_id,
        uri="/bags/drive_001.mcap",
        format_=RecordingFormat.MCAP,
    )
    sequence_id = mcap_group_sequence_resolver.create(
        session=db_session,
        collection_id=collection.collection_id,
        recording_id=recording_id,
    )
    linked_sample_ids = sample_resolver.create_many(
        session=db_session,
        samples=[SampleCreate(collection_id=collection.collection_id)],
    )
    db_session.add(
        SampleSequenceLinkTable(
            sample_id=linked_sample_ids[0], sequence_sample_id=sequence_id, seq_number=0
        )
    )
    db_session.commit()
    collection_id = collection.collection_id

    # Act
    dataset_resolver.delete_dataset(
        session=db_session,
        dataset_id=collection.dataset_id,
    )

    # Assert - collection, sequence, MCAP specialisation, and links are all deleted
    assert collection_resolver.get_by_id(session=db_session, collection_id=collection_id) is None
    assert db_session.get(SequenceTable, sequence_id) is None
    assert db_session.get(McapGroupSequenceTable, sequence_id) is None
    assert (
        db_session.exec(
            select(SampleSequenceLinkTable).where(
                col(SampleSequenceLinkTable.sequence_sample_id) == sequence_id
            )
        ).all()
        == []
    )


def test_delete_dataset__with_mcap_temporal_annotation(db_session: Session) -> None:
    # Arrange
    fixture = mcap_helpers.create_mcap_sequence(session=db_session)
    collection_id = fixture.sequence_collection.collection_id
    label = create_annotation_label(session=db_session, root_collection_id=collection_id)
    annotation_ids = annotation_resolver.create_many(
        session=db_session,
        parent_collection_id=collection_id,
        annotations=[
            AnnotationCreate(
                parent_sample_id=fixture.sample_id,
                annotation_label_id=label.annotation_label_id,
                annotation_type=AnnotationType.CLASSIFICATION,
                start_time_ns=1_700_000_000_000_000_001,
                end_time_ns=1_700_000_000_500_000_000,
            )
        ],
    )
    assert db_session.get(TemporalSpanTable, annotation_ids[0]) is not None

    # Act
    dataset_resolver.delete_dataset(
        session=db_session,
        dataset_id=fixture.sequence_collection.dataset_id,
    )

    # Assert
    assert db_session.get(TemporalSpanTable, annotation_ids[0]) is None


def test_delete_dataset__with_sensor_calibrations(db_session: Session) -> None:
    # Arrange
    collection = create_collection(session=db_session)
    recording_id = recording_resolver.create(
        session=db_session,
        dataset_id=collection.dataset_id,
        uri="/bags/drive_001.mcap",
        format_=RecordingFormat.MCAP,
    )
    group = create_collection(session=db_session, sample_type=SampleType.GROUP)
    slot_children = collection_resolver.create_group_components(
        session=db_session,
        parent_collection_id=group.collection_id,
        components=[("front_camera", SampleType.MCAP)],
    )
    front_slot_id = slot_children["front_camera"].collection_id
    db_session.add(
        McapGroupComponentDefinitionTable(
            collection_id=front_slot_id,
            mcap_data_type=McapDataType.VIDEO_FRAME,
            channel_id=3,
        )
    )
    db_session.add(
        SensorCalibrationTable(
            recording_id=recording_id,
            collection_id=front_slot_id,
            width=1920,
            height=1080,
            k=[500.0, 0.0, 320.0, 0.0, 500.0, 240.0, 0.0, 0.0, 1.0],
        )
    )
    db_session.commit()
    calibration_id = db_session.exec(
        select(SensorCalibrationTable.sensor_calibration_id).where(
            col(SensorCalibrationTable.recording_id) == recording_id
        )
    ).one()

    # Act
    dataset_resolver.delete_dataset(
        session=db_session,
        dataset_id=collection.dataset_id,
    )

    # Assert - calibration row deleted; the GCD row (from a different dataset) is untouched.
    assert db_session.get(SensorCalibrationTable, calibration_id) is None
    remaining_group = collection_resolver.get_by_id(
        session=db_session, collection_id=group.collection_id
    )
    assert remaining_group is not None


def test_delete_dataset__with_sensor_calibrations__deletes_when_component_dataset_deleted(
    db_session: Session,
) -> None:
    # Recording on one dataset, GCD slot on another; calibration links across them.
    recording_root = create_collection(session=db_session)
    recording_id = recording_resolver.create(
        session=db_session,
        dataset_id=recording_root.dataset_id,
        uri="/bags/drive_001.mcap",
        format_=RecordingFormat.MCAP,
    )
    group = create_collection(session=db_session, sample_type=SampleType.GROUP)
    slot_children = collection_resolver.create_group_components(
        session=db_session,
        parent_collection_id=group.collection_id,
        components=[("front_camera", SampleType.MCAP)],
    )
    front_slot_id = slot_children["front_camera"].collection_id
    db_session.add(
        McapGroupComponentDefinitionTable(
            collection_id=front_slot_id,
            mcap_data_type=McapDataType.VIDEO_FRAME,
            channel_id=3,
        )
    )
    db_session.add(
        SensorCalibrationTable(
            recording_id=recording_id,
            collection_id=front_slot_id,
            width=1920,
            height=1080,
            k=[500.0, 0.0, 320.0, 0.0, 500.0, 240.0, 0.0, 0.0, 1.0],
        )
    )
    db_session.commit()
    calibration_id = db_session.exec(
        select(SensorCalibrationTable.sensor_calibration_id).where(
            col(SensorCalibrationTable.recording_id) == recording_id
        )
    ).one()

    # Act - delete the component-definition dataset; recording dataset remains.
    dataset_resolver.delete_dataset(
        session=db_session,
        dataset_id=group.dataset_id,
    )

    # Assert - calibration removed so GCD delete does not FK-fail; recording stays.
    assert db_session.get(SensorCalibrationTable, calibration_id) is None
    assert (
        collection_resolver.get_by_id(
            session=db_session, collection_id=recording_root.collection_id
        )
        is not None
    )
    assert recording_resolver.get_by_id(session=db_session, recording_id=recording_id) is not None


def test_delete_dataset__with_static_transforms(db_session: Session) -> None:
    # Arrange
    collection = create_collection(session=db_session)
    recording_id = recording_resolver.create(
        session=db_session,
        dataset_id=collection.dataset_id,
        uri="/bags/drive_001.mcap",
        format_=RecordingFormat.MCAP,
    )
    db_session.add(
        StaticTransformTable(
            recording_id=recording_id,
            parent="livox_front_left",
            child="main",
            qx=0.0,
            qy=0.0,
            qz=0.0,
            qw=1.0,
            tx=0.1,
            ty=0.2,
            tz=0.3,
        )
    )
    db_session.commit()
    transform_id = db_session.exec(
        select(StaticTransformTable.static_transform_id).where(
            col(StaticTransformTable.recording_id) == recording_id
        )
    ).one()

    # Act
    dataset_resolver.delete_dataset(
        session=db_session,
        dataset_id=collection.dataset_id,
    )

    # Assert
    assert db_session.get(StaticTransformTable, transform_id) is None


def test_delete_dataset__with_tags(db_session: Session) -> None:
    # Arrange
    dataset = create_collection(session=db_session, collection_name="to_delete")
    collection_id = dataset.collection_id  # Capture before delete
    img = create_image(session=db_session, collection_id=collection_id, file_path_abs="/a.png")
    tag = create_tag(session=db_session, collection_id=collection_id, tag_name="my_tag")
    tag_id = tag.tag_id  # Capture before delete
    tag_resolver.add_tag_to_sample(session=db_session, tag_id=tag_id, sample=img.sample)

    # Act
    dataset_resolver.delete_dataset(
        session=db_session,
        dataset_id=dataset.dataset_id,
    )

    # Assert - collection and tags deleted
    assert collection_resolver.get_by_id(session=db_session, collection_id=collection_id) is None
    assert tag_resolver.get_by_id(session=db_session, tag_id=tag_id) is None


def test_delete_dataset__with_export_job(db_session: Session, tmp_path: Path) -> None:
    # Arrange
    dataset = create_collection(session=db_session, collection_name="to_delete")
    collection_id = dataset.collection_id  # Capture before delete
    export_path = tmp_path / "coco.json"
    export_path.write_text("{}")
    job = export_job_resolver.create(
        session=db_session,
        collection_id=collection_id,
        export_path=str(export_path),
    )
    export_key = job.export_key  # Capture before delete

    # Act
    dataset_resolver.delete_dataset(
        session=db_session,
        dataset_id=dataset.dataset_id,
    )

    # Assert - collection, export job, and its on-disk artifact are all gone
    assert collection_resolver.get_by_id(session=db_session, collection_id=collection_id) is None
    assert export_job_resolver.get(session=db_session, export_key=export_key) is None
    assert not export_path.exists()


def test_delete_dataset__with_export_job__removes_directory_artifact(
    db_session: Session, tmp_path: Path
) -> None:
    # Arrange
    dataset = create_collection(session=db_session, collection_name="to_delete")
    collection_id = dataset.collection_id  # Capture before delete
    export_dir = tmp_path / "yolo"
    export_dir.mkdir()
    (export_dir / "labels.txt").write_text("cat")
    job = export_job_resolver.create(
        session=db_session,
        collection_id=collection_id,
        export_path=str(export_dir),
    )
    export_key = job.export_key  # Capture before delete

    # Act
    dataset_resolver.delete_dataset(
        session=db_session,
        dataset_id=dataset.dataset_id,
    )

    # Assert - export job and its directory artifact are both gone
    assert export_job_resolver.get(session=db_session, export_key=export_key) is None
    assert not export_dir.exists()


def test_delete_dataset__with_export_job__leaves_artifact_outside_temp_dir(
    db_session: Session, tmp_path: Path, mocker: MockerFixture
) -> None:
    # Arrange - the fake temp directory does not contain the export artifact below
    mocker.patch(
        "lightly_studio.export.export_artifact.tempfile.gettempdir",
        return_value=str(tmp_path / "temp"),
    )
    dataset = create_collection(session=db_session, collection_name="to_delete")
    collection_id = dataset.collection_id  # Capture before delete
    export_path = tmp_path / "outside" / "coco.json"
    export_path.parent.mkdir()
    export_path.write_text("{}")
    job = export_job_resolver.create(
        session=db_session,
        collection_id=collection_id,
        export_path=str(export_path),
    )
    export_key = job.export_key  # Capture before delete

    # Act
    dataset_resolver.delete_dataset(
        session=db_session,
        dataset_id=dataset.dataset_id,
    )

    # Assert - the DB row is gone but the untrusted artifact path is left untouched
    assert export_job_resolver.get(session=db_session, export_key=export_key) is None
    assert export_path.exists()


def test_delete_dataset__does_not_affect_other_datasets(db_session: Session) -> None:
    # Arrange - create two datasets
    dataset_to_delete = create_collection(session=db_session, collection_name="to_delete")
    delete_collection_id = dataset_to_delete.collection_id  # Capture before delete
    create_image(session=db_session, collection_id=delete_collection_id, file_path_abs="/a.png")
    tag_to_delete = create_tag(
        session=db_session, collection_id=delete_collection_id, tag_name="tag_delete"
    )
    delete_tag_id = tag_to_delete.tag_id  # Capture before delete

    other_dataset = create_collection(session=db_session, collection_name="other")
    other_collection_id = other_dataset.collection_id  # Capture before delete
    other_image = create_image(
        session=db_session, collection_id=other_collection_id, file_path_abs="/other.png"
    )
    other_sample_id = other_image.sample_id  # Capture before delete
    other_tag = create_tag(
        session=db_session, collection_id=other_collection_id, tag_name="tag_other"
    )
    other_tag_id = other_tag.tag_id  # Capture before delete

    # Act
    dataset_resolver.delete_dataset(
        session=db_session,
        dataset_id=dataset_to_delete.dataset_id,
    )

    # Assert - deleted dataset is gone
    assert (
        collection_resolver.get_by_id(session=db_session, collection_id=delete_collection_id)
        is None
    )
    assert tag_resolver.get_by_id(session=db_session, tag_id=delete_tag_id) is None

    # Assert - other dataset is intact
    assert (
        collection_resolver.get_by_id(session=db_session, collection_id=other_collection_id)
        is not None
    )
    assert tag_resolver.get_by_id(session=db_session, tag_id=other_tag_id) is not None

    other_samples = sample_resolver.get_filtered_samples(
        session=db_session,
        collection_id=other_collection_id,
    )
    assert other_samples.total_count == 1
    assert other_samples.samples[0].sample_id == other_sample_id


def test_delete_dataset__with_evaluation_sample_metrics(db_session: Session) -> None:
    # Arrange
    dataset = create_collection(session=db_session, collection_name="to_delete")
    run = evaluation_sample_metric_helpers.create_run(
        session=db_session, collection_id=dataset.collection_id
    )
    image = create_image(session=db_session, collection_id=dataset.collection_id)
    run_id = run.id  # Capture before delete
    evaluation_sample_metric_resolver.create_many(
        session=db_session,
        records=[
            EvaluationSampleMetricCreate(
                evaluation_run_id=run_id,
                sample_id=image.sample_id,
                metric_name="precision",
                value=0.9,
            )
        ],
    )

    # Act
    dataset_resolver.delete_dataset(
        session=db_session,
        dataset_id=dataset.dataset_id,
    )

    # Assert - evaluation run and its metrics deleted
    assert evaluation_run_resolver.get_by_id(session=db_session, evaluation_id=run_id) is None
    metrics = evaluation_sample_metric_resolver.get_all_by_evaluation_run_id(
        session=db_session,
        evaluation_run_id=run_id,
    )
    assert metrics == []


def test_delete_dataset__with_evaluation_class_metrics(db_session: Session) -> None:
    # Arrange
    dataset = create_collection(session=db_session, collection_name="to_delete")
    run = evaluation_sample_metric_helpers.create_run(
        session=db_session, collection_id=dataset.collection_id
    )
    run_id = run.id  # Capture before delete
    label = create_annotation_label(session=db_session, root_collection_id=dataset.collection_id)
    evaluation_class_metric_resolver.create_many(
        session=db_session,
        records=[
            EvaluationClassMetricCreate(
                evaluation_run_id=run_id,
                annotation_label_id=label.annotation_label_id,
                metric_name="average_precision",
                value=0.6,
            )
        ],
    )

    # Act
    dataset_resolver.delete_dataset(
        session=db_session,
        dataset_id=dataset.dataset_id,
    )

    # Assert - evaluation run and its class metrics deleted
    assert evaluation_run_resolver.get_by_id(session=db_session, evaluation_id=run_id) is None
    metrics = evaluation_class_metric_resolver.get_all_by_evaluation_run_id(
        session=db_session,
        evaluation_run_id=run_id,
    )
    assert metrics == []


def test_delete_dataset__with_evaluation_runs(db_session: Session) -> None:
    # Arrange
    dataset = create_collection(session=db_session, collection_name="to_delete")
    gt_collection = create_collection(
        session=db_session,
        collection_name="to_delete__gt",
        parent_collection_id=dataset.collection_id,
        sample_type=SampleType.ANNOTATION,
    )
    pred_collection = create_collection(
        session=db_session,
        collection_name="to_delete__pred",
        parent_collection_id=dataset.collection_id,
        sample_type=SampleType.ANNOTATION,
    )
    run = evaluation_run_resolver.create(
        session=db_session,
        evaluation_run_input=EvaluationRunCreate(
            name="my_eval",
            gt_annotation_collection_id=gt_collection.collection_id,
            dataset_id=gt_collection.dataset_id,
            pred_annotation_collection_id=pred_collection.collection_id,
            task_type=EvaluationTaskType.OBJECT_DETECTION,
        ),
    )
    run_id = run.id  # Capture before delete
    dataset_collection_id = dataset.collection_id  # Capture before delete

    # Act
    dataset_resolver.delete_dataset(
        session=db_session,
        dataset_id=dataset.dataset_id,
    )

    # Assert - evaluation run and its metrics deleted
    assert evaluation_run_resolver.get_by_id(session=db_session, evaluation_id=run_id) is None
    metrics = evaluation_sample_metric_resolver.get_all_by_evaluation_run_id(
        session=db_session,
        evaluation_run_id=run_id,
    )
    assert metrics == []
    # Assert - dataset and evaluation run deleted
    assert (
        collection_resolver.get_by_id(session=db_session, collection_id=dataset_collection_id)
        is None
    )
    assert evaluation_run_resolver.get_by_id(session=db_session, evaluation_id=run_id) is None


def test_delete_dataset__with_evaluation_annotation_metrics(db_session: Session) -> None:
    # Arrange
    dataset = create_collection(session=db_session, collection_name="to_delete")
    run = evaluation_sample_metric_helpers.create_run(
        session=db_session, collection_id=dataset.collection_id
    )
    image = create_image(session=db_session, collection_id=dataset.collection_id)
    run_id = run.id  # Capture before delete
    label = create_annotation_label(session=db_session, root_collection_id=dataset.collection_id)
    pred_annotation = create_annotation(
        session=db_session,
        collection_id=dataset.collection_id,
        sample_id=image.sample_id,
        annotation_label_id=label.annotation_label_id,
    )
    create_annotation_metrics(
        session=db_session,
        run_id=run_id,
        pair_metric_stubs=[
            TruePositiveMetricStub(
                sample_id=image.sample_id,
                metrics={"iou": 0.8},
                gt_annotation_label_id=label.annotation_label_id,
            )
        ],
    )
    evaluation_annotation_metric_resolver.create_many(
        session=db_session,
        records=[
            EvaluationAnnotationMetricCreate(
                evaluation_run_id=run_id,
                sample_id=image.sample_id,
                pred_annotation_id=pred_annotation.sample_id,
            ),
        ],
    )

    # Act
    dataset_resolver.delete_dataset(
        session=db_session,
        dataset_id=dataset.dataset_id,
    )

    # Assert - evaluation run and its annotation metrics deleted
    assert evaluation_run_resolver.get_by_id(session=db_session, evaluation_id=run_id) is None
    metrics = evaluation_annotation_metric_resolver.get_all_by_evaluation_run_id(
        session=db_session,
        evaluation_run_id=run_id,
    )
    assert metrics == []


def test_delete_dataset__raises_for_nonexistent_dataset(db_session: Session) -> None:
    # Arrange
    nonexistent_id = uuid.uuid4()

    # Act & Assert
    with pytest.raises(ValueError, match="not found"):
        dataset_resolver.delete_dataset(
            session=db_session,
            dataset_id=nonexistent_id,
        )


def test_delete_dataset__with_labeling_model(db_session: Session) -> None:
    dataset = create_collection(session=db_session, collection_name="to_delete")
    dataset_id = dataset.dataset_id  # Capture before delete
    other_dataset_id = create_collection(session=db_session, collection_name="to_keep").dataset_id
    for labeling_dataset_id in (dataset_id, other_dataset_id):
        labeling_model_resolver.set_remote(
            session=db_session,
            labeling_model=LabelingModelCreate(
                dataset_id=labeling_dataset_id, model_id="car-detector", url="http://labeling.test"
            ),
        )

    dataset_resolver.delete_dataset(session=db_session, dataset_id=dataset_id)

    assert (
        labeling_model_resolver.get_all_by_dataset_id(session=db_session, dataset_id=dataset_id)
        == []
    )
    kept = labeling_model_resolver.get_all_by_dataset_id(
        session=db_session, dataset_id=other_dataset_id
    )
    assert [labeling_model.model_id for labeling_model in kept] == ["car-detector"]


def test_delete_dataset__with_attributes(db_session: Session) -> None:
    dataset = create_collection(session=db_session, collection_name="to_delete")
    other = create_collection(session=db_session, collection_name="to_keep")
    image = create_image(session=db_session, collection_id=dataset.collection_id)
    label = create_annotation_label(session=db_session, root_collection_id=dataset.collection_id)
    (annotation,) = create_annotations(
        session=db_session,
        collection_id=dataset.collection_id,
        annotations=[
            AnnotationDetails(
                sample_id=image.sample_id, annotation_label_id=label.annotation_label_id
            )
        ],
    )
    other_image = create_image(session=db_session, collection_id=other.collection_id)
    other_label = create_annotation_label(
        session=db_session, root_collection_id=other.collection_id
    )
    (other_annotation,) = create_annotations(
        session=db_session,
        collection_id=other.collection_id,
        annotations=[
            AnnotationDetails(
                sample_id=other_image.sample_id,
                annotation_label_id=other_label.annotation_label_id,
            )
        ],
    )
    other_annotation_id = other_annotation.sample_id
    parked = AttributeTable(dataset_id=dataset.dataset_id, name="parked")
    other_parked = AttributeTable(dataset_id=other.dataset_id, name="parked")
    db_session.add(parked)
    db_session.add(other_parked)
    db_session.commit()
    other_parked_id = other_parked.attribute_id
    yes = AttributeOptionTable(attribute_id=parked.attribute_id, name="yes", position=0)
    other_yes = AttributeOptionTable(attribute_id=other_parked_id, name="yes", position=0)
    db_session.add(yes)
    db_session.add(other_yes)
    db_session.commit()
    db_session.add(
        AttributeValueTable(
            sample_id=annotation.sample_id,
            attribute_id=parked.attribute_id,
            attribute_option_id=yes.attribute_option_id,
        )
    )
    db_session.add(
        AttributeValueTable(
            sample_id=other_annotation_id,
            attribute_id=other_parked_id,
            attribute_option_id=other_yes.attribute_option_id,
        )
    )
    db_session.commit()

    dataset_resolver.delete_dataset(session=db_session, dataset_id=dataset.dataset_id)

    assert db_session.exec(select(AttributeTable.attribute_id)).all() == [other_parked_id]
    assert db_session.exec(select(AttributeOptionTable.attribute_id)).all() == [other_parked_id]
    assert db_session.exec(select(AttributeValueTable.sample_id)).all() == [other_annotation_id]


def test_delete_dataset__with_attribute_value_in_other_dataset(db_session: Session) -> None:
    dataset = create_collection(session=db_session, collection_name="to_delete")
    other = create_collection(session=db_session, collection_name="to_keep")
    other_image = create_image(session=db_session, collection_id=other.collection_id)
    other_label = create_annotation_label(
        session=db_session, root_collection_id=other.collection_id
    )
    (other_annotation,) = create_annotations(
        session=db_session,
        collection_id=other.collection_id,
        annotations=[
            AnnotationDetails(
                sample_id=other_image.sample_id,
                annotation_label_id=other_label.annotation_label_id,
            )
        ],
    )
    parked = AttributeTable(dataset_id=dataset.dataset_id, name="parked")
    db_session.add(parked)
    db_session.commit()
    yes = AttributeOptionTable(attribute_id=parked.attribute_id, name="yes", position=0)
    db_session.add(yes)
    db_session.commit()
    # The database does not check that the annotation and the attribute have the same dataset.
    db_session.add(
        AttributeValueTable(
            sample_id=other_annotation.sample_id,
            attribute_id=parked.attribute_id,
            attribute_option_id=yes.attribute_option_id,
        )
    )
    db_session.commit()

    dataset_resolver.delete_dataset(session=db_session, dataset_id=dataset.dataset_id)

    assert db_session.exec(select(AttributeValueTable)).all() == []
    assert db_session.exec(select(AttributeTable)).all() == []
