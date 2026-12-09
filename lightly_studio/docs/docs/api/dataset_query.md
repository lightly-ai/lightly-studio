---
title: DatasetQuery API Reference
description: Python API reference for LightlyStudio's DatasetQuery, used to filter, sort, and sample dataset items with a fluent query interface.
---

# DatasetQuery

## DatasetQuery
::: lightly_studio.core.dataset_query.dataset_query
    options:
        members: [DatasetQuery]
        # The transport members are internal.
        filters: ["!^_[^_]", "!^slice_limit$", "!^build_export_request$", "!^build_evaluation_request$"]

## ImageSampleField

::: lightly_studio.core.dataset_query.image_sample_field
    options:
        members: [ImageSampleField]
        show_if_no_docstring: true

## MetadataAccessor

Access metadata by key, for example `ImageSampleField.metadata["camera"]` or
`VideoSampleField.metadata["camera"]`. For nested values, use dots between dictionary keys
and brackets for array indices: `metadata["odometry.speed"]` selects the `speed` value inside
`odometry`, and `metadata["odometry.acc[1]"]` selects the second element of its `acc` array. See
[Metadata queries](../workflows/search_and_filter.md#metadata-queries) for examples and comparison rules.

::: lightly_studio.core.dataset_query.metadata_expression
    options:
        members: [MetadataAccessor]

## MetadataField

::: lightly_studio.core.dataset_query.metadata_expression
    options:
        members: [MetadataField]

## VideoSampleField

::: lightly_studio.core.dataset_query.video_sample_field
    options:
        members: [VideoSampleField]
        show_if_no_docstring: true

## ClassificationField

::: lightly_studio.core.dataset_query.classification_query
    options:
        members: [ClassificationField]
        show_if_no_docstring: true

## ClassificationQuery

::: lightly_studio.core.dataset_query.classification_query
    options:
        members: [ClassificationQuery]

## VideoEventField

::: lightly_studio.core.dataset_query.video_event_query
    options:
        members: [VideoEventField]
        show_if_no_docstring: true

## VideoEventQuery

::: lightly_studio.core.dataset_query.video_event_query
    options:
        members: [VideoEventQuery]

## VideoFrameQuery

::: lightly_studio.core.dataset_query.video_frame_query
    options:
        members: [VideoFrameQuery]

## ObjectDetectionField

::: lightly_studio.core.dataset_query.object_detection_query
    options:
        members: [ObjectDetectionField]
        show_if_no_docstring: true

## ObjectDetectionQuery

::: lightly_studio.core.dataset_query.object_detection_query
    options:
        members: [ObjectDetectionQuery]

## SegmentationMaskField

::: lightly_studio.core.dataset_query.segmentation_mask_query
    options:
        members: [SegmentationMaskField]
        show_if_no_docstring: true

## SegmentationMaskQuery

::: lightly_studio.core.dataset_query.segmentation_mask_query
    options:
        members: [SegmentationMaskQuery]

## SampleEvaluationQuery

::: lightly_studio.core.dataset_query.sample_evaluation_query
    options:
        members: [SampleEvaluationQuery]

## AnnotationMetricQuery

::: lightly_studio.core.dataset_query.annotation_evaluation_query
    options:
        members: [AnnotationMetricQuery]

## AnnotationEvaluationMetricField

::: lightly_studio.core.dataset_query.annotation_evaluation_metric_expression
    options:
        members: [AnnotationEvaluationMetricField]
        show_if_no_docstring: true

## EvaluationMetricField

::: lightly_studio.core.dataset_query.evaluation_metric_expression
    options:
        members: [EvaluationMetricField]
        show_if_no_docstring: true

## OrderByEvaluationMetricField

::: lightly_studio.core.dataset_query.order_by
    options:
        members: [OrderByEvaluationMetricField]
