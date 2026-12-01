"""Seed a fresh database with a sample dataset and serve the LightlyStudio GUI."""

import argparse
import json
from pathlib import Path

import lightly_studio as ls
from lightly_studio.database import db_manager

DATASETS_ROOT = Path(__file__).resolve().parents[3] / "lightly_studio" / "datasets"
COCO_ROOT = DATASETS_ROOT / "coco_subset_128_images"
VOC_ROOT = DATASETS_ROOT / "voc2012_10_images"


def main() -> None:
    """Parse the arguments, seed the database, and block while the server runs."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", required=True, help="DuckDB file. It is deleted first.")
    parser.add_argument("--dataset", choices=["coco", "voc-masks"], default="coco")
    parser.add_argument("--port", type=int, default=8011)
    args = parser.parse_args()

    if not DATASETS_ROOT.is_dir():
        raise SystemExit(
            f"{DATASETS_ROOT} does not exist. Run `make download-example-dataset` "
            "in the repository root."
        )
    db_manager.connect(db_file=args.db, cleanup_existing=True)
    if args.dataset == "coco":
        _seed_coco_boxes()
    else:
        _seed_voc_masks()
    ls.start_gui(port=args.port, open_browser=False)


def _seed_coco_boxes() -> None:
    """128 COCO images with the same boxes in a ground truth and a prediction source."""
    dataset = ls.ImageDataset.create(name="coco_boxes")
    dataset.add_images_from_path(path=COCO_ROOT / "images")
    for annotation_source in ("ground_truth", "predictions"):
        dataset.add_annotations_from_coco(
            annotations_json=COCO_ROOT / "instances_train2017.json",
            images_root=COCO_ROOT / "images",
            annotation_source=annotation_source,
            embed_annotations=False,
        )


def _seed_voc_masks() -> None:
    """10 VOC images with two segmentation mask sources, one mask for each class."""
    class_id_to_name = {
        int(class_id): name
        for class_id, name in json.loads((VOC_ROOT / "class_id_to_name.json").read_text()).items()
    }
    dataset = ls.ImageDataset.create(name="voc_masks")
    dataset.add_images_from_path(path=VOC_ROOT / "JPEGImages")
    for annotation_source, masks_folder in (
        ("ground_truth_masks", "SegmentationClass"),
        ("predicted_masks", "SegmentationClassPredictions"),
    ):
        dataset.add_annotations_from_pascal_voc_segmentations(
            masks_path=VOC_ROOT / masks_folder,
            images_root=VOC_ROOT / "JPEGImages",
            class_id_to_name=class_id_to_name,
            annotation_source=annotation_source,
        )


if __name__ == "__main__":
    main()
