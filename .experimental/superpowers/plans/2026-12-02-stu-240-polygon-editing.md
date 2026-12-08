# STU-240 Draw and Edit Polygons Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Users draw new polygons and edit existing ones (vertices, parts, whole polygon) in the detail view of images and video frames.

**Architecture:** Pure, unit-tested functions do all geometry and selection transitions. One hook saves an edit: it sends the update, adds the undo/redo entry and fires `polygon_edited`, as the box edit does. The edit layer is an SVG overlay with `d3-drag` handles on the selected polygon; it keeps only the preview of a running drag. The draw layer is a new toolbar status `'polygon'`.

Three rules keep the layers from conflicting (the "Polygon state" table below lists every piece of state they cover):
- **One owner per state.** The draw and edit layers are mounted by the active tool, which a Space pan keeps (as the AI-assisted labeling overlays are). Each module-level store (draft, part/vertex selection) is cleared by the layer that owns it when that layer unmounts, so no other code resets it. The stores exist only because the container and the card read them.
- **One key handler.** The container has the only window key listener for polygons. It sends each key to one owner: the draw layer while a draft exists, else the edit layer. The layers export `handleKeyDown` and don't listen on the window. The panel skips keys the handler took (`defaultPrevented`). Esc without a draft stays with the annotation card, as today: the card takes it in the capture phase and stops it, so the panel's Esc (which leaves the tool) never runs while the card shows. This stays polygon-scoped; route other tools through it only when a second tool keeps state between clicks.
- **One source of the current parts.** `sample.annotations` lags behind an edit until the refetch. Three parts close that gap:
  - *One writer.* The container owns the one `usePolygonSave` instance. Its `write` is the only code that sends polygon parts: a save, its undo and its redo all go through it. Each write records `{ base, parts }` for the annotation ID, where `base` is the server's annotation object at that time.
  - *One lifetime rule.* An entry applies while the server still sends its `base` object (a box keeps its local box until the server's box changes, the same way). Because undo and redo are writes too, the entry always holds the last parts sent. So it stays correct when a refetch returns data equal to the cache and `reuseUnchangedAnnotations` keeps the object, for example after an undo that ran before the edit's refetch.
  - *One list for readers.* The container builds `displayedAnnotations = applyEditedPolygons(annotations, $editedPolygons)`. Everything downstream (rendering, card, label, edit layer, add part) gets displayed annotations and the `save` function as props, never a server object. Only the hook pairs server objects with entries.

**Tech Stack:** SvelteKit, Svelte 5, TypeScript, svelte/store, d3-drag, TanStack Query, vitest; FastAPI, SQLModel, Alembic, pytest.

**Spec:** `.experimental/superpowers/specs/2026-12-01-stu-239-polygon-editing-design.md`

## PRs

Twelve stacked PRs. Each branch is based on the previous one. Lines are estimated added non-test lines, without the generated API client.

| PR | Branch | Tasks | Content | Non-test LOC |
|----|--------|-------|---------|-------|
| 1 | `michal-stu-240-1-polygon-shortcut` | 1.1 | `key_toolbar_polygon` setting: migration, backend, Settings dialog | ~50 |
| 2 | `michal-stu-240-2-polygon-geometry` | 2.1 | Geometry and selection functions | ~160 |
| 3 | `michal-stu-240-3-polygon-save` | 2.2–2.3 | Undo entry, save hook | ~80 |
| 4 | `michal-stu-240-4-polygon-edit-drags` | 3.1–3.2 | Selection store, Esc in the card, edit drags | ~160 |
| 5a | `michal-stu-240-5-polygon-edit-layer` | 3.3 | Edit layer | 374 |
| 5b | `michal-stu-240-5b-polygon-edit-mount` | 3.4 | Mount the edit layer in the detail view: drag vertices and parts | 209 |
| 6 | `michal-stu-240-6-polygon-insert-delete` | 3.5 | Insert a vertex on an edge, delete vertices and parts | ~110 |
| 7 | `michal-stu-240-7-polygon-draft` | 4.1 | Generic pending shapes (refactor), draft store and draft geometry | ~110 |
| 8a | `michal-stu-240-8a-polygon-create` | 4.2a | Create a polygon: create hook | 170 (224 with this plan edit) |
| 8b | `michal-stu-240-8b-polygon-draw-layer` | 4.2 | Draw layer, not mounted | 312 |
| 8c | `michal-stu-240-8-polygon-drawing` | 4.3 | Polygon tool | 102 |
| 9 | `michal-stu-240-9-polygon-add-part` | 5.1 | Shift + draw adds a part | ~80 |

PR 5a and PR 8b are over the 200-line target. PR 5a is one layer whose components work only together. In PR 8b the drag, the preview and the layer are one input flow, the same case as 5a. So they stay unsplit. PR 5b is over the target but under the guardrail's 215-line limit. PRs 5a, 5b and 8a–8c give measured guardrail counts.

## Global Constraints

- Do not copy code from the prototype branch `michal-stu-239-polygon-editing-prototype`. Only these values come from it, use them as they are:
  `TRACE_SPACING_PX = 12`, `CLOSE_RADIUS_PX = 8`, `DRAFT_VERTEX_RADIUS_PX = 4`, `VERTEX_RADIUS_PX = 5`,
  `EDGE_HOVER_WIDTH_PX = 12`, `UNSELECTED_PART_FILL_OPACITY = 0.15`. All are screen pixels: divide by the zoom `scale` in SVG.
- Every part keeps at least `MIN_POLYGON_PART_VERTICES` (3, from `$lib/utils`) vertices.
- Names in the GUI: "polygon", "part", "Polygon tool" (glossary). Not "ring", "sub-polygon", "multipolygon".
- Shortcut `p`, settings column `key_toolbar_polygon`, frontend key `keyToolbarPolygon`.
- Undo descriptions: `Edit polygon` (any edit), `Add polygon part`. Create uses the existing `Create annotation`.
- Analytics: `annotation_draw_started` with `{ collection_id, tool: 'polygon', parent_sample_type }` once per new polygon draft (not for an added part). `polygon_edited` with `{ collection_id, edit: PolygonEditKind }` once per saved edit, after success. Create and delete keep `annotation_created` / `annotation_deleted`.
- Save failure toast: `Failed to save the polygon. Please try again.` The polygon then shows the parts of the last write that succeeded (the save hook takes back the failed write's entry, Task 2.3).
- Saves work as box edits do (`SampleDetailsAnnotation.onBoundingBoxChanged`): each edit sends its request at once, with the parts the user sees as its undo state. No save queue, and nothing blocks edits or undo while a request runs. Overlapping requests on one annotation (an edit during a running save or undo) can race, as they can for boxes and masks today. That is accepted; fix it for all annotation types together if users hit it, not for polygons alone. So is a second action (undo, tool switch, lock, selection) during a running drag, draft or create.
- Editing works on the sample/frame detail view only. The annotation details page stays read-only for polygons, and so do locked annotations.
- Load `frontend-guide`, `clean-code` before editing frontend files; `python-guide`, `backend-guide` for Part 1 backend files; `changelog` for changelog lines; `adding-analytics-events` for Tasks 2.3 and 4.2–4.3; `pull-requests` before opening each PR.
- Frontend validation from `lightly_studio_view/` (after `nvm use`): `npx vitest run <changed test files>`, then `make static-checks` before each commit. Never run the full frontend suite.
- Commit only when the user asks (repo preference); the commit steps below mark the points where a commit belongs.

## Review Focus

1. **Save ordering is deliberately not handled** (see Global Constraints). Reviewers: flag races only if polygons are worse than boxes.
2. **Undo or redo changes the part count while a part or vertex is selected.** Expected: a selection that points past the parts, or a part level on a polygon left with one part, falls back to the annotation level; the store holds the resolved selection, so the next Esc deselects; nothing throws. Pinned in Tasks 2.1 (`resolvePolygonSelection`) and 3.3.
3. **An imported polygon that crosses the image edge.** Expected: moving one vertex doesn't clamp the others; moving a part bigger than the image moves it freely. Pinned in Task 2.1.
4. **Keys while a polygon is being drawn, with a polygon selected, also during a Space pan.** Expected: Backspace removes the last vertex, Esc cancels, Enter closes; none deletes, deselects or opens the card's class search. The container's key handler sends them to the draft only, and the card is hidden while `isDrawing`. Pinned in Tasks 4.2–4.3.
5. **Space pan in the middle of a draft or with a vertex selected.** Expected: Space keeps the draft and the selection; switching to another tool cancels the draft. Both layers are mounted by the active tool (`getActiveTool`), so Space keeps them mounted. Clicking the Drag button during a Space pan keeps `panFrom`, so the draft survives and Space release returns to the Polygon tool; the box tool behaves the same, so it stays. Pinned in Tasks 3.4 and 4.3.
6. **Deselect and reselect a polygon before the refetch of its last edit arrives, then edit again.** Expected: the polygon shows the edited shape throughout and the second save keeps the first edit. Pinned in Tasks 2.3 and 3.4.
7. **Undo right after an edit, before the edit's refetch arrives.** The refetch then returns the data the cache already has, so the server object stays. Expected: the polygon shows the undone parts and the next edit starts from them, because the undo is a write that replaces the entry. Pinned in Tasks 2.3 and 3.4.

## Polygon state

Every piece of state the plan adds, with its owner and lifetime. Checked against: Space pan, deselect, reselect, tool switch, leaving edit mode, sample change, undo, refetch (late or failed), failed save. A task that adds state adds a row here first.

| State | Owner, storage | Lives from → until | Kept through | Read by | Box or mask equivalent |
|---|---|---|---|---|---|
| Draft vertices, `addPartTo` | Draw layer; module store `usePolygonDraft` | First click → close, Esc, Backspace on the last vertex, draw layer unmount (tool switch, leaving edit mode, a selection from the sidebar, which sets `'cursor'`), sample change | Space pan | Container: key routing, edit layer `isInteractive`, add-part target | `temporaryBbox`, local, one drag |
| Shift held | Draw layer; same store | Shift down, or `shiftKey` on a mouse event → Shift up, window blur, draw layer unmount | Space pan | Add-part target | — |
| Add-part target | Derived: `draft.addPartTo`, else Shift + selected unlocked polygon | — | — | Highlight, edit layer `isInteractive`, draw layer cursor and color | — |
| Part or vertex selection | Edit layer; module store `usePolygonSelection` (the card's Esc reads it) | Click → deselect, another annotation, edit layer unmount (`{#key}` per ID; a tool other than cursor or polygon; leaving edit mode; sample change). The layer writes back the resolved selection when parts change. | Space pan, selection tool → Polygon tool, refetch | Edit layer, card Esc | — (boxes have `annotationId` only) |
| Edited parts | The container's `usePolygonSave` instance; store `editedPolygons`, one `{ base, parts }` entry per annotation ID | A write (save, undo, redo) → the next write for that ID, a new server object for it (`reuseUnchangedAnnotations` keeps the object while the data is unchanged, and then the entry equals the last write), a failed write (the entry it replaced comes back, or that entry's fallback if its write failed too), container unmount | Deselect, reselect, Space pan, tool switch | The container only, through `applyEditedPolygons`; everyone else reads the displayed list | `SampleAnnotation.boundingBox`: local in an always-mounted component, reset by `{#key selectionBox}` when the server box changes |
| Drag preview | Edit layer, local | Drag start → end | — | Edit layer | Box `onMove`, local |
| `isMovingAnnotation` | Edit layer, through the context | Drag start → end, edit layer unmount | — | Card | `SampleDetailsAnnotation`, reset on destroy |
| Created polygon before the refetch | Draw layer's `usePolygonCreate`; `usePendingShapes`, per instance | Close → the annotation is in the data, sample change, draw layer unmount | Space pan | Draw layer preview | `usePendingBbox` |
| Class request | `usePendingBoxClass`, module store | Close without a sticky class → pick or cancel, draw layer unmount, sample change | Space pan | `PendingBoxCard` | The same store |
| `isDrawing` | Draw layer, through the context | = a draft exists; `false` on unmount | Space pan | Frame arrows, card, highlight, hide rule, `isPanEnabled` (always true for `'drag'`), SLIC toolbar | Box: during its drag |
| Status, `panFrom` | Existing toolbar context | — | — | Both layers through `getActiveTool` | AI-assisted labeling overlays |

---

## Part 1 (PR 1): Shortcut setting

### Task 1.1: `key_toolbar_polygon` setting, backend and Settings dialog

**Files:**
- Create: `lightly_studio/src/lightly_studio/migrations/versions/<unix-ts>_<rev>_add_polygon_shortcut.py`
- Modify: `lightly_studio/src/lightly_studio/models/settings.py` (field in `SettingBase` after `key_toolbar_slic`, default in `SettingDefaults`)
- Modify: `lightly_studio/src/lightly_studio/resolvers/settings_resolver.py` (copy the field in the update, next to `key_toolbar_slic`)
- Modify: `lightly_studio_view/src/lib/hooks/useSettings.ts`, `lightly_studio_view/src/lib/components/Settings/settingsDialogState.svelte.ts`, `lightly_studio_view/src/lib/components/Settings/settingsDialogConfig.ts`
- Regenerate: `lightly_studio_view/src/lib/api/lightly_studio_local/` (`make export-schema` in `lightly_studio`, then `npm run generate-api-client` in `lightly_studio_view`)
- Test: `lightly_studio/tests/resolvers/test_settings_resolver.py`, `lightly_studio_view/src/lib/components/Settings/settingsDialogState.test.ts`, `lightly_studio_view/src/lib/components/Settings/SettingsDialog.test.ts`

**Interfaces:**
- Produces: `SettingView.key_toolbar_polygon: string` (default `"p"`), `settingsStore.key_toolbar_polygon`, `ShortcutSettingKey 'keyToolbarPolygon'`, tool shortcut row `{ id: 'toolbar-polygon', label: 'Polygon tool', key: 'keyToolbarPolygon' }` placed after the bounding box row.

- [ ] **Step 1: Write the failing tests**

In `test_settings_resolver.py`, extend the existing default, update and persist tests like `key_toolbar_slic`: default `== "p"`, update to `"o"`, read back `"o"`.
In `settingsDialogState.test.ts`: the form state maps `key_toolbar_polygon: 'o'` to `keyToolbarPolygon: 'o'` and back into the saved payload.
In `SettingsDialog.test.ts`: add `key_toolbar_polygon: 'p'` to the fixture; the Shortcuts tab shows a row labelled `Polygon tool` with `P`.

- [ ] **Step 2: Run the tests to verify they fail**

Run: `cd lightly_studio && uv run pytest tests/resolvers/test_settings_resolver.py`
Expected: FAIL, `SettingView` has no attribute `key_toolbar_polygon`.

- [ ] **Step 3: Add the column and field**

Migration: `add_column("setting", sa.Column("key_toolbar_polygon", sa.String(), nullable=False, server_default="p"))`, downgrade drops it. `down_revision` is the current head (check `uv run alembic heads` from `lightly_studio/src/lightly_studio`; `4a26bbcf161f` at the time of writing). Field description: `"Key to activate the polygon tool in the toolbar"`.

- [ ] **Step 4: Regenerate the API client, then wire the frontend**

`useSettings` default `key_toolbar_polygon: 'p'`; dialog state maps `keyToolbarPolygon` both ways with fallback `'p'`, as `keyToolbarSlic` does.

- [ ] **Step 5: Run the tests to verify they pass**

Run: `cd lightly_studio && make static-checks && uv run pytest tests/resolvers/test_settings_resolver.py`
Run: `cd lightly_studio_view && npx vitest run src/lib/components/Settings && make static-checks`
Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git commit -m "feat: add a configurable shortcut setting for the polygon tool"
```
No changelog line: the tool arrives in Part 4.

---

## Part 2 (PRs 2–3): Geometry and saving

### Task 2.1: Polygon geometry and selection functions (PR 2)

**Files:**
- Create: `lightly_studio_view/src/lib/utils/polygonGeometry.ts`, `lightly_studio_view/src/lib/utils/polygonSelection.ts`
- Modify: `lightly_studio_view/src/lib/utils/index.ts` (export both)
- Test: `lightly_studio_view/src/lib/utils/polygonGeometry.test.ts`, `lightly_studio_view/src/lib/utils/polygonSelection.test.ts`

**Interfaces:**
- Produces (`polygonGeometry.ts`); every function returns new arrays and never mutates its input:
  ```ts
  export type PolygonPoint = [number, number];
  export type PolygonParts = PolygonPoint[][];          // same shape as AnnotationUpdateInput['polygons']
  export interface ImageBounds { width: number; height: number }

  export const clampPoint: (point: PolygonPoint, bounds: ImageBounds) => PolygonPoint;
  export const getPartsBox: (parts: PolygonParts) => BoundingBox;      // from $lib/types
  export const moveVertex: (parts: PolygonParts, partIndex: number, vertexIndex: number, point: PolygonPoint) => PolygonParts;
  export const insertVertex: (parts: PolygonParts, partIndex: number, edgeStartIndex: number, point: PolygonPoint) => PolygonParts; // new vertex at edgeStartIndex + 1
  export const projectOntoSegment: (start: PolygonPoint, end: PolygonPoint, point: PolygonPoint) => PolygonPoint; // closest point, clamped to the segment
  /** Moves one part, or all parts when partIndex is null. Clamps the offset only if the moved box fits in bounds. */
  export const translateParts: (parts: PolygonParts, partIndex: number | null, offset: PolygonPoint, bounds: ImageBounds) => PolygonParts;
  /** null: the annotation itself must be deleted. */
  export const deleteVertex: (parts: PolygonParts, partIndex: number, vertexIndex: number) => PolygonParts | null;
  export const deletePart: (parts: PolygonParts, partIndex: number) => PolygonParts | null;
  ```
- Produces (`polygonSelection.ts`), the selection below the annotation level, as pure transitions:
  ```ts
  export type PolygonSelection =
      | { level: 'annotation' }
      | { level: 'part'; partIndex: number }
      | { level: 'vertex'; partIndex: number; vertexIndex: number; fromPart: boolean };
  export const ANNOTATION_LEVEL: PolygonSelection;
  export const clickPolygonPart: (current: PolygonSelection, partIndex: number, partCount: number) => PolygonSelection;
  export const clickPolygonVertex: (current: PolygonSelection, partIndex: number, vertexIndex: number) => PolygonSelection;
  /** null when already at the annotation level. */
  export const stepUpPolygonSelection: (current: PolygonSelection) => PolygonSelection | null;
  /** Falls back to the annotation level when an index points past the parts. */
  export const resolvePolygonSelection: (current: PolygonSelection, parts: PolygonParts) => PolygonSelection;
  ```
  Transitions: `clickPolygonPart` from annotation → part (annotation if `partCount === 1`); from part i on i → annotation; from part i on j → part j; from vertex → part of the click (annotation if one part). `clickPolygonVertex` sets `fromPart` to whether the current level is `part`; a click on another vertex of the same part keeps the current `fromPart`. `stepUp`: vertex → `fromPart ? part : annotation`; part → annotation. `resolvePolygonSelection` also drops the part level when one part is left: a part selection becomes the annotation level, a vertex keeps `fromPart: false`.

- [ ] **Step 1: Write the failing tests**

```ts
const square: PolygonParts = [[[0, 0], [10, 0], [10, 10], [0, 10]]];
const triangle: PolygonPoint[] = [[20, 20], [30, 20], [25, 30]];
const bounds = { width: 100, height: 100 };

it('moveVertex replaces one vertex only', () => {
    expect(moveVertex(square, 0, 2, [12, 12])).toEqual([[[0, 0], [10, 0], [12, 12], [0, 10]]]);
});
it('insertVertex adds the vertex after the edge start', () => {
    expect(insertVertex(square, 0, 3, [0, 5])[0]).toEqual([[0, 0], [10, 0], [10, 10], [0, 10], [0, 5]]);
});
it('projectOntoSegment clamps to the segment ends', () => {
    expect(projectOntoSegment([0, 0], [10, 0], [5, 3])).toEqual([5, 0]);
    expect(projectOntoSegment([0, 0], [10, 0], [-5, 3])).toEqual([0, 0]);
});
it('translateParts clamps a part that fits in the image', () => {
    expect(translateParts(square, 0, [-5, 95], bounds)).toEqual([[[0, 90], [10, 90], [10, 100], [0, 100]]]);
});
it('translateParts does not clamp a part larger than the image', () => {
    const huge: PolygonParts = [[[-10, 0], [120, 0], [120, 50]]];
    expect(translateParts(huge, null, [5, 0], bounds)).toEqual([[[-5, 0], [125, 0], [125, 50]]]);
});
it('translateParts moves only the given part', () => {
    expect(translateParts([square[0], triangle], 1, [1, 1], bounds)[0]).toBe(square[0]);
});
it('deleteVertex removes a triangle part, and null for the last part', () => {
    expect(deleteVertex([square[0], triangle], 1, 0)).toEqual([square[0]]);
    expect(deleteVertex([triangle], 0, 0)).toBeNull();
    expect(deleteVertex(square, 0, 1)).toEqual([[[0, 0], [10, 10], [0, 10]]]);
});
it('deletePart returns null for the last part', () => {
    expect(deletePart([square[0], triangle], 0)).toEqual([triangle]);
    expect(deletePart(square, 0)).toBeNull();
});
it('does not mutate its input', () => { /* structuredClone before, toEqual after, for moveVertex and translateParts */ });
```

```ts
it('a polygon with one part has no part level', () => {
    expect(clickPolygonPart(ANNOTATION_LEVEL, 0, 1)).toEqual(ANNOTATION_LEVEL);
});
it('a click on the selected part selects the whole polygon', () => {
    expect(clickPolygonPart({ level: 'part', partIndex: 1 }, 1, 2)).toEqual(ANNOTATION_LEVEL);
});
it('Esc from a vertex returns to the level it was picked from', () => {
    const fromPart = clickPolygonVertex({ level: 'part', partIndex: 1 }, 1, 2);
    expect(stepUpPolygonSelection(fromPart)).toEqual({ level: 'part', partIndex: 1 });
    expect(stepUpPolygonSelection(clickPolygonVertex(ANNOTATION_LEVEL, 0, 2))).toEqual(ANNOTATION_LEVEL);
    expect(stepUpPolygonSelection(ANNOTATION_LEVEL)).toBeNull();
});
it('another vertex of the same part keeps the level it was picked from', () => {
    const fromPart = clickPolygonVertex({ level: 'part', partIndex: 1 }, 1, 2);
    expect(clickPolygonVertex(fromPart, 1, 0)).toEqual({ level: 'vertex', partIndex: 1, vertexIndex: 0, fromPart: true });
});
it('a selection past the parts falls back to the annotation level', () => {
    expect(resolvePolygonSelection({ level: 'part', partIndex: 1 }, square)).toEqual(ANNOTATION_LEVEL);
    expect(resolvePolygonSelection({ level: 'vertex', partIndex: 0, vertexIndex: 4, fromPart: false }, square)).toEqual(ANNOTATION_LEVEL);
});
it('a polygon left with one part has no part level', () => {
    expect(resolvePolygonSelection({ level: 'part', partIndex: 0 }, square)).toEqual(ANNOTATION_LEVEL);
    expect(resolvePolygonSelection({ level: 'vertex', partIndex: 0, vertexIndex: 1, fromPart: true }, square))
        .toEqual({ level: 'vertex', partIndex: 0, vertexIndex: 1, fromPart: false });
});
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `npx vitest run src/lib/utils/polygonGeometry.test.ts src/lib/utils/polygonSelection.test.ts`
Expected: FAIL, modules not found.

- [ ] **Step 3: Implement both files** to the signatures above. `translateParts` clamps the offset with the box of the moved parts: if `box.width <= bounds.width && box.height <= bounds.height`, clamp so the box stays inside, else apply the offset as is.

- [ ] **Step 4: Run the tests to verify they pass**, then `make static-checks`.

- [ ] **Step 5: Commit** — `feat: add polygon edit geometry and selection transitions`

### Task 2.2: Polygon undo entry (PR 3)

**Files:**
- Create: `lightly_studio_view/src/lib/services/addPolygonUpdateToUndoStack.ts`
- Test: `lightly_studio_view/src/lib/services/addPolygonUpdateToUndoStack.test.ts`

**Interfaces:**
- Consumes: `PolygonParts` (Task 2.1), `ReversibleAction` from `$lib/hooks/useReversibleActions`.
- Produces:
  ```ts
  export const POLYGON_EDIT_GROUP_ID = 'polygon-edit';
  export const addPolygonUpdateToUndoStack: (params: {
      annotationId: string;
      previous: PolygonParts;
      next: PolygonParts;
      description: 'Edit polygon' | 'Add polygon part';
      addReversibleAction: (action: ReversibleAction) => void;
      /** The save hook's history write (Task 2.3). It resolves the ID, records the parts and refetches. */
      write: (annotationId: string, parts: PolygonParts) => Promise<void>;
  }) => void;
  ```
  Undo calls `write(annotationId, previous)`, redo `write(annotationId, next)`. The entry sends no request of its own, so undo and redo can't skip the hook's bookkeeping.

- [ ] **Step 1: Write the failing tests** (model: `addAnnotationUpdateToUndoStack.test.ts`)
  - `undo writes the previous parts`
  - `redo writes the next parts`
  - `entry has the description and group ID` (`'Add polygon part'`, `POLYGON_EDIT_GROUP_ID`)
- [ ] **Step 2: Run to verify they fail** — `npx vitest run src/lib/services/addPolygonUpdateToUndoStack.test.ts`
- [ ] **Step 3: Implement** `addPolygonUpdateToUndoStack`.
- [ ] **Step 4: Run to verify they pass**, then `make static-checks`.
- [ ] **Step 5: Commit** — `feat: add the undo and redo entry for polygon edits`

### Task 2.3: Save hook

**Files:**
- Create: `lightly_studio_view/src/lib/hooks/usePolygonSave/usePolygonSave.ts`, `lightly_studio_view/src/lib/services/editedPolygon.ts`
- Modify: `lightly_studio_view/src/lib/hooks/index.ts` (export `usePolygonSave`, `type PolygonEditKind`)
- Modify: `lightly_studio_view/src/lib/hooks/useUpdateAnnotationsMutation/useUpdateAnnotationsMutation.ts` (prefactor, its own commit: fire `annotation_label_updated` only when the input has a `label_name`; today each single update fires it, so each polygon edit, undo and redo would too), with its test
- Test: `lightly_studio_view/src/lib/hooks/usePolygonSave/usePolygonSave.test.ts`, `lightly_studio_view/src/lib/services/editedPolygon.test.ts`

**Interfaces:**
- Consumes: `useUpdateAnnotationsMutation` (`updateAnnotations(inputs, collectionId?, options?)`), `useGlobalStorage().addReversibleAction`, `usePostHog`, `annotationIds` from `$lib/services/annotationIdMap`, `HISTORY_REQUEST`, Task 2.2.
- Produces:
  ```ts
  export type PolygonEditKind =
      | 'move_vertex' | 'insert_vertex' | 'delete_vertex'
      | 'move_part' | 'delete_part' | 'move_polygon' | 'add_part';
  export type SavePolygon = (input: {
      annotationId: string; previous: PolygonParts; next: PolygonParts; edit: PolygonEditKind;
  }) => Promise<boolean>;   // resolves to whether it saved
  export function usePolygonSave(params: {
      getCollectionId: () => string;
      /** The server's annotations of the shown sample (the container's `annotations`). */
      getAnnotations: () => AnnotationView[];
      refetch: () => void;
  }): {
      editedPolygons: Readable<EditedPolygons>;
      save: SavePolygon;
  }

  // editedPolygon.ts: the parts the server data doesn't have yet (see "Polygon state")
  /** `displayed` is `base` with the parts and their box, built once per write, so the displayed list keeps one object per entry. */
  export interface EditedPolygon { base: AnnotationView; parts: PolygonParts; displayed: AnnotationView }
  export const createEditedPolygon: (base: AnnotationView, parts: PolygonParts) => EditedPolygon;
  export type EditedPolygons = Partial<Record<string, EditedPolygon>>;   // by annotation ID
  /** Replaces each annotation whose entry has it as `base` with the entry's `displayed`. Other objects stay the same. */
  export const applyEditedPolygons: (annotations: AnnotationView[], edited: EditedPolygons) => AnnotationView[];
  ```
  The hook has one private `write(annotationId, parts, options)`, the only code that sends polygon parts:
  1. `id = annotationIds.resolve(annotationId)`. If `getAnnotations()` has that ID, set `editedPolygons[id] = createEditedPolygon(<that object>, parts)`, so the displayed list shows the parts at once. An annotation that is not shown (an undo after a sample change) gets no entry. After its request succeeds, the entry it replaced is dropped if it is still there: the cache can still hold that entry's `base`, which would show the old parts again. A failed request keeps the entry, as the server still has its parts.
  2. `updateAnnotations([{ annotation_id: id, collection_id, polygons: parts }], collectionId, options)`, then `refetch()`.
  3. On error: if the entry is still the one this write set (same object), put back its fallback, or drop it if there is none. Then rethrow. A write's fallback is the entry it replaced; when that entry's own write fails first, the fallback becomes that write's fallback. So two overlapping writes that both fail never show parts the server rejected: the fallback holds the last parts that reached the server, which the cache may not have yet.

  `save` = `write(annotationId, next)`, then `addPolygonUpdateToUndoStack` (description `Add polygon part` for `add_part`, else `Edit polygon`; its `write` is the hook's `write` with `HISTORY_REQUEST`), then `trackEvent('polygon_edited', { collection_id, edit })`. On error: `toast.error('Failed to save the polygon. Please try again.')`, no undo entry, no event, resolve `false`. Entries are never dropped on success: `applyEditedPolygons` ignores an entry once the server sends a new object for its ID. Must be called during component init (it uses TanStack hooks).

- [ ] **Step 1: Write the failing tests** (mock `useUpdateAnnotationsMutation`, `usePostHog`, `useGlobalStorage` with `vi.mock`, as in `useUpdateAnnotationsMutation.test.ts`)
  - `saves the parts and adds one undo entry` — `updateAnnotations` called with `[{ annotation_id: 'a', collection_id: 'c', polygons: next }]`; `addReversibleAction` called once with `description: 'Edit polygon'`.
  - `fires polygon_edited after success` — `trackEvent('polygon_edited', { collection_id: 'c', edit: 'move_vertex' })`.
  - `a failed save shows the toast, adds nothing and resolves false`.
  - `a save records the parts before the request, a failed save drops them`.
  - `a failed save does not drop the entry of a newer save`.
  - `a failed save after a saved edit shows that edit again, not the cached parts` (save B resolves, no refetch; save C fails: the entry is B's). The same for a failed undo.
  - `overlapping failed saves do not show the parts of either` (saves B and C run; B fails, then C fails: the entry from before B, or none).
  - `undo records the previous parts and sends them with HISTORY_REQUEST` — run the undo of the added action: `editedPolygons['a'].parts` is `previous`, with the same `base`.
  - `undo targets the current ID after the annotation was re-created` (`annotationIds.replace('a', 'b')` → `annotation_id: 'b'`).
  - `a write for an annotation that is not shown records nothing`.
  - `an undo for an annotation that is no longer shown drops its entry`.
  - `a failed undo for an annotation that is no longer shown keeps its entry`.
  - `editedPolygon.test.ts`: `createEditedPolygon` sets the parts and the box that contains them; `applyEditedPolygons` returns the entry's `displayed` for an annotation that is its `base` (the same object on each call, so a refetch that changes nothing does not redraw the polygon), ignores the entry for a new object with the same ID (refetch), and keeps the other objects.
- [ ] **Step 2: Run to verify they fail** — `npx vitest run src/lib/hooks/usePolygonSave/usePolygonSave.test.ts`
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run to verify they pass**, then `make static-checks`.
- [ ] **Step 5: Commit** — `feat: add the polygon save hook with undo`

---

## Part 3 (PRs 4–6): Editing

### Task 3.1: Selection store and Esc in the annotation card (PR 4)

**Files:**
- Create: `lightly_studio_view/src/lib/hooks/usePolygonSelection/usePolygonSelection.ts`
- Modify: `lightly_studio_view/src/lib/hooks/index.ts`
- Modify: `lightly_studio_view/src/lib/components/SampleDetails/AnnotationCard/useAnnotationCardActions.svelte.ts` (Esc steps up first, the close button still closes)
- Modify: `lightly_studio_view/src/lib/components/SampleDetails/AnnotationCard/AnnotationCardLayer/AnnotationCardLayer.svelte` (`CARD_TYPES` gets `AnnotationType.POLYGON`)
- Test: `lightly_studio_view/src/lib/hooks/usePolygonSelection/usePolygonSelection.test.ts`, `lightly_studio_view/src/lib/components/SampleDetails/AnnotationCard/useAnnotationCardActions.svelte.test.ts`

**Interfaces:**
- Consumes: Task 2.1 selection functions.
- Produces (module-level store, like `usePendingBoxClass`; the edit layer clears it when it unmounts, Task 3.3):
  ```ts
  export function usePolygonSelection(): {
      /** The sub-selection of `annotationId`; any other ID is at the annotation level. */
      selection: Readable<{ annotationId: string; selection: PolygonSelection } | null>;
      set(annotationId: string, selection: PolygonSelection): void;
      /** false when `annotationId` is already at the annotation level. */
      canStepUp(annotationId: string): boolean;
      /** Does nothing when `canStepUp` is false. */
      stepUp(annotationId: string): void;
      clear(): void;
  }
  ```
  Card actions: `escape` (the compact card's Esc) calls `stepUp` when `canStepUp`, else `close`. `close` (the header's close button) always deselects.

- [ ] **Step 1: Write the failing tests**
  - store: `stepUp leaves the selection of another annotation unchanged`, `stepUp moves a part selection to the annotation level`.
  - card actions: `escape steps up from a selected part before it deselects` — after `set(id, { level: 'part', partIndex: 0 })`, first `escape()` keeps `annotationId`, second sets it to `null`; `close deselects also when a polygon part is selected`.
  (The card showing for a polygon is pinned in Task 3.4's container test.)
- [ ] **Step 2: Run to verify they fail.**
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run to verify they pass**, then `make static-checks`.
- [ ] **Step 5: Commit** — `feat: show the annotation card for polygons and step up the polygon selection on Esc`

### Task 3.2: Edit drags

**Files:**
- Create: `lightly_studio_view/src/lib/components/SampleDetails/PolygonEditLayer/createPolygonEditDrags.ts`
- Test: `lightly_studio_view/src/lib/components/SampleDetails/PolygonEditLayer/createPolygonEditDrags.test.ts`

**Interfaces:**
- Consumes: Task 2.1 geometry.
- Produces: three `d3-drag` behaviors that share one callback set. They read image coordinates from `event.x/event.y` (the handles live in the zoomed SVG group, so d3 already gives image pixels).
  ```ts
  export interface PolygonDragCallbacks {
      getParts: () => PolygonParts;
      bounds: ImageBounds;
      onStart: () => void;                    // sets isMovingAnnotation
      onPreview: (parts: PolygonParts) => void;
      /** `previous` is the `getParts()` result from the drag start, never the preview. Only when the parts changed. */
      onCommit: (previous: PolygonParts, next: PolygonParts, edit: PolygonEditKind) => void;
      onEnd: () => void;                      // always, after onCommit
  }
  export const createVertexDrag: (callbacks: PolygonDragCallbacks, partIndex: number, vertexIndex: number) => DragBehavior<SVGCircleElement, unknown, unknown>;
  /** Inserts the vertex on the first move, then moves it. Commits 'insert_vertex'. */
  export const createSplitDrag: (callbacks: PolygonDragCallbacks, partIndex: number, edgeStartIndex: number) => DragBehavior<SVGCircleElement, unknown, unknown>;
  /** Moves the part, or all parts when partIndex is null. A drag without movement calls onClick instead. */
  export const createFillDrag: (callbacks: PolygonDragCallbacks & { onClick: () => void }, partIndex: number | null) => DragBehavior<SVGPathElement, unknown, unknown>;
  ```
  Vertex and split points go through `clampPoint`; fill drags use `translateParts` from the parts at drag start. Edits: vertex → `move_vertex`, fill → `move_part` or `move_polygon`.
  One gesture at a time: a second touch during a drag is ignored. The click distance reads the client position of the touch from `changedTouches` for a touch event. A fill drag that leaves the click distance is never a click, even if it ends at its start. `onEnd` runs in `finally`.

- [ ] **Step 1: Write the failing tests** — call the behavior's `on('start'|'drag'|'end')` listeners directly with fake events (`{ x, y, subject: { x, y } }`):
  - `vertex drag clamps the vertex to the image and commits move_vertex`
  - `split drag inserts one vertex and commits insert_vertex` (two drag events → one inserted vertex, at the last position)
  - `fill drag without movement calls onClick and commits nothing`
  - `fill drag of the annotation moves all parts and commits move_polygon`
  - `a drag commits the parts from its start as previous` (`getParts` returns the preview after the first move: `previous` is still the start parts)
  - `onEnd runs after onCommit`, `onEnd runs when onCommit throws`
  - `touch fill drag that stays within the click distance calls onClick`, `a second touch during a drag is ignored`
- [ ] **Step 2–4: Run failing, implement, run passing**, then `make static-checks`.
- [ ] **Step 5: Commit** — `feat: add the drags that edit polygon vertices and parts`

### Task 3.3: Edit layer (PR 5a)

**Files:**
- Create in `lightly_studio_view/src/lib/components/SampleDetails/PolygonEditLayer/`:
  - `PolygonEditLayer.svelte` — owns the drag preview and the save; renders the parts below.
  - `PolygonPartFills/PolygonPartFills.svelte` — one fill path per part, the outline, fill drags.
  - `PolygonVertexHandles/PolygonVertexHandles.svelte` — vertex circles.
  - `index.ts`
- Test: `PolygonEditLayer.test.ts` next to the component.

**Interfaces:**
- Consumes: Tasks 2.1–3.2, `useAnnotationLabelContext().setIsMovingAnnotation`.
- Produces:
  ```ts
  // PolygonEditLayer props
  interface Props {
      annotation: AnnotationView;   // a polygon annotation from the displayed list
      collectionId: string;
      scale: number;
      bounds: ImageBounds;
      colorStroke: string;
      colorFill: string;            // the annotation's fill color, with alpha
      save: SavePolygon;            // the container's (Task 2.3)
      refetch: () => void;          // for the delete in Task 3.5
      /** false while drawing, while Shift adds a part, or during a Space pan. */
      isInteractive: boolean;
      /** Same value the container passes to SampleDetailsAnnotation's label. */
      showLabel: boolean;
  }
  ```
  Behaviour:
  - Label: when `showLabel`, render `SampleAnnotationLabel` at the top-left of `getPartsBox(parts)`, as `SampleAnnotation` does.
  - Parts: `parts` = the drag preview while a drag runs, else the annotation's own parts; the displayed list already has the edited ones (Task 3.4). Each edit calls `save({ annotationId: annotation.sample_id, previous, next, edit })`, where `previous` is the parts before the edit: a drag passes the ones from its start (Task 3.2), not the preview, or undo would restore the dragged shape. The save hook records it, so the layer keeps no copy of its own, and a refetch, undo or failed save needs no handling here.
  - Selection: `resolvePolygonSelection($selection for this annotation, parts)`; when it differs from the stored one, the layer `set`s it, so the card's Esc steps from what is shown. Fill click → `clickPolygonPart`; vertex pointerdown → `clickPolygonVertex`.
  - Lifetime: `clear()` of the selection store on destroy. The container mounts one layer per annotation (Task 3.4), so deselecting, selecting another polygon, leaving edit mode or changing the sample starts at the annotation level.
  - Fills: annotation level: every part fill opacity 0 (still `pointer-events="all"` while `isInteractive`). Part level: selected part 0, others `UNSELECTED_PART_FILL_OPACITY`. Selected part/whole polygon: outline in `hsl(var(--primary))`; others `colorStroke`. All strokes `vector-effect="non-scaling-stroke"`, width 2.
  - Vertex handles: `r = VERTEX_RADIUS_PX / scale`, white fill, `colorStroke` stroke; the selected vertex filled with `colorStroke`. Shown for every part at annotation level, for the selected part at part/vertex level.
  - Each drag: `setIsMovingAnnotation(true)` on start, `false` on end and on destroy during a drag (the card hides meanwhile), as `SampleDetailsAnnotation` does. The card follows the edit through the displayed list (Task 3.4), so no `setMovedAnnotation`.
  - `isInteractive === false` → `pointer-events="none"` on every fill, handle and split target itself, not only on the group: an explicit `pointer-events="all"` on a child overrides the group's `none`.

- [ ] **Step 1: Write the failing tests** (render with the annotation label context and `save: vi.fn()`):
  - `shows a handle for every vertex at the annotation level`
  - `a click on a part of a two-part polygon selects the part and restores the other part's fill` (other fill `fill-opacity` `0.15`, handles only on the clicked part)
  - `a drag saves the moved parts with the parts before it as previous` (`save` with the annotation's ID)
  - `shows the new parts when the annotation prop changes` (rerender with other parts, no drag running)
  - `a selection past the parts after undo falls back to the annotation level and is stored` (selection part 1, rerender with one part → handles on all vertices, store at the annotation level, no throw)
  - `unmounting during a drag sets isMovingAnnotation to false`
  - `the layer ignores pointer input while isInteractive is false` (each fill path and handle has `pointer-events="none"`)
  - `unmounting clears the part or vertex selection`
  - `handle radius stays 5 screen pixels` (`scale: 2` → `r="2.5"`)
  - `shows the class label at the moved box when showLabel is set`
- [ ] **Step 2: Run to verify they fail.**
- [ ] **Step 3: Implement** the components; keep each under 100 lines.
- [ ] **Step 4: Run to verify they pass**, then `make static-checks`.
- [ ] **Step 5: Commit** — `feat: add the polygon edit layer`

### Task 3.4: Mount the edit layer in the detail view (PR 5b)

**Files:**
- Modify: `lightly_studio_view/src/lib/components/SampleDetails/SampleDetailsImageContainer/SampleDetailsImageContainer.svelte`
- Modify: `lightly_studio_view/src/lib/components/SampleDetails/SampleDetailsImageContainer/SampleDetailsImageContainer.helpers.ts` (new helper)
- Modify: `lightly_studio_view/src/lib/components/SampleAnnotation/SampleAnnotation.svelte` (remove the read-only TODO)
- Modify: `lightly_studio_view/src/lib/contexts/SampleDetailsToolbar.svelte.ts` (new `getActiveTool`), `lightly_studio_view/src/lib/hooks/useAssistedLabelingTools/useAssistedLabelingTools.svelte.ts` (use it)
- Modify: `lightly_studio_view/src/lib/components/SampleDetails/SampleDetailsToolbar/SampleDetailsToolbar.svelte` (prefactor: the end of a Space pan keeps the selection), test `SampleDetailsToolbar.test.ts`
- Modify: `CHANGELOG.md`
- Test: `SampleDetailsImageContainer.helpers.test.ts`, `SampleDetailsImageContainer.test.ts`, `contexts/SampleDetailsToolbar.test.ts`

**Interfaces:**
- Produces:
  ```ts
  export const getEditablePolygon: (params: {
      annotations: AnnotationView[]; selectedId: string | null | undefined;
      isEditingMode: boolean; activeTool: ToolbarStatus | undefined; isOnAnnotationDetailsView: boolean;
      isLocked: (id: string) => boolean;
  }) => AnnotationView | undefined;
  ```
  Returns the selected polygon when editing, the active tool is `'cursor'` (Part 4 adds `'polygon'`), not on the annotation details view, and not locked.
  `activeTool` is `status === 'drag' ? panFrom : status`. Add it here as `getActiveTool(context)` in `contexts/SampleDetailsToolbar.svelte.ts` and use it in `useAssistedLabelingTools` too, so both use one rule:
  ```ts
  /** The tool in use: a Space pan keeps the tool it interrupts. */
  export const getActiveTool = (context: SampleDetailsToolbarContext): ToolbarStatus | undefined =>
      context.status === 'drag' ? context.panFrom : context.status;
  ```
  So the layer and its selection stay through a Space pan, with `isInteractive={context.status !== 'drag'}` so the pan reaches `ZoomableContainer`. The Drag button (no `panFrom`) unmounts it.
  Prefactor, its own commit first: today the toolbar's status effect calls `setAnnotationId(null)` each time the status becomes `'cursor'`, also when a Space pan ends, so a pan deselects (boxes too). The effect remembers the status before `'drag'`. When the status returns from `'drag'` to `'cursor'` and was `'cursor'` before, it skips only `setAnnotationId(null)`; the other resets run as today. A switch to the selection tool from any other tool still deselects. (Selection tool → Drag button → selection tool now keeps the selection too.)
  Annotations: the container keeps today's `annotations` (server objects, `reuseUnchangedAnnotations`) and creates the one save hook: `const { editedPolygons, save } = usePolygonSave({ getCollectionId, getAnnotations: () => annotations, refetch })` (Task 2.3). It adds `displayedAnnotations = applyEditedPolygons(annotations, $editedPolygons)`. Everything after that reads `displayedAnnotations`: `actualAnnotationsToShow` (rendering, card layer, labels) and `getEditablePolygon`. Only the hook reads `annotations`. The layers get `save` as a prop.
  The container hides that annotation's `SampleDetailsAnnotation` (the edit layer draws it) and renders `PolygonEditLayer` inside `{#key editablePolygon.sample_id}` (one layer per annotation, so its selection never carries over) after the tool layers block, so it sits above every interaction rect (Part 4's draw rect too), with `class:invisible={$isHidden}`. Wrap it in `<g bind:this={polygonEditGroup}>`; `handleCanvasClick` returns early when the target is inside it, like it does for `annotationLayer`. Without this early return, a click on a handle or a fill would select the vertex or part, then bubble up and clear the selection. Colors from `getColorByLabel`/custom colors as `SampleAnnotation` does (extract the color derivation from `SampleAnnotation.svelte` into `getAnnotationColors(annotation, ...)` in `SampleAnnotation/utils.ts` so both use one rule).
  Changelog: `- Edit polygons in the detail view: drag vertices, parts or the whole polygon.`

- [ ] **Step 1: Write the failing tests** — context: `getActiveTool` returns `panFrom` during a pan, else the status. Helper: returns the polygon for `'cursor'`; `undefined` for a box, a locked polygon, the annotation details view, and the Drag tool. Toolbar: `a Space pan from the selection tool keeps the selected annotation` (status `'cursor'` → `'drag'` → `'cursor'`: `annotationId` unchanged); `switching to the selection tool from another tool deselects`. Container: `a Space pan keeps the vertex selection` (status `'drag'`, `panFrom: 'cursor'`: handles render with `pointer-events="none"`, selection unchanged; then status back to `'cursor'`: still selected); `deselecting and selecting the polygon again starts at the annotation level`; `a saved move survives deselect and reselect before the refetch` (save resolves, the refetch is held back: the deselected polygon and then the edit layer show the moved vertex, and a second drag's `previous` has it); `undo before the refetch shows the previous parts` (save resolves, undo runs, the refetch returns the unchanged server object: the handles are at the previous parts, and the next drag's `previous` has them); `the card follows a moved polygon before the refetch`. With a selected polygon in edit mode, `data-testid="polygon-vertex-handle"` count equals the vertex count, `annotation_polygon` for that ID is not rendered twice, and `data-testid="annotation-card"` is shown; `a click on a vertex handle keeps the selection` — `annotationId` unchanged after a click on a `polygon-vertex-handle`, `null` after a click on the image.
- [ ] **Step 2–4: Run failing, implement, run passing**, then `make static-checks`.
- [ ] **Step 5: Check in the app** (`run` skill): select an imported polygon, drag a vertex, move a part, move the whole polygon, undo and redo each; repeat on a video frame.
- [ ] **Step 6: Commit** — `feat: edit polygons in the detail view`

### Task 3.5: Insert and delete vertices and parts (PR 6)

**Files:**
- Create: `PolygonEditLayer/PolygonEdgeSplitHandle/PolygonEdgeSplitHandle.svelte` — hover target per edge and the split point, with `createSplitDrag` (Task 3.2).
- Modify: `PolygonEditLayer/PolygonEditLayer.svelte` (split handles, exported `handleKeyDown`)
- Modify: `SampleDetailsImageContainer.svelte` (the polygon key handler)
- Modify: `lightly_studio_view/src/lib/components/SampleDetails/SampleDetailsPanel.svelte` (`handleDeleteKeyDown` returns early on `event.defaultPrevented`)
- Modify: `CHANGELOG.md` (extend the Task 3.4 line)
- Test: `PolygonEditLayer.test.ts`, `SampleDetailsImageContainer.test.ts`, `SampleDetailsPanel.test.ts`

**Interfaces:**
- Consumes: Tasks 3.2–3.4, `useDeleteAnnotationWithUndo`, `isDeleteKey`, `isTextInputTarget`, `isOverlayTarget` from `$lib/utils`.
- Produces: the polygon key handler in the container, the only window key listener for polygons:
  ```ts
  // <svelte:window onkeydowncapture={handlePolygonKeyDown} />
  const handlePolygonKeyDown = (event: KeyboardEvent) => {
      if (isTextInputTarget(event.target) || isOverlayTarget(event.target)) return;
      // The component instance (`<PolygonEditLayer bind:this={polygonEditLayer}>`), not the
      // `polygonEditGroup` element of Task 3.4. Task 4.3 asks the draw layer first.
      if (polygonEditLayer?.handleKeyDown(event)) {
          event.preventDefault();
          event.stopPropagation();
      }
  };
  ```
  Each layer exports `handleKeyDown(event): boolean` (true when it used the key) and adds no window listener that uses a key (Task 5.1 only reads Shift). Capture phase, so it runs before the panel; the panel skips `defaultPrevented` keys. The card's compact view ignores Delete and Backspace, so it doesn't conflict.
  Behaviour:
  - Split point: an invisible line per edge with `stroke-width = EDGE_HOVER_WIDTH_PX / scale`; on pointermove it shows a circle (`r = VERTEX_RADIUS_PX / scale`) at `projectOntoSegment`. Only on the edges of parts with handles.
  - Edit layer `handleKeyDown`: Delete/Backspace (`isDeleteKey`, so a held key deletes once) at every level, so the layer owns Delete for the polygon it shows: at the annotation level → `deleteWithUndo(annotation, refetch)`; else `deleteVertex`/`deletePart`; `null` → `deleteWithUndo(annotation, refetch)`, as the panel deletes a box (`annotation` is the displayed one, so the delete's undo restores the parts the user saw); else `save(...)` with `delete_vertex`/`delete_part`.
  - Selection after an edit: after a vertex delete → its part if it remains and the polygon has more than one part, else the annotation level; after a part delete → annotation level; after an insert → the new vertex. When the annotation was deleted, nothing is selected: the layer clears `annotationId`, as `SampleDetailsPanel` does.
  Changelog line becomes: `- Edit polygons in the detail view: drag vertices, parts or the whole polygon, insert a vertex on an edge, and delete vertices or parts.`

- [ ] **Step 1: Write the failing tests** (mock `useDeleteAnnotationWithUndo` too):
  - `dragging the split point of an edge saves one inserted vertex and selects it`
  - `Delete on a selected vertex of a triangle part saves without that part` (`save` with `edit: 'delete_vertex'`, `next` without the part)
  - `a repeated Delete press does nothing` (`repeat: true`)
  - `Delete at the annotation level deselects the deleted polygon`
  - `Delete on the selected last part deletes the annotation` (`deleteWithUndo` called, `save` not)
  - `Delete at the annotation level deletes the annotation with the displayed parts` (`deleteWithUndo` called with the layer's `annotation`, `handleKeyDown` returns `true`)
  - container: `Delete on a selected vertex is prevented, Backspace in a text input is not`
  - panel: `Delete that the edit layer handled does not delete the annotation` (`defaultPrevented` → `deleteWithUndo` not called)
- [ ] **Step 2–4: Run failing, implement, run passing**, then `make static-checks`.
- [ ] **Step 5: Check in the app**: split an edge, delete a vertex, delete a part, delete the last part; undo and redo each.
- [ ] **Step 6: Commit** — `feat: insert and delete polygon vertices and parts`

---

## Part 4 (PRs 7–8c): Drawing

### Task 4.1: Draft store and draft geometry (PR 7)

**Files:**
- Create: `lightly_studio_view/src/lib/components/SampleDetails/PolygonDrawLayer/polygonDraft.ts`, `.../PolygonDrawLayer/usePolygonDraft.ts`
- Test: `polygonDraft.test.ts`, `usePolygonDraft.test.ts` next to them
- Move: `SampleObjectDetectionRect/createLabelIdLookup.ts` (+ test) → `lightly_studio_view/src/lib/services/createLabelIdLookup.ts`; update the box import.
- Modify: `SampleObjectDetectionRect/usePendingBbox.ts` → generic `usePendingShapes<TShape>()` in `$lib/hooks/usePendingShapes/` (same API, `start(shape: TShape)`; move and rename file and test, update the box). It moves to `$lib/hooks` because the draw layer imports it too. The create hook (Task 4.2a) uses `usePendingShapes<PolygonPoint[]>()`. Commit this refactor on its own before the draft store.

**Interfaces:**
- Produces:
  ```ts
  // polygonDraft.ts
  export const TRACE_SPACING_PX = 12;
  export const CLOSE_RADIUS_PX = 8;
  export const shouldAddTracePoint: (last: PolygonPoint, point: PolygonPoint, scale: number) => boolean; // screen distance >= 12
  export const canClosePolygon: (vertices: PolygonPoint[]) => boolean;                                // >= 3
  export const isOnFirstVertex: (vertices: PolygonPoint[], point: PolygonPoint, scale: number) => boolean; // screen distance <= 8
  /** A trace closes when it left the first vertex's radius and ends back in it. */
  export const doesTraceClose: (trace: PolygonPoint[], vertices: PolygonPoint[], scale: number) => boolean;

  // usePolygonDraft.ts — module level, so the container and the edit layer can read it.
  // The draw layer owns its lifetime: it cancels the draft when it unmounts (Task 4.2).
  export interface PolygonDraft { sampleId: string; vertices: PolygonPoint[]; addPartTo: string | null }
  export function usePolygonDraft(): {
      draft: Readable<PolygonDraft | null>;
      start(point: PolygonPoint, sampleId: string, addPartTo: string | null): void;
      addVertex(point: PolygonPoint): void;
      removeLastVertex(): void;   // removing the only vertex cancels
      cancel(): void;
  }
  ```
- [ ] **Step 1: Write the failing tests** — screen distance is image distance × `scale`: `shouldAddTracePoint([0,0],[24,0],0.5)` → true, `([0,0],[23,0],0.5)` → false; `isOnFirstVertex` at 8 and 9 screen px; `doesTraceClose` false for a trace that never left the radius; `removeLastVertex` on one vertex leaves `draft === null`; `cancel` clears; `start` stores the `sampleId`.
- [ ] **Step 2–4: Run failing, implement, run passing** (including the moved `createLabelIdLookup` and `usePendingShapes` tests), then `make static-checks`.
- [ ] **Step 5: Commit** — `refactor: make the pending box store generic` (refactor first), then `feat: add the polygon draft store and draft geometry`

### Task 4.2a: Create hook (PR 8a)

**Files:**
- Create: `lightly_studio_view/src/lib/components/SampleDetails/PolygonDrawLayer/usePolygonCreate/usePolygonCreate.svelte.ts`
- Create: `SampleDetails/drawnShape.ts` (`DRAWN_SHAPE_FILL`, the fill of a box or polygon until its annotation is saved; the box in `SampleObjectDetectionRect.svelte` uses it too)
- Modify: `lightly_studio_view/src/lib/services/index.ts` (export `addAnnotationCreateToUndoStack`)
- Modify: `AnnotationCard/PendingBoxCard/PendingBoxCard.svelte` (label → `Annotation class for the new annotation`; it now serves polygons too)
- Test: `usePolygonCreate.svelte.test.ts`, with the harness `UsePolygonCreateHarness.test.svelte`

**Interfaces:**
- Consumes: `usePendingShapes` (Task 4.1), `usePendingBoxClass().requestClass(bbox)`, `useStickyClassName`, `createLabelIdLookup`, `useCreateAnnotation`, `addAnnotationCreateToUndoStack` (with `redoWith`), `isAnnotationSourceBlocked`, `getPartsBox`.
- Produces:
  ```ts
  // Call during component init.
  export function usePolygonCreate(params: {
      getSampleId: () => string; getCollectionId: () => string;
      getAnnotations: () => AnnotationView[]; refetch: () => void;
      onPendingChange?: (change: PendingChange) => void;
  }): {
      pendingPolygons: Readable<PendingShape<PolygonPoint[]>[]>; // until the refetch has the annotation
      createPolygon(vertices: PolygonPoint[]): Promise<void>;
  }
  ```
  Behaviour:
  - Class = sticky class, else `requestClass(getPartsBox([vertices]))`; `null` → drop. Create `{ parent_sample_id, annotation_type: AnnotationType.POLYGON, annotation_label_id, annotation_collection_name: annotationSource ?? undefined, polygons: [vertices] }`. Keep the pending shape until the refetch has the annotation; then select it (`setAnnotationId`, `setLastCreatedAnnotationId`) unless a newer draft started or `sampleId` changed since the close (the user can navigate while the create request is pending). Error: the box's toast text and `getCreateLabelErrorMessage`.
  - Lifetime: an `$effect` on `sampleId` drops the pending polygons and the class request, as the box tool does. Navigation is free again after the close, so the effect is what drops a waiting class request.

- [ ] **Step 1: Write the failing tests** (mock the create hooks; render a harness, call `createPolygon(vertices)`).
  - `creates a polygon with the sticky class, selects it and adds an undo entry` — `createAnnotation` input `polygons: [[p1, p2, p3]]`, `annotation_type: 'polygon'`.
  - `keeps the polygon pending and reports a pending change while it is saved`
  - `a failed save removes the pending polygon and shows an error` — no undo entry.
  - `without a sticky class the polygon waits for a class picked at its box` — `requestClass` called with the vertices' box.
  - `a sample change cancels the class request` — `createAnnotation` not called.
  - `a polygon created after the sample changed is not selected` — change `sampleId`, resolve the create: `setAnnotationId` not called with the new ID.
- [ ] **Step 2–4: Run failing, implement, run passing**, then `make static-checks`.
- [ ] **Step 5: Commit** — `feat: add the polygon create hook`

### Task 4.2: Draw layer (PR 8b)

**Files:**
- Create in `lightly_studio_view/src/lib/components/SampleDetails/PolygonDrawLayer/`: `PolygonDrawLayer.svelte` (keys, lifetime, pending polygons), `createPolygonDrawDrag.ts` (the `d3-drag` input), `PolygonDraftPreview/PolygonDraftPreview.svelte` (polyline, preview edge, vertex dots), `index.ts`
- Modify: `polygonDraft.ts` (`DRAFT_VERTEX_RADIUS_PX`, `isClosingClick`)
- Modify: `SampleAnnotationRect/SampleAnnotationRect.svelte` (`cursor` also accepts `'pointer'` and `'copy'`)
- Test: `PolygonDrawLayer.test.ts`

**Interfaces:**
- Consumes: Task 4.1, `usePolygonCreate` (Task 4.2a), `SampleAnnotationRect` (interaction rect), `clampPoint`, `DRAWN_SHAPE_FILL`.
- Produces: `PolygonDrawLayer` props `{ sample: { width; height; annotations }; sampleId; collectionId; scale; drawerStrokeColor; refetch; interactionRect (bindable); isPanning: boolean; onCreatePendingChange?: (change: PendingChange) => void }`.
  Behaviour:
  - Space pan: the container keeps the layer mounted and passes `isPanning` (Task 4.3). While panning, the interaction rect gets `pointerEvents="none"`, as in `SmartSelectOverlay`, so the pan reaches `ZoomableContainer`, and the preview edge to the mouse is hidden. Keys keep working.
  - `d3-drag` on the interaction rect. Start: no draft → `start(clampPoint(p), sampleId, null)`, `setAnnotationId(null)`, `cancelPendingBoxClass()`, fire `annotation_draw_started` (tool `'polygon'`). Draft and `isOnFirstVertex && canClosePolygon` → close. Else `addVertex`. Drag: `addVertex` when `shouldAddTracePoint`. End: close if `doesTraceClose`.
  - The layer sets `context.isDrawing` to `$draft !== null` (also during a pan), and `false` on destroy. While drawing, the navigation arrows block, the card hides (so its Enter and Esc keys are off) and other annotations fade. The pan still works through the `isPanEnabled` rule in Task 4.3.
  - Exported `handleKeyDown(event): boolean`, called by the container's key handler (Task 4.3), no window listener. Only while a draft exists, also while panning: Enter → close if `canClosePolygon`; Backspace → `removeLastVertex`; Esc → `cancel`; Delete → nothing; each returns `true`, so no key deletes the selected polygon or one of its vertices while a part is drawn. Other keys → `false`.
  - Close: read `$draft`, then `cancel()` (the store has no read-and-clear function: a function that returns a value does not change state), then `createPolygon(vertices)` (Task 4.2a). The layer draws `pendingPolygons` with `DRAWN_SHAPE_FILL`.
  - Preview: `pointer-events="none"` on the whole preview, so a mouse down on a vertex dot or an edge reaches the interaction rect (the close click on the first vertex needs it). Closed edges in `drawerStrokeColor`, width 2, non-scaling; edge to the mouse, snapped to the first vertex when a click would close; vertex dots `r = DRAFT_VERTEX_RADIUS_PX / scale`; first vertex white when a click would close, else filled. Cursor: `pointer` when a click would close, else `crosshair`.
  - Lifetime: `cancel()` on destroy and in an `$effect` on `sampleId`, as the box tool does. Switching tools and leaving edit mode unmount the layer, so they cancel the draft without other code. Navigation is blocked while drawing, also during a pan; for the draft, the `sampleId` effect is a safety net for other ways to change the sample.

- [ ] **Step 1: Write the failing tests** (mock the create hooks, keep `usePolygonCreate` real). `d3-drag` 3 listens to `mousedown` on the rect, then `mousemove`/`mouseup` on the window, not to pointer events: fire `mouseDown` on the interaction rect and `mouseMove`/`mouseUp` on `window`, with `view: window`. Keys: call the component's exported `handleKeyDown`.
  - `three clicks and Enter close the polygon and show it while it is saved` — `createAnnotation` input `polygons: [[p1, p2, p3]]`.
  - `a click on the first vertex closes the polygon` (the preview has `pointer-events="none"`)
  - `a drag traces a vertex every 12 screen pixels`
  - `a trace that ends back on the first vertex closes the polygon`
  - `Enter with two vertices does nothing`
  - `Backspace removes the last vertex` (`handleKeyDown` returns `true`)
  - `Esc cancels the draft`
  - `Delete with a draft is used and changes nothing` (`handleKeyDown` returns `true`, the vertices stay)
  - `keys without a draft are not used` (`handleKeyDown` returns `false`)
  - `fires annotation_draw_started once per polygon`
  - `the first vertex turns white when a click would close`
  - `a vertex placed outside the image is clamped`
  - `unmounting cancels the draft and sets isDrawing to false`
  - `a sample change cancels the draft` — rerender with another `sampleId`: `draft === null`.
  - `while panning, the draft stays and pointer input is ignored` — rerender with `isPanning: true`: vertices unchanged, `isDrawing` still true, interaction rect `pointer-events="none"`.
- [ ] **Step 2–4: Run failing, implement, run passing**, then `make static-checks`.
- [ ] **Step 5: Commit** — `feat: add the polygon draw layer`

### Task 4.3: Polygon tool in the toolbar and container (PR 8c)

**Files:**
- Modify: `lightly_studio_view/src/lib/contexts/SampleDetailsToolbar.svelte.ts` (`ToolbarStatus` gets `'polygon'`)
- Modify: `lightly_studio_view/src/lib/components/SampleDetails/SampleDetailsToolbar/SampleDetailsToolbar.svelte`
- Modify: `SampleDetailsImageContainer.svelte`, `SampleDetailsImageContainer.helpers.ts` (`getEditablePolygon` also for `'polygon'`; `isPanEnabled` for `'drag'`)
- Modify: `SampleDetailsPanel.svelte` (`handleDeleteKeyDown` also for `'polygon'`; the reset on leaving edit mode checks `!$isEditingMode`, not the store object `!isEditingMode`, so it never ran, and also ends a running pan)
- Modify: `CHANGELOG.md`
- Test: `SampleDetailsToolbar/SampleDetailsToolbar.test.ts`, `SampleDetailsImageContainer.helpers.test.ts`, `SampleDetailsImageContainer.test.ts`, `SampleDetailsPanel.test.ts`

**Interfaces:**
- Toolbar item after the bounding box: `{ id: 'polygon', label: 'Polygon tool', icon: Pentagon /* '@lucide/svelte/icons/pentagon' */, shortcut: $settingsStore.key_toolbar_polygon, action: 'draw', visible: !isOnAnnotationDetailsView, disabledReason: createToolDisabledReason }`; `'polygon'` joins `CREATE_TOOLS`.
- `activatePolygon()`: `setStatus('polygon')`, `setAnnotationType(AnnotationType.POLYGON)`, keep `annotationId` if `isPolygonSelected`, else `setAnnotationId(null)`; `setLastCreatedAnnotationId(null)`. The toolbar gets the new prop `isPolygonSelected` from the container (the selected annotation is in `sample.annotations` and has type polygon). It can't use the context's `annotationType`: selection sets that only for masks (`useAnnotationSelection`).
- Container: mounts `PolygonDrawLayer` while `getActiveTool(context) === 'polygon'` (Task 3.4; not on the annotation details view), with `isPanning={context.status === 'drag'}` and `bind:this={polygonDrawLayer}`. No draft cancel effect: the layer cancels on unmount (Task 4.2). Crosshair lines also for `'polygon'`; the edit layer stays above the draw layer with `isInteractive = !$draft && context.status !== 'drag'`.
- Key handler (Task 3.5): the draft first, `polygonDrawLayer?.handleKeyDown(event) || polygonEditLayer?.handleKeyDown(event)`. While a draft exists the draw layer takes Enter, Backspace and Esc, so the edit layer and the panel never see them.
- `isPanEnabled({ status, isDrawing, isErasing, blocksPan })`: `status === 'drag' || !(isDrawing || isErasing || blocksPan)`. The Drag tool and a Space pan always pan: no tool draws in the `'drag'` status, and the draw layer keeps `isDrawing` true during a pan.
- Panel, on leaving edit mode: `setStatus('cursor')`, and if a pan runs, `isPanModeEnabled = false`, `panFrom = undefined`. Else releasing Space after edit mode ended restores the earlier tool, and the next edit session opens with it.
- Changelog: `- Draw polygons with the new Polygon tool (P): click to place vertices or drag to trace, Enter or a click on the first vertex to close, Backspace to remove the last vertex.` And under Fixed: `- Leaving edit mode in the detail view resets the tool to the selection tool.`

- [ ] **Step 1: Write the failing tests**
  - toolbar: `P activates the Polygon tool`; `the Polygon tool keeps a selected polygon` (`isPolygonSelected: true`, `annotationType` not set); `the Polygon tool clears a selected box`.
  - container: `selecting a polygon with the selection tool and pressing P keeps it selected` (real click on the polygon, then P).
  - container: `switching to the Drag button cancels the draft` (status `'drag'`, no `panFrom`); `a Space pan keeps the draw layer and the draft` (status `'drag'`, `panFrom: 'polygon'`).
  - container keys, with a polygon selected at the vertex level and a draft: `Backspace removes the last draft vertex, not the selected vertex`; `Enter closes the draft and doesn't open the class search`; the same during a Space pan.
  - helper: `getEditablePolygon` returns the polygon for `'polygon'`; `isPanEnabled` is true for `'drag'` while drawing, false for `'polygon'` while drawing.
  - panel: `leaving edit mode resets the tool to the cursor` (for the box tool too); `leaving edit mode during a Space pan does not restore the tool on Space release`. Container: `leaving edit mode cancels the draft`.
  - container: with status `'polygon'` and a selected polygon, both the draw rect and the vertex handles render; with a draft, the edit layer has `pointer-events="none"`.
- [ ] **Step 2–4: Run failing, implement, run passing**, then `make static-checks`.
- [ ] **Step 5: Check in the app**: draw by clicks and by tracing, close both ways, Space pan mid-draft, Esc, Backspace, class picker without a sticky class, undo/redo the create; a video frame, where the arrows are blocked while drawing.
- [ ] **Step 6: Commit** — `feat: add the Polygon tool`

---

## Part 5 (PR 9): Adding a part

### Task 5.1: Shift + draw adds a part

**Files:**
- Modify: `PolygonDrawLayer/usePolygonDraft.ts` (Shift state, reset with the draft when the layer unmounts), `PolygonDrawLayer/polygonDraft.ts` (target helper), `PolygonDrawLayer/PolygonDrawLayer.svelte`
- Modify: `SampleDetailsImageContainer.svelte`, `SampleDetailsImageContainer.helpers.ts` (highlight helper)
- Modify: `CHANGELOG.md`
- Test: `polygonDraft.test.ts`, `PolygonDrawLayer.test.ts`, `SampleDetailsImageContainer.helpers.test.ts`, `SampleDetailsImageContainer.test.ts`

**Interfaces:**
- Produces:
  ```ts
  // usePolygonDraft additions
  isShiftHeld: Readable<boolean>;
  setShiftHeld(value: boolean): void;  // the draw layer sets it from `shiftKey` of window capture listeners (keydown, keyup, pointermove, pointerdown) and on window blur, and resets it on destroy. On the window, not on its rect: Shift may be held before the layer mounts (Shift+P), and the edit layer above the rect would take the events. These listeners only read the modifier and never consume an event, so the one-key-handler rule holds

  // polygonDraft.ts
  export const getAddPartTarget: (params: {
      draft: Pick<PolygonDraft, 'addPartTo'> | null; isShiftHeld: boolean;
      editablePolygonId: string | undefined;
  }) => string | null;   // draft.addPartTo while drawing; else the editable polygon's ID (getEditablePolygon: selected, unlocked, Edit mode) while Shift is held

  // SampleDetailsImageContainer.helpers.ts
  export const getAnnotationHighlight: (params: {
      annotationId: string; selectedId: string | null | undefined;
      isDrawing: boolean; addPartTargetId: string | null;
  }) => 'active' | 'disabled' | 'auto';
  ```
  `getAnnotationHighlight`: the add-part target → `'active'`; else drawing or a target exists → `'disabled'`; else today's rule. It replaces the inline highlight expression and `determineHighlightForAnnotation`.
  Draw layer: a draft started while the target exists stores `addPartTo` and doesn't deselect. Preview and cursor: the target's class color (`getAnnotationColors` from Task 3.4), cursor `copy` while a target exists (before the first click too). The draft's start reads Shift from the mouse down's `shiftKey`. The layer gets three new props from the container: `addPartTargetId` (the container derives it once), `annotations` (the displayed list with edits, also the hidden annotations, so a target hidden during the draft still gets its part) and `save` (Task 2.3). Close with `addPartTo`: target still in `annotations` → `previous` = its parts, then `save({ annotationId: target.sample_id, previous, next: [...previous, vertices], edit: 'add_part' })`, and keep it selected at the annotation level; target gone (undo deleted it) → drop the draft with `toast.error('The polygon was deleted. Draw the part again.')`. No `annotation_draw_started` for parts.
  The edit layer's `isInteractive` becomes `!$draft && !addPartTargetId && context.status !== 'drag'`.
  The container's rule that hides the selected annotation while `isDrawing` (for the mask preview) stays as it is: the edit layer draws the target, also during a pan (Task 3.4).
  Changelog: `- Hold Shift and draw on a selected polygon to add a part to it.`

- [ ] **Step 1: Write the failing tests**
  - `getAddPartTarget`: Shift + editable polygon → its ID; no editable polygon → `null`; a draft's `addPartTo` wins after Shift is released.
  - `getAnnotationHighlight`: target `'active'`, others `'disabled'`; no target and not drawing → today's rule.
  - draw layer: `Shift + three clicks + Enter saves the polygon with one more part` (`save` with `edit: 'add_part'`, `next.length === previous.length + 1`, `createAnnotation` not called); `adding a part after a saved vertex move keeps the move while the refetch is pending` (container test, the refetch held back: `previous` has the moved vertex); `the cursor is copy while there is a target`; `reads Shift from window keys and the mouse down`. Container: `Shift held before the Polygon tool is active adds a part on the first mouse down` (mouse down with `shiftKey: true`, no Shift keydown); `a part whose polygon is hidden during the draft is added`; `Shift held before the Polygon tool is active disables the edit layer on the first pointer move` (pointer move with `shiftKey: true` on a fill of the selected polygon: the fill has `pointer-events="none"`).
  - container: `adding a part keeps the polygon selected`; `a part whose polygon was deleted is dropped with the toast`; `the add-part target stays visible during a Space pan`.
- [ ] **Step 2–4: Run failing, implement, run passing**, then `make static-checks`.
- [ ] **Step 5: Check in the app**: Shift-hover fades the others before the first click, add a part, undo removes only that part, redo adds it again.
- [ ] **Step 6: Commit** — `feat: add a part to a polygon with Shift + draw`
