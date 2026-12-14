# STU-237 Polygon Segmentation Evaluation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Instance and semantic segmentation evaluation accept polygons on either side, in any mix with masks, in the SDK and the GUI.

**Architecture:** Each task maps to a set of expected annotation types. The annotation resolver fetches several types at once. One shared decoder turns a stored mask (RLE) or polygon (`labelformat.mask_utils.multipolygon_to_mask`) into an image-size boolean mask; both segmentation metrics use it and keep their IoU and matching code. The GUI dialog uses the same type sets, and polygon fills switch to one `evenodd` path per part.

**Tech Stack:** Python, SQLModel, numpy, labelformat; SvelteKit, TypeScript, vitest.

**Spec:** `.experimental/superpowers/specs/2026-12-11-stu-237-polygon-segmentation-evaluation-design.md`

## Global Constraints

- Labelformat: pin `labelformat @ git+https://github.com/lightly-ai/labelformat.git@95ba62e`. The release check (`check_labelformat_pin`) rejects a git pin, so a labelformat release must replace it before the next studio release (see PR Plan).
- Masks are not stored. Polygons are rasterized in memory per run.
- Segmentation tasks expect `{segmentation_mask, polygon}`; object detection `{object_detection}`; classification `{classification}`.
- The "Polygon annotations are not yet supported" error is removed.
- Semantic samples with nothing to score: no `miou` row, the run goes on, one warning per run with the count.
- Load the skills from `AGENTS.md` before editing: python-guide, backend-guide, clean-code for Python; frontend-guide, clean-code for the view; changelog for `CHANGELOG.md`; glossary for docs text.
- Backend commands run from `lightly_studio/`; frontend commands from `lightly_studio_view/`.
- Frontend: run only the affected vitest files, never the full suite or `make test`.
- Commit steps give the commit message. Commit only after the user has seen the diff and approved it.

## Review Focus

1. A polygon partly outside the image: only the in-image pixels count. Test in Task 5 (`test_decode_binary_mask__clips_polygon_to_image`).
2. A polygon fully off the image: empty mask, the instance GT becomes an FN, no crash, also at `iou_threshold=0`. Tests in Task 5 (`..._off_image_polygon_is_empty`, `test_instance_segmentation_evaluation__off_image_polygon_is_fn`) and Task 10.
3. A semantic sample whose only annotations are off-image polygons: skipped with the warning, not a crash. Test in Task 5 (`test_segmentation_evaluation__skips_sample_with_only_empty_polygons`).
4. Object detection validation (`dataset.validate_annotations()`) on a source with polygons still raises. Test in Task 4 (`test_validate_object_detection__raises_on_polygon_source`).
5. The GUI dialog hides a polygon source for object detection and classification. Test in Task 7.

## PR Plan

Estimates count added non-test lines as the diff shows them: changed lines, docstrings, imports, and lines that ruff or prettier wraps count; lock files, deleted lines, and tests do not.

| PR | Branch | Base | Tasks | Est. LOC |
|----|--------|------|-------|----------|
| 1 `docs: spec and plan for polygon segmentation evaluation` | `michal-stu-237-1-polygon-segmentation-evaluation-spec` | `main` | spec + this plan | ~345 |
| 2 `fix: skip empty semantic samples and never match zero-IoU pairs` | `michal-stu-237-2-segmentation-evaluation-fixes` | PR 1 | 1, 10 | ~25 |
| 3 `refactor: share segmentation mask decoding between metrics` | `michal-stu-237-3-segmentation-mask-decoding` | PR 2 | 2 | ~65 |
| 4 `feat: evaluate segmentation with polygon annotations` | `michal-stu-237-4-polygon-segmentation-evaluation` | PR 3 | 3, 4, 5, 6, 7 | ~120 |
| 5 `fix: fill polygon parts with evenodd as evaluation does` | `michal-stu-237-5-polygon-evenodd-fill` | PR 1 | 8 | ~65 |

