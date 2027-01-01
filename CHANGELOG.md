# Changelog

All notable changes to Lightly**Studio** will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- In the 3D workspace, set the dimensions of a cuboid once and copy them to its whole track with **Apply dimensions to track**.
- In the 3D workspace, lock a cuboid in the annotation list to prevent accidental edits. The lock covers its whole track in the same annotation source, until you unlock it or leave the sequence.
- Servers with several users can limit which samples a user may annotate, caption, tag or sample from: replace `get_sample_write_check` in `create_app`.
- See the attribute values of each annotation, such as `visibility: fair`, in the annotation list of the image, video frame and 3D frame details, with a note on values that come from an earlier frame. The values are read-only.
- Python SDK: `McapDataset.add_labels_from_folder` now also adds the attribute values of the cuboids, from metadata such as `attribute.visibility: fair`. It skips a file with an attribute or option that the dataset does not have, and logs the reason.
- The MCAP export now writes the attribute values of each cuboid as metadata, such as `attribute.visibility: fair`. A cuboid also has the values that come from an earlier frame of its track.
- Python SDK: Define the attributes of annotations, such as `visibility` with the options `poor`, `fair` and `good`, with `dataset.add_attributes` and `ls.SingleChoiceAttribute`. The call adds only what is missing. List them with `dataset.get_attributes`.

### Changed

- BREAKING: Python SDK: `ls.connect()` now fails if the server has an older release than this one. Upgrade the server together with `lightly-studio`.
- Usage tracking in the GUI now reports failed server requests. A report has the error type and the HTTP status, but not the message, the response body or the request URL.
- BREAKING: Renaming or deleting a tag through the REST API needs the new action `tag.manage` instead of `tag.write`. If you replace `get_policy`, allow the new action. Nothing changes for local use.
- Python SDK: Deleting captions now deletes none of them when one does not exist. A remote connection checks this for each request of up to 1000 captions.
- MCAP files no longer show the top menu. The breadcrumb row now has the buttons for editing, undo, redo, plugins, export and settings.
- BREAKING: Python SDK: `ls.register_default_embedder` and `ls.register_labeling_model` now raise an error after `ls.connect()`, because the server never used these models. Use `dataset.add_embeddings` or `ls.register_remote_labeling_model` instead.
- BREAKING: The response to deleting an annotation or a caption that does not exist now has the message in the key `error` instead of `detail`. Read `error` in API clients that show this message.
- The response to deleting an annotation class that does not exist now has the ID of the class and says "Annotation class" instead of "Annotation label".
- BREAKING: Python SDK: Adding YOLO boxes or polygons now fails on a malformed label line, for example one with a confidence above 1. Correct the line that the error names, or pass `annotation_task=ls.AnnotationFileTask.INSTANCE_SEGMENTATION` if the label files contain polygons.

### Deprecated

### Removed

- MCAP files no longer have a fullscreen button.

### Fixed

- The page no longer stops reacting to clicks after you create, refine or cancel a few-shot classifier.
- If you may not tag the selected samples, a new tag no longer stays in the tag list without samples.
- Segmentation mask edits no longer lose pixels when you draw quickly or switch between the brush, the eraser and SLIC.
- When a page fails because of an error in the GUI, the error page no longer says that the API is not reachable.
- Delete or Backspace now deletes the selected segmentation mask and a box that you just drew.
- Undo works again after LightlyStudio could not delete a caption.
- Running a classifier now marks the evaluation runs of its annotation source as stale, so you know to recompute them.
- In the 3D workspace, playback no longer shows the old position of a cuboid for a moment after you edit it.
- When you edit a caption, you can now clear the input and type a new text. The old text no longer comes back.
- Python SDK: YOLO boxes with a confidence are no longer skipped, and YOLO boxes and polygons now keep their confidence. For predictions that you added before, add them again to a new annotation source.
- Python SDK: If adding images stops before the embedding step, adding them again now embeds all images of the dataset that have no embedding. Before, some or all of them stayed without one.
- Python SDK: `McapDataset.add_labels_from_folder` now stops with a `PermissionError` if the server rejects your credentials or your role. Before, it skipped each file and returned normally.

### Security

- The REST API reads, renames and deletes a tag, or adds and removes its samples, only if the tag is in the collection of the URL.
- Usage tracking in the GUI no longer sends browser console errors. A report of an unhandled error now has only the error type, without the message or the stack trace.
- Usage events from the GUI no longer contain the query string and the hash of page URLs. The hash can contain a camera name from your data.

## \[1.7.0\] - 2026-12-21

### Added

- Sampling
    - On the image or video grid, open **Sample** or **Menu > Sampling**, or choose **Filter to this tag and sample** from a tag’s menu. Choose a goal to sample from all images or videos matching your filters, including those on pages you haven't loaded.
    - Find samples similar to tagged examples, pick typical examples or outliers, diversify by annotated objects, remove near-duplicates, balance your subset, or favor high or low values of a numeric field. Combine strategies and adjust their strengths in **Advanced**.
    - Preview a selection and save exactly those samples to a new tag, or save directly. Extend an existing selection while keeping the original tag unchanged.

- Labeling
    - Edit polygons on the annotation details page: move, add, and delete vertices, and move and delete parts, as in the sample view.
    - Press Delete or Backspace on the annotation details page to delete the annotation in Edit mode. A confirmation opens first.
    - Turn off the editor that opens next to the selected annotation in **Settings > Annotations**.

- Videos
    - In the video query editor, filter frames by `frame_number`, `frame_timestamp_pts`, `rotation_deg` and frame tags inside `frame(...)`, and filter videos by `created_at`.
    - Set the volume of a video with the slider next to the speaker icon in the video player. Your browser remembers the volume and the mute state for the next videos.
    - The video player shows how much of the video has loaded, as a lighter bar on the seek bar.

- Evaluation and export
    - Instance and semantic segmentation evaluation accept polygon annotations, alone or mixed with masks, including COCO polygon sources. If your sources have polygons, run segmentation evaluation again: earlier runs left them out.
    - Python SDK: Find object-detection boxes with a zero or negative width or height, or outside the image, with `dataset.validate_annotations()`.

- Python SDK with a remote server
    - Python SDK: After `ls.connect()`, create image and video datasets and add images and videos with their annotations and captions, as you do locally. The files must be in a cloud bucket or on a path the server can read.
    - Python SDK: After `ls.connect()`, read and change the tags, metadata, fields and annotations of samples, split a query into tags, and loop over video frames.
    - Python SDK: After `ls.connect()`, connect a remote embedding server with `register_remote_embedder` and a remote labeling model with `ls.register_remote_labeling_model`.

- Other
    - Click a point in the embedding plot to open its details page.

### Changed

- Datasets
    - BREAKING: DuckDB datasets created with an earlier version stop working. Re-index your data. Enterprise users are not affected.
    - BREAKING: Python SDK: `ls.connect()` sends all requests to the REST API of the server and no longer gets its database or cloud credentials, so label files in a bucket need local cloud credentials. Upgrade the server and `lightly-studio` in every script environment at the same time.

- Labeling
    - Rename the **Smart select** tool to **Select object** and **Find all instances** to **Find objects**. Their pop-ups show clearer instructions and save buttons.
    - In **Find objects**, add example boxes around objects that the description misses, and remove each box on its own.

- Grid
    - Hovering a video in the grid plays a low-resolution preview clip, so it starts sooner and loads less data, and a grid of paused videos uses less CPU. The clips use about 500 MB in `~/.cache/lightly-studio/video-previews`; set `LIGHTLY_STUDIO_VIDEO_PREVIEW_CACHE_MAX_MB` to change the size, or `LIGHTLY_STUDIO_VIDEO_PREVIEW_CACHE_DIR` to a folder that only the cache uses.
    - Grid tile chips are easier to read. Tags come first, then the biggest class, and a dark band at the bottom keeps the filename and chips readable on bright images.
    - The **Show on thumbnails** menu is now a **Show** button with the number of shown fields. **Reset** brings back the collection's default fields.

- Other
    - You can set a sampling strategy’s strength to zero. An empty strength field now prevents sampling.
    - Python SDK: `VideoDataset.add_videos_from_path` and `CreateVideo` use hardware decoding when available. Pass `use_hardware_decoder=False` to either to use the CPU.

### Removed

- Remove the **Maximum instances** setting from **Find objects**. It now shows up to 32 objects.

### Fixed

- Labeling
    - Undo and Redo now include annotations saved with **Select object**, **Find objects** and **Auto-label**. One Undo removes all the annotations of one save.
    - A mask brush or eraser stroke is no longer lost or cut short when the mouse is released by accident, for example after pressing Space, or when the annotations reload during the stroke on large images.
    - Holding Escape on a polygon vertex or part now steps up one level only, instead of also deselecting the annotation.

