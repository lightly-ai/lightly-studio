from __future__ import annotations

from collections.abc import Callable, Sequence
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from pytest_mock import MockerFixture
from sqlmodel import Session, col, select

from lightly_studio.analytics import tracking
from lightly_studio.api.app import app
from lightly_studio.api.routes import webapp
from lightly_studio.core.file_outcome_report import MissingInputFileError
from lightly_studio.core.mcap import add_mcaps, annotation_mcap, matching
from lightly_studio.core.mcap.folder_labels import (
    _IndexedSequence,
    annotation_mcap_uris,
    match_sequence,
    recording_index,
)
from lightly_studio.core.mcap.mcap_dataset import McapDataset
from lightly_studio.models.annotation.annotation_base import AnnotationBaseTable, AnnotationType
from lightly_studio.models.attribute import (
    AttributeOptionTable,
    AttributeValueTable,
)
from lightly_studio.models.collection import SampleType
from lightly_studio.models.recording import RecordingFormat
from lightly_studio.resolvers import (
    annotation_resolver,
    mcap_group_sequence_resolver,
    recording_resolver,
    sequence_resolver,
    tag_resolver,
)
from lightly_studio.transport.local.local_tag_transport import LocalTagTransport
from tests.core.mcap import attribute_helpers, helpers
from tests.core.mcap.test_add_mcaps import COMPONENTS, MAX_PAIRING_DIFF_NS, POINT_CLOUD_COMPONENT
from tests.helpers_resolvers import create_collection


def test_annotation_mcap_uris(tmp_path: Path) -> None:
    (tmp_path / "a_labeled.mcap").write_bytes(b"")
    (tmp_path / "b.mcap").write_bytes(b"")

    found = annotation_mcap_uris(path=str(tmp_path), suffix="_labeled")

    assert [Path(uri).name for uri in found] == ["a_labeled.mcap"]


@pytest.mark.usefixtures("both_transports")
def test_recording_index(persistent_session: Session) -> None:
    collection = create_collection(session=persistent_session, sample_type=SampleType.SEQUENCE)
    recording_id = recording_resolver.create(
        session=persistent_session,
        dataset_id=collection.dataset_id,
        uri="C:\\bags\\drive.mcap",
        format_=RecordingFormat.MCAP,
    )
    sample_id = mcap_group_sequence_resolver.create(
        session=persistent_session,
        collection_id=collection.collection_id,
        recording_id=recording_id,
    )

    by_uri, by_file_name = recording_index(dataset_id=collection.dataset_id)

    sequence = _IndexedSequence(sample_id=sample_id, recording_id=recording_id)
    assert by_uri == {"C:/bags/drive.mcap": sequence}
    assert by_file_name == {"drive.mcap": [sequence]}


def test_match_sequence__exact_uri() -> None:
    sequence = _IndexedSequence(sample_id=uuid4(), recording_id=uuid4())

    matched = match_sequence(
        annotation_uri="s3://bucket/runs/foo_labeled.mcap",
        suffix="_labeled",
        by_uri={"s3://bucket/runs/foo.mcap": sequence},
        by_file_name={},
    )

    assert matched is sequence


def test_match_sequence__file_name() -> None:
    sequence = _IndexedSequence(sample_id=uuid4(), recording_id=uuid4())

    matched = match_sequence(
        annotation_uri="s3://labels/foo_labeled.mcap",
        suffix="_labeled",
        by_uri={},
        by_file_name={"foo.mcap": [sequence]},
    )

    assert matched is sequence


def test_match_sequence__ambiguous_file_name() -> None:
    sequences = [
        _IndexedSequence(sample_id=uuid4(), recording_id=uuid4()),
        _IndexedSequence(sample_id=uuid4(), recording_id=uuid4()),
    ]

    with pytest.raises(MissingInputFileError, match="matches 2 recordings"):
        match_sequence(
            annotation_uri="s3://labels/foo_labeled.mcap",
            suffix="_labeled",
            by_uri={},
            by_file_name={"foo.mcap": sequences},
        )


def test_match_sequence__missing() -> None:
    with pytest.raises(MissingInputFileError, match="No indexed recording"):
        match_sequence(
            annotation_uri="s3://labels/foo_labeled.mcap",
            suffix="_labeled",
            by_uri={},
            by_file_name={},
        )