- **PR 1:** the spec and plan only, so reviewers agree on the design before code. Create the branch from the current `michal-stu-237-polygon-segmentation-evaluation-spec` work. It is over the 215-line guardrail, and a smaller split does not help: the plan alone is about 240 lines. Say in the description that the PR is the design and needs a human review anyway.
- **PR 2** goes before polygon support, so an off-image polygon never stops a semantic run and is an FN at every threshold. Its tests use boxes, masks and samples with no annotations only.
- **PR 3:** decoder module ~55 (module docstring, imports, function docstring, RLE branch, shape check), metric call sites ~10. No behavior change, so the existing metric tests pass unchanged. A separate PR because the guidelines keep a refactor out of a behavior change; it also leaves PR 4 room for the unplanned lines that review rounds add. Stacked on PR 2 because both change `semantic_segmentation_metric.py`.
- **PR 4:** pin 1, resolver ~15 (signature, docstring, filter, eager loads), validators ~40 (type-set map, renamed lookup, error message, docstrings), callers and recompute TODO ~12, polygon branch ~15 (imports, branch, docstring), docs and changelog ~12, dialog ~10. About 105; budget ~120 for wrapping and error-message details. Task 9's results go in its description.
- **PR 5:** `SampleAnnotationPolygon` group and per-part paths ~25, canvas loop ~12, `polygonPartToSvgPath` ~10, edit and draw layers ~4, moved type and constant plus updated imports ~14. It does not depend on PRs 2–4.
- Before each push, run `cd fast_track && GUARDRAILS=diff-size make run-guardrails BASE_REF=<base branch>`.
- **Before the next studio release:** release labelformat with `multipolygon_to_mask`, then replace the git pin with `"labelformat>=<that version>"` and run `uv lock`, in a `chore:` PR on `main`.

---

### Task 1: Skip semantic samples with nothing to score

**Files:**
- Modify: `lightly_studio/src/lightly_studio/evaluation/semantic_segmentation_metric.py`
- Modify: `CHANGELOG.md`
- Test: `lightly_studio/tests/evaluation/test_image_dataset_evaluate.py`, `lightly_studio/tests/services/evaluation_service/test_recompute_evaluation_run.py`

**Interfaces:**
- Produces: `create_and_persist_semantic_segmentation_metrics_per_sample` no longer raises for an empty `class_ious`; it logs once via a module `logger = logging.getLogger(__name__)`.

- [ ] **Step 1: Write the failing tests** (use `caplog` at `WARNING`; cover samples with `annotation_collection_coverage_resolver.add_many` on both `gt` and `pred` collections):
  - `test_segmentation_evaluation__skips_samples_with_nothing_to_score`: image A scored as in `test_segmentation_evaluation`; images B and C covered, no annotations. Force one sample per batch so the test catches a warning logged inside the batch loop: `monkeypatch.setattr(batching, "batched", functools.partial(batching.batched, batch_size=1))` (patching `DEFAULT_BATCH_SIZE` does not work, because `batched` binds its default at definition). Expect one `miou` row (image A) and exactly one warning record containing `"2"`.
  - `test_recompute_evaluation_run__semantic_segmentation_skips_empty_samples` (follow `test_recompute_evaluation_run__instance_segmentation`): image A with the masks of `test_segmentation_evaluation`, plus a covered image B with no annotations → after recompute one `miou` row, `approx(1.0)`, and one warning containing `"1"`. The initial run warns too: call `caplog.clear()` right before the recompute.
- [ ] **Step 2:** Run those tests. Expected: FAIL with "expected at least one class mask".
- [ ] **Step 3: Implement:** count samples with empty `class_ious` and `continue`; after the batch loop, if the count is above 0: `logger.warning("Semantic segmentation evaluation skipped %d samples with nothing to score.", skipped_count)`. Update the docstring `Raises:` (only the missing-image case remains).
- [ ] **Step 4:** Run `uv run pytest tests/evaluation tests/services/evaluation_service -q`. Expected: PASS.
- [ ] **Step 5:** Changelog, `### Fixed`: "Semantic segmentation evaluation no longer fails on a sample with nothing to score. The sample gets no mIoU." Run `make static-checks`, then commit `fix: skip semantic segmentation samples with nothing to score`.

### Task 2: Share mask decoding between the metrics

