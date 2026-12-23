---
title: Labeling Models API
description: Python API reference for LightlyStudio labeling models — implement the LabelingModel interface and run it in the process or on a remote server to label images in the GUI.
---

# Labeling Models

!!! example "Beta API"
    The Labeling Models API is in beta. Its interface may change in future
    releases without a deprecation period.

A labeling model suggests annotations in the GUI. Subclass [`LabelingModel`](#labelingmodel),
then register an instance with [`register_labeling_model`](#register_labeling_model), or serve it
and connect a dataset with [`register_remote_labeling_model`](#register_remote_labeling_model).

See [Label with Your Own Model](../workflows/labeling_models.md) for a guide.

## register_labeling_model

::: lightly_studio.assisted_labeling.public_api
    options:
        members: [register_labeling_model]

## register_remote_labeling_model

::: lightly_studio.assisted_labeling.public_api
    options:
        members: [register_remote_labeling_model]

## LabelingModel

::: lightly_studio_serve.labeling.labeling
    options:
        members: [LabelingModel]

## ModelTask

::: lightly_studio_serve.labeling.labeling
    options:
        members: [ModelTask]

## PredictedAnnotation

::: lightly_studio_serve.labeling.types
    options:
        members: [PredictedAnnotation]

## Serving

Serve a labeling model with [`serve`](embeddings.md#serve) from `lightly_studio_serve`, and pass
the model as `labeling_model`. The server then has these endpoints:

| Endpoint | Response |
|---|---|
| `GET /v1/labeling/describe` | The model ID, the task, the annotation classes and the readiness. |
| `POST /v1/labeling/predict` | The predicted annotations of one image. |

`lightly_studio_serve.labeling_protocol` holds the paths and the request and response models.