- Videos
    - Videos in cloud storage start to play sooner, and the GUI stays responsive while they play. Videos in S3 and GCS also load faster, most of all in the video details view.
    - The video grid loads faster on PostgreSQL for datasets with many videos.

- Filtering
    - Selecting a confusion matrix cell together with other filters no longer freezes LightlyStudio on large PostgreSQL datasets.
    - Metadata fields in the filter panel no longer jump while you click or move a slider in them, also in Safari.
    - The image and annotation details pages now step only through the points selected in the embedding plot, and count only those.

- Evaluation and export
    - Semantic segmentation evaluation no longer fails on a sample with nothing to score. The sample gets no mIoU.
    - Evaluation with an IoU threshold of 0 no longer counts a prediction and a ground truth that do not overlap as a match.
    - Polygons with a self-crossing part are filled as evaluation scores them.

- Python SDK
    - Python SDK: Run `add_samples_from_*`, `add_videos_from_path` or `add_videos_from_youtube_vis` again after an interrupted ingestion to add what is missing: annotations, captions, split and directory tags, and embeddings. A second run adds nothing twice.
    - Python SDK: Running `add_samples_from_*` again after a complete ingestion no longer marks the evaluation runs as stale. A run that adds images or annotations still marks them as stale.
    - Python SDK: `add_samples_from_labelformat`, `add_samples_from_coco_caption` and `add_videos_from_youtube_vis` accept a cloud bucket path for the images, the captions file and the videos.
    - Python SDK: `add_samples_from_coco` keeps the directory tags from `tag_depth` when the embedding fails.

- Other
    - The sampling menu now tells you when example tags or annotation sources are loading or could not load.

### Security

- BREAKING: Other websites open in your browser can no longer read the answers of the local server. The server now refuses a request with an unknown `Host` header. To open the app at another address, for example a forwarded port, list it in `LIGHTLY_STUDIO_ALLOWED_HOSTS`. A server that listens on all network interfaces, for example with `host="0.0.0.0"` or `host="::"`, accepts any address.
- BREAKING: Loading a classifier file can no longer run code on the server. Classifiers are now saved as `.json` files, and `.pkl` files from older versions do not load. Train the classifier again and save it.
- The server no longer returns files from outside the web app folder for a request path that starts with `//` or has `..` in it.
- The routes that prepare an export, compute embeddings on request, or read classifiers now name an action, so a deployment with several users can deny them by role. A custom policy must allow the new actions `export.create`, `embedding.compute` and `classifier.read` to keep these routes working. `POST /api/classifiers/get_negative_samples` now needs the existing action `classifier.write`.
- Database errors from the server no longer show the SQL statement. The server log still has it.
- The server log and the error reports no longer show the body and the input values of a request that is not valid, for example an API key. The error response also does not repeat the input values.
- Usage tracking no longer reports errors from your own scripts. An error report now has only the error type and the lines in LightlyStudio code where it happened, without the message, file paths or source code.

## \[1.6.0\] - 2026-12-09

### Added

- Polygon annotations
    - Draw and edit polygons with the new Polygon tool (`P`).
    - The GUI shows the outline and fill of polygon annotations instead of their bounding boxes.
    - Python SDK: Add polygon annotations from COCO and YOLO with `annotation_task=AnnotationFileTask.INSTANCE_SEGMENTATION`.

- Labeling
    - Redo undone annotation edits with the Redo button, Cmd/Ctrl+Shift+Z or Ctrl+Y. After each undo or redo, a message names the action. Brush and eraser strokes can still only be undone.
    - Label video frames with the "Smart select", "Find all instances", and "Auto-label" tools in the frame details view, as you do on images.
    - Lock or unlock all annotations of a sample at once in edit mode, from the Annotations panel header or from the header of each annotation source.
    - Click outside the annotations on the sample details page to clear the selected annotation. In edit mode, this works with the Selection tool.
    - Type the mask brush size in pixels, from 1 px up to 500 px.
    - Python SDK: Label images in the GUI with your own model. Subclass `ls.LabelingModel`, register it with `ls.register_labeling_model`, and run it with the "Auto-label" tool.
    - Python SDK: Run your labeling model on a remote server. Serve it with `lightly_studio_serve.serve(labeling_model=...)` and connect a dataset with `ls.register_remote_labeling_model`.

- Evaluation and export
    - Start an instance segmentation evaluation in the GUI and set its minimum overlap (IoU) and class matching.
    - Python SDK: Get the metric values of each sample of an evaluation run with `dataset.evaluate().sample_metrics(run_id=...)`.

- Python SDK
    - Python SDK: Change the tags, metadata, captions, annotations and fields of many samples with few requests in a `with dataset.batch():` block. This makes loops over samples faster. A warning suggests the block when a loop sends many single sample writes to a remote server.
    - Python SDK: Add embeddings from your own embedding model with `dataset.add_embeddings()`. Use them in sampling and similarity with `embedding_model_name`.
    - Python SDK: Get the embeddings of the images, videos or video frames of a query as a NumPy array with `query.to_embeddings()`.
    - Python SDK: Get the metadata of the samples of a query as a dictionary with `query.to_metadata()`, for example to make a pandas DataFrame.
    - Python SDK: Get the sample IDs of a query without the sample data with `query.iter_sample_ids()`.
    - Python SDK: After `ls.connect()`, compute typicality and similarity, run sampling and evaluations, read evaluation results, export image, video and video frame datasets, and add or delete annotations and captions. Requests are sent again when the server is busy or cannot be reached.

- Other
    - Choose what grid thumbnails show with the "Show on thumbnails" menu in the grid header: tags, annotation classes, annotation sources, metadata values or the filename on images, and the class name on annotations.
    - Play videos slower or faster, from 0.25× to 2×, with the speed menu in the video player.

- Documentation
    - A new tutorial shows how to label images with your own model.

### Changed

- Python SDK
    - BREAKING: Python SDK: A sample keeps the tags, metadata, captions and fields, such as `width`, that it read. To see changes from other sample objects or bulk methods, run a new query.
    - BREAKING: Python SDK: COCO instance segmentation loads polygons as polygon annotations with their vertices, not as segmentation masks with only a box. Query them with `PolygonQuery` instead of `SegmentationMaskQuery`.
    - BREAKING: Python SDK: `VideoFrameDataset.get_sample()` raises `IndexError` for an unknown sample ID, as the other datasets do. Catch `IndexError` instead of `NoResultFound`.
    - Python SDK: The progress bar for loading YouTube-VIS and ActivityNet video annotations shows the percentage and the remaining time.

- Other
    - The "Show filenames" setting moved from Settings to the "Show on thumbnails" menu of the images grid, and is now set per collection. Tick "Filename" there to show filenames again.
    - Segmentation evaluation reports an error for annotation sources with polygons.
    - Editors can open "API keys" from the avatar menu.
    - The panels of the grid page have the same spacing, corners and title style.

### Deprecated

- Python SDK: `annotation_type` in the COCO methods. Use `annotation_task` instead.
- Python SDK: `DatasetQuery.filter_by_sample_ids`. It will be removed in a future version.
- Python SDK: The `session` argument of `DatasetQuery`. It has no effect. Use `dataset.query()` to create a query.
- Python SDK: `dataset.session`. Use the methods of the dataset, for example `dataset.query()`.
- Python SDK: `sample.sample_table` and `sample.get_object_session()`. Use the properties and methods of the sample, for example `sample.tags` and `sample.annotations`.

### Removed

- BREAKING: Python SDK: `ImageSample(inner=...)`, `VideoSample(inner=...)`, `VideoFrameSample(inner=...)`, `McapSample(inner=...)`, `GroupSample(inner=...)` and `sample.inner` of these samples. Get samples from a dataset query or with `dataset.get_sample()`, and MCAP samples from a group sample, for example `group_sample["lidar"]`. Then read their fields, for example `sample.width`.
- BREAKING: Python SDK: `DatasetQuery.session`. Use the methods of the query and of its samples to read and change the data.
- BREAKING: Python SDK: The annotations of `sample.annotations` no longer have `annotation_base`, `inner` and `get_object_session()`. Use `annotation.annotation_id` to get the annotation ID, and `annotation.start_time_s` and `annotation.end_time_s` to get the time range of a video annotation.

### Fixed

- Annotations
    - Annotations on frames of a rotated video, such as a portrait phone video, show at the correct size and place in all views and in exports. Annotations that you drew on such frames with an earlier version can show at the wrong scale, so check them.
    - The mask brush and eraser paint exact pixels with hard edges, and no longer leave blurry or partly erased pixels in the mask.
    - Leaving edit mode in the detail view resets the tool to the selection tool.
    - Video annotations stay visible when you switch the video player to fullscreen.
    - Annotation source colors that you pick stay after a page refresh. Each browser keeps its own colors.