**Files:**
- Create: `lightly_studio/src/lightly_studio/evaluation/segmentation_mask_decoding.py`
- Modify: `lightly_studio/src/lightly_studio/evaluation/instance_segmentation_metric.py` (`_to_instance_masks`)
- Modify: `lightly_studio/src/lightly_studio/evaluation/semantic_segmentation_metric.py` (`_class_masks_from_annotations`)
- Test: `lightly_studio/tests/evaluation/test_segmentation_mask_decoding.py`

**Interfaces:**
- Produces: `segmentation_mask_decoding.decode_binary_mask(annotation: AnnotationBaseTable, image: ImageTable) -> NDArray[np.bool_] | None` — shape `(image.height, image.width)`; `None` if the annotation has no `segmentation_details.segmentation_mask`. Raises `ValueError` on a shape mismatch, with the message the metrics use today.

Hand-worked values use an image of width 4, height 2. Top row mask = RLE `[0, 4, 4]`.

- [ ] **Step 1: Write the failing tests** in `test_segmentation_mask_decoding.py`:
  - `test_decode_binary_mask__rle_mask`: top row mask → `[[1,1,1,1],[0,0,0,0]]`.
  - `test_decode_binary_mask__returns_none_without_details`: an object-detection annotation → `None`.
  - `test_decode_binary_mask__raises_on_shape_mismatch`: a mask whose RLE does not cover the image → `ValueError`. Move an existing metric test for this case here if one exists.
- [ ] **Step 2:** Run `uv run pytest tests/evaluation/test_segmentation_mask_decoding.py -q`. Expected: FAIL (module missing).
- [ ] **Step 3: Implement** `decode_binary_mask`: move the `BinaryMaskSegmentation.from_rle(...)` call and the shape check from both metrics. Both metrics call it and `continue` on `None`; delete their RLE code. No behavior change.
- [ ] **Step 4:** Run `uv run pytest tests/evaluation tests/services/evaluation_service -q`. Expected: PASS, with the existing metric tests unchanged.
- [ ] **Step 5:** `make static-checks`, then commit `refactor: share segmentation mask decoding between metrics`.

### Task 3: Pin labelformat

**Files:**
- Modify: `lightly_studio/pyproject.toml:46`
- Modify: `uv.lock`

- [ ] **Step 1:** Replace `"labelformat>=0.1.18"` with `"labelformat @ git+https://github.com/lightly-ai/labelformat.git@95ba62e"`. Keep the comment above it.
- [ ] **Step 2:** Run `uv lock` at the repo root. Expected: `uv.lock` names labelformat from git at `95ba62e`.
- [ ] **Step 3:** Run `cd lightly_studio && uv run python -c "from labelformat import mask_utils; print(mask_utils.multipolygon_to_mask)"`. Expected: prints the function.
- [ ] **Step 4:** Run `uv run pytest tests/core tests/export -q -x`. Expected: PASS (the bump changes nothing else).
- [ ] **Step 5:** Commit `chore: pin labelformat with multipolygon_to_mask`.

### Task 4: Expected type sets, validation, and fetching

**Files:**
- Modify: `lightly_studio/src/lightly_studio/resolvers/annotation_resolver/get_all_by_collection_id_and_parent_sample_ids.py`
- Modify: `lightly_studio/src/lightly_studio/evaluation/validators.py`
- Modify: `lightly_studio/src/lightly_studio/evaluation/image_dataset_evaluate.py:377-413`
- Modify: `lightly_studio/src/lightly_studio/services/evaluation_service/recompute_evaluation_run.py:106-136`
- Modify: `lightly_studio/src/lightly_studio/validation/run_validation.py:55-60`
- Test: `lightly_studio/tests/resolvers/annotations/test_get_all_by_collection_id_and_parent_sample_ids.py`, `lightly_studio/tests/evaluation/test_validators.py`, `lightly_studio/tests/validation/test_run_validation.py`

**Interfaces:**
- Produces:
  - `annotation_resolver.get_all_by_collection_id_and_parent_sample_ids(session, parent_sample_ids, annotation_collection_id, annotation_types: Collection[AnnotationType]) -> list[AnnotationBaseTable]` (the `annotation_type` parameter is replaced).
  - `validators.TASK_TO_ANNOTATION_TYPES: dict[EvaluationTaskType, frozenset[AnnotationType]]`
  - `validators.get_annotation_types_for_task(task_type: EvaluationTaskType) -> frozenset[AnnotationType]` (replaces `get_annotation_type_for_task`; same `ValueError` for unknown tasks).

