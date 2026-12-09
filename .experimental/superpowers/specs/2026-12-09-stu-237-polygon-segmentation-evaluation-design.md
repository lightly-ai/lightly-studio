# STU-237: Evaluate segmentation with polygon annotations

## Why

Segmentation evaluation compares masks only. Since STU-165, a source with polygons fails with
"Polygon annotations are not yet supported for … evaluation." This includes every COCO
segmentation source. So users cannot evaluate a model when the ground truth or the predictions
are polygons. The common case is polygon ground truth with mask predictions.

## Goal

Instance and semantic segmentation evaluation accept polygons on either side, in any mix with
masks, in the SDK and the GUI. A polygon's IoU matches COCOeval (pycocotools) within reason.

Out of scope:

- Segmentation average precision. Only object detection has AP today.
- Crowd regions. The COCO import drops `iscrowd`, so crowd masks count as normal ground truth.
- Polygon holes. Polygons have none.
- Faster mask IoU. Comparing full-image masks per pair costs more than rasterizing.
- Polygon-to-mask export in studio. It can reuse the new function later.
- Type checks in recompute. Recompute does not check annotation types as a new run does, so it
  drops types added to a source after the run. Fixing that changes recompute for every task.

## Approach

Rasterize each polygon to a mask in memory, then reuse the existing mask IoU and matching code,
as COCOeval does. Masks are not stored.

**Where the rasterizer lives: a public function in labelformat.** Labelformat's Pascal VOC writer
has a private PIL rasterizer. We replace it with a public function, used by the writer and by
studio. Alternatives:

- Import the private function. Breaks without warning on a rename.
- A copy in studio. Duplicate code, and studio evaluation already uses labelformat classes.

**Which rule: a pixel is inside if its center is inside the polygon.** This is what pycocotools
does, minus its rounding to 1/5 px. On 300 random polygons, the mean IoU against pycocotools was
0.98. Alternatives:

- PIL, as labelformat does now: mean IoU 0.90, and 0.46 to 0.80 on 6 to 20 px objects, because
  PIL includes the border pixels.
- Port pycocotools' C code, or depend on pycocotools: exact, but more code or a compiled
  dependency, for little gain.

The new rule replaces PIL, with no parameter or second function. No known user needs the old
pixels, and a choice nobody asks for is more code to test.

## Design

### labelformat

```python
def multipolygon_to_mask(
    multipolygon: MultiPolygon, width: int, height: int
) -> NDArray[np.bool_]:
```

In `mask_utils.py`, next to `mask_to_multipolygon`. Returns a `(height, width)` mask.

- Pixel `(row, col)` is inside a part if `(col + 0.5, row + 0.5)` is inside it.
- A center exactly on an edge is outside on a left or top edge, inside on a right or bottom
  edge, as in pycocotools. Half-pixel vertices are common, and the opposite rule would shift
  their masks by one pixel (IoU 0.39 for a 4×4 square). Parts sharing an edge never both claim
  a pixel, and none is lost.
- Within a part: even-odd rule, as pycocotools. A point is inside if a ray from it crosses the
  outline an odd number of times. This matters only for an outline that crosses itself.
- Across parts: union, as pycocotools.
- Vertices outside the image are allowed. Pixels outside are dropped.
- A part with fewer than 3 vertices raises `ValueError`, as today.
- numpy only. Each edge checks only the pixel columns it spans, so the work grows with the
  outline length. (A quick version that checked all columns took 0.08 ms for 10 vertices and
  3.7 ms for 200 on a 1920×1080 image. PIL takes 0.2 to 0.4 ms.)

The Pascal VOC writer uses it. Its polygon masks shrink by about one border pixel, which the
labelformat changelog notes. Then release labelformat and raise studio's pin.

**Known difference from pycocotools.** pycocotools rounds vertices and crossings to 1/5 px, so
objects under about 2 px wide can differ: a sliver can get no pixels here and one pixel in COCO,
which turns an IoU of 1 into 0. We accept this.

**For a later labelformat design.** `mask_to_multipolygon`, used by the mask-pair importer, has
two bugs that show under this rule. It lists every outline twice, and under even-odd the two
copies cancel to an empty mask. It also puts vertices on pixel indices, not pixel edges, so a
4×4 square comes back as 3×3. Studio evaluation does not use it.

### Studio

- **Validation:** segmentation tasks accept masks and polygons in any mix. The expected type of
  a task becomes a set: `{SEGMENTATION_MASK, POLYGON}` for segmentation, one type for the other
  tasks. The "not yet supported" error goes.
- **Fetching:** a new run and recompute both fetch every expected type, with mask and polygon
  details loaded. Today recompute skips polygons without an error. Reword its TODO to cover only
  the missing type checks.
- **Decoding:** both segmentation metrics turn a stored polygon into a `MultiPolygon`, then into
  an image-size mask with the labelformat function. Mask decoding, IoU and matching stay as
  they are.
- **Empty masks:** a sub-pixel or off-image polygon gives an empty mask. Today a semantic sample
  with no foreground on either side fails the whole run, and stored empty masks can do that
  already. Instead, the sample gets no `miou` and the run goes on. Instance segmentation needs
  no change: an empty mask has IoU 0 with everything, like a mask that does not overlap.
- **GUI dialog:** the "Trigger evaluation" dialog lists a source only if all its types equal one
  expected type, `segmentation_mask` for segmentation. Make that a set with `polygon` too, so
  polygon, mixed and COCO sources appear.
- **GUI fill:** the GUI fills all parts of a polygon as one `nonzero` path (STU-271), so a
  self-crossing part can show areas that evaluation leaves out. Instead, fill each part as its
  own `evenodd` path, everywhere a polygon is filled: the SVG view, the canvas grids, the edit
  layer, and a new polygon before it is saved.
  - Where parts overlap, their semi-transparent fills stack and look darker. We accept this:
    overlaps are rare, and an exact fill needs group opacity in SVG and an offscreen canvas per
    polygon in the grids.
  - The dialog and fill changes go in one GUI PR.
- **Changelog:** segmentation evaluation accepts polygons, including COCO segmentation sources.

## Checks

- **labelformat tests** compare full expected masks, not pixel counts, because masks with the
  same count can differ. Cases: rectangle, triangle, partly outside the image, overlapping parts,
  parts sharing an edge, self-crossing part, half-pixel vertices, diagonal edge through pixel
  centers, reversed direction, repeated vertices, a closed ring, and a sub-pixel sliver (the
  known difference). Some expected masks come from pycocotools once and are written into the
  test, so tests do not need it. Plus a Pascal VOC writer test with a polygon.
- **Studio tests:** both segmentation tasks with polygon ground truth and mask predictions,
  polygons on both sides, and mixed sources, with IoUs worked out by hand. Validation accepts
  polygons. Recompute handles polygons. A semantic run with an empty-mask sample finishes, for a
  new run and recompute. The dialog lists polygon and mixed sources. A self-crossing part is
  drawn with `evenodd` in SVG and canvas.
- **Manual COCOeval check, once:** on a small COCO subset without crowd annotations, compare
  each image's IoU matrix (all predictions × ground truths) with pycocotools' `maskUtils.iou`.
  Not TP/FP/FN: the matchers break ties differently and COCOeval caps predictions per image, so
  counts can differ for reasons other than rasterizing. Put the script and results in the PR
  description.

## Left to the builder

- How to vectorize the rasterizer, as long as the work grows with the outline length.
- How to shape the expected-type change in validation, and how the two metrics share polygon
  decoding.
- The COCO subset for the manual check.
