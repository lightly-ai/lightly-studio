# Tutorials

Tutorials show end-to-end LightlyStudio workflows for common dataset preparation and model
development tasks. Each tutorial walks through a complete, practical workflow — from raw,
unlabeled data to a trained and evaluated model.

## Object Detection

<div class="grid cards wide" markdown>

-   **[Curate a Traffic CCTV Dataset for YOLO Training](yolo-traffic-cctv-object-detection.md)**

    [![Curate a Traffic CCTV Dataset for YOLO Training](https://storage.googleapis.com/lightly-public/studio/tutorials/prepare-a-yolo-dataset/final-screen.jpg)](yolo-traffic-cctv-object-detection.md)

    Explore embeddings, remove near-duplicates, auto-label with a detection plugin, and review annotations before training.

-   **[Evaluate YOLO26 on Your Dataset with LightlyStudio](yolo26-model-evaluation.md)**

    [![Evaluate YOLO26 on Your Dataset with LightlyStudio](https://storage.googleapis.com/lightly-public/studio/tutorials/detection-model-evaluation/confusion-matrix-overview-crop.jpg)](yolo26-model-evaluation.md)

    Compare predictions against ground truth, use the confusion matrix and embeddings to find failure patterns, and export issues for relabeling.

-   **[Auto-label Images with Any Model, Locally or on a Remote Server](labeling-with-your-own-model.md)**

    [![Auto-label Images with Any Model, Locally or on a Remote Server](https://storage.googleapis.com/lightly-public/studio/tutorials/labeling-with-your-own-model/thumbnail.jpg)](labeling-with-your-own-model.md)

    Serve a LightlyTrain detector, or any other model, and label images in the GUI with its suggestions. Run the model in LightlyStudio or on its own GPU server.
</div>

## Embeddings

<div class="grid cards wide" markdown>

-   **[Explore LightlyTrain Embeddings in LightlyStudio](lightlytrain-embeddings.md)**

    [![Explore LightlyTrain Embeddings in LightlyStudio](https://storage.googleapis.com/lightly-public/studio/tutorials/lightlytrain-embeddings/dinov3-tiny-after-distill.png)](lightlytrain-embeddings.md)

    Distill a large embedding model into a small one with LightlyTrain, then visualize and curate its embeddings — find clusters and outliers, and select a diverse subset.

-   **[Explore and Annotate Images with Embeddings](imagenette-image-embeddings.md)**

    [![Explore and Annotate Images with Embeddings](https://storage.googleapis.com/lightly-public/studio/docs/embedding_plot_v1.0.4.png)](imagenette-image-embeddings.md)

    Explore Imagenette in the embedding plot, use the lasso and legend to inspect groups of similar images, and annotate them group by group.
</div>

## Video

<div class="grid cards wide" markdown>

-   **[QA Egocentric Video Data with Epic-Kitchens-100](epic-kitchens-100.md)**

    [![QA Egocentric Video Data with Epic-Kitchens-100](https://storage.googleapis.com/lightly-public/studio/tutorials/epic-kitchen/epickitchen_overview.png)](epic-kitchens-100.md)

    Do QA on 37000 egocentric kitchen clips: find near-duplicates, low-quality clips, and narrations that do not match the video.
</div>