- [ ] **Step 1: Write the failing tests**
  - Resolver: `test_get_all_by_collection_id_and_parent_sample_ids__multiple_types` — a collection with one mask, one polygon, one box; `annotation_types={SEGMENTATION_MASK, POLYGON}` returns the mask and the polygon only, with `segmentation_details` and `polygon_details` eagerly loaded: before reading either relationship, assert it is not in `sqlalchemy.inspect(annotation).unloaded` (as `tests/resolvers/image_resolver/test_get_for_export.py:242` does), then that it is not `None`. Update the existing tests to pass `annotation_types={...}`.
  - Validators:
    - `test_get_annotation_types_for_task` parametrized: both segmentation tasks → `frozenset({SEGMENTATION_MASK, POLYGON})`; `OBJECT_DETECTION` → `frozenset({OBJECT_DETECTION})`; `CLASSIFICATION` → `frozenset({CLASSIFICATION})`.
    - Delete the three `test_validate_no_polygons__*` tests.
    - Rewrite `test_resolve_and_validate_collection__polygon_source` to assert it returns the collection id for both segmentation tasks; add the same with a mask plus a polygon (`..._mixed_source`).
    - `test_resolve_and_validate_collection__rejects_polygon_for_object_detection`: `pytest.raises(ValueError, match="'object_detection'")`.
    - Update `test_validate_annotation_types__*` to pass `expected_types=frozenset({...})`.
  - run_validation: `test_validate_object_detection__raises_on_polygon_source` — a box source that also has a polygon raises `ValueError`.
- [ ] **Step 2:** Run `uv run pytest tests/evaluation/test_validators.py tests/resolvers/annotations/test_get_all_by_collection_id_and_parent_sample_ids.py -q`. Expected: FAIL (`get_annotation_types_for_task` missing, unexpected kwarg `annotation_types`).
- [ ] **Step 3: Implement**
  - Resolver: filter with `col(AnnotationBaseTable.annotation_type).in_(annotation_types)`; add one `joinedload` per type in the set, same mapping as today. Update the docstring.
  - Validators: drop `_POLYGON_UNSUPPORTED_TASK_LABELS` and `_validate_no_polygons`. `_validate_annotation_types(annotation_types, collection_id, expected_types: frozenset[AnnotationType])` raises `f"Collection {collection_id} contains annotations of types other than {expected}."` where `expected` is the sorted values joined as `'polygon', 'segmentation_mask'` (keeps `match="segmentation_mask"` in `test_segmentation_evaluation__raises_on_wrong_annotation_type` passing). In `resolve_and_validate_collection`, call `get_annotation_types_for_task`, delete the `_validate_no_polygons` call, pass `expected_types=` to `_validate_annotation_types`, and update the docstring.
  - `image_dataset_evaluate._prepare_evaluation_data`, `recompute._fetch_annotations_for_run`, `run_validation`: pass `annotation_types=validators.get_annotation_types_for_task(...)`.
  - Recompute TODO becomes: `# TODO(Michal, 11/2026): Validate the annotation types as a new run does. Recompute skips annotations of types added to a source after the run.`
- [ ] **Step 4:** Run `uv run pytest tests/evaluation tests/services/evaluation_service tests/resolvers/annotations tests/validation -q`. Expected: PASS except tests that build polygon runs end to end (none exist yet).
- [ ] **Step 5:** Run `make static-checks`. Expected: PASS. Commit `feat: accept polygons in segmentation evaluation validation`.

### Task 5: Decode polygons

**Files:**
- Modify: `lightly_studio/src/lightly_studio/evaluation/segmentation_mask_decoding.py`
- Test: `lightly_studio/tests/evaluation/test_segmentation_mask_decoding.py`, `test_instance_segmentation.py`, `test_semantic_segmentation_metric.py`, `test_image_dataset_evaluate.py`, `lightly_studio/tests/services/evaluation_service/test_recompute_evaluation_run.py`

