# Validate Annotations

You can add object-detection annotations from COCO, YOLO, Pascal VOC, and labelformat.
A bad export can add boxes with a wrong size or position. Use
`dataset.validate_annotations()` to check the annotations for integrity problems and get a
report. The method is available for image datasets.

## Validate in Python

Call `validate_annotations()` with the annotation source to check. It returns a
[`ValidationReport`](../api/validation.md#validationreport).

```python
report = dataset.validate_annotations(annotation_source="predictions")

for issue in report.degenerate_boxes:
    print("zero or negative size:", issue.sample_id, issue.annotation_id)
for issue in report.out_of_bounds_boxes:
    print("outside the image:", issue.sample_id, issue.annotation_id)
```

It reports these problems:

- a non-positive width or height (`degenerate_boxes`)
- a box that extends past the image bounds (`out_of_bounds_boxes`)

Each issue gives the image `sample_id` and the flagged `annotation_id`. Pass a
[`DatasetQuery`](../api/dataset_query.md) of the same dataset to check only a subset of the
samples. A query of another dataset raises `ValueError`.

```python
from lightly_studio.core.dataset_query import ImageSampleField

query = dataset.query().match(ImageSampleField.tags.contains("train"))
report = dataset.validate_annotations(annotation_source="predictions", query=query)
```

See the [Annotation Validation API Reference](../api/validation.md) for the full API surface.
