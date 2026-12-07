"""Example of auto-labeling a full dataset with your own model.

The script labels all images with a LightlyTrain model and starts the GUI. The annotations
are in the annotation source with the name of the model. Run the script again on the same
database and the covered images are skipped. Use `relabel=True` to label them again.

To label with SAM3, start auto-labeling in the GUI (menu > "Auto-label"), or remove the
comment marks from the SAM3 call below. Each SAM3 call is one paid request for each image
and prompt.

Install LightlyTrain to run the example:

    pip install lightly-train lightly-studio
"""

from __future__ import annotations

from environs import Env

import lightly_studio as ls
from lightly_studio.database import db_manager
from lightly_studio.examples.example_labeling_model import LightlyTrainLabelingModel

MODEL = "ltdetrv2-s-coco"


def main() -> None:
    """Create the dataset, auto-label it with the model and start the GUI."""
    env = Env()
    env.read_env()

    db_manager.connect(cleanup_existing=True)
    ls.register_labeling_model(model=LightlyTrainLabelingModel(model=MODEL))
    dataset = ls.ImageDataset.create()
    dataset.add_images_from_path(path=env.path("EXAMPLES_DATASET_PATH"))

    model_result = dataset.auto_label(model_id=MODEL, threshold=0.5)
    print(f"{MODEL}: {model_result}")

    # SAM3 costs one request for each image and prompt, so the call is off by default.
    # first_sample_ids = [sample.sample_id for sample in dataset.slice(limit=20)]
    # sam3_result = dataset.auto_label_with_sam3(
    #     prompts=["person", "car"], sample_ids=first_sample_ids, relabel=True
    # )
    # print(f"SAM3: {sam3_result}")

    ls.start_gui()


if __name__ == "__main__":
    main()