**Interfaces:**
- Consumes: Task 2 `decode_binary_mask`; Task 4 fetching (polygon annotations arrive with `polygon_details` loaded).
- Produces: `decode_binary_mask` also decodes `polygon_details`; it returns `None` only if the annotation has neither a mask nor polygon details.

All hand-worked values use an image of width 4, height 2. "Left square" = polygon `[[(0,0),(2,0),(2,2),(0,2)]]` → columns 0–1, 4 px. "Middle square" = `[[(1,0),(3,0),(3,2),(1,2)]]` → columns 1–2, 4 px. Full mask = RLE `[0, 8]`; top row mask = RLE `[0, 4, 4]`.

- [ ] **Step 1: Write the failing tests** in `test_segmentation_mask_decoding.py`:
  - `test_decode_binary_mask__polygon`: left square → `[[1,1,0,0],[1,1,0,0]]`.
  - `test_decode_binary_mask__multi_part_polygon`: parts `(0,0),(1,0),(1,1),(0,1)` and `(3,1),(4,1),(4,2),(3,2)` → `[[1,0,0,0],[0,0,0,1]]`.
  - `test_decode_binary_mask__clips_polygon_to_image`: `[[(2,0),(6,0),(6,2),(2,2)]]` → `[[0,0,1,1],[0,0,1,1]]`.
  - `test_decode_binary_mask__off_image_polygon_is_empty`: `[[(10,10),(12,10),(12,12),(10,12)]]` → all `False`, shape `(2, 4)`.
  - `test_decode_binary_mask__triangle`: `[[(0,0),(4,0),(0,2)]]` → `[[1,1,1,0],[1,0,0,0]]` (a bounding-box fill would give all `True`).
  - `test_decode_binary_mask__overlapping_parts_are_unioned`: parts left square and middle square → `[[1,1,1,0],[1,1,1,0]]` (an XOR would leave column 1 empty).
  - `test_decode_binary_mask__sub_pixel_polygon_with_pixel_center`: `[[(0.25,0.25),(0.75,0.25),(0.75,0.75),(0.25,0.75)]]` → `[[1,0,0,0],[0,0,0,0]]`.
  - `test_decode_binary_mask__sub_pixel_polygon_without_pixel_center`: `[[(0.1,0.1),(0.4,0.1),(0.4,0.4),(0.1,0.4)]]` → all `False`.
  - Metrics: `test_to_instance_masks__decodes_polygon` (left square → one `InstanceMask`, 4 px, label and confidence kept); `test_class_masks_from_annotations__accumulates_polygon_and_mask` (same label, left square + top row mask → 6 px).
- [ ] **Step 2:** Run `uv run pytest tests/evaluation/test_segmentation_mask_decoding.py -q`. Expected: FAIL (polygons decode to `None`).
- [ ] **Step 3: Implement** the polygon branch of `decode_binary_mask`: `mask_utils.multipolygon_to_mask(multipolygon=MultiPolygon(polygons=[[(x, y) for x, y in part] for part in details.polygons]), width=image.width, height=image.height)`. The metrics need no change.
- [ ] **Step 4:** Run `uv run pytest tests/evaluation -q`. Expected: PASS.
- [ ] **Step 5: Write end-to-end tests** in `test_image_dataset_evaluate.py`, following `test_instance_segmentation_evaluation` and `test_segmentation_evaluation`:
  - `test_instance_segmentation_evaluation__polygon_gt_mask_pred`: GT left square, pred full mask, `iou_threshold=0.4` → `tp=1, fp=0, fn=0`, match `iou == approx(0.5)`.
  - `test_instance_segmentation_evaluation__polygons_both_sides`: GT left square, pred middle square, `iou_threshold=0.3` → `tp=1, fp=0, fn=0`, match `iou == approx(1/3)`.
  - `test_instance_segmentation_evaluation__mixed_sources`: GT has `dog` left square and `cat` top row mask; pred has `dog` full mask and `cat` polygon `[[(0,0),(4,0),(4,1),(0,1)]]`; `classwise=True`, `iou_threshold=0.4` → `tp=2, fp=0, fn=0`, match IoUs `approx(0.5)` (dog) and `approx(1.0)` (cat).
  - `test_instance_segmentation_evaluation__triangle_gt_mask_pred`: GT triangle `[[(0,0),(4,0),(0,2)]]`, pred full mask, `iou_threshold=0.4` → `tp=1, fp=0, fn=0`, match `iou == approx(0.5)`.
  - `test_instance_segmentation_evaluation__off_image_polygon_is_fn`: GT off-image polygon, pred full mask, `iou_threshold=0.5` → `tp=0, fp=1, fn=1`.
  - `test_segmentation_evaluation__polygon_gt_mask_pred`: GT left square, pred full mask, same label → `miou == approx(0.5)`.
  - `test_segmentation_evaluation__polygons_both_sides`: GT left square, pred middle square, same label → `miou == approx(1/3)`.
  - `test_segmentation_evaluation__mixed_sources`: GT has `dog` left square and `cat` top row mask; pred has `dog` full mask and `cat` polygon `[[(0,0),(4,0),(4,1),(0,1)]]` → `miou == approx(0.75)`.
  - `test_segmentation_evaluation__skips_sample_with_only_empty_polygons`: the only image has off-image polygons on both sides → no `miou` rows, one warning containing `"1"` (`caplog` at `WARNING`).
  - `test_recompute_evaluation_run__semantic_segmentation_polygons` (follow `test_recompute_evaluation_run__instance_segmentation`): polygons both sides as above → after recompute `miou == approx(1/3)`.