- Filtering
    - The "No annotations" class filter no longer hangs on PostgreSQL datasets with many annotations.
    - Numeric metadata filters display up to three decimal places and accept rounded limits outside the data range. Focus a field to see and edit its exact value.
    - Python SDK: A query with an annotation field outside its annotation query, for example `dataset.match(PolygonField.width > 20)`, raises an error. Before, it matched every sample. Wrap the field in its query, for example `PolygonQuery(PolygonField.width > 20)`.

- Sampling
    - In the sampling dialog, extending a tag shows how many more samples are available. The dialog warns when the tag has samples outside the current filters.
    - Diversity, deduplication, typicality and similarity sampling leave out images without an embedding. Before, they tagged the wrong images or failed with "is not a number". A message says how many images were left out.
    - The sampling dialog accepts zero, precise decimals and weights above one for class and metadata balancing, and any nonnegative minimum deduplication distance, such as 0.0001.

- Evaluation and export
    - Segmentation masks exported to COCO and YouTube-VIS are no longer marked as crowd annotations. COCO evaluation tools now use them instead of ignoring them. Crowd annotations from imported COCO files are also exported as non-crowd.
    - COCO import reads RLE segmentation masks that are not marked as crowd annotations.

- Other
    - Python SDK: `ls.connect()` no longer changes the database schema of the server. If the database schema of the installed lightly-studio does not match the server, it stops with an error that tells you to install the matching version.
    - Python SDK: `dataset.update_metadata()` no longer fails when a sample ID is in the list more than once. The metadata of all entries is merged.
    - Viewers and labelers no longer see evaluation and class color controls that they are not allowed to use.
    - The video frame details page has the same spacing and background as the image details page.
    - The API reference sidebar shows full method names. In narrow windows, the documentation menu indents pages under their group headings.

### Security

- The GUI server no longer has an endpoint that sets cloud storage credentials without authentication.

## \[1.5.0\] - 2026-11-26

### Added


- Annotations
    - In edit mode, click a box or mask to open a card next to it. From the card, change its class, move it to another annotation source, or delete it.
    - When no class is selected, a new box asks for its class right at the box.
    - Delete an annotation source and its annotations in the new "Annotation sources" tab of the settings, or in Python with `ImageDataset.delete_annotation_source`.
    - Press Delete or Backspace to delete the selected annotation in edit mode.

- Filtering
    - Find images with any bounding box, segmentation mask, or classification in the query editor with `object_detection()`, `segmentation_mask()`, or `classification()`.
    - Filter images and videos without annotations with the "No annotations" option in the annotation class filter. Combine it with classes to also see the samples of those classes.
    - Filter video collections by categorical metadata.
    - The query editor shows a warning when a query uses a tag that does not exist.

- Video queries
    - Filter videos by temporal events in the query editor, for example `event(class_name = "run" AND start_time_s < 5)`.
    - Use `frame(...)` in the video query editor to match annotations and timestamps on the same frame.

- Sample details
    - Collapse the right side panel in the sample and video details to give the image or video more space.
    - Brightness, contrast and mask opacity sliders are in a popover next to the zoom controls, also outside edit mode.
    - Edit, Undo, Plugins and Settings are in the breadcrumb row.

- Embedding plot
    - The embedding plot asks before it computes a plot for 250,000 or more samples, and shows a timer while the plot computes.
    - The embedding plot shows a hint for what Shift + click does on the hovered point: pick, add, or remove.

- Polygon annotations groundwork
    - The GUI shows polygon annotations as boxes. Polygons can't be edited in the GUI yet.
    - Export polygons to YOLO with the new "Image Segmentation Polygons (YOLO)" export, or with `to_yolo_instance_segmentation` in the Python SDK.


### Changed

- Video queries
    - BREAKING: In the video query editor, `classification(...)` now matches whole-video classifications. Use `event(...)` for temporal events, or combine both with `OR` to include both kinds.
    - BREAKING: Python SDK: On videos, `ClassificationQuery` now matches whole-video classifications. Use `VideoEventQuery` for temporal events, or combine both queries with `OR(...)` to keep both kinds of matches.

- Other
    - BREAKING: Python SDK: `to_annotation_create(...)` of `CreateClassification`, `CreateObjectDetection`, and `CreateSegmentationMask` takes the annotation class ID in place of `session` and `dataset_id`. To add annotations by class name, use `sample.add_annotations(...)`.
    - The "Image Segmentation Mask (COCO)" export is now "Image Segmentation (COCO)" and includes polygons.
    - Each metadata field in the filter panel has a checkbox. A collapsed field shows a short summary of its filter, for example a range or "2 of 3" values. Active fields move to the top, and the metadata filter chips are removed.
    - The embedding plot keeps showing its points while new ones load after a filter change.
    - Locked annotations are easier to see in edit mode: their lock icon in the sample details shows in the primary color.

### Deprecated

- Python SDK: `to_coco_segmentation_masks`. Use `to_coco_instance_segmentation` instead.

### Fixed

- Embedding plot
    - The embedding plot keeps its hidden classes, zoom and active tool when you close it, switch tabs, change filters, or draw a selection.
    - The embedding plot selection is cleared when you switch to another tab, so the grid no longer stays narrowed after the Plot filter chip is gone.

- Other
    - Images with many annotations open faster when LightlyStudio runs on a remote server.
    - In the sample details, the outline of the selected annotation source and of the "Source name" input is no longer cut off at the sides.
    - LightlyStudio no longer prints DuckDB leak warnings when it exits, for example when you stop the GUI with Ctrl+C.

## \[1.4.0\] - 2026-11-18

### Added

- Filtering
    - Reapply any of the last 10 queries used in a collection from the query history.
    - Search any filter list, select all its values, or clear the selection.
    - Shift-click individual points in the embedding plot to show the selected images, annotations, or videos in the grid.

- Video queries
    - Python SDK: Use `VideoFrameQuery` to find videos where annotations and timestamps match on the same frame. Use `VideoEventQuery` to find events by annotation class, annotation source, confidence, or start and end times.
    - Filter videos in the GUI query editor by duration, frame rate, tags, metadata, or video annotations. For example, `fps >= 29.97` finds videos at or above 29.97 frames per second.

- Labeling
    - Choose an annotation source in the Annotations panel when labeling images. Choose “New source” to create one with your first annotation.
    - Python SDK: Register a custom labeling model with `register_labeling_model()`. Use the REST API to list available models and preview their predictions on an image.

- Documentation
    - The Enterprise guide explains how to use custom embeddings.

### Changed

- Filtering
    - Find image dimensions and numeric and categorical metadata together in the Metadata section. Expand a field to filter by it, or search by name when there are more than eight fields.

### Removed

- BREAKING: LightlyStudio no longer supports Python 3.10. Upgrade to Python 3.11–3.15 before installing this release.

### Fixed

- Filtering and annotations
    - Applying an empty query or one containing only comments clears the query filter.
    - Annotation class counts load faster in the image sidebar, both with an annotation source selected and with no filters applied.
    - Grids with annotated samples load faster, and images with many annotations open faster in the detail view.
    - You can delete annotations that have metadata.

- Evaluation and export
    - Object detection and instance segmentation evaluations run faster, and evaluation results save faster.
    - Bounding box, segmentation mask, and classification exports finish faster.
    - Deleting a dataset now succeeds even if an exported file cannot be removed.

## \[1.3.0\] - 2026-11-12

### Added

- Annotations
    - A new "Annotation classes" tab in the settings to add, find, rename, recolor and delete the annotation classes of a dataset.
    - Annotation class colors are saved in the dataset and shared by all users of it.

- Filtering
    - Filter samples by evaluation run and per-sample metrics in the GUI query filter using `sample_evaluation(...)`.
    - Type exact minimum and maximum filter values alongside the sliders for numeric metadata, image and video dimensions, video frame numbers, FPS, and duration.
    - Typing `(`, `[`, `"` or `'` in the query editor wraps the selected text in that pair.

- Evaluation
    - Python SDK: Compute per-class and mean average precision for object detection with `compute_average_precision=True` in `ObjectDetectionEvaluationConfig`. Read the results with `dataset.evaluate().metrics(run_id)`, averaged over IoU thresholds 0.50 to 0.95 and at each threshold.

- Embedding plot
    - The embedding plot shows the active plot filter and lets you clear it right on the plot.

- Other
    - Python SDK: Added Python 3.15 support.

### Changed