@pytest.mark.usefixtures("both_transports")
def test_add_labels_from_folder__skips_a_second_call(
    persistent_session: Session,
    tmp_path: Path,
) -> None:
    dataset, group_ids = _index(session=persistent_session, tmp_path=tmp_path)
    _write_labels(tmp_path / "recording.mcap")
    dataset.add_labels_from_folder(path=tmp_path, topic="/scene_update")
    dataset.add_labels_from_folder(path=tmp_path, topic="/scene_update")
    assert len(_cuboids(session=persistent_session, parent_sample_ids=group_ids)) == 1


@pytest.mark.usefixtures("both_transports")
def test_add_labels_from_folder__overwrite(
    persistent_session: Session,
    tmp_path: Path,
) -> None:
    dataset, group_ids = _index(session=persistent_session, tmp_path=tmp_path)
    _write_labels(tmp_path / "recording.mcap", px=1.0)
    dataset.add_labels_from_folder(path=tmp_path, topic="/scene_update")
    _write_labels(tmp_path / "recording.mcap", px=5.0)

    dataset.add_labels_from_folder(path=tmp_path, topic="/scene_update", overwrite=True)

    cuboids = _cuboids(session=persistent_session, parent_sample_ids=group_ids)
    assert len(cuboids) == 1
    assert cuboids[0].cuboid_3d_details is not None
    assert cuboids[0].cuboid_3d_details.px == pytest.approx(5.0)


@pytest.mark.usefixtures("both_transports")
def test_add_labels_from_folder__overwrite_keeps_other_annotation_sources(
    persistent_session: Session,
    tmp_path: Path,
) -> None:
    dataset, group_ids = _index(session=persistent_session, tmp_path=tmp_path)
    _write_labels(tmp_path / "recording.mcap", px=1.0)
    dataset.add_labels_from_folder(
        path=tmp_path, topic="/scene_update", annotation_source="predictions"
    )
    _write_labels(tmp_path / "recording.mcap", px=5.0)

    dataset.add_labels_from_folder(path=tmp_path, topic="/scene_update", overwrite=True)

    positions = sorted(
        cuboid.cuboid_3d_details.px
        for cuboid in _cuboids(session=persistent_session, parent_sample_ids=group_ids)
        if cuboid.cuboid_3d_details is not None
    )
    assert positions == [pytest.approx(1.0), pytest.approx(5.0)]