- [ ] **Step 6:** Run `uv run pytest tests/evaluation/test_image_dataset_evaluate.py tests/services/evaluation_service/test_recompute_evaluation_run.py -q -k "segmentation"`. Expected: PASS.
- [ ] **Step 7:** `make static-checks`, then commit `feat: evaluate segmentation with polygon annotations`.

### Task 6: Docs and changelog

**Files:**
- Modify: `lightly_studio/docs/docs/workflows/evaluation.md:143-144` and the semantic segmentation section
- Modify: `CHANGELOG.md`

- [ ] **Step 1:** Replace "must contain segmentation-mask annotations, the same type semantic segmentation uses" with text saying each source can contain masks, polygons, or a mix, for both segmentation tasks. Add one sentence that polygons are rasterized to masks as COCOeval does.
- [ ] **Step 2:** Changelog, `### Added`: "Instance and semantic segmentation evaluation accept polygon annotations, alone or mixed with masks, including COCO polygon sources. If your sources have polygons, run segmentation evaluation again: earlier runs left them out."
- [ ] **Step 3:** Commit `docs: polygons in segmentation evaluation`.

### Task 7: Trigger evaluation dialog lists polygon sources

**Files:**
- Modify: `lightly_studio_view/src/lib/components/EvaluationRunsPanel/TriggerEvaluationDialog/TriggerEvaluationDialog.helpers.ts:87-107`
- Test: `.../TriggerEvaluationDialog/TriggerEvaluationDialog.helpers.test.ts`, `.../TriggerEvaluationDialog.test.ts`

**Interfaces:**
- Produces: `sourceMatchesTask(annotationTypes: string[], taskType: EvaluationTaskType): boolean` (unchanged signature).

- [ ] **Step 1: Write the failing tests** in the helpers test:
  - `['polygon']` and `['polygon', 'segmentation_mask']` match `instance_segmentation` and `semantic_segmentation`.
  - `['polygon']` does not match `object_detection` or `classification`.
  - `['polygon', 'object_detection']` does not match `instance_segmentation`.
  - In `TriggerEvaluationDialog.test.ts`, a polygon-only source appears in the source pickers for a segmentation task.
- [ ] **Step 2:** `cd lightly_studio_view && npx vitest run src/lib/components/EvaluationRunsPanel/TriggerEvaluationDialog`. Expected: FAIL.
- [ ] **Step 3:** Replace `TASK_TO_ANNOTATION_TYPE` with `TASK_TO_ANNOTATION_TYPES: Record<EvaluationTaskType, ReadonlySet<string>>` (segmentation: `segmentation_mask`, `polygon`) and check `annotationTypes.length > 0 && annotationTypes.every((type) => expected.has(type))` (keep the empty-source guard). Update the doc comment.
- [ ] **Step 4:** Rerun the vitest command. Expected: PASS. Run `make static-checks`.
- [ ] **Step 5:** Commit `feat: list polygon sources for segmentation evaluation`.

