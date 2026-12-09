# Edit Polygons on the Annotation Details Page Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** On the annotation details page, Delete/Backspace opens the panel's delete confirmation, and the shown polygon is editable with the Selection tool as in the sample view.

**Architecture:** `AnnotationDetailsPanel` gets a window key handler that opens its own confirmation popover. The polygon edit layer, on the details page, leaves annotation-removing deletes to that handler and steps Escape up itself. Then `getEditablePolygon` stops refusing the details page.

**Tech Stack:** Svelte 5, TypeScript, vitest + @testing-library/svelte.

**Spec:** `.experimental/superpowers/specs/2026-12-09-edit-polygons-annotation-details-design.md`

## Global Constraints

- Frontend only. Paths below are relative to `lightly_studio_view/src/lib/components/`, except `CHANGELOG.md` at the repository root. Load `frontend-guide` and `clean-code` before editing; components stay under 100 lines, so new key handlers go into hooks. `AnnotationDetailsPanel.svelte` is already over (120 lines): add to it only hook calls, listeners and the state they need.
- Run only the affected vitest files, never the full suite.
- The sample view's behavior does not change: delete with undo, Escape via the annotation card. One fix found in review: a held Escape steps up only once there too.
- On the details page, the Delete key works in Edit mode with any tool. No undo; confirm runs the button's existing flow.
- The Polygon tool stays hidden on the details page; no annotation is ever created there.

## Review Focus

1. Delete while focus is inside the open confirmation popover → nothing happens (`isOverlayTarget` skips it). Test in Task 1.
2. Delete typed into a text field on the page → no confirmation. Test in Task 1.
3. Delete during a polygon drag → the layer swallows the key, no confirmation. Test in Task 2.
4. A held Delete (`event.repeat`) → no confirmation. Test in Task 1.
5. Escape at the whole-polygon level on the details page → not consumed by the layer, the annotation stays selected. Tests in Tasks 2 and 3.
6. A held Escape (`event.repeat`) → steps up once, on the details page and in the sample view. Tests in Task 2.

Not covered by automated tests: that the collapsed side panel is laid out before the popover anchors to its trigger (jsdom has no layout). Task 3's manual check covers it.

## PR Plan

Stacked: each PR's base is the previous PR's branch (the first one targets `main`). Load the `pull-requests` skill before opening each one.

| PR | Branch | Base | Est. LOC added (non-test) | Contents |
|----|--------|------|------|----------|
| 1 | `michal-stu-296-1-spec-and-plan` | `main` | ~200 (docs only) | The spec and this plan only. |
| 2 | `michal-stu-296-2-delete-key` | PR 1 | ~40 | Task 1, with its changelog entry. Works on its own: the Delete key opens the confirmation for every annotation type. |
| 3 | `michal-stu-296-3-edit-polygons` | PR 2 | ~35 | Tasks 2 and 3, with their changelog entry. Task 2 only matters once Task 3 enables the edit layer on the details page, so they ship together. |

**Keep this plan current.** When the implementation diverges from this plan (a different file, name, signature, test, or behavior), update the plan in the same PR that diverges, so that the plan on each branch matches its code.

---

### Task 1: Delete key opens the confirmation on the details page

**Files:**
- Create: `AnnotationDetails/AnnotationDetailsPanel/useDeleteKeyConfirmation/useDeleteKeyConfirmation.ts` and its `index.ts` barrel
- Modify: `AnnotationDetails/AnnotationDetailsPanel/AnnotationDetailsPanel.svelte` (already 120 lines: add only the hook call, `<svelte:window>` and the `deleteTrigger` state)
- Create: `AnnotationDetails/AnnotationDetailsPanel/AnnotationDetailsPanel.test.ts`
- Modify: `hooks/useDeleteAnnotation/useDeleteAnnotation.ts` and its test
- Modify: `CHANGELOG.md`

**Interfaces:**
- Produces: `useDeleteKeyConfirmation({ getIsEditingMode: () => boolean, openDeleteConfirmation: () => void }): { handleKeyDown: (event: KeyboardEvent) => Promise<void> }`. On the details page, a Delete/Backspace that nobody prevented opens the popover with `data-testid="confirm-delete-annotation"`. Task 2 relies on this to receive annotation-removing polygon deletes.