- Annotations
    - The class for new annotations is remembered per collection across browser sessions and follows class renames and deletions. Selecting an existing annotation no longer changes it.
    - Users with the labeler or viewer role can only choose existing annotation classes in the labeling tools.
    - BREAKING: Annotation classes have new database fields for their custom color. DuckDB databases created with an earlier version are not upgraded and stop working. Re-index your data. Enterprise users are not affected.

- Embedding plot
    - Embedding plots color faster when no filters are active and when coloring image and crop embeddings by annotation class.

- Other
    - Python SDK: BREAKING: Upgraded scikit-learn to 1.9.1 on Python 3.11 and newer. Retrain saved random-forest classifiers created with scikit-learn 1.7.2 before loading them in the upgraded environment.
    - Python SDK: BREAKING: `multi_strategies` accepts only the built-in sampling strategies, and `SamplingStrategy` is removed. Type strategy lists as `Sequence[Strategy]` from `lightly_studio.sampling.sampling_config`.

### Fixed

- Annotations
    - Renaming an annotation class that has annotations no longer fails on DuckDB. If your DuckDB database was created before this version, re-index your data to get the fix.
    - Smart select stays active when you select a segmentation mask or change its class in the sample details sidebar.
    - Zooming with the mouse wheel or trackpad works while the Smart select tool is active.
    - Parts of a segmentation mask stroke that land on locked annotations no longer trim other annotations' masks.

- Filtering
    - The browser no longer freezes when a collection has an integer metadata field with a very wide range, such as an ID.
    - The value counts of categorical metadata now match the filters of the images grid.

## \[1.2.1\] - 2026-11-02

### Added

- Point clouds
    - Explore and edit annotations in synchronized top, side, and front views alongside the 3D scene. Expand any view for a closer look while keeping zoom and navigation synchronized.
    - Edit the location, dimensions, and rotation of a cuboid in the annotation details panel.
    - Resize a cuboid with handles on its faces.
    - Change the class of a cuboid in the annotation list.
    - Show the points and annotations on the camera images of the camera strip, and enlarge a camera image for a closer look.
    - Collapse the camera strip to give the scene more space.
    - Accumulate point clouds from neighboring ticks in the 3D scene. Set how many ticks to include in the scene settings.
    - Color the point cloud from the camera images with the new "Camera RGB" color mode.
    - Adjust point size, navigation helpers, and annotation tooltips in the scene settings.
    - Export the cuboid annotations and frame tags of MCAP recordings as Foxglove SceneUpdate files from the export dialog, as a download or to S3.
    - Python SDK: Export the cuboid annotations and frame tags of MCAP recordings as Foxglove SceneUpdate files with `McapDataset.export_annotations_to_folder`.

- Annotations
    - Label with the "Smart select" and "Find all instances" assisted labeling tools in the sample details view, which save results as segmentation masks or bounding boxes. The tools use SAM 3 on fal.ai, need the `fal` extra (`pip install "lightly-studio[fal]"`) and the `FAL_KEY` environment variable, and send images to fal.ai.
    - Delete selected annotations in bulk from the annotation grid.
    - Set the opacity of segmentation masks with the "Mask opacity" slider in the sample details view.
    - Reset brightness, contrast, and mask opacity to their defaults with one button in the sample details view.

- Filtering
    - See histograms of the image width and height in the distribution panel of image datasets, and compare them by tag. Select a range on a histogram to filter the images by width or height.
    - Use metadata and boolean values in the query editor, with hover help and a metadata filter example.

- Other
    - Python SDK: `connect()` trusts the custom CA certificates of an S3-compatible storage when the enterprise instance provides them.

### Changed

- Embedding plot
    - Saved embedding plots now load in milliseconds instead of seconds on datasets with over 100k samples.

- Settings
    - The settings dialog is organized in tabs.
    - "Save changes" in the settings dialog is enabled only when there are changes to save.

- Other
    - The sample details view keeps collapsed and hidden annotation sources when you go to another sample. A page reload restores the defaults.
    - DuckDB database files retain a format readable by DuckDB 1.x when created or updated with DuckDB 2.x.

### Removed

- BREAKING: Dropped Python 3.9 support. Upgrade to Python 3.10–3.14.

### Fixed

- Annotations
    - Labeling with superpixels no longer skips cells or leaves pixels behind.
    - Existing selections no longer disappear while you paint with superpixels, and selecting many cells is faster.
    - Brush, eraser, and box drawing previews now use the custom color of the label.
    - In the annotation grid, changing the class after "Select all" now changes every selected annotation, not only the first 100. The selected annotations count and undo also cover all of them.
    - In Safari, the image in the details view has the correct size again, so annotations and labeling tools line up with it and show on top of it.

- Filtering
    - The header of the filters panel, with the button to hide the panel, stays visible when you scroll the filters. You no longer have to scroll back to the top to hide the panel.
    - In the distribution panel, metadata bars now include images without annotations. Before, those images showed as filtered out even with no filters set.
    - The distribution panel keeps the selected plot when you open a sample and go back to the grid.

- Other
    - In the settings dialog, pressing Escape while setting a shortcut now cancels the change instead of closing the dialog. The "Go back" shortcut is now always Escape and can no longer be changed.
    - Exporting from the export dialog no longer fails on Windows.
    - Python SDK: `add_samples_from_coco` now shows the real cause when it cannot read the annotations file from cloud storage.

## \[1.2.0\] - 2026-10-23

### Added

- Point clouds
    - Explore MCAP point-cloud sequences in the GUI, now available to all users.
    - Label 3D cuboids directly in the scene: create, move, rotate, resize by dragging a face, and delete.
    - Search sequences by text, filter them by tag, see them in the embedding plot, and create selections of them.
    - Play sequences smoothly: upcoming ticks are buffered and shown on the timeline, and you can buffer the whole sequence.

- Evaluation
    - Edit the settings of an evaluation and rerun it, in the evaluation panel or the API.
    - Delete an evaluation in the evaluation panel or the API. Annotations stay unchanged, and filters that use the evaluation are removed.

- Filtering
    - Filter by metadata in the query editor, e.g. `metadata["score"] >= 0.8`.
    - Python SDK: Filter images and videos by metadata, including nested fields, e.g. `ImageSampleField.metadata["odometry.speed"] < 15`.
    - Filter captions by tag and metadata in the captions tab.
    - Reset all filters with one click with the new "Clear all filters" button.

- Annotations
    - Copy an annotation to another annotation source in the details view, or create a new source while you copy.
    - Set your own keyboard shortcut for AI-assisted labeling in the settings.

- Other
    - Get started quickly with a short onboarding tour on image datasets.
    - See why a button is disabled in its tooltip.
    - Show sharp pixel edges when you zoom into images with the new image interpolation setting.
    - Python SDK: Embed video frames on a remote embedding server registered with `register_default_embedder`.
    - Python SDK: Report anonymous usage data on how data is loaded (format and source). Set `LIGHTLY_STUDIO_ANALYTICS_ENABLED=false` to opt out.

### Changed

- Tags
    - BREAKING: A tag now holds only samples of its own collection, and tags no longer have a `kind` field. PostgreSQL migrates automatically. DuckDB users must re-index their data before they create tags.
    - Adding many samples to a tag is faster.

- Embeddings
    - BREAKING: Python SDK: Image search in the GUI now needs an embedder that implements `ImageBytesEmbedder`. Implement it in your custom embedder to keep image search.
    - Python SDK: New video datasets embed frames with Perception Encoder (`PE-Core-T16-384`) instead of MobileCLIP. Existing datasets are not changed.
    - Python SDK: Crops and frames are embedded automatically with a previously used compatible remote embedder.

- Embedding plot
    - Set the text axes with the new "Define axes" button. The applied texts show at the plot edges, and "Reset axes" returns to PaCMAP.
    - Text axes are now balanced and comparable. Lines at x = 0 and y = 0 split the plot into four parts, and axes with weak text matches now look small.
    - Points that are filtered out or have no category are easier to see on dark backgrounds.

- Evaluation
    - The evaluation panel has clearer settings and confusion matrix filters. Sorts are grouped by metric, show the highest counts first, and mark missing results.
    - Python SDK: `dataset.evaluate()` and evaluation recompute are faster on large datasets.

- Other
    - Python SDK: `start_gui()` opens the browser. Pass `open_browser=False`, or use `lightly-studio gui --no-browser`, to turn this off.

### Fixed

- Annotations
    - Annotation cards stay aligned, source colors stay stable, and confidence stays visible when you hide annotations or switch to editing.
    - Deleting annotations now also deletes their captions.

- Evaluation
    - Evaluation results are kept when a recompute fails.

- Other
    - The grids return to the exact scroll position when you go back from the details view.
    - Python SDK: `start_gui()` stops cleanly on Ctrl+C, without a traceback.
    - The GUI footer no longer shows a dev commit hash for released versions.

