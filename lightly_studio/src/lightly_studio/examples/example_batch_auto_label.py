"""Example of auto-labeling a full dataset with your own model and with SAM3.

The script labels all images with a LightlyTrain model, labels the first images again with
SAM3 text prompts, and starts the GUI. Each run saves its annotations in its own annotation
source. Run the script again on the same database and the covered images are skipped.

You can also start auto-labeling in the GUI: open the menu and select "Auto-label".

SAM3 needs the same setup as SAM3 assisted labeling in the GUI. Install LightlyTrain to
run the example:

    pip install lightly-train lightly-studio
"""

from __future__ import annotations

from environs import Env

import lightly_studio as ls
from lightly_studio.database import db_manager
from lightly_studio.examples.example_labeling_model import LightlyTrainLabelingModel

MODEL = "ltdetrv2-s-coco"
SAM3_PROMPTS = ["person", "car"]
SAM3_SAMPLE_COUNT = 20


def main() -> None:
    """Create the dataset, auto-label it twice and start the GUI."""
    env = Env()
    env.read_env()

    db_manager.connect(cleanup_existing=True)
    ls.register_labeling_model(model=LightlyTrainLabelingModel(model=MODEL))
    dataset = ls.ImageDataset.create()
    dataset.add_images_from_path(path=env.path("EXAMPLES_DATASET_PATH"))

    model_result = dataset.auto_label(model_id=MODEL, threshold=0.5)
    print(f"{MODEL}: {model_result}")

    first_sample_ids = [sample.sample_id for sample in dataset.slice(limit=SAM3_SAMPLE_COUNT)]
    sam3_result = dataset.auto_label_with_sam3(
        prompts=SAM3_PROMPTS, sample_ids=first_sample_ids, threshold=0.5
    )
    print(f"SAM3: {sam3_result}")

    ls.start_gui()


if __name__ == "__main__":
    main()