- [ ] **Step 1: Write failing tests** in `AnnotationDetailsPanel.test.ts`, through the panel so the real popover is covered.
  - Setup: `vi.mock` `../../SegmentTags/SegmentTags.svelte` and `./AnnotationMetadata/AnnotationMetadata.svelte` with the existing `AnnotationDetails/SampleDetailsPanelStub.test.svelte`; both create TanStack queries or mutations and fail without a query client. Also mock `useDeleteAnnotation` and `useAnnotationDeleteNavigation`. Use the real `useGlobalStorage`, with `isSampleDetailsSidePanelCollapsed` set to `true` before each test.
  - Delete and Backspace in edit mode expand the side panel and open the confirmation; nothing is deleted yet.
  - Confirm deletes with `trigger: 'keyboard'` and calls `gotoNextAnnotation`; confirm after the button opened it sends `trigger: 'button'`; Cancel closes without deleting.
  - Delete fired on the focused confirm button, after collapsing the side panel again: the side panel stays collapsed, nothing deleted, confirmation open.
  - Ignored (`it.each`): not in edit mode; already prevented (a `window` capture listener calls `preventDefault()`, dispatch with `cancelable: true`); `repeat: true`; target is an `<input>`.
- [ ] **Step 2: Run** the test file — expect FAIL.
- [ ] **Step 3: Implement** the hook. `handleKeyDown` returns early on `event.defaultPrevented`, a text-input or overlay target, `!isDeleteKey(event)`, or not editing. No tool check: the page has one annotation, and no tool on it uses the key. Otherwise `preventDefault()`, `openSampleDetailsSidePanel()`, `await tick()` (the trigger must be laid out before the popover anchors to it), then `openDeleteConfirmation()`. The panel passes `openDeleteConfirmation: () => (showDeleteConfirmation = true)`.
- [ ] **Step 4: Run** the test file, `SampleDetails/SampleDetailsPanel.test.ts`, and `make static-checks` in `lightly_studio_view` — expect PASS.
- [ ] **Step 5: Analytics.** The key is a new way to do an existing action, so `useDeleteAnnotation`'s options take `trigger?: 'keyboard' | 'button'`, sent as a property of `annotation_deleted` when given (test in `useDeleteAnnotation.test.ts`). The panel tracks how the confirmation opened (`deleteTrigger`, reset to `'button'` when it closes) and passes it on confirm.
- [ ] **Step 6: Changelog** entry (load the `changelog` skill): the Delete and Backspace keys on the annotation details page.
- [ ] **Step 7: Commit.**

### Task 2: Edit layer defers annotation deletes and steps Escape up on the details page

**Files:**
- Modify: `SampleDetails/PolygonEditLayer/usePolygonDeleteKey/usePolygonDeleteKey.ts` (+ its test)
- Create: `SampleDetails/PolygonEditLayer/usePolygonEscapeKey/usePolygonEscapeKey.ts` (+ `.test.ts` and an `index.ts` barrel)
- Create: `SampleDetails/PolygonEditLayer/usePolygonEditKeys/usePolygonEditKeys.ts` (+ an `index.ts` barrel)
- Modify: `SampleDetails/AnnotationCard/AnnotationCardCompact/AnnotationCardCompact.svelte` (+ `AnnotationCard.svelte.test.ts`): a held Escape steps up once in the sample view too
- Modify: `SampleDetails/PolygonEditLayer/PolygonEditLayer.svelte` (97 lines: add only the hook call)

**Interfaces:**
- Consumes: `labelContext.isOnAnnotationDetailsView` from `useAnnotationLabelContext()`; `stepUpPolygonSelection` from `$lib/utils`.
- Produces: `usePolygonEscapeKey({ getSelection: () => PolygonSelection, select: (selection: PolygonSelection) => void }): { handleKeyDown: (event: KeyboardEvent) => boolean }`. A small `usePolygonEditKeys` hook (`PolygonEditLayer/usePolygonEditKeys/` with an `index.ts` barrel, same params as `usePolygonDeleteKey`) composes both, so the layer stays under 100 lines: `PolygonEditLayer.handleKeyDown` is `deleteKey.handleKeyDown(event) || escapeKey.handleKeyDown(event)` inside it.

