# Auto-label images with any model, locally or on a remote server

!!! example "Beta"
    Labeling models are in beta. The interface may change in future releases without a
    deprecation period.

In this tutorial, you connect your own model to LightlyStudio and use it to label images in the
GUI. The model suggests annotations. You delete the wrong ones and save the rest.

Any object detection or instance segmentation model works. You wrap it in a `LabelingModel`
class, and run it in one of two places:

- **Locally**, in the LightlyStudio process. This is the simplest setup.
- **On a remote server**. Use this when the model needs its own GPU or its own dependency
  versions. The model weights stay on the server.

This tutorial uses a pretrained [LightlyTrain](https://docs.lightly.ai/train) detector on a
remote server. To keep the setup simple, the server runs on your own machine. At the end, you
move the server to a GPU machine, and you run the same model locally.

You will:

- Serve a LightlyTrain detector with `lightly_studio_serve`.
- Connect a dataset to the server.
- Label images in the GUI with the `Auto-label` tool.

## Installation

You need Python 3.11–3.13. LightlyTrain does not support Python 3.14 or later yet.

```bash
pip install lightly-studio lightly-train
```

`lightly-studio` includes `lightly-studio-serve`, the package that serves the model. On a
separate server, install only the server packages: `pip install lightly-studio-serve lightly-train`.
Use a `lightly-studio-serve` release after 0.2.0. Version 0.2.0 cannot serve labeling models.

Both scripts in this tutorial read the API key of the server from an environment variable. Set
it in each terminal that you use:

```bash
export LABELING_API_KEY="your-secret-key"
```

## Step 1: Serve the model

Create `server.py`:

```python title="server.py"
import os
import threading

import lightly_train
from lightly_studio_serve import LabelingModel, ModelTask, PredictedAnnotation, serve
from PIL.Image import Image

# A LightlyTrain model name, or the path of a model that you trained
MODEL = "ltdetrv2-s-coco"


class LightlyTrainModel(LabelingModel):
    model_id = MODEL
    task = ModelTask.OBJECT_DETECTION

    def __init__(self) -> None:
        self._model = lightly_train.load_model(MODEL)
        # Maps each class ID to its annotation class
        self._classes: dict[int, str] = dict(self._model.classes)
        # The server calls predict from several threads
        self._lock = threading.Lock()

    @property
    def class_names(self) -> list[str]:
        return list(self._classes.values())

    def predict(self, image: Image, threshold: float) -> list[PredictedAnnotation]:
        with self._lock:
            output = self._model.predict(image=image, threshold=threshold)
        labels = output["labels"].tolist()
        boxes = output["bboxes"].tolist()
        scores = output["scores"].tolist()
        return [
            PredictedAnnotation(class_name=self._classes[label], box=tuple(box), score=score)
            for label, box, score in zip(labels, boxes, scores)
        ]


if __name__ == "__main__":
    serve(labeling_model=LightlyTrainModel(), api_key=os.environ["LABELING_API_KEY"])
```

Only `__init__` and `predict` are specific to LightlyTrain. To serve a different model, load it
in `__init__` and return one `PredictedAnnotation` for each object from `predict`. A
`PredictedAnnotation` has an annotation class, a box `(x_min, y_min, x_max, y_max)` in pixels,
and a score from 0 to 1.

Start the server, and keep it running:

```bash
python server.py
```

When the model is loaded, the server prints:

```text
INFO:     Uvicorn running on http://127.0.0.1:8080 (Press CTRL+C to quit)
```

!!! tip "Use a model that you trained with LightlyTrain"
    `ltdetrv2-s-coco` predicts the 80 COCO classes. To label your own classes,
    [train an object detection model](https://docs.lightly.ai/train/stable/object_detection.html)
    with LightlyTrain, then set `MODEL` to the exported model, for example
    `"out/my_experiment/exported_models/exported_best.pt"`.

## Step 2: Connect a dataset to the server

In a second terminal, create `label.py`. It ingests the example dataset, connects the dataset to
the server, and starts the GUI:

```python title="label.py"
import os

import lightly_studio as ls

dataset_path = ls.utils.download_example_dataset(download_dir="dataset_examples")

# Deletes lightly_studio.db in this folder, so that each run starts clean
ls.db_manager.connect(cleanup_existing=True)
dataset = ls.ImageDataset.create()
dataset.add_images_from_path(path=f"{dataset_path}/coco_subset_128_images/images")

ls.register_remote_labeling_model(
    dataset=dataset, url="http://127.0.0.1:8080", api_key=os.environ["LABELING_API_KEY"]
)
ls.start_gui()
```

```bash
python label.py
```

Start the server before you run `label.py`. `register_remote_labeling_model` connects to the
server, and gives an error if the server does not answer.

The dataset saves the URL and the API key. A later `lightly-studio gui` shows the model with no
new registration.

!!! warning "The API key is saved in plain text"
    Each person who can read the database can read the key.

## Step 3: Label images in the GUI

1. Open an image and click `Edit annotations`.
2. In the toolbar, select the `Auto-label` tool.
3. Select `ltdetrv2-s-coco` and a confidence threshold, then click `Run model`.
4. To delete a wrong suggestion, click the delete button at the corner of its box. To delete all
   of them, click `Reset` or press `Escape`.
5. Click `Save`. The button shows the number of suggestions, for example `Save 4`.
   LightlyStudio adds the annotations, and creates each annotation class that does not exist
   yet.

<video loop muted playsinline controls style="width: 100%;">
  <source src="https://storage.googleapis.com/lightly-public/studio/tutorials/labeling-with-your-own-model/auto-label-image.mp4" type="video/mp4">
</video>

The `Auto-label` tool also works on video frames. Open a video frame and follow the same steps.

<video loop muted playsinline controls style="width: 100%;">
  <source src="https://storage.googleapis.com/lightly-public/studio/tutorials/labeling-with-your-own-model/auto-label-video-frame.mp4" type="video/mp4">
</video>

## Move the server to a GPU machine

On the GPU machine, listen on all network interfaces, and give a TLS certificate. Each request
sends the API key, so TLS (HTTPS) must encrypt it on the network:

```python
serve(
    labeling_model=LightlyTrainModel(),
    host="0.0.0.0",
    api_key=os.environ["LABELING_API_KEY"],
    ssl_certfile="cert.pem",
    ssl_keyfile="key.pem",
)
```

Then connect the dataset to the new URL. Call `register_remote_labeling_model` again to replace
the old URL:

```python
ls.register_remote_labeling_model(
    dataset=dataset, url="https://gpu-machine:8080", api_key=os.environ["LABELING_API_KEY"]
)
```

To end TLS at a proxy instead, see the
[`lightly_studio_serve` README](https://github.com/lightly-ai/lightly-studio/blob/main/lightly_studio_serve/README.md).

## Run the model locally instead

You do not need a server if the model runs on your machine. Register the same class in the
LightlyStudio process, before you start the GUI:

```python
import lightly_studio as ls
from server import LightlyTrainModel

ls.register_labeling_model(model=LightlyTrainModel())

dataset = ls.ImageDataset.load_or_create()
ls.start_gui()
```

The registration is not saved. Register the model each time that you start the GUI.

## Troubleshooting

- **The `Auto-label` tool does not show the model.** LightlyStudio cannot connect to the
  server. Make sure that the server runs. LightlyStudio tries again after 30 seconds.
- **`Run model` gives an error.** The server stopped, or the model is not ready yet.
- **The GUI uses a different model than you expect.** A model from `register_labeling_model`
  with the same `model_id` replaces the remote model.

## Next steps

- Train a LightlyTrain model on the annotations that you saved, then serve the new model. Each
  round of training makes the suggestions better. See [Export](../workflows/export.md) to
  export the annotations.
- Compare the predictions with ground truth in
  [Evaluate YOLO26 on Your Dataset](yolo26-model-evaluation.md).
- For instance segmentation models and all options, see
  [Label with Your Own Model](../workflows/labeling_models.md) and the
  [Python API reference](../api/labeling_models.md).