## \[1.1.3\] - 2026-10-07

### Added

- Add `quickstart-enterprise` CLI command to seed a remote enterprise instance with a demo dataset.
- Python SDK: Index `.mcap` recordings into a dataset with `McapDataset.load_or_create(...)` and `dataset.add_mcaps_from_path(...)`.
- Python SDK: Attach 3D cuboids and frame tags from annotation MCAPs with `dataset.add_labels_from_folder(...)`. A later call skips sequences that already have that annotation source.
- Python SDK: Embed search queries on a remote embedding server with `register_remote_embedder`.
- Add AI-Assisted labeling with adjustable superpixels for creating and editing instance segmentation masks in WASM-capable browsers.
- Python SDK: Enable metric recomputing for instance-segmentation.
- Show the distribution panel on the videos grid in the GUI, with annotation class and metadata distributions.
- Lay out the embedding plot along two text axes in the GUI, for example from "young" to "old" and from "sad" to "happy". Rectangle and lasso selection work on this layout.
- Python SDK: Embed images that are added after `register_remote_embedder` on the remote embedding server, if the server embeds image bytes.
- Python SDK: Store the URL and API key of a remote embedder that `register_default_embedder` registered before an import, so that a later process, such as `lightly-studio gui`, searches on the server with no new registration.
- Python SDK: Embed annotation crops on a remote embedding server that `register_default_embedder` registered, if the server embeds image bytes.

### Changed

- Redesign the embedding plot selection tools as visible, sticky Pan, Rectangle, and Lasso buttons in the GUI.
- Show the Rectangle and Lasso drag shortcuts in the embedding plot tool tooltips.
- Show categorical metadata filters in the image sidebar with an optional field picker and expanded value lists.
- Keep the query editor button enabled in the GUI. Clicking "Re-apply" refreshes the results with the current data.
- Move the Tags, Metadata, and Embeddings docs pages under Workflows and add Enterprise sign-up and demo buttons to the docs landing page. The old URLs redirect.

### Fixed

- Disable the subpart diversity sampling strategy when no object detection or segmentation annotation sources exist in the collection.
- Combine typicality and similarity computation and sampling into one backend request that continues if the frontend disconnects.
- Fix the `Values` field in the distribution panel using a larger font than the other fields.
- Fix the focus outline of the bulk annotation panel controls missing its left and right edges.
- Fix instance segmentation masks that cannot be selected with a click when their bounding boxes are hidden in the GUI.
- Fix undoing an annotation deletion restoring it to the default source instead of its original one.
- Return 409 instead of 500 for text and image search on a collection whose embedding space cannot embed the query, and 502 when its embedding server cannot be used.
- Python SDK: Keep the image embeddings stored before an embedder failure, and embed only the images without an embedding when the images are added again with `embed=True`.

## \[1.1.2\] - 2026-09-21

### Added

- Choose how many categorical metadata values to show in distribution plots.
- Python SDK: Read aggregate evaluation metrics (per-class and micro-averaged precision, recall, and F1, plus classification accuracy) with `dataset.evaluate().metrics(run_id)`.
- Python SDK: Evaluate instance-segmentation predictions with `dataset.evaluate().instance_segmentation(...)`, matching predicted masks to ground truth by mask IoU and storing per-image and per-mask metrics.
- Add an optional preselected tag selector to the sampling dialog.

### Changed

- Speed up coloring the embedding plot by tags on large datasets by up to 2x.
- Show loading spinners in distribution plots in the GUI. 
- Preselected samples are now part of the sampling result.
- Move each docs page into a folder named for its nav section. The old URLs redirect.
- Speed up video embedding by decoding videos in parallel, overlapping decoding with the model forward (up to about 2.4× faster when embedding many videos).
- Register a custom embedder with `register_default_embedder` and the capability interfaces from `lightly_studio_serve.embedder`, replacing `set_default_embedding_model` and the `EmbeddingGenerator` protocols.

### Fixed

- Categorical distribution requests are now up to 80% faster by fetching only the selected field.
- Fix `hf://` directory ingest reporting every file as missing.
- Fix the distribution panel and annotation class counts not updating when a filter changes.
- Speed up the initial page load in the GUI by up to ~3.5 seconds by no longer loading the query editor on every page.
- Grid thumbnails no longer start a native image drag when the pointer moves slightly during a click, so quick selection clicks are not lost.

## \[1.1.1\] - 2026-09-14

### Added

- Add a Split dataset menu action to divide images or videos into tagged splits using the current filters.
- Add a Glossary page to the docs.
- Add bulk classification editing for selected images in the GUI.

### Changed

- Reduce peak memory usage during image indexing by up to 45% by clearing unused GPU cache.
- Reduce grid-view overscan prefetching for videos and frames from 20 additional rows to 2, lowering initial frontend load by avoiding unnecessary backend-rendered videos.
- Increase max_concurrency of requests to the backend from 100 to 128 to reduce chance of seeing 503 errors in the frontend.
- Improved metadata loading by reducing latency by up to 70% and increasing throughput by up to 4× under concurrent requests.
- Speed up distribution plot tag comparisons by up to 4.9x by requesting and calculating only the metadata field being viewed.
- Speed up Python SDK iteration and sampling setup with remote databases by avoiding an extra database query for each sample.
- Improved categorical metadata loading performance, reducing database work and page-load latency for large datasets.
- Improved metadata loading by reducing numeric database queries from 13 to 8 and making responses up to 25% faster.
- Speed up metadata-weighting sampling by reading all metadata values in one query instead of one query per sample.
- Change the video decoding backend for the GUI from OpenCV to PyAV, resulting in up to 6× faster decoding performance for parallel streams when loading the grid view and scrolling.

### Removed

- Improved initial metadata loading performance by up to 30% for large datasets by removing duplicate histogram calculations.

### Fixed

- Fix sampling, typicality, similarity, few-shot classification and the 2D embedding view crashing on PostgreSQL. New installs on Python 3.10 or later got pgvector 0.5.0, which reads embeddings in a format LightlyStudio does not support yet, so pgvector is now pinned below 0.5.0.
- Fixed keyboard input in a plugin dialog triggering the keyboard shortcuts behind it.

## \[1.1.0\] - 2026-09-07

### Added

- Distribution plot
    - Compare the annotation class distribution by sample tag.
    - Compare metadata distributions by sample tag.
    - Make annotation classes selectable in distribution plot.
    - Switch categorical and numerical metadata distributions between sample counts and percentages.

- Sampling
    - Python SDK: Continue sampling from an existing tagged selection with the `preselected_tag_name` parameter. Passing the same name as `sampling_result_tag_name` grows that tag with the newly selected samples instead of requiring a fresh tag.
    - Python SDK: Select video-frame sequences with `selected_sequence_length` on `Sampling.diverse()`. It defaults to `None`, which selects individual frames. `n_samples_to_select` still counts frames and must be a multiple of the sequence length.
    - Python SDK: Balance a sampling over the values of a categorical metadata field with `Sampling.metadata_balancing()`, using the same `uniform`, `input`, and explicit target distributions as annotation class balancing.
    - Add the Metadata Balancing strategy to the sampling dialog, to balance a selection over the values of a categorical metadata field such as weather or city.
    - Python SDK: Select images by the diversity of their annotation crop embeddings with `Sampling.subpart_diversity()`.

- Sort annotations and samples
    - Sort the annotations grid by a per-annotation evaluation metric, such as IoU.
    - Python SDK: Order video queries by `VideoSampleField.created_at`.
    - Add an order-by control to the videos grid.

- Other
    - Report anonymous usage data on app launch. Set `LIGHTLY_STUDIO_ANALYTICS_ENABLED=false` to opt out.
    - Azure Blob Storage is supported in the LightlyStudio Enterprise version.
    - Python SDK: Read stored evaluation runs and their confusion matrix with `dataset.evaluate().list_runs()` and `dataset.evaluate().confusion_matrix(run_id)`.
    - Recompute stale evaluation runs from the GUI or API after annotation changes.
    - Python SDK: Create and read MCAP locator samples.

### Changed

- Performance
    - BREAKING: Change embedding model schema in the database. DuckDB users need to re-index their data. PostgreSQL users (Enterprise) are unaffected, the migration is automatic.
    - Speed up cloud storage (S3, GCS, Azure blob) indexing by enabling parallel requests.
    - Speed up cloud image indexing by reading image dimensions in small chunks instead of downloading most of each image.
    - Speed up object embeddings by loading input images in parallel.
    - Speed up the previous and next navigation in the GUI for large datasets.
    - Bump lightly-mundig to 0.1.15; its sampling algorithms are up to 7x faster.