def test_add_labels_from_folder__logs_unknown_topic(
    persistent_session: Session,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    dataset, group_ids = _index(session=persistent_session, tmp_path=tmp_path)
    _write_labels(tmp_path / "recording.mcap")

    dataset.add_labels_from_folder(path=tmp_path, topic="/wrong_topic")

    assert "Topic '/wrong_topic' is not in annotation MCAP" in caplog.text
    assert "SceneUpdate topics in the file: /scene_update" in caplog.text
    assert _cuboids(session=persistent_session, parent_sample_ids=group_ids) == []


@pytest.mark.usefixtures("patch_collection")
def test_add_labels_from_folder__warns_when_dataset_has_no_recordings(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    dataset = McapDataset.create(components=COMPONENTS, name="perception")

    dataset.add_labels_from_folder(path=tmp_path, topic="/scene_update")

    assert "Dataset 'perception' has no indexed recordings to add labels to." in caplog.text


def test_add_labels_from_folder__warns_without_annotation_files(
    persistent_session: Session,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    dataset, _ = _index(session=persistent_session, tmp_path=tmp_path)

    dataset.add_labels_from_folder(path=tmp_path, topic="/scene_update")

    assert "No annotation MCAPs named '<recording>_labeled.mcap'" in caplog.text


def test_add_labels_from_folder__logs_file_that_is_not_an_mcap(
    persistent_session: Session,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    dataset, _ = _index(session=persistent_session, tmp_path=tmp_path)
    (tmp_path / "recording_labeled.mcap").write_text("not an mcap")

    dataset.add_labels_from_folder(path=tmp_path, topic="/scene_update")

    assert "Cannot add annotations from" in caplog.text


def test_add_labels_from_folder__logs_missing_annotation_file(
    persistent_session: Session,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
    mocker: MockerFixture,
) -> None:
    dataset, _ = _index(session=persistent_session, tmp_path=tmp_path)
    missing = annotation_mcap.annotation_mcap_uri(recording_uri=str(tmp_path / "recording.mcap"))
    mocker.patch(
        "lightly_studio.core.mcap.folder_labels.annotation_mcap_uris",
        return_value=[missing],
    )

    dataset.add_labels_from_folder(path=tmp_path, topic="/scene_update")

    assert f"Cannot add annotations from '{missing}': the file does not exist." in caplog.text


@pytest.mark.usefixtures("both_transports")
def test_add_labels_from_folder__attribute_values(
    persistent_session: Session,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    dataset, group_ids = _index(session=persistent_session, tmp_path=tmp_path)
    attribute_helpers.add_attribute(
        session=persistent_session,
        dataset_id=dataset.dataset_id,
        name="visibility",
        option_names=["fair"],
    )
    _write_labels(
        source_path=tmp_path / "recording.mcap",
        metadata=[{"key": "attribute.Visibility", "value": " FAIR "}],
    )

    dataset.add_labels_from_folder(path=tmp_path, topic="/scene_update")

    assert "Cannot add annotations" not in caplog.text
    [cuboid] = _cuboids(session=persistent_session, parent_sample_ids=group_ids)
    assert _option_names(session=persistent_session, annotation_id=cuboid.sample_id) == ["fair"]


@pytest.mark.usefixtures("both_transports")
@pytest.mark.parametrize(
    ("metadata", "reason"),
    [
        (
            [{"key": "attribute.colour", "value": "red"}],
            "The dataset has no attributes named 'colour'.",
        ),
        (
            [{"key": "attribute.visibility", "value": "perfect"}],
            "'perfect' is not an option of the attribute 'visibility'. Options: fair.",
        ),
        ([{"key": "attribute.", "value": "fair"}], "'attribute.' has no attribute name."),
        (
            [
                {"key": "attribute.visibility", "value": "fair"},
                {"key": "attribute.Visibility", "value": "fair"},
            ],
            "has the attribute 'Visibility' twice.",
        ),
        (
            [
                {"key": "attribute.visibility"},
                {"key": "attribute.Visibility", "value": "fair"},
            ],
            "the attribute 'visibility' has no value.",
        ),
    ],
)
def test_add_labels_from_folder__skips_file_with_wrong_attributes(
    persistent_session: Session,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
    metadata: list[dict[str, str]],
    reason: str,
) -> None:
    dataset, group_ids = _index(session=persistent_session, tmp_path=tmp_path)
    attribute_helpers.add_attribute(
        session=persistent_session,
        dataset_id=dataset.dataset_id,
        name="visibility",
        option_names=["fair"],
    )
    _write_labels(source_path=tmp_path / "recording.mcap", px=1.0)
    dataset.add_labels_from_folder(path=tmp_path, topic="/scene_update")
    _write_labels(source_path=tmp_path / "recording.mcap", px=5.0, metadata=metadata)

    dataset.add_labels_from_folder(path=tmp_path, topic="/scene_update", overwrite=True)

    labels_uri = tmp_path / "recording_labeled.mcap"
    assert f"Cannot add annotations from '{labels_uri}': " in caplog.text
    assert reason in caplog.text
    cuboids = _cuboids(session=persistent_session, parent_sample_ids=group_ids)
    assert len(cuboids) == 1
    assert cuboids[0].cuboid_3d_details is not None
    assert cuboids[0].cuboid_3d_details.px == pytest.approx(1.0)


@pytest.mark.usefixtures("both_transports")
def test_add_labels_from_folder__adds_next_file_after_skipped_file(
    persistent_session: Session,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    dataset, first_group_ids = _index(session=persistent_session, tmp_path=tmp_path)
    second_path = helpers.write_mcap(path=tmp_path / "second.mcap")
    second_sequence_id = add_mcaps.index_recording(
        session=persistent_session,
        collection_id=dataset.collection_id,
        mcap_path=str(second_path),
        sync_component=POINT_CLOUD_COMPONENT,
        components=COMPONENTS,
        sync_rule=matching.latest_at_or_before(max_diff_ns=MAX_PAIRING_DIFF_NS),
    )
    second_links = sequence_resolver.get_sample_links(
        session=persistent_session, sequence_sample_id=second_sequence_id
    )
    _write_labels(
        source_path=tmp_path / "recording.mcap",
        metadata=[{"key": "attribute.colour", "value": "red"}],
    )
    _write_labels(source_path=tmp_path / "second.mcap")

    dataset.add_labels_from_folder(path=tmp_path, topic="/scene_update")

    skipped_uri = tmp_path / "recording_labeled.mcap"
    assert (
        f"Cannot add annotations from '{skipped_uri}': "
        "The dataset has no attributes named 'colour'. "
        "Create them with `add_attributes` before you add the annotations."
    ) in caplog.text
    assert _cuboids(session=persistent_session, parent_sample_ids=first_group_ids) == []
    second_group_ids = [link.sample_id for link in second_links]
    assert len(_cuboids(session=persistent_session, parent_sample_ids=second_group_ids)) == 1


@pytest.mark.parametrize("connect_transport", ["remote"], indirect=True)
def test_add_labels_from_folder__server_without_attributes(
    connect_transport: Callable[[], None],
    persistent_session: Session,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
    mocker: MockerFixture,
) -> None:
    dataset, first_group_ids = _index(session=persistent_session, tmp_path=tmp_path)
    second_path = helpers.write_mcap(path=tmp_path / "second.mcap")
    second_sequence_id = add_mcaps.index_recording(
        session=persistent_session,
        collection_id=dataset.collection_id,
        mcap_path=str(second_path),
        sync_component=POINT_CLOUD_COMPONENT,
        components=COMPONENTS,
        sync_rule=matching.latest_at_or_before(max_diff_ns=MAX_PAIRING_DIFF_NS),
    )
    second_links = sequence_resolver.get_sample_links(
        session=persistent_session, sequence_sample_id=second_sequence_id
    )
    _write_labels(
        source_path=tmp_path / "recording.mcap",
        metadata=[{"key": "attribute.visibility", "value": "fair"}],
    )
    _write_labels(source_path=tmp_path / "second.mcap")
    # An old server does not have the route, so its webapp answers with the index page.
    index_file = tmp_path / "index.html"
    index_file.write_text("<!doctype html><html></html>")
    mocker.patch.object(webapp, "index_file", index_file)
    attributes_path = "/api/v1/datasets/{dataset_id}/attributes"
    old_routes = [r for r in app.router.routes if getattr(r, "path", None) != attributes_path]
    mocker.patch.object(app.router, "routes", old_routes)
    connect_transport()

    dataset.add_labels_from_folder(path=tmp_path, topic="/scene_update")

    skipped_uri = tmp_path / "recording_labeled.mcap"
    assert (
        f"Cannot add annotations from '{skipped_uri}': The LightlyStudio server does not support "
        f"GET /api/v1/datasets/{dataset.dataset_id}/attributes. Upgrade the server."
    ) in caplog.text
    assert _cuboids(session=persistent_session, parent_sample_ids=first_group_ids) == []
    second_group_ids = [link.sample_id for link in second_links]
    assert len(_cuboids(session=persistent_session, parent_sample_ids=second_group_ids)) == 1


@pytest.mark.usefixtures("both_transports")
def test_add_labels_from_folder__second_call_keeps_attribute_values(
    persistent_session: Session, tmp_path: Path
) -> None:
    dataset, group_ids = _index(session=persistent_session, tmp_path=tmp_path)
    attribute_helpers.add_attribute(
        session=persistent_session,
        dataset_id=dataset.dataset_id,
        name="visibility",
        option_names=["fair", "good"],
    )
    _write_labels(
        source_path=tmp_path / "recording.mcap",
        metadata=[{"key": "attribute.visibility", "value": "fair"}],
    )
    dataset.add_labels_from_folder(path=tmp_path, topic="/scene_update")
    _write_labels(
        source_path=tmp_path / "recording.mcap",
        metadata=[{"key": "attribute.visibility", "value": "good"}],
    )

    dataset.add_labels_from_folder(path=tmp_path, topic="/scene_update")

    [cuboid] = _cuboids(session=persistent_session, parent_sample_ids=group_ids)
    assert _option_names(session=persistent_session, annotation_id=cuboid.sample_id) == ["fair"]


@pytest.mark.usefixtures("both_transports")
def test_add_labels_from_folder__overwrite_replaces_attribute_values(
    persistent_session: Session, tmp_path: Path
) -> None:
    dataset, group_ids = _index(session=persistent_session, tmp_path=tmp_path)
    attribute_helpers.add_attribute(
        session=persistent_session,
        dataset_id=dataset.dataset_id,
        name="visibility",
        option_names=["fair", "good"],
    )
    _write_labels(
        source_path=tmp_path / "recording.mcap",
        metadata=[{"key": "attribute.visibility", "value": "fair"}],
    )
    dataset.add_labels_from_folder(path=tmp_path, topic="/scene_update")
    _write_labels(
        source_path=tmp_path / "recording.mcap",
        metadata=[{"key": "attribute.visibility", "value": "good"}],
    )

    dataset.add_labels_from_folder(path=tmp_path, topic="/scene_update", overwrite=True)

    [cuboid] = _cuboids(session=persistent_session, parent_sample_ids=group_ids)
    assert _option_names(session=persistent_session, annotation_id=cuboid.sample_id) == ["good"]
    # The value of the deleted annotation is deleted too.
    assert len(persistent_session.exec(select(AttributeValueTable)).all()) == 1


@pytest.mark.usefixtures("both_transports")
def test_add_labels_from_folder__tracks_attribute_values_of_all_files(
    persistent_session: Session, tmp_path: Path, mocker: MockerFixture
) -> None:
    dataset, _ = _index(session=persistent_session, tmp_path=tmp_path)
    second_path = helpers.write_mcap(path=tmp_path / "second.mcap")
    third_path = helpers.write_mcap(path=tmp_path / "third.mcap")
    add_mcaps.index_recording(
        session=persistent_session,
        collection_id=dataset.collection_id,
        mcap_path=str(second_path),
        sync_component=POINT_CLOUD_COMPONENT,
        components=COMPONENTS,
        sync_rule=matching.latest_at_or_before(max_diff_ns=MAX_PAIRING_DIFF_NS),
    )
    add_mcaps.index_recording(
        session=persistent_session,
        collection_id=dataset.collection_id,
        mcap_path=str(third_path),
        sync_component=POINT_CLOUD_COMPONENT,
        components=COMPONENTS,
        sync_rule=matching.latest_at_or_before(max_diff_ns=MAX_PAIRING_DIFF_NS),
    )
    attribute_helpers.add_attribute(
        session=persistent_session,
        dataset_id=dataset.dataset_id,
        name="visibility",
        option_names=["fair"],
    )
    _write_labels(
        source_path=tmp_path / "recording.mcap",
        metadata=[{"key": "attribute.visibility", "value": "fair"}],
    )
    _write_labels(
        source_path=tmp_path / "second.mcap",
        metadata=[{"key": "attribute.visibility", "value": "perfect"}],
    )
    _write_labels(
        source_path=tmp_path / "third.mcap",
        metadata=[{"key": "attribute.visibility", "value": "fair"}],
    )
    mock_track = mocker.patch.object(tracking, "track")

    dataset.add_labels_from_folder(path=tmp_path, topic="/scene_update")

    # The second file is skipped, because the attribute has no option `perfect`.
    mock_track.assert_called_once_with(
        event="samples_ingested",
        properties={
            "source": "local",
            "sample_type": "mcap",
            "format": "mcap_labels",
            "attribute_value_count": 2,
        },
    )


def test_add_labels_from_folder__failed_frame_tags_store_no_attribute_values(
    persistent_session: Session, tmp_path: Path, mocker: MockerFixture
) -> None:
    dataset, group_ids = _index(session=persistent_session, tmp_path=tmp_path)
    attribute_helpers.add_attribute(
        session=persistent_session,
        dataset_id=dataset.dataset_id,
        name="visibility",
        option_names=["fair"],
    )
    _write_labels(
        source_path=tmp_path / "recording.mcap",
        metadata=[{"key": "attribute.visibility", "value": "fair"}],
        frame_tags=["night"],
    )
    mock_track = mocker.patch.object(tracking, "track")
    mock_add_to_samples = mocker.patch.object(
        LocalTagTransport, "add_to_samples", side_effect=ValueError("The tag is not valid.")
    )

    dataset.add_labels_from_folder(path=tmp_path, topic="/scene_update")

    assert _cuboids(session=persistent_session, parent_sample_ids=group_ids) == []
    assert mock_track.call_args.kwargs["properties"]["attribute_value_count"] == 0

    # The next call does not skip the sequence, so it stores the labels and the frame tags.
    mocker.stop(mock_add_to_samples)
    dataset.add_labels_from_folder(path=tmp_path, topic="/scene_update")

    assert len(_cuboids(session=persistent_session, parent_sample_ids=group_ids)) == 1
    assert mock_track.call_args.kwargs["properties"]["attribute_value_count"] == 1
    assert tag_resolver.get_names_by_sample_ids(
        session=persistent_session, sample_ids=group_ids
    ) == {group_ids[0]: ["night"]}


def test_add_labels_from_folder__failed_frame_tags_keep_overwritten_annotations(
    persistent_session: Session, tmp_path: Path, mocker: MockerFixture
) -> None:
    dataset, group_ids = _index(session=persistent_session, tmp_path=tmp_path)
    _write_labels(source_path=tmp_path / "recording.mcap", px=1.0)
    dataset.add_labels_from_folder(path=tmp_path, topic="/scene_update")
    _write_labels(source_path=tmp_path / "recording.mcap", px=5.0, frame_tags=["night"])
    mocker.patch.object(
        LocalTagTransport, "add_to_samples", side_effect=ValueError("The tag is not valid.")
    )

    dataset.add_labels_from_folder(path=tmp_path, topic="/scene_update", overwrite=True)

    [cuboid] = _cuboids(session=persistent_session, parent_sample_ids=group_ids)
    assert cuboid.cuboid_3d_details is not None
    assert cuboid.cuboid_3d_details.px == pytest.approx(1.0)


def _index(session: Session, tmp_path: Path) -> tuple[McapDataset, list[UUID]]:
    path = helpers.write_mcap(tmp_path / "recording.mcap")
    dataset = McapDataset.create(components=COMPONENTS, name="perception")
    sequence_sample_id = add_mcaps.index_recording(
        session=session,
        collection_id=dataset.collection_id,
        mcap_path=str(path),
        sync_component=POINT_CLOUD_COMPONENT,
        components=COMPONENTS,
        sync_rule=matching.latest_at_or_before(max_diff_ns=MAX_PAIRING_DIFF_NS),
    )
    links = sequence_resolver.get_sample_links(
        session=session, sequence_sample_id=sequence_sample_id
    )
    return dataset, [link.sample_id for link in links]


def _cuboids(session: Session, parent_sample_ids: list[UUID]) -> list[AnnotationBaseTable]:
    return list(
        annotation_resolver.get_all_by_parent_sample_ids(
            session=session,
            parent_sample_ids=parent_sample_ids,
            annotation_types=[AnnotationType.CUBOID_3D],
        )
    )


def _option_names(session: Session, annotation_id: UUID) -> list[str]:
    """Return the options that are stored on an annotation."""
    return list(
        session.exec(
            select(AttributeOptionTable.name)
            .join(
                AttributeValueTable,
                col(AttributeValueTable.attribute_option_id)
                == col(AttributeOptionTable.attribute_option_id),
            )
            .where(col(AttributeValueTable.sample_id) == annotation_id)
        ).all()
    )


def _write_labels(
    source_path: Path,
    px: float = 1.0,
    metadata: Sequence[dict[str, str]] = (),
    frame_tags: Sequence[str] = (),
) -> None:
    timestamp_ns = helpers.LIDAR_LOG_TIMES_NS[0]
    sec, nsec = divmod(timestamp_ns, 1_000_000_000)
    entities = [_entity(sec=sec, nsec=nsec, px=px, metadata=metadata)]
    if frame_tags:
        entities.append(_frame_tags_entity(sec=sec, nsec=nsec, frame_tags=frame_tags))
    helpers.write_json_mcap(
        path=Path(annotation_mcap.annotation_mcap_uri(recording_uri=str(source_path))),
        topic="/scene_update",
        schema_name="foxglove_msgs/msg/SceneUpdate",
        messages=[(timestamp_ns, {"entities": entities})],
    )


def _entity(
    sec: int, nsec: int, px: float, metadata: Sequence[dict[str, str]]
) -> dict[str, object]:
    return {
        "id": "truck_1",
        "timestamp": {"sec": sec, "nsec": nsec},
        "frame_id": "odom",
        "metadata": [
            {"key": "class", "value": "truck"},
            {"key": "track_id", "value": "1"},
            *metadata,
        ],
        "cubes": [
            {
                "pose": {
                    "position": {"x": px, "y": 0.0, "z": 0.0},
                    "orientation": {"x": 0.0, "y": 0.0, "z": 0.0, "w": 1.0},
                },
                "size": {"x": 1.0, "y": 1.0, "z": 1.0},
            }
        ],
    }


def _frame_tags_entity(sec: int, nsec: int, frame_tags: Sequence[str]) -> dict[str, object]:
    return {
        "id": "frame",
        "timestamp": {"sec": sec, "nsec": nsec},
        "frame_id": "odom",
        "metadata": [{"key": tag, "value": "true"} for tag in frame_tags],
        "cubes": [],
    }
