"""Tests that attribute values survive an MCAP export, an import and a second export."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from lightly_studio.core.mcap import add_labels
from lightly_studio.core.mcap.annotation_mcap import DEFAULT_SCENE_UPDATE_TOPIC
from lightly_studio.core.mcap.type_definitions import SceneUpdateLabels
from lightly_studio.database import db_manager
from tests.core.mcap import attribute_helpers, helpers
from tests.export import mcap_helpers


@pytest.mark.usefixtures("patch_collection")
def test_attribute_values_round_trip(tmp_path: Path) -> None:
    dataset, sequence, _ = mcap_helpers.index_recording(tmp_path=tmp_path)
    session = db_manager.persistent_session()
    attribute_helpers.add_attribute(
        session=session, dataset_id=dataset.dataset_id, name="parked", option_names=["yes", "no"]
    )
    attribute_helpers.add_attribute(
        session=session,
        dataset_id=dataset.dataset_id,
        name="visibility",
        option_names=["fair", "good"],
    )
    first_ns, second_ns = helpers.LIDAR_LOG_TIMES_NS
    first_frame = SceneUpdateLabels(
        cuboids=(
            replace(
                mcap_helpers.cuboid(timestamp_ns=first_ns, track_id=1),
                attributes=(("parked", "yes"), ("visibility", "fair")),
            ),
            replace(
                mcap_helpers.cuboid(timestamp_ns=first_ns, track_id=2),
                attributes=(("visibility", "good"),),
            ),
            mcap_helpers.cuboid(timestamp_ns=first_ns, track_id=3),
        )
    )
    # Track 1 inherits `parked` and changes `visibility`. Track 2 inherits `visibility`.
    second_frame = SceneUpdateLabels(
        cuboids=(
            replace(
                mcap_helpers.cuboid(timestamp_ns=second_ns, track_id=1),
                attributes=(("visibility", "good"),),
            ),
            mcap_helpers.cuboid(timestamp_ns=second_ns, track_id=2, interpolated=True),
            replace(
                mcap_helpers.cuboid(timestamp_ns=second_ns, track_id=3),
                attributes=(("parked", "no"),),
            ),
        )
    )
    add_labels.write_sequence_labels(
        dataset=dataset,
        sequence=sequence,
        annotation_mcap_uri="memory://recording_labeled.mcap",
        messages=[(first_ns, first_frame), (second_ns, second_frame)],
        annotation_source="original",
    )

    first_uris = dataset.export_annotations_to_folder(
        output_dir=str(tmp_path / "first_export"), annotation_source="original"
    )
    dataset.add_labels_from_folder(
        path=tmp_path / "first_export",
        topic=DEFAULT_SCENE_UPDATE_TOPIC,
        annotation_source="imported",
    )
    second_uris = dataset.export_annotations_to_folder(
        output_dir=str(tmp_path / "second_export"), annotation_source="imported"
    )

    assert [
        (cuboid.timestamp_ns, cuboid.track_id, cuboid.interpolated, cuboid.attributes)
        for _, labels in add_labels.read_scene_updates(
            annotation_mcap_uri=first_uris[0], topic=DEFAULT_SCENE_UPDATE_TOPIC
        )
        for cuboid in labels.cuboids
    ] == [
        (first_ns, 1, False, (("parked", "yes"), ("visibility", "fair"))),
        (first_ns, 2, False, (("visibility", "good"),)),
        (first_ns, 3, False, ()),
        (second_ns, 1, False, (("parked", "yes"), ("visibility", "good"))),
        (second_ns, 2, True, (("visibility", "good"),)),
        (second_ns, 3, False, (("parked", "no"),)),
    ]
    # The import gives new numbers to the tracks 1, 2 and 3.
    assert [
        (cuboid.timestamp_ns, cuboid.track_id, cuboid.interpolated, cuboid.attributes)
        for _, labels in add_labels.read_scene_updates(
            annotation_mcap_uri=second_uris[0], topic=DEFAULT_SCENE_UPDATE_TOPIC
        )
        for cuboid in labels.cuboids
    ] == [
        (first_ns, 4, False, (("parked", "yes"), ("visibility", "fair"))),
        (first_ns, 5, False, (("visibility", "good"),)),
        (first_ns, 6, False, ()),
        (second_ns, 4, False, (("parked", "yes"), ("visibility", "good"))),
        (second_ns, 5, True, (("visibility", "good"),)),
        (second_ns, 6, False, (("parked", "no"),)),
    ]