- Python SDK
    - Python SDK: `ImageDataset.add_images_from_path` now accepts `tag_depth > 1` to tag images by several leading directory levels (previously only `tag_depth=1` was supported).
    - Python SDK: COCO and YOLO imports now accept `tag_depth > 1` to tag samples by several leading directory levels.
    - Python SDK (beta): Simplified embedding generator interface. Implement `embedding_space_spec`, returning the new `EmbeddingSpaceSpec` (`space_key`, `dimension`) instead of the former `get_embedding_model_input`.
    - Python SDK: Split a dataset into new sample tags with `DatasetQuery.split()`

### Deprecated

### Removed

- Remove the LightlyEdge classifier export format. Downloading a classifier no longer asks for a
  format and always writes the scikit-learn format, which is the only one LightlyStudio can load.
- Drop the legacy `embedding_model_hash` field from the classifier export format. Classifiers
  exported by older versions can no longer be loaded.

### Fixed

- Distribution plot
    - Numerical metadata distributions in percentage mode now scale each compared tag independently, so bars match the tooltip.
    - Categorical metadata distributions now include aggregated "Other" and "Missing" bars, so percentages are shares of all samples instead of only the values shown.

- Permissions
    - Viewer users can no longer create or delete tags; existing tags remain visible.

- Other
    - Fix requests failing intermittently while the GUI is under load, caused by concurrent access to a shared database session.
    - Hide every bounding box and its annotation counts when all annotation sources are unchecked, instead of showing them all.
    - Keep long-lived PostgreSQL connections alive.
    - Fix a bug where the "Load Classifier (.pkl)" button failed to open the file picker.

- Security
    - Scope export downloads to the collection they were prepared for, so an export key from one collection can no longer be used to download an export prepared for a different collection.

## \[1.0.5\] - 2026-08-14

### Added
- Show indexed categorical metadata values in distribution panel.
- Add the `lightly-studio quickstart` CLI command, which downloads the COCO example dataset and launches the GUI in one step. Pass `--no-browser` to skip opening the browser.
- Export image and video classification annotations to CSV via the GUI and Python SDK.
- Python SDK: Export video frames as image files via `VideoFrameDataset.export().to_image_files()` with support for PNG, JPEG, WEBP, BMP, and TIFF formats. Returns the paths of the created files.
- Google Cloud Storage (GCS) is supported in the LightlyStudio Enterprise version.
- Python SDK: Connect to LightlyStudio Enterprise with a long-lived API key by passing `api_key` to `lightly_studio.connect()` or setting `LIGHTLY_STUDIO_API_KEY`.
- Python SDK: Add support for table parameters in plugins, allowing users to pass multiple rows of input.

### Changed

- Show a busy indicator on save/delete/export/execute buttons while their action is running (caption, tag, operator, evaluation, and export actions).

### Removed

- The ignored `is_numeric` field on sort expressions in the images-list and adjacent-samples
  request bodies. Requests that still send it keep working; it is dropped during validation.
- The `cast_to_float` argument of `OrderByMetadataField`. Top-level numeric fields are now
  detected automatically, so `OrderByMetadataField("score", cast_to_float=True)` becomes
  `OrderByMetadataField("score")`. Nested fields (e.g. `stats.score`) now always sort
  lexicographically.

### Fixed

- Left and right arrow keys no longer navigate between samples while editing text or using an open
  dialog, menu, or listbox.
- Sorting by a numeric metadata field now orders numerically (e.g. `9` before `10`) without
  the caller declaring the field type.
- Tagging by embedding region now correctly limits samples to the selected area.
- Export downloads are no longer blocked by popup blockers.
- Grid annotation overlays now render at tile resolution to bound memory usage for large source images.
- Annotation class names no longer overflow in class selection.
- Autofocus lets users create their first annotation faster.
- Opening a DuckDB database that another lightly_studio process already has open now raises a clear error instead of a raw DuckDB traceback.
- Coloring the 2D embedding plot by annotations or metadata now loads faster, especially for large datasets.
- Changing annotation colors is now smoother and shows a live preview while dragging the color picker.
- Hover previews in the annotations embedding plot now show the relevant image crop and annotation overlay, matching the annotations grid.
- Custom annotation color opacity is now applied to segmentation masks in the detail view. Contributed by @sam-watts.

## \[1.0.4\] - 2026-07-27

### Added

- Python SDK: Allow embedding video frames by adding the `embed_frames` parameter to `VideoDataset.add_videos_from_path` and `VideoDataset.add_videos_from_youtube_vis`.
- Python dataset queries can now filter annotation evaluation results for false positives and false negatives.
- Show numeric metadata values in distribution panel.
- Add a selector for the numeric metadata histogram bin count.
- Introduce button to see expanded distribution for numeric metadata values.
- Add metadata filter chips to the left sidebar
- Display classification annotations in the annotations grid.
- Show a preview image when hovering over the 2d embedding plot.
- Python SDK: `ImageDataset.add_samples_from_coco` and `add_samples_from_yolo` now accept `tag_depth` to tag imported samples by their folder structure, in addition to the split tag.

### Changed

- The left filter panel can now be collapsed entirely to reclaim space for the grid; a "Filters" button in the grid header restores it.
- Image and video opening paths (indexing and embedding) now handle errors consistently: broken files are tolerated and skipped instead of breaking the whole operation.

### Fixed

- Class distribution bar chart: tooltip was clipped when hovering a chart with a single class.
- Long tags shown in the left side menu are truncated.

## \[1.0.3\] - 2026-07-10

### Added

- Python SDK: `limit` parameter on `ImageDataset.add_samples_from*` methods to index only the first N samples of a dataset.
- Python dataset queries now support model evaluation queries on the annotation level.
- View class distribution for image classification.
- Custom embedding models can be registered.

### Changed

- Embedding plot legend is now compact and scrollable, and the WebGPU fallback message is no longer shown.

## \[1.0.2\] - 2026-07-02

### Added

- Annotation classes can now be shown or hidden individually in the grid views using an eye icon toggle in the Annotation Classes sidebar.
- Python SDK: `target_fps` parameter on `VideoDataset.add_videos_from_path` to subsample frames to a
  lower frame rate. Retained frames keep their original frame numbers.
- Sampling in Browser now supports combining multiple strategies (diversity, typicality, similarity, metadata weighting, class balancing) in a single selection.
- Sampling dialog now accepts a percentage input alongside the absolute sample count. Editing either field updates the other based on the current    
filtered sample count.
- Deduplication strategy is available in the Sampling Dialog in the GUI
- Improve confusion matrix usability for large numbers of classes
- Python dataset queries now support classifications, object detections, and segmentation mask annotations.
- Python dataset queries now model evaluation queries on the sample level.
- Improved performance when tagging all samples in the GUI for large datasets.
- Annotation source selection for exports: when multiple annotation collections exist, the export dialog shows a dropdown to choose which collection to export from. The annotation source can also be specified via the Python API using the `annotation_collection_id` parameter.
- All embedding plot legend entries (especially e.g. `Excluded by filters`, `No category`, etc.) can be hidden by clicking on them.
- YOLO object detection export: object detection annotations can now be exported in YOLO format from the GUI export dialog, via the Python API (`dataset.export().to_yolo_object_detections(...)`), and via the export API (`export_format=object_detection_yolo`).
- Object-level (annotation) embeddings: annotations can now be embedded and searched by text or image similarity and visualized in the embedding plot.

## \[1.0.1\] - 2026-06-17

### Added

- Show plugin description and a link to documentation when no plugins are available.
- When sorting the image grid by a numeric field, the field value is now shown as an overlay on each sample.
- Query editor now supports annotation `source` and `confidence` fields in queries.
- Panel toggles (Embeddings, Query, Evaluation) moved to a right-rail icon menu beside the collection grid.
- Python SDK: `annotation_source` parameter on `ImageDataset.add_samples_from*` methods and
  `Sample.add_annotation` / `add_annotations` to import or add annotations to a named source.
- Python SDK: `Annotation.annotation_source` property to read the annotation source name.
- Python SDK: `Sampling.deduplicate` method to select a deduplicated subset based on embedding distance.

### Changed

- The embedding plot legend now reflects the active filter: categories with no
  matching samples are hidden. When there are more values than fit in the
  legend, the least frequent values are merged into a single "Other" category.

### Fixed

- Fixed embedding rendering for users without WebGPU by updating `embedding-atlas` from `0.10.0` to `0.21.0`.
- The query filter is now applied consistently across features that use the image filter, such as the embedding plot, sampling, and select-all.
- Brush tool's `Finish` button gives better visual feedback when an annotation can be finished.

## \[1.0.0\] - 2026-06-05

### Added

