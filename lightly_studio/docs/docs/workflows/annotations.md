# Create and Edit Annotations

LightlyStudio supports three annotation types:

- classification,
- object detection, and
- segmentation, with masks or polygons.

You can inspect and edit annotations in the GUI, or add and read them in Python. For dataset-level
ingestion from formats such as COCO, YOLO, and Label Studio, see [Image Dataset](image_dataset.md)
and [Video Dataset](video_dataset.md).

!!! info "Terminology"
    - **Annotation**: A classification, object-detection box, polygon, or segmentation mask attached to a sample.
    - **Prediction**: An annotation with an optional confidence score.
    - **Annotation class**: The category of an annotation, e.g. `"dog"` or `"cat"`.
    - **Annotation source**: A named group of annotations, e.g. `ground_truth` or `model_a`.
    

## Annotations in the GUI

Annotations are shown in sample detail view and in the annotation-focused views. To create, update,
or delete them, open a sample and click the pencil icon (`Edit annotations`) at the top right. The
toolbar on the left of the image then shows the editing tools:

<div style="display: flex; flex-wrap: wrap; gap: 1.5rem; align-items: flex-start;" markdown>

![Annotation toolbar](../_static/annotations/toolbar.png){ width="40" }

| Tool | Shortcut | Use |
|---|---|---|
| Selection | `S` | Selects and edits annotations |
| Drag | `D` | Pans the image. Hold Space to pan temporarily. |
| Bounding Box Tool | `B` | Draws object detection boxes |
| Polygon tool | `P` | Draws polygons |
| Mask brush | `M` | Paints segmentation masks |
| Superpixel brush | `A` | Builds a mask from image regions |

</div>

To change the shortcuts, open `Menu` > `Settings`. If a labeling model is registered, the toolbar
also shows `Auto-label`, see [Labeling Models](labeling_models.md).

Changes save as you make them. A new annotation gets the annotation class you picked last. The
class list opens only when no class is picked yet. To create an annotation class, type its name in
the class list and choose the `Create` row. To change the class of an annotation or delete it, use
the class dropdown or the trash icon on its card in the side panel.

### Draw Bounding Boxes

Select the Bounding Box Tool (`B`) and drag over the object.

<video autoplay loop muted playsinline controls style="width: 100%;">
  <source src="https://storage.googleapis.com/lightly-public/studio/docs/annotation_box_v1.6.0.mp4" type="video/mp4">
</video>

### Draw and Edit Polygons

Select the Polygon tool (`P`):

- Click or drag to place vertices.
- Press Backspace to remove the last vertex, or Escape to cancel.
- Press Enter or click the first vertex to close the polygon.
- Hold Shift and draw on a selected polygon to add a part to it.

To edit a polygon, select it:

- Drag a vertex to move it. Drag the fill to move the whole polygon, or click a part to select
  it and then drag that part.
- Click an edge to add a vertex.
- Select a vertex or a part and press Delete or Backspace to delete it. Without a selected vertex or
  part, the key deletes the whole polygon.

<video autoplay loop muted playsinline controls style="width: 100%;">
  <source src="https://storage.googleapis.com/lightly-public/studio/docs/polygon_editing_v1.5.0.mp4" type="video/mp4">
</video>

### Paint Segmentation Masks

Select the Mask brush (`M`) and paint over the object. Each stroke saves when you release the mouse.
Set the brush size in the panel at the bottom left. To remove paint, click the eraser in that panel,
or press `X` when the size field is not focused.
Click `Done` to finish the mask, so that the next stroke starts a new one.

<video autoplay loop muted playsinline controls style="width: 100%;">
  <source src="https://storage.googleapis.com/lightly-public/studio/docs/annotation_mask_v1.6.0.mp4" type="video/mp4">
</video>

To paint faster, select the Superpixel brush (`A`). It splits the image into small regions. Click a
region to add it to the mask, and click it again to remove it. Set the region size to `Coarse`,
`Medium`, or `Fine` in the panel at the bottom left.

<video autoplay loop muted playsinline controls style="width: 100%;">
  <source src="https://storage.googleapis.com/lightly-public/studio/docs/annotation_superpixel_v1.6.0.mp4" type="video/mp4">
</video>

### Add Classifications

