# ENT-641: Redo for reversible actions — design

Linear: [ENT-641](https://linear.app/lightly/issue/ENT-641/add-redo-for-reversible-actions-in-lightlystudio-where-possible)

## Intent

LightlyStudio has undo only. Cognito asked for redo after their first tests: a labeler who undoes
one step too far today has to redo the edit by hand. This adds redo for every action where
re-applying is safe, with the standard shortcuts and a Redo button next to Undo.

## Goals

- Redo for every action type where re-applying gives back the exact state the undo removed.
- Cmd/Ctrl+Shift+Z and Ctrl+Y (Windows/Linux) redo. Neither fires while typing in an input.
- A Redo button next to every existing Undo button, disabled when nothing can be redone.
- Any new annotation edit after an undo clears the redo history, including edits that are not on
  the undo stack (see Redo invalidation).
- Undo and redo stay correct when an annotation gets a new ID, which happens every time an
  annotation is re-created.

## Non-goals

- Backend changes. The backend cannot re-create an annotation with its old ID, and we keep it that
  way (see Approaches).
- Redo for segmentation brush and eraser strokes (see Unsupported action types).
- An undo/redo history panel, or persisting history across page loads.
- Undo or redo for actions not on the undo stack today (tracks, tags, metadata, ...).

## Anti-goals

- Redo that "mostly" restores state. If redo cannot reproduce the exact state, the action is
  undo-only. A silent partial redo is worse than no redo.
- Ctrl+Shift+Z doing an undo. Today it does: both shortcut handlers check
  `key.toLowerCase() === 'z'` and ignore Shift. This must be fixed.

## Current state

- `useReversibleActions` (`src/lib/hooks/useReversibleActions.ts`) keeps a global store of up to
  50 `ReversibleAction`s, newest first. Each has one `execute` callback that undoes it.
  `executeReversibleAction(id)` runs it and drops it plus every newer entry.
- Two undo paths read this store:
  - `useEditModeControls` (`components/EditModeControls/`), used by `Header.svelte` (Ctrl+Z) and
    `EditModeControls.svelte` (Undo button). It guards against concurrent undos with `isUndoing`
    and shows a toast on failure.
  - `BreadcrumbHeaderActions.svelte` has its own copy of the undo logic, its own Ctrl+Z handler
    and its own Undo button, without the `isUndoing` guard or the toast.
- Undo entries are built by `src/lib/services/add*ToUndoStack.ts`. Each captures only the
  "before" state. Several call sites push the entry before the edit is saved.
- Re-creating an annotation gives it a new ID. Two separate fixes exist:
  `replacementIds` in `addAnnotationMoveToUndoStack.ts`, and `createAnnotationIdMap` in
  `PointCloudLabelingWorkspace/cuboidUndo/`, owned by `useWorkspaceEditing`. 2D actions do not
  remap at all. Today, undoing a 2D delete and then undoing an earlier box change of the same
  annotation fails, because the box-change entry holds the old ID.

## Approaches

1. **One shared annotation ID map on the frontend — chosen.** Promote the cuboid
   `AnnotationIdMap` to a single global map next to the undo store. Every undo and redo resolves
   annotation IDs through it before calling the API, and every re-create records
   `old → new` in it. Frontend only, and it replaces the two separate fixes. Cost: every action
   must resolve its IDs; forgetting it is a bug that only shows after a re-create.
2. **Backend restores with the same ID.** Let annotation create accept an optional `sample_id`, so
   re-created annotations keep their ID. Removes the problem at the root, but needs an API change,
   collision handling, and a check of everything linked to an annotation (tracks, metadata,
   captions). Rejected: larger blast radius for a 2-point ticket.
3. **Disable redo for entries that reference a re-created ID.** Simplest, but redo would silently
   be unavailable after most delete/create sequences, which are the common case. Rejected.

## Design

### Reversible action

```ts
export interface ReversibleAction {
    id: string;
    description: string;      // e.g. "label change for 2 annotations"
    groupId: string;
    timestamp: Date;
    /** Reverts the action. */
    execute: ReversibleActionCallback;
    /** Re-applies the action after `execute`. Absent for undo-only actions. */
    redo?: ReversibleActionCallback;
}
```

`execute` keeps its name to keep the diff small. Each action's `execute` and `redo` must be safe to
run alternately any number of times (undo → redo → undo → ...). Closures must not hold state that
only holds for the first run (see the move action below), and must resolve annotation IDs through
the shared map on every run.

`description` drops the "Undo " prefix; the UI adds "Undo: " or "Redo: ". (Today the prefix is
baked in, e.g. "Undo delete annotation", and the tooltip shows "Undo: Undo delete annotation".)

### History store

`useReversibleActions` keeps two stores: `reversibleActions` (undo stack, newest first, max 50) and
`redoableActions` (redo stack, most recently undone first, max 50).

| Operation | Undo stack | Redo stack |
|---|---|---|
| `addReversibleAction` (a new user edit) | push | **clear** |
| `invalidateRedo()` (an annotation edit outside undo/redo) | unchanged | **clear** |
| `undo()` succeeds, action has `redo` | pop | push |
| `undo()` succeeds, action has no `redo` | pop | **clear** (later redos assumed this action's effect) |
| `redo()` succeeds | push | pop |
| `undo()` / `redo()` throws | unchanged | unchanged |
| `clearReversibleActions()` | clear | clear; also reset the ID map |
| `clearReversibleActionsByGroupId(g)` | drop group `g` | drop group `g` |

`executeReversibleAction(id)` is replaced by `undo()` and `redo()`, which act on the top entry.
Only the top entry is ever executed today, so the "drop all newer entries" behaviour goes away.

Redo pushes onto the undo stack through an internal path, not `addReversibleAction`, so it does not
clear the redo stack.

### Redo invalidation

Many annotation edits never push an undo entry: cuboid creation (`useCreateCuboidAnnotation`), the
cuboid details number fields (`PointCloudAnnotationDetails/updateAnnotationGeometry.ts`,
`useAnnotationDetailsEditing`), track editing (`useAnnotationTrackEditing`), bulk delete
(`useBulkDeleteAnnotations`), SLIC (`useSlicInteraction`), `SampleSegmentationMaskRect`,
`AnnotationDetailsPanel`, `VideoDetails`. If they did not clear redo, a redo after one of them would
overwrite it silently, e.g. drag a cuboid → undo → type a new x in the details panel → redo writes
the old dragged geometry over the typed value.

Decision: clear the redo stack centrally in the shared annotation mutation hooks, not per call site.

- `useReversibleActions` exposes `invalidateRedo()`, which clears the redo stack unless an undo or
  redo is running. "Running" is a module-level flag (or counter) that `undo()` / `redo()` set for
  the duration of the callback, so the API calls inside an undo or redo do not clear their own
  history.
- Call `invalidateRedo()` on success in: `useCreateAnnotation`, `useDeleteAnnotation`,
  `useUpdateAnnotationsMutation` (and the single-update hook if separate),
  `useBulkDeleteAnnotations`, and the cuboid geometry and track mutation paths if they bypass those
  hooks. The builder greps for annotation create/update/delete API calls outside these hooks and
  routes or covers them too.
- Calling it on success (not on start) is fine: a failed edit changed nothing.
- Out of scope: tag, metadata and caption-edit mutations. No redoable action depends on them.
  (Caption delete is redoable, but redo only deletes the caption that undo re-created, which other
  caption edits do not touch.)
- Known edge: a user edit that finishes while an undo/redo is running is not counted, because the
  flag is global. The controller already blocks a second undo/redo, and edits during the short
  undo window are rare. Accepted.

### Shared annotation ID map

Move `createAnnotationIdMap` from `PointCloudLabelingWorkspace/cuboidUndo/` to
`src/lib/hooks/useReversibleActions/` (or next to it) and export one module-level instance through
`useReversibleActions` / `useGlobalStorage`, e.g. `annotationIds.resolve(id)` and
`annotationIds.replace(oldId, newId)`.

- Every `execute` / `redo` that calls the API with an annotation ID calls `resolve` first.
- Every `execute` / `redo` that re-creates an annotation calls `replace(idBeforeThisRun, newId)`.
- `useWorkspaceEditing` and its hooks use the shared map instead of their own instance.
- `replacementIds` in `addAnnotationMoveToUndoStack.ts` is deleted in favour of the shared map.
- The map is reset only by `clearReversibleActions()`. Group clears keep it, because other entries
  may still need the mapping.

### One undo/redo controller

Merge the two undo paths into `useEditModeControls`, which gains `redo(triggeredBy)` and an
`isRedoing`-style guard. Use one `isBusy` flag for both, so undo and redo never run at the same
time. `BreadcrumbHeaderActions.svelte` switches to `useEditModeControls` and drops its own logic.

- PostHog: `edit_redo` with the same properties as `edit_undo`.
- Failure: toast "Failed to redo. Please try again.", entry stays on the redo stack.

### Shortcuts

A single helper decides the intent of a key event, used by `Header.svelte` and
`BreadcrumbHeaderActions.svelte`:

- Redo: (Ctrl or Cmd) + Shift + Z, or Ctrl + Y (not Cmd+Y, which is a browser history shortcut on
  macOS).
- Undo: (Ctrl or Cmd) + Z without Shift.
- Skip when the target is an input (`isInputElement`), as today. Call `preventDefault()` on a
  match.

Check whether both handlers can be active on the same page. If they can, an undo would run twice
today; the shared `isBusy` guard covers that, but the builder should confirm only one handler is
mounted per page and fix it if not.

### Redo button

Next to each Undo button (`EditModeControls.svelte`, `BreadcrumbHeaderActions.svelte`), with the
lucide `redo-2` icon, the same style, disabled when the redo stack is empty or a step is running,
tooltip `Redo: <description>`. Text sketch of the header:

```
[ ↶ Undo ] [ ↷ Redo ] [ Edit / Done ]
```

### Per action type

Each `add*ToUndoStack` service gets the "after" data it needs as new parameters. When a call site
does not pass them, the action stays undo-only. That keeps brush/eraser call sites unchanged.

| Action (service) | Call sites | Redo |
|---|---|---|
| Label change (`addAnnotationLabelChangeToUndoStack`) | AnnotationMetadataLabel, useChangeAnnotationClass, AnnotationsGrid (bulk), SampleDetailsSidePanelAnnotation, classification segment, useUpdateCuboidClass | `updateAnnotations` with the new label names. New param: the new label per annotation. IDs resolved on each run. |
| Box / mask update (`addAnnotationUpdateToUndoStack`) | SampleDetailsAnnotation, VideoFrameAnnotation (box drag) | `updateAnnotation` with the new box and mask. New param: next box (+ mask). Brush and eraser callers pass nothing → undo-only. |
| Cuboid geometry (`addCuboidGeometryChangeToUndoStack`) | useUpdateCuboidAnnotation | `restoreGeometry(resolve(id), nextCuboid)`. New param: next cuboid. |
| Annotation create (`addAnnotationCreateToUndoStack`) | SampleObjectDetectionRect, classification segment, copy to source | Undo deletes `resolve(id)`. Redo re-creates from a create input built from the annotation (share `buildRestoreInput` with the delete service), then `replace`. Brush `createNewMask` (has `onUndo` restoring overridden masks) → undo-only. |
| Annotation delete (`addAnnotationDeleteToUndoStack`) | useDeleteAnnotationWithUndo (cards, rows, panel, cuboids), classification segment, SampleEraserRect | Undo re-creates and `replace`s (already reports via `onRestored`; switch to the shared map). Redo deletes `resolve(id)`. |
| Move by copy (`addAnnotationMoveToUndoStack`) | useMoveAnnotationByCopy | Undo re-creates the original, then deletes the copy. Redo re-creates the copy in the target source, then deletes the original. Both `replace` the re-created ID. Drop the one-shot `isOriginalRecreated` flag; keep the "create first, then delete" order and make a retry after a failed delete skip the create (track it per run, not per action). |
| Caption delete (`addCaptionDeleteToUndoStack`) | CaptionsItem, SampleDetailsCaptionSegment | Undo re-creates the caption and keeps its new ID in the closure. Redo deletes that caption. Captions have no other undo entries, so no shared map is needed. |

### Unsupported action types (undo-only)

- **Segmentation brush and eraser strokes** (`useSegmentationMaskBrush`, `useSegmentationMaskEraser`,
  including brush-created masks). A stroke also trims other masks through
  `applySegmentationMaskConstraints`, and may delete them entirely. Undo restores those from the
  "before" snapshot, but the "after" state of the other masks is never captured. Redo would need
  that, and replaying the constraints against a possibly changed sample is not guaranteed to give
  the same result. Follow-up if users ask.

The list above is the documented list the ticket asks for. Put it in the user docs page that
describes undo, if one exists, else in the PR description.

## Tests

- Unit: `useReversibleActions` (every row of the history-store table, max size, group clear on
  both stacks, ID-map reset).
- Unit: `invalidateRedo()` clears redo outside undo/redo and is a no-op inside them; each covered
  mutation hook calls it on success.
- Unit: the shortcut helper (Cmd/Ctrl+Shift+Z, Ctrl+Y, Cmd+Y ignored, plain Z, input targets).
- Unit: each service's `redo`, including undo → redo → undo → redo on the same entry, and the ID
  map being used after a re-create (e.g. delete → undo → redo deletes the re-created ID).
- Unit: `useEditModeControls` redo (guard, toast on failure, tracking event).
- E2E: annotation label change undo → redo; annotation delete undo → redo; Redo button disabled
  after a new edit, including one not on the undo stack.

## Left to the builder

- Exact file for the shared ID map and the shortcut helper.
- Whether `description` strings move to the "no prefix" form in this PR or the UI strips the prefix.
- Splitting into PRs: a sensible order is (1) store + controller + shortcuts + button + ID map +
  redo invalidation in the mutation hooks, with label change and box update, (2) create/delete/caption, (3) cuboid and move. Size is not a reason
  to split by itself.