### Task 8: Fill each polygon part as its own evenodd path

**Files:**
- Modify: `lightly_studio_view/src/lib/components/SampleAnnotation/utils.ts:252-258`
- Modify: `lightly_studio_view/src/lib/components/SampleAnnotation/SampleAnnotationPolygon/SampleAnnotationPolygon.svelte`
- Modify: `lightly_studio_view/src/lib/components/SampleDetails/PolygonEditLayer/PolygonPartFills/PolygonPartFills.svelte`
- Modify: `lightly_studio_view/src/lib/components/SampleDetails/PolygonDrawLayer/PolygonDrawLayer.svelte`
- Modify: `lightly_studio_view/src/lib/workers/maskRendererUtils.ts:263-290`
- Move: `PolygonPart` and `MIN_POLYGON_PART_VERTICES` from `src/lib/utils/normalizePolygonWinding.ts` to `src/lib/utils/polygonGeometry.ts`; delete `normalizePolygonWinding.ts` and its test (no callers remain); update importers (`grep -rln "normalizePolygonWinding" src`) and `src/lib/utils/index.ts`.
- Check: `e2e/pages/sample-details-page.ts:35` and `e2e/pages/annotation-details-page.ts:6` select `annotation_polygon`, which moves to the `<g>`. The selectors still match, but a click at the centre of a self-crossing polygon can land in an unfilled area. Run the polygon e2e tests (`run-e2e` label on the draft PR) and fix the page objects if they fail.
- Test: `SampleAnnotation/utils.test.ts`, `workers/maskRendererUtils.test.ts`, `SampleAnnotation/SampleAnnotation.test.ts`, `SampleDetailsImageContainer/SampleDetailsImageContainer.svelte.test.ts`, `AnnotationCanvas/AnnotationCanvas.test.ts`

**Interfaces:**
- Produces: `polygonPartToSvgPath(part: PolygonPart): string` in `SampleAnnotation/utils.ts` — `M x y L … Z` for one part, `''` under 3 vertices. Replaces `polygonsToSvgPath`.
- SVG markup: `<g data-testid="annotation_polygon" aria-label={label} fill-rule="evenodd" fill stroke fill-opacity …>` holding one `<path data-testid="annotation_polygon_part" d={polygonPartToSvgPath(part)} vector-effect="non-scaling-stroke" pointer-events="all">` per part. Presentation attributes inherit from the `<g>`.

- [ ] **Step 1: Write the failing tests**
  - `utils.test.ts`: `polygonPartToSvgPath([[1,2],[11,2],[11,14]]) === 'M1 2L11 2L11 14Z'`; a clockwise part keeps its vertex order (no winding normalization); 2 vertices → `''`.
  - `SampleAnnotation.test.ts`: a two-part polygon renders two `annotation_polygon_part` paths inside one `annotation_polygon` group with `fill-rule="evenodd"`; the self-crossing pentagram part `[[2,0],[3.2,4],[0,1.5],[4,1.5],[0.8,4]]` (its center has winding 2, so `nonzero` would fill it and `evenodd` does not) is one path `'M2 0L3.2 4L0 1.5L4 1.5L0.8 4Z'`. Update existing `d` assertions to the part test id; `stroke` and click assertions stay on the group.
  - `maskRendererUtils.test.ts`: replace "fills all parts of a polygon in one nonzero path, then strokes it" with "fills and strokes each part as its own evenodd path": two parts → `beginPath` 3 times (one for the clip, one per part), `fill('evenodd')` twice, `stroke` twice. Update the winding test at `maskRendererUtils.test.ts:270`: the second `moveTo` is the part's own first vertex, not `[6, 2]` from the reversed part.
  - `AnnotationCanvas.test.ts:701,834`: expect `fill('evenodd')` instead of `fill('nonzero')`.
  - `SampleDetailsImageContainer.svelte.test.ts:399`: read `d` from `annotation_polygon_part`; the `annotation_polygon` group has no `d`.
  - `PolygonPartFills` and `PolygonDrawLayer` paths have `fill-rule="evenodd"` (assert in their existing tests, or in `SampleDetailsImageContainer.svelte.test.ts` for the edit layer).