In the side panel, click `+` under `Classification`, open the new class field, and pick an
annotation class for the whole sample.

<video autoplay loop muted playsinline controls style="width: 100%;">
  <source src="https://storage.googleapis.com/lightly-public/studio/docs/annotation_classification_v1.6.0.mp4" type="video/mp4">
</video>

## Manage Annotation Classes

To add, rename, recolor, or delete the annotation classes of a dataset, open `Menu` > `Settings` >
`Annotation classes`. Deleting a class also deletes all its annotations. Annotation class
settings are shared for all users of the dataset.

![Annotation classes tab](https://storage.googleapis.com/lightly-public/studio/docs/settings_annotation_classes_v1.2.1.png)

## Annotations in Python

Use the [Python API](../api/annotation.md) to create annotations and predictions directly, add them from model
outputs, or inspect them programmatically.

### Classification

Use [CreateClassification](../api/annotation.md#createclassification) for sample-level labels:

```python
from lightly_studio.core.annotation import CreateClassification

sample.add_annotation(
    CreateClassification(
        class_name="cat",
        confidence=0.95,  # optional
    ),
    annotation_source="model-v1",
)
```

Model predictions can be added as multi-label classifications by passing all predictions for a
sample at once:

```python
from lightly_studio.core.annotation import CreateClassification

predictions = {
    "/data/cat.jpg": [("cat", 0.95), ("indoor", 0.81)],
    "/data/dog.jpg": [("dog", 0.91)],
}

for sample in dataset:
    sample_predictions = predictions.get(sample.file_path_abs, [])
    if not sample_predictions:
        continue
    sample.add_annotations(
        annotations=[
            CreateClassification(class_name=class_name, confidence=confidence)
            for class_name, confidence in sample_predictions
        ],
        annotation_source="model-v1",
    )
```

Calling `add_annotation(...)` or `add_annotations(...)` again appends annotations to the selected
annotation source.

The same API attaches classifications directly to whole video samples:

```python
from lightly_studio import VideoDataset
from lightly_studio.core.annotation import CreateClassification

dataset = VideoDataset.load()
video = next(iter(dataset))
video.add_annotation(
    CreateClassification(class_name="sports", confidence=0.92),
    annotation_source="model-v1",
)
```

Whole-video classifications can be exported with
`dataset.export().to_csv_classifications("classifications.csv")`. Classifications with temporal
spans represent events within a video and are not included in this export.

### Object Detection

Use [CreateObjectDetection](../api/annotation.md#createobjectdetection) for bounding boxes:

```python
from lightly_studio.core.annotation import CreateObjectDetection

sample.add_annotation(
    CreateObjectDetection(
        class_name="car",
        x=10,
        y=20,
        width=30,
        height=40,
        confidence=0.9,  # optional
    )
)
```

To add object detection annotations at the dataset level, use
[add_annotations_from_coco](../api/dataset.md#lightly_studio.ImageDataset.add_annotations_from_coco),
[add_annotations_from_yolo](../api/dataset.md#lightly_studio.ImageDataset.add_annotations_from_yolo),
or
[add_annotations_from_labelformat](../api/dataset.md#lightly_studio.ImageDataset.add_annotations_from_labelformat).

### Segmentation Mask

Use [CreateSegmentationMask](../api/annotation.md#createsegmentationmask) for segmentation masks.
In most cases, [`from_binary_mask(...)`](../api/annotation.md#lightly_studio.core.annotation.CreateSegmentationMask.from_binary_mask) is the easiest option:

```python
import numpy as np
from lightly_studio.core.annotation import CreateSegmentationMask

mask = np.array([
    [0, 0, 0, 0],
    [0, 1, 1, 0],
    [0, 1, 1, 0],
    [0, 0, 0, 0],
])

sample.add_annotation(
    CreateSegmentationMask.from_binary_mask(
        class_name="car",
        binary_mask=mask,
        confidence=0.85,  # optional
    )
)
```

If you already have RLE masks, use
[from_rle_mask](../api/annotation.md#lightly_studio.core.annotation.CreateSegmentationMask.from_rle_mask).

??? note "RLE mask format details"

    For segmentation annotations,
    [`CreateSegmentationMask`](../api/annotation.md#createsegmentationmask) expects
    `segmentation_mask` as row-wise Run-Length Encoding (RLE):

    - Flatten the mask row by row.
    - The first number counts leading background pixels.
    - If the mask starts with foreground, the first number must be `0`.
    - Counts then alternate between foreground and background.

    Example 2x4 mask:
    ```
    [[0, 1, 1, 0],
     [1, 1, 1, 1]]
    ```

    Flattened:
    ```
    [0, 1, 1, 0, 1, 1, 1, 1]
    ```

    Encoded:
    ```
    [1, 2, 1, 4]
    ```

To add segmentation annotations at the dataset level, use
[add_annotations_from_coco](../api/dataset.md#lightly_studio.ImageDataset.add_annotations_from_coco),
[add_annotations_from_labelformat](../api/dataset.md#lightly_studio.ImageDataset.add_annotations_from_labelformat),
or
[add_annotations_from_pascal_voc_segmentations](../api/dataset.md#lightly_studio.ImageDataset.add_annotations_from_pascal_voc_segmentations).

### Polygon

Use [CreatePolygon](../api/annotation.md#createpolygon) for instance outlines. A polygon has one or
more parts. Each part is a list of `(x, y)` vertices in pixels:

```python
from lightly_studio.core.annotation import CreatePolygon

sample.add_annotation(
    CreatePolygon(
        class_name="car",
        polygons=[
            [(10, 20), (40, 20), (40, 60), (10, 60)],
            [(50, 20), (70, 20), (60, 40)],
        ],
        confidence=0.8,  # optional
    )
)
```

LightlyStudio computes the bounding box from the vertices.

To add polygon annotations at the dataset level, pass
`annotation_task=ls.AnnotationFileTask.INSTANCE_SEGMENTATION` to
[add_annotations_from_coco](../api/dataset.md#lightly_studio.ImageDataset.add_annotations_from_coco)
or
[add_annotations_from_yolo](../api/dataset.md#lightly_studio.ImageDataset.add_annotations_from_yolo).


### Predictions

Predictions are represented by the same objects as annotations. The only difference is that
predictions can include a `confidence` value and are usually stored in their own annotation source.

For image datasets, the `add_annotations_from_*` methods are the easiest way to add
predictions to a named source:

```python
import lightly_studio as ls

dataset = ls.ImageDataset.create()
dataset.add_images_from_path(path="./path/to/images")

dataset.add_annotations_from_coco(
    annotations_json="./ground_truth.json",
    images_root="./path/to/images",
    annotation_source="ground_truth",
)

dataset.add_annotations_from_coco(
    annotations_json="./predictions_model_a.json",
    images_root="./path/to/images",
    annotation_source="model_a",
)
```

Supported methods:

- [add_annotations_from_coco](../api/dataset.md#lightly_studio.ImageDataset.add_annotations_from_coco)
- [add_annotations_from_yolo](../api/dataset.md#lightly_studio.ImageDataset.add_annotations_from_yolo)
- [add_annotations_from_labelformat](../api/dataset.md#lightly_studio.ImageDataset.add_annotations_from_labelformat)
- [add_annotations_from_pascal_voc_segmentations](../api/dataset.md#lightly_studio.ImageDataset.add_annotations_from_pascal_voc_segmentations)
 
LightlyStudio stores the confidence of predictions as annotation confidence. In COCO files, it reads
the `score` field, for boxes only. In YOLO label files, it reads the optional confidence at the end of
each line, for boxes and polygons.

### Reading annotations

Each sample exposes its annotations through `sample.annotations`:

```python
from lightly_studio.core.annotation import ObjectDetectionAnnotation

for sample in dataset:
    for annotation in sample.annotations:
        if isinstance(annotation, ObjectDetectionAnnotation):
            print(annotation.x, annotation.y, annotation.width, annotation.height)
```

Available annotation classes:

- [ClassificationAnnotation](../api/annotation.md#classificationannotation)
- [ObjectDetectionAnnotation](../api/annotation.md#objectdetectionannotation)
- [SegmentationMaskAnnotation](../api/annotation.md#segmentationmaskannotation)
- [PolygonAnnotation](../api/annotation.md#polygonannotation)

See [Annotation API Reference](../api/annotation.md) for the full API and
[Search and Filter](search_and_filter.md) for annotation-based queries.
