# STU-237: Evaluate segmentation with polygon annotations

## Why

Segmentation evaluation compares masks only. A source with polygons fails with "Polygon
annotations are not yet supported". That includes most COCO segmentation sources, because COCO
stores single objects as polygons (RLE segmentations import as masks and pass). So users
cannot evaluate a model when either side is polygons. The common case is polygon ground truth
with mask predictions.

## Goal

Instance and semantic segmentation evaluation accept polygons on either side, in any mix with
masks, in the SDK and the GUI. A polygon's IoU matches COCOeval (pycocotools) within reason.

Out of scope:

- Segmentation average precision. Only object detection has AP today.
- Crowd regions. Studio's COCO import drops `iscrowd`, so crowd masks count as normal ground
  truth.
- Polygon holes. Polygons have none.
- Faster mask IoU. Comparing full-image masks costs more than rasterizing.
- Polygon-to-mask export. It can reuse the labelformat function later.
- Type checks in recompute. Recompute drops types added to a source after the run. Fixing that
  changes recompute for every task.

## Approach

Rasterize each polygon to a mask in memory, as COCOeval does, then reuse the existing mask IoU
and matching code. Masks are not stored.

The rasterizer is done: `multipolygon_to_mask` in labelformat (#109, on main, not released). A
pixel is inside if its center is inside the polygon. Against pycocotools the mean IoU is 0.98.
Objects under about 2 px wide can differ, because pycocotools rounds to 1/5 px. PIL, porting
pycocotools, and a copy in studio were rejected in labelformat's design
(`.superpowers/specs/2026-12-10-multipolygon-to-mask-design.md` there).

## Backend

- **Labelformat:** pin commit `95ba62e`. The bump changes nothing else in studio: the changed
  Pascal VOC writer and `mask_to_multipolygon` are not used for polygons in studio. The next
  studio release needs a labelformat release first: the release check rejects a git pin.
- **Validation:** a task's expected type becomes a set: masks and polygons for segmentation, one
  type for the others. The "not yet supported" error goes. Object detection validation
  (`run_validation.py`) uses the same lookup and must keep working.
- **Fetching:** a new run and recompute both fetch every expected type. Recompute skips polygons
  today without an error. Reword its TODO to cover only the missing type checks.
  - A run recomputed before this change left out polygons that were added to its sources later,
    yet shows as current. We do not mark such runs stale: they are rare. The changelog asks
    users to run segmentation evaluation again if their sources have polygons.
- **Decoding:** both segmentation metrics turn a stored polygon into an image-size mask with
  `multipolygon_to_mask`. Mask decoding, IoU and matching stay as they are. The function rejects
  vertices beyond ±1e9, which studio accepts, so such a polygon fails the run. We accept this: no
  real annotation has such coordinates.
- **Empty masks:** an off-image polygon, or a sub-pixel one that contains no pixel center,
  gives an empty mask.
  - Instance segmentation and semantic classes need no change. An empty instance mask has IoU 0
    with everything. A semantic class that is empty on both sides is dropped already.
  - The matcher pairs IoU 0 at `iou_threshold=0`, for boxes and masks today. Fix it before
    polygon support, so a pair with IoU 0 never matches and an off-image ground truth stays an FN.
  - A semantic sample with no class left raises today and stops the whole run. Polygons make this
    reachable, and a covered sample with no annotations hits it already. Instead, the sample gets
    no `miou` and the run goes on, for a new run and recompute. Log one warning per run with the
    number of skipped samples, not one per sample, since a dataset can have many.
- **Docs and changelog:** the evaluation docs say masks, polygons, or a mix. The changelog:
  segmentation evaluation accepts polygons, including COCO polygon sources, and semantic
  segmentation no longer fails on a sample with nothing to score. It also asks users to run
  segmentation evaluation again if their sources have polygons.

## GUI

- **Dialog:** "Trigger evaluation" lists a source only if all its types match the task's one
  expected type. Make it a set with `polygon` for segmentation, so polygon and mixed sources,
  such as most COCO imports, appear.
- **Fill:** the GUI fills all parts of a polygon as one `nonzero` path, so a self-crossing part
  can show areas that evaluation leaves out. Instead, fill each part as its own `evenodd` path,
  everywhere a polygon is filled: SVG view, canvas grids, edit layer, and a new polygon before
  it is saved.
  - Overlapping parts stack their semi-transparent fills and look darker. We accept this:
    overlaps are rare, and an exact fill needs group opacity in SVG and an offscreen canvas per
    polygon in the grids.

## Checks

- **Backend tests**, with IoUs worked out by hand:
  - Both segmentation tasks: polygon ground truth with mask predictions, polygons on both sides,
    mixed sources.
  - Validation accepts polygons for segmentation and still rejects other types.
  - Recompute scores polygons.
  - Decoding: overlapping parts are unioned, not XORed; a sub-pixel polygon is empty or fills
    one pixel, depending on whether it contains a pixel center.
  - A semantic sample with nothing to score gets no `miou` and one warning is logged, for a new
    run and recompute.
- **GUI tests:** the dialog lists polygon and mixed sources. A self-crossing part, such as a
  pentagram whose center `nonzero` would fill, is drawn with `evenodd`, one path per part, in SVG
  and canvas.
- **Manual COCOeval check, once:** on a small COCO subset without crowd annotations, compare
  each image's IoU matrix with pycocotools' `maskUtils.iou`. Not TP/FP/FN: the matchers break
  ties differently and COCOeval caps predictions per image. Compare only pairs with nonzero IoU
  on either side, since zero pairs hide errors in a mean. Report the mean and max difference and
  the sizes of the outlier objects. Put the script and results in the PR description.

## Left to the builder

- The shape of the expected-type change in validation and in the resolver call.
- How the two metrics share polygon decoding.
- The COCO subset for the manual check.