- [ ] **Step 2:** `npx vitest run src/lib/components/SampleAnnotation src/lib/workers/maskRendererUtils.test.ts src/lib/components/SampleDetails src/lib/components/AnnotationCanvas`. Expected: FAIL.
- [ ] **Step 3: Implement:** canvas loop over `polygon.parts`: `beginPath`, add the part, `fill('evenodd')`, `stroke()`, inside the existing clip. Replace the `utils.ts` comment with: "One subpath per part, filled with `evenodd` as evaluation rasterizes it. Overlapping parts stack their fills." Update the three Svelte files.
- [ ] **Step 4:** Rerun the vitest command. Expected: PASS. Run `make static-checks`.
- [ ] **Step 5:** Changelog, `### Fixed`: "Polygons with a self-crossing part are filled as evaluation scores them." Commit `fix: fill polygon parts with evenodd as evaluation does`.

### Task 9: Manual COCOeval check (once, not committed)

- [ ] **Step 1:** Pick 20 COCO val2017 images with polygon objects and no `iscrowd=1` annotations. Import ground truth as `gt`; build `pred` as a copy of `gt` with each polygon's vertices shifted by +2 px in x, stored as masks for half the images.
- [ ] **Step 2:** Write a throwaway script in the session scratchpad (studio code does not use pycocotools) that, per image, rasterizes GT and pred with `decode_binary_mask`, computes `compute_mask_iou_matrix`, and compares it with pycocotools. For pycocotools, take each GT polygon's `segmentation` from the COCO JSON (flat `[x0, y0, x1, y1, …]` per part, not studio's `[[x, y], …]`) and merge its parts into one RLE with `maskUtils.merge(maskUtils.frPyObjects(segmentation, h, w))`, as `COCO.annToRLE` does; encode each mask prediction with `maskUtils.encode(np.asfortranarray(mask.astype(np.uint8)))`; then call `maskUtils.iou(pred_rles, gt_rles, [0] * G)`. Keep only pairs where either IoU is nonzero; zero pairs dominate the matrix and hide errors in a mean. Over those pairs, report the mean and max absolute IoU difference, and the width of each object in a pair that differs by more than 0.05.
- [ ] **Step 3:** Expected: mean difference over nonzero pairs below 0.02. Outliers are expected mostly on objects under about 2 px wide; report any others, do not treat them as a pass. Paste the script and results in the PR description.

### Task 10: Never match pairs that do not overlap

At `iou_threshold=0`, which the API and GUI accept, the matcher pairs a prediction and a ground truth with IoU 0 and counts a TP. This affects boxes and masks today; polygons add off-image ground truth.

**Files:**
- Modify: `lightly_studio/src/lightly_studio/evaluation/object_detection_metric.py` (`match_with_iou_matrix`)
- Modify: `CHANGELOG.md`
- Test: `lightly_studio/tests/evaluation/test_object_detection.py`, `lightly_studio/tests/evaluation/test_instance_segmentation.py`

- [ ] **Step 1: Write the failing tests:**
  - `test_match_with_iou_matrix__zero_iou_never_matches`: one prediction, one GT, IoU matrix `[[0.0]]`, `iou_threshold=0` → no matches, one FP, one FN.
  - `test_match_image__no_match_at_threshold_zero` (instance segmentation): two nonempty masks that do not overlap, and an empty GT mask with a nonempty prediction, `iou_threshold=0` → no matches.
- [ ] **Step 2:** Run those tests. Expected: FAIL (a TP is found).
- [ ] **Step 3: Implement:** match only if `iou > 0 and iou >= iou_threshold`. Update the `iou_threshold` docstring: "A pair with IoU 0 never matches."
- [ ] **Step 4:** Run `uv run pytest tests/evaluation -q`. Expected: PASS.
- [ ] **Step 5:** Changelog, `### Fixed`: "Evaluation with an IoU threshold of 0 no longer counts a prediction and a ground truth that do not overlap as a match." Run `make static-checks`, then commit `fix: never match a prediction and ground truth that do not overlap` on the PR 2 branch.
