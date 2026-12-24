# Label with Your Own Model

!!! example "Beta"
    Labeling models are in beta. The interface may change in future releases without a
    deprecation period.

Label images and video frames in the GUI with your own object detection or instance
segmentation model, for example a model that you trained with
[LightlyTrain](https://docs.lightly.ai/train). The model suggests annotations. You delete the
wrong ones and save the rest.

The model runs in the LightlyStudio process, or on a remote server.

## Write a model

Subclass `ls.LabelingModel`:

```python
import lightly_studio as ls
from PIL.Image import Image


class MyModel(ls.LabelingModel):
    model_id = "my-detector"
    task = ls.ModelTask.OBJECT_DETECTION
    class_names = ["car", "person"]

    def predict(self, image: Image, threshold: float) -> list[ls.PredictedAnnotation]:
        # Run your model here.
        return [ls.PredictedAnnotation(class_name="car", box=(10, 20, 110, 80), score=0.9)]
```

| Member | Description |
|---|---|
| `model_id` | The name that the GUI shows. |
| `task` | `ls.ModelTask.OBJECT_DETECTION` or `ls.ModelTask.INSTANCE_SEGMENTATION`. |
| `class_names` | The annotation classes that the model can predict. |
| `predict` | Gets the image as an RGB PIL image and the confidence threshold. Returns one `ls.PredictedAnnotation` for each object. |
| `ready` | Optional. Return `False` while the model loads its weights. A model in the process shows in the GUI when `ready` is `True`. A model on a remote server shows at once, but `Run model` gives an error until `ready` is `True`. |

A `PredictedAnnotation` has an annotation class, a box `(x_min, y_min, x_max, y_max)` in pixels,
and a score from 0 to 1. For instance segmentation, also set `mask`: a boolean array with the
height and the width of the image. LightlyStudio drops the annotations with a score below the
threshold, so `predict` can ignore the threshold.

The GUI calls `predict` from several threads. If your model is not thread-safe, hold a lock in
`predict`.

## Run the model in the process

Register the model before you start the GUI:

```python
ls.register_labeling_model(model=MyModel())

dataset = ls.ImageDataset.create()
dataset.add_images_from_path(path="path/to/images")
ls.start_gui()
```

The registration is not saved. Register the model each time that you start the GUI.

After `ls.connect()`, `register_labeling_model` raises an error. Run the model on a remote server
instead.

For a runnable example with a LightlyTrain model, see `examples/example_labeling_model.py`.

## Run the model on a remote server

Use a remote server if the model needs its own GPU or its own dependency versions.

1. On the server, install a `lightly-studio-serve` release after 0.2.0, and serve the model.
   Version 0.2.0 does not accept `labeling_model`. Import `LabelingModel`, `ModelTask` and
   `PredictedAnnotation` from `lightly_studio_serve`. They are the same classes.

    ```python
    from lightly_studio_serve import serve

    serve(labeling_model=MyModel(), api_key="your-secret-key")
    ```

    `serve` listens on `127.0.0.1:8080` by default. For any other address, use TLS, because
    each request sends the API key. See the
    [`lightly_studio_serve` README](https://github.com/lightly-ai/lightly-studio/blob/main/lightly_studio_serve/README.md).

2. Connect the dataset to the running server. You do this one time:

    ```python
    ls.register_remote_labeling_model(
        dataset=dataset, url="https://gpu-box:8080", api_key="your-secret-key"
    )
    ```

    The dataset saves the URL and the API key. A later GUI session shows the model with no new
    registration. To change the URL or the key, call the function again.

!!! warning "The API key is saved in plain text"
    Each person who can read the database can read the key.

If LightlyStudio cannot connect to the server, the GUI hides the model and tries again after
30 seconds. If the server stops after it connected, the model stays in the GUI and `Run model`
gives an error. If a model from `register_labeling_model` has the same `model_id`, LightlyStudio
uses that model.

For a runnable example, see `examples/example_remote_labeling_model.py`. For a step-by-step
walkthrough with a LightlyTrain model, see
[Auto-label Images with Any Model](../tutorials/labeling-with-your-own-model.md).

## Label an image or a video frame

1. Open an image or a video frame and click `Edit annotations`.
2. Select the `Auto-label` tool. The tool shows when a model is ready.
3. Select a model and a confidence threshold, then click `Run model`.
4. Delete the wrong suggestions. Press `Escape` to delete all of them.
5. Click `Save`. LightlyStudio adds the annotations, and creates each annotation class that
   does not exist yet.

For an instance segmentation model, you can save the suggestions as masks or as boxes.
