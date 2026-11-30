"""The Python client exports a dataset query with the same output in local and remote mode."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path

import pytest

from lightly_studio import ImageDataset
from lightly_studio.core.dataset_query.image_sample_field import ImageSampleField
from lightly_studio.core.dataset_query.order_by import OrderByField
from lightly_studio.database import db_manager
from tests.helpers_resolvers import create_annotation, create_annotation_label, create_image


@pytest.mark.usefixtures("patch_collection")
@pytest.mark.parametrize("connect_transport", ["local", "remote"], indirect=True)
def test_export(connect_transport: Callable[[], None], tmp_path: Path) -> None:
    session = db_manager.persistent_session()
    collection_id = ImageDataset.create(name="my_dataset").collection_id
    images = [
        create_image(
            session=session,
            collection_id=collection_id,
            file_path_abs=path,
            width=width,
            height=100,
        )
        for path, width in [("/c.png", 300), ("/a.png", 200), ("/b.png", 50), ("/d.png", 400)]
    ]
    cat = create_annotation_label(session=session, root_collection_id=collection_id)
    create_annotation(
        session=session,
        collection_id=collection_id,
        sample_id=images[0].sample_id,
        annotation_label_id=cat.annotation_label_id,
        annotation_data={"x": 10, "y": 20, "width": 30, "height": 40},
    )
    connect_transport()

    dataset = ImageDataset.load(name="my_dataset")
    query = dataset.match(ImageSampleField.width > 100).order_by(
        OrderByField(ImageSampleField.file_name)
    )[1:]
    dataset.export(query).to_coco_object_detections(output_json=tmp_path / "coco.json")
    dataset.export(query).to_yolo_object_detections(output_folder=tmp_path / "yolo")

    coco = json.loads((tmp_path / "coco.json").read_text())
    assert [image["file_name"] for image in coco["images"]] == ["/c.png", "/d.png"]
    assert [annotation["bbox"] for annotation in coco["annotations"]] == [[10.0, 20.0, 30.0, 40.0]]
    yolo_labels = tmp_path / "yolo" / "labels"
    assert (yolo_labels / "c.txt").read_text() == "0 0.08333333333333333 0.4 0.1 0.4\n"
    assert (yolo_labels / "d.txt").read_text() == ""