- [ ] **Step 1: Write failing tests** (mock `isOnAnnotationDetailsView` on the label context, `false` by default).
  - `usePolygonDeleteKey`, on the details page: at the annotation level and on a vertex of a lone triangle → returns `false`, no save, no `deleteWithUndo`; a part of two → still saves `delete_part`; during a drag → returns `true`, no save.
  - `usePolygonEscapeKey`: on the details page, a vertex selected from its part steps up to the part and returns `true`; a held Escape (`event.repeat`) returns `true` without selecting; at the annotation level returns `false`. In the sample view it returns `false` and does not select, because the annotation card steps up there and two step-ups would skip a level.
- [ ] **Step 2: Run** both test files — expect FAIL.
- [ ] **Step 3: Implement.** In `usePolygonDeleteKey`, return `false` when `getPolygonDeleteEdit` returns `null` on the details page, after the `isMovingAnnotation` check. `usePolygonEscapeKey` acts only on Escape on the details page, and selects only when the key is not repeated. In `AnnotationCardCompact`, a repeated Escape is still prevented and stopped, but does not call `onEscape`.
- [ ] **Step 4: Run** both test files and `PolygonEditLayer.test.ts` — expect PASS.
- [ ] **Step 5: Commit.**

### Task 3: Enable polygon editing on the details page

**Files:**
- Modify: `SampleDetails/SampleDetailsImageContainer/SampleDetailsImageContainer.helpers.ts:79-104` (+ `.helpers.test.ts:133`)
- Modify: `SampleDetails/SampleDetailsImageContainer/SampleDetailsImageContainer.svelte:244-251`
- Test: `SampleDetails/SampleDetailsImageContainer/SampleDetailsImageContainer.svelte.test.ts`
- Modify: `CHANGELOG.md`

**Interfaces:**
- Consumes: Tasks 1 and 2.
- Produces: `getEditablePolygon` without the `isOnAnnotationDetailsView` parameter.

- [ ] **Step 1: Write failing tests** in `SampleDetailsImageContainer.svelte.test.ts`, a `describe('on the annotation details page')` inside `describe('polygon editing')`. They run the real key path: the container's capture listener and the real edit layer. A key the layer does not prevent reaches Task 1's handler.
  - Setup:
    - `renderEditor()`, then set `annotationLabelContext.isOnAnnotationDetailsView = true` and `flushSync()`.
    - Copy the `SVGSVGElement.prototype.viewBox` mock from `ZoomableContainer/ZoomableContainer.test.ts`: on the details page, the zoom container auto-focuses with a d3 transition that reads `viewBox.baseVal`, which jsdom lacks.
    - Hoist the `deleteWithUndo` mock, which is an inline `vi.fn()` now.
  - Delete on a part of two: the key is prevented and one save is sent.
  - Delete at the annotation level: assert the edit layer is shown first (without it the test passes before the change), then the key is not prevented, nothing is saved, and `deleteWithUndo` is not called.
  - Escape steps up from a vertex (straight to the annotation level) and is prevented; then, at the annotation level, it is not prevented and `annotationLabelContext.annotationId` stays `'polygon-1'`.
- [ ] **Step 2: Run** the test file — expect FAIL (no edit layer on the details page).
- [ ] **Step 3: Implement.** Remove the parameter from the helper, its call site and the helper test's details-view case. vitest does not check types, so the removal is verified by `make static-checks`.
- [ ] **Step 4: Run** both container test files, `SampleDetailsPanel.test.ts`, and `make static-checks` in `lightly_studio_view` — expect PASS.
- [ ] **Step 5: Manual check** with the `run` skill on an image and a video-frame polygon annotation details page: move, insert and delete a vertex, delete a part, undo each; delete a vertex of a lone triangle → confirmation; with the side panel collapsed, Delete opens the panel and the confirmation at its trigger; Delete with the brush on a mask → confirmation; Escape steps up, and a held Escape steps up once; sample view unchanged apart from the held Escape.
- [ ] **Step 6: Changelog** entry: editing polygons on the annotation details page.
- [ ] **Step 7: Commit.**