- Show confusion matrix in evaluation results for classification.
- Enable picker for annotation source menu
- Embedding plot: added a "No coloring" option to the "Color by" dropdown to disable coloring.
- Show ground truth and prediction annotation sources in run details panel
- Image details view: annotations are now grouped by annotation source.
- Image details view: annotation source visibility can be toggled.
- Image details view: pick the target annotation source for new annotations from an on-canvas selector.

### Changed

- Header menu: show collection name in Annotations entries
- Embedding plot coloring now supports multiple categories per sample, resolving issues with toggling visibility of categories in the legend.
- Made annotation and plot colors more distinguishable.
- General UI improvements.

### Fixed

- Embedding plot: when a coloring has more categories than the legend can display, the extra
  categories are now grouped into an "Other" entry instead of exceeding the available legend slots.
- Grid top bar no longer overflows its container or covers the grid when a side panel is open;
  it now shrinks with the available width and wraps onto a second line when too narrow.
- Fixed operations on large datasets (more than ~65,535 samples) failing on PostgreSQL with
  `number of parameters must be between 0 and 65535`.
- Fixed cascaded delete for annotations linked by calculated metrics.
- Grid annotation source selection now persists when navigating to image details and back.

## \[1.0.0rc1\] - 2026-05-28

### Added

- Sample selection respects the current image or video filters.
- Added sort-by support via GUI.
- Added similarity selection option.
- Show confusion matrix in evaluation results for object detection.
- Added option to select annotation source for class balancing.
- Added query editor for advanced filtering with custom queries.
- Added Model Evaluation:
    - Users can manage annotations from different sources, e.g. ground truth and predictions.
    - Users can evaluate per sample metrics for object detection, classification and semantic segmentation
    - Users can sort the image grid by the sample metrics: finding errors quickly.
    - Users can display confusion matrix to find error patterns.

### Changed

- Renamed the annotation class field `label` to `class_name` across the Python SDK and query language. Breaking change.
- Renamed the `collection_name` and `name` arguments to `annotation_source`. Breaking change.
- Renamed selection to sampling. Breaking change.

### Fixed

- Fixed hovering over breadcrumb links on detail pages (annotations, video frames) triggering unwanted navigation.

## \[0.4.14\] - 2026-05-18

### Added

- Added `ImageDataset.add_annotations_from_coco`, `add_annotations_from_yolo`, and `add_annotations_from_labelformat` methods to attach annotations to images already in the dataset. Re-using the same `annotation_source` appends; a new `annotation_source` creates a new annotation source. Enables ingesting ground truth and predictions from multiple sources side-by-side.
- Added `lt_train_script` to the Python API (`lightly_studio.lt_train_script`) to generate a LightlyTrain object detection script from split tags. The helper exports train/val COCO annotation files via `dataset.export(...).to_coco_object_detections(...)` and writes `train_object_detection.py` with the exported paths.
- Image samples can be sorted in the grid using image attributes and metadata.
- Added drag-and-drop from the image grid into the image search area.
- Added a select-all button to select all grid items matching the active filters.
- Added `Cmd+A` / `Ctrl+A` keyboard shortcut to select all samples matching the current filters in grid views (images, videos, video frames, annotations).
- Added API endpoints to fetch only sample IDs with optional filters for images, video frames, and annotations (used by the select-all keyboard shortcut).


### Changed

- Refactored annotation mask rendering to use a shared web worker pool instead of spawning one worker per canvas.
- Few-shot classifier predictions now land in an annotation collection named after the classifier instead of the generic `annotation` collection, so multi-prediction views can distinguish classifiers. Rerunning a classifier reuses the same collection.
- Removed the license key requirement for sampling.


## \[0.4.13\] - 2026-04-21

### Added

- Added a floating selection panel to grid pages.
- Tags can be created and assigned directly from the sample and annotation detail view.
- Tags can be created and assigned directly from the side panel in the grid view.
- Tags can be renamed directly from the side panel in the grid view.
- Tags can be deleted from the side panel in the grid view.
- Show Embedding Plot selection as a filter item in the left panel.
- Added thumbnail quality setting in the Settings dialog. Enable "High Quality Thumbnails" to load compressed JPEG thumbnails in grid views, reducing bandwidth for large datasets.
- Added `Dataset.update_metadata` method to update metadata of multiple samples at once.
- Exposed Pascal VOC segmentation export from the Python interface.
- Added cloud storage support for Pascal VOC semantic segmentation annotations.

### Changed

 - Embedding plot shows only 2 categories `Filtered` and `Not Filtered`.

### Fixed

- Fixed annotation editing UX in sample details by showing a Saving indicator while changes are persisted.


## \[0.4.12\] - 2026-04-01

### Added

- Added tooltips to features in annotation items in the right panel to improve usability.
- Added keyboard navigation (Space + W/A/S/D) for moving within the zoomable image container.
- Added instance segmentation export to COCO in the GUI.
- Added semantic segmentation export to PASCAL VOC in the GUI.
- Added instance segmentation export to YouTube-VIS in the GUI.
- Added scopes to operators: now operators are tied to certain scopes and also retrieve filters. This enables to execute operators on specific collections, with specific filters, or even on individual samples.
- Added `ImageSample.add_annotations` method, as well as `VideoSample.add_annotations`.
- Added `ImageSample.add_captions` method, as well as `VideoSample.add_captions`.
- Added `SampleMetadata.update` method, allowing batch metadata updates of samples.
- Added support for Python 3.14.
- Added `lightly-studio` command line command. Use `lightly-studio gui` to start the GUI.

### Changed

- Smarter font loading reduces initial download from 500kB to 150kB
- Reduced grid page size to 32 items to improve grid view performance.
- Added DatasetTable to the database model, databases from previous versions are incompatible with this one.
- Improved the documentation structure.

### Fixed

- Speedup frontend by eliminating two redundant initial video list requests.
- Fixed semantic text search in image and video grids so editing an active query no longer resets or clears the search unexpectedly.
- Fixed tag creation dialog layout so long tag lists stay scrollable instead of expanding the modal.
- Improved video details playback so annotation overlays update more smoothly under higher browser latency.
- Fixed video details playback stopping one frame before the end.

## \[0.4.11\] - 2026-03-10

### Added

- Added option to customize the semantic segmentation keyboard shortcut in the settings dialog.
- Operators lifecycle management: operators now have `startup` and `shutdown` methods, which be default pass. The new methods can be used for example to start and stop inference server.

### Changed

- Improved semantic segmentation loading performance in the GUI.

### Fixed

- Navigation menu immediately updates to display the Captions page when the first caption is added.

## \[0.4.10\] - 2026-03-09

### Added

- `Dataset.export()` now supports instance segmentation export to COCO using `to_coco_instance_segmentations()`.
- Added keyboard shortcuts: to switch between the brush and eraser; to adjust the brush size.

### Changed

- Replaced grid size slider icons with clickable `+` / `−` buttons for zooming in and out.
- Restructured the navigation menu to follow the dataset structure. This makes the menu work with group datasets.
- Disable annotation class text rendering in the detail view by default (can be changed in settings).

### Fixed

- Fixed crosshair helper lines in annotation draw mode so vertical and horizontal lines remain the same thickness when zooming.
- Settings dialog is now scrollable on small screens.
- Added `✕` button to clear an active text search, matching the existing image search behavior.
- Fixed "Annotation updated successfully" toast appearing when clicking a bounding box without moving or resizing it.
- Improved deletion UX in sample details and captions list views: replaced confirmation popups with immediate deletion and Ctrl+Z undo support.
- Fixed grid not scrolling to the top when text search results are returned from cache.
- Fixed performance issues where annotations lagged behind the video.
- Fixed concurrency issue on video datasets.

## \[0.4.9\] - 2026-02-27

### Added

- Semantic segmentation labeling support:
    - Load semantic segmentation from Pascal VOC format
    - Visualize and label semantic segmentation in the GUI
- Object tracking support:
    - Loading videos with object track annotations from youtube-vis format via `dataset.add_videos_from_youtube_vis`.
    - Visualize object track-IDs in the GUI (available for object detection and instance segmentation).
- Hotkeys: 
    - Added `Escape` shortcut support in the embedding plot to clear the current selection.
    - Added Shift+click range selection in grid views.
- Added cloud storage support for COCO object detection and instance segmentation annotations.
- Add “View Video” button in the frame details view to open video details for the selected frame.
- Example script for LightlyTrain training and inference plugins.

### Changed

- Selection now resets when switching between grid views, while filters persist.
- Embedding model weights are now saved to the user cache by default. The cache dir can be changed via `LIGHTLY_STUDIO_MODEL_CACHE_DIR`.

### Removed

- Removed Python 3.8 support.
- Removed the redundant `Hide Embeddings` button from the toolbar when the embedding plot is open (the `✕` close control remains in the plot panel).
- Removed unused `MetadataFilters` component in favor of `CombinedMetadataDimensionsFilters`.

### Fixed

- Fixed right-click `Copy image` in grid and detail views to copy images from the GUI.
- Improved image sample listing performance (up to 3x faster) by optimizing ORM loading.
- Fixed annotation details mask editing to keep focus stable.
- Fixed embedding plot UI stability and improved legend/control layout for narrow windows.
- Fixed instance-segmentation brush/eraser edits occasionally being applied to the wrong sample after navigating between samples.
- Fixed sample-details navigation so keyboard and button navigation keep active tool behavior deterministic across samples.
- Fixed embedding plot selection UX so rectangle/lasso overlays disappear after selection while selected samples remain highlighted.
- Fixed embedding plot so old selections are cleared when you change other filters, keeping the grid and plot in sync.
- Fixed outdated `VideoDataset` import path in README and docs quickstart examples.
- Fixed caption creation UX in edit mode: clicking `+` now opens a focused input draft, captions are created only on explicit save/Enter, and spaces in the draft input are handled correctly.
- Fixed metadata float filter sliders to avoid max-value truncation and reduced UI slowdowns for large numeric ranges by capping slider tick density.
- Fixed auto-refresh side panel after annotation changes.
- Fixed video frame slider not updating current frame when dragging.

## \[0.4.8\] - 2026-02-11

### Added

- Editing of segmentation masks and deletion of annotations in the details view.
- Customizable toolbar shortcuts.
- GUI (Video):
    - Visualize video embeddings in the embedding plot.
    - Auto Selection for videos.
    - Video can be played/paused by space bar.
- Python Interface:
    - Group samples can be loaded in Python UI.
    - Semantic segmentation annotations can be loaded in Python UI (e.g. with `add_samples_from_pascal_voc_segmentations`).
    - Annotation Python UI: add/delete an annotation (`Sample.add_annotation()`, `Sample.delete_annotation()`), create `CreateInstanceSegmentation` and `CreateSemanticSegmentation` using `from_binary_mask()` or `from_rle_mask()`


### Changed

- Embedding plot doesn't require a license key anymore.
- Improved segmentation mask drawing performance.
- Improved caption support for videos:
    - Preview video when hover-over in caption grid view,
    - Caption preview in video grid view.

### Fixed

- Fixed Brush and eraser tools for segmentation masks to draw smooth strokes and stop reliably on mouse release.
- Fixed tag removal bug in sample detail views.
- Fixed interrupted checkpoint download that yielded a corrupted file.

## \[0.4.7\] - 2026-01-19

### Added
- Added `VideoDataset` class.
- Added Captions support for videos.
- Allow creating tags from all samples matching the current filters when no samples are explicitly selected.
- Added notebook/Colab support and usage snippet to the docs.
- Added image similarity search via drag-and-drop, file upload, or clipboard paste.
- Added similarity score display for images and videos when using embedding-based search.
- Added `VideoSampleField` for querying video datasets. `VideoDataset.query()` now works.
- Added helper functions and a tutorial on running Python and the GUI in parallel.
- Added image sample loader from Lightly prediction format.
- Added image classification editing: users can now add, remove, and modify image classification.
- Added support for creating and editing instance segmentation via GUI.
- Users can read annotations via Python using the new `annotations` property on all sample classes: `ImageSample` and `VideoSample`.
- Added a toolbar for creating and editing annotations.
- Added video hover playback in the captions view.
- Enabled spacebar to play/pause video in the video details view.
- Updated video grid view to display the first caption when available.

### Changed

- Renamed `Dataset` to `Collection` in the internal code.
- Migrated `DatasetQuery.export()` to `Dataset.export()`.
- Reduced the package size by using `opencv-python-headless`.
- `AnnotationLabelTable` is now linked to a dataset.
- `lightly_studio.Dataset` class has been renamed to `lightly_studio.ImageDataset`.
- Renamed `SampleField` to `ImageSampleField`.
- Allow resizing and adjusting a bbox immediately after it is drawn instead of starting a new bbox.
- Improved erase mode by making masks more transparent while erasing to simplify mask corrections.

### Fixed
- Fixed a startup problem when IPv6 is not enabled.

## \[0.4.6\] - 2025-12-16

### Added

- Added metadata section to video and video frame details.
- Added tag support for videos and video frames in the GUI.
- Introduced navigation between video details.
- Enabled video and video frames filtering.
- Added text search for videos.
- Added plugins: This is the initial version for plugins. It supports the execution of operators.
- Added cloud storage support for video frames.
- Added export for image captions.
- Added semantic search by adding perception encoder core as embeddings model.
- Added `VideoSample` class.

### Changed

- Renamed `lightly_studio.core.sample.Sample` to `ImageSample`.

## \[0.4.5\] - 2025-12-02

### Added

- Added reading and updating of captions to the `Sample` class.
- Added export functionality for image datasets with captions to the python `Dataset` class interface.
- Added keyboard shortcut support for toggling annotation edit mode.
- Added sliders to adjust brightness and contrast for more accurate labeling.
- Added version info to the footer.

### Changed

- Improved the undo functionality. Works now in more views and one can undo the creation and deletion of annotations.
- Reduced the minimum size of bounding box creation from 10px side length to 4px.
- Print server errors to the console.
- Header actions (classifier, selection, export, settings) are grouped into a menu.

### Fixed

- Fixed an issue with wrongly displayed annotations grid view in the presence of classification annotation type.
- Fixed video sample type in examples in readme and docs.
- Fixed a problem with listing all items on scroll in samples and annotations grid views.
- Fixed an image size reading issue for some JPEG formats.

## \[0.4.4\] - 2025-11-26

### Added

- Added video support. A video dataset can be loaded from a local folder and inspected in the GUI.
- Added video annotation support to the GUI. Video annotations can be currently loaded and exported only manually.
- Renamed `Dataset.add_samples_from_path` to `Dataset.add_images_from_path`.
- Added class balancing with a uniform or the input distribution as target. These options can be set for the `AnnotationClassBalancingStrategy`.
- Added download_example_dataset utility function to simplify the quickstart experience by removing the need for git clone.
- Added `tag_depth` parameter to `Dataset.add_samples_from_path` to automatically create tags from subdirectory names.
- Added labeling support for captions: Add/delete/edit captions from the GUI
- Added similarity metadata calculation to `Dataset`.

### Changed

- Renamed the `distribution` field of `AnnotationClassBalancingStrategy` to `target_distribution`.
- Display multiple captions per image in the Captions view.

### Fixed

- Support pyav >= v14 by removing the deprecated `av.AVError` import.

## \[0.4.3\] - 2025-11-13

### Added

- Added class balancing with a uniform or the input distribution as target. These options can be set for the `AnnotationClassBalancingStrategy`.
- Added `annotation_balancing` convenience method to the `Selection` interface to simplify class balancing selections.

### Fixed

- Fixed installation issue with Python 3.13: Properly declare package compatibility in pyproject.toml.

## \[0.4.2\] - 2025-11-11

### Added

- Added new selection strategy: `AnnotationClassBalancingStrategy`.
- Support for Python 3.13.
- Display captions within Sample Details.
- Added more detailed setup instructions to CONTRIBUTION.md
- Added a detailed section about cloud support to the docs.

### Changed

- Changed the grid slider to define how many items will appear per row.
- Auto-scroll to the selected annotation in the sample details side panel.

### Fixed

- Fixed issue when embedding plot wasn't updating after changing filters.
- Prevent duplicated annotation labels: Fixed an issue that occurred when adding samples from yolo using multiple splits.
- Added `requests` as an explicit dependency to prevent potential errors during embedding model download.
- Embedding generation RAM usage fixed by using `np.ndarray`.

## \[0.4.1\] - 2025-10-27

### Added

- Added a footer with useful links and information about filtered and total annotations or samples.
- Improved class docstrings for the most important user-facing classes.
- Added `Annotation` tags section within the Annotation Details.
- Added undoable action for editing annotations on the sample details.
- Allowed users to remove `Annotation` tags from the Annotation Details.

### Changed
- Updated button text to "View sample" in annotation details panel for better clarity.
- Pressing Escape while adding an annotation now cancels add-annotation mode.
- Improved the navbar to display button titles on hover and removed button text on small screens.
- Samples are now ordered by their filenames in the GUI.
- Introduce button to reset viewport changes for embedding plot.
- Improve UX for label picker when adding labels.

### Removed

- Branding link from the `Embedding View`s status bar

## \[0.4.0\] - 2025-10-21

### Added
- Public LightlyStudio release
