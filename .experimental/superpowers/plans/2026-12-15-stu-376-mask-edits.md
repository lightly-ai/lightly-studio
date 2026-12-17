# STU-376 One Store for Mask Edits Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Brush, eraser and SLIC strokes go through one mask edit store per sample, so no stroke, reload or failed save can lose pixels.

**Architecture:** Pure functions apply a stroke to the current masks and order the resulting changes. A plain-TypeScript store (svelte/store `writable`s, no runes) owns the edited masks, sends one request at a time, adds the undo entry, handles failures and drops its masks once the query cache has caught up. The sample details panel makes one store per sample query and shares it by context; the store reads that query's cache directly, as its only input from the server. A navigation waits in `onNavigate` until the store is idle (no open stroke, empty request queue), so the next sample's store never overlaps with it. Card deletes and moves, with their undo and redo, go through the store's request queue. Tools hand the store only the stroke; the image view and the annotation cards show the current masks.

**Tech Stack:** SvelteKit, Svelte 5, TypeScript, svelte/store, TanStack Query, vitest.

**Spec:** `.experimental/superpowers/specs/2026-12-11-stu-376-mask-edits-design.md`

## PR Overview

Fourteen stacked PRs. Each branch is based on the one above it. The sizes count added non-test lines, as the Fast Track guardrail does: imports, blank lines and comments count, `tests/` folders don't.

| PR | Branch | Tasks | Content | Non-test LOC |
|----|--------|-------|---------|-------|
| 1 | `michal-stu-376-mask-edits-design` | — | Spec and this plan only | 0 |
| 2 | `michal-stu-376-2-mask-stroke-rules` | 2.1 | Types, `applyStroke` | ~160 |
| 3 | `michal-stu-376-3-mask-save-order` | 3.1–3.2 | `orderMaskChanges`, request queue | ~100 |
| 4 | `michal-stu-376-4-mask-edit-store` | 4.1 | Store: strokes on existing annotations | ~200 |
| 5 | `michal-stu-376-5-mask-edit-creates` | 5.1 | Store: creates and joins | ~110 |
| 6a | `michal-stu-376-6a-mask-edit-store-modules` | 6.0 | Refactor: cached masks and requests move out of the store | ~95 |
| 6b | `michal-stu-376-6b-mask-edit-undo` | 6.1 | Undo and redo | ~290 |
| 7a | `michal-stu-376-7a-mask-edit-first-load` | 7.1 | First load, back to the cache; the load state moves into its own module | ~110 |
| 7b | `michal-stu-376-7b-mask-edit-errors` | 7.2–7.3 | Errors, card requests, randomized test | ~280 |
| 8 | `michal-stu-376-8-mask-edit-adapters` | 8.1–8.2 | Server API hook, query cache adapter | ~160 |
| 9 | `michal-stu-376-9-mask-edit-store-panel` | 9.1–9.3 | Context, panel wiring, navigation guard, card deletes and moves through the store, busy | ~210 |
| 10 | `michal-stu-376-10-brush-slic-store` | 10.1–10.4 | Brush and SLIC go through the store; old brush paths removed | ~220 |
| 11 | `michal-stu-376-11-eraser-store` | 11.1 | Eraser goes through the store; old eraser path removed; changelog | ~80 |
| 12 | `michal-stu-376-12-mask-edits-view` | 12.1 | The image view and the cards show the current masks | ~120 |

PR 1 is the current branch. It holds only the spec and this plan.

The spec's rollout puts all removals in step 4. This plan removes each old path in the PR that stops using it (10 and 11), so no PR leaves dead code; PR 12 only changes the view.

Release PRs 10–12 together. Between them, the eraser and moves behave as today: the eraser saves outside the store until PR 11, and a move copies the cached mask until PR 12.

## Global Constraints

- Frontend only. No backend or API client change.
- Load `frontend-guide` and `clean-code` before editing any `.ts` or `.svelte` file; `changelog` for Task 11.1; `glossary` for user-facing text; `pull-requests` before opening each PR.
- Validation, from `lightly_studio_view/` after `nvm use`: `npx vitest run <changed test files>`, then `make static-checks`. Never run the full suite. If `svelte-check` errors point to the generated client in `src/lib/api/lightly_studio_local/`, run `make export-schema` in `lightly_studio/`, then `npm run generate-api-client`; otherwise investigate the reported files.
- ESLint caps a function's complexity at 10. Split the store into small helpers from the start.
- Commit only when the user asks. The commit steps mark where a commit belongs.
- New module: `lightly_studio_view/src/lib/services/maskEditStore/`, public API through its `index.ts`. Plain `.ts`, svelte/store for reactive state.
- User-facing text, exactly:
  - `Invalid segmentation mask` (existing): a first stroke that locks cover entirely, a SLIC remove that empties the mask.
  - `Failed to save the segmentation mask. Please try again.`: the one toast of a failed request. For `AnnotationClassNotAvailableError` show its message instead (`getCreateLabelErrorMessage(error, fallback)` from `useCreateLabel`).
  - A failure of a request that an undo or redo sent shows no store toast: the undo rejects and `useEditModeControls` shows `Failed to undo. Please try again.`
  - A failure of a card request shows no store toast either: the card shows its own, as today.
  - `Annotation deleted successfully` (existing): an eraser stroke that deletes the annotation.
  - Undo descriptions (existing): `Edit annotation`, `Create annotation`, `Delete annotation`. Group id: `mask-edit`.
- Pending operation name for the store's busy state: `mask-edits`.
- Requests use the existing mutation hooks, so `annotation_created` and `annotation_deleted` analytics stay as they are. `annotation_draw_started` stays in the tools. No new events.
- Redo: every store request passes `{ fromHistory: true }`, so the hooks don't clear redo when it succeeds. Instead the store calls `invalidateRedo()` when it accepts a stroke. The undo entry appears before the save, so redo must be cleared then too: otherwise redo of an erase-delete could still run between a new stroke and its save.
- Each store sends to the collection and dataset of its own sample. Nothing in a request reads the route or a getter when it is sent.
- Before a new store's first load it refuses strokes and stroke undo, and accepts card requests. After a failure, until the reload, it refuses everything: strokes, every undo and redo, and card requests (spec §6).
- The STU-257 regression tests from PR #3899 in `SampleSegmentationMaskRect.test.ts` and `SampleEraserRect/SampleEraserRect.test.ts` keep their scenarios. Adapt their mocks to the store; don't delete them.

## Review Focus

1. **A stroke on an annotation the store just created, before the reload.** The create returned, the selection moved to the real ID, but the cache doesn't have it yet. Expected: brush and eraser start from the store's mask; the eraser doesn't show `No segmentation mask to erase`. Pinned in Tasks 10.2 and 11.1.
2. **A navigation right after a stroke, and a quick return.** Expected: the next page shows once the store is idle, also for browser back and a `goto` with `invalidateAll`; a stroke during the wait is saved before the page changes. The panel then makes a new store, which reloads the sample before it accepts a stroke. The same holds for a switch between the image view and the annotation details page, and between two annotations of one image on that page: each has its own query, so each gets its own store. Pinned in Tasks 7.1, 9.1 and 9.2.
3. **A brush stroke that covers all pixels of another annotation.** Expected: that annotation is saved with an empty mask; its stored bounding box stays, as today, since the server ignores a `null` box; it is not deleted. Pinned in Task 2.1.
4. **Hidden annotations and non-mask annotations under a stroke.** Expected: a hidden mask is trimmed as today (trimming reads the cache, not the visible list); boxes, polygons and classifications are never touched. Pinned in Tasks 2.1 and 5.1.
5. **Two quick strokes without a selection in different classes.** Expected: two creates; only a stroke in the same class and source joins a pending create. Pinned in Task 5.1.
6. **A navigation while a stroke waits for its class.** The class list is loading or the class picker is open when the user navigates. Expected: the stroke is open, so the navigation waits; the stroke reaches the store of pointer down and is saved before the page changes, or the user cancels the picker. The next sample's store never gets it. If the tool unmounts meanwhile, its open stroke closes, so the store doesn't stay busy, and a hand-over that finishes later sends nothing. Pinned in Tasks 4.1, 9.2 and 10.2.
7. **A card delete or move while strokes save.** Expected: the annotation hides at once, later strokes don't trim it, and the card's requests go out after the requests queued before them, so no request fails and no stroke is dropped. A move queues its create and delete in one step, so a navigation can't come between them; if the copy fails, the delete is dropped and the original stays. The undo and redo of both go through the queue too. Pinned in Tasks 7.2 and 9.3.

---

## Interfaces used across tasks

Defined in Task 2.1 (`services/maskEditStore/types.ts`) unless noted:

```ts
export type PixelMask = Uint8Array; // width * height, 1 = set
export interface EncodedMask { rle: number[]; boundingBox: BoundingBox | null }
export type MaskStroke =
    | { tool: 'brush'; mode: 'add'; pixels: PixelMask }
    | { tool: 'eraser'; mode: 'remove'; pixels: PixelMask }
    | { tool: 'slic'; mode: 'add' | 'remove'; pixels: PixelMask };
export type AnnotationOrigin =
    | { kind: 'new'; parentSampleId: string; labelName: string; annotationSource: string | null }
    | { kind: 'existing'; annotation: AnnotationView };
export type MaskEdit =
    | { kind: 'mask'; pixels: PixelMask; encoded: EncodedMask; origin: AnnotationOrigin }
    | { kind: 'deleted'; origin: AnnotationOrigin };
export type MaskEdits = ReadonlyMap<string, MaskEdit>;
/** The server calls of one store, bound to its sample's collection and dataset. */
export interface MaskEditApi {
    /** Waits for the class list and creates a missing class. Rejects with AnnotationClassNotAvailableError when it can't. */
    create(origin: AnnotationOrigin, mask: EncodedMask, options: EditRequestOptions): Promise<CreateAnnotationResponse>;
    /** Rejects when the annotation is gone (the server answers 400); the store takes the failure path. */
    update(annotationId: string, mask: EncodedMask, options: EditRequestOptions): Promise<void>;
    remove(annotationId: string, annotationType: string, options: EditRequestOptions): Promise<void>;
}
/** The store's only input from the server: one query of the sample's annotations. */
export interface AnnotationsCache {
    /** The query's annotations in the cache now; empty while it has no data. Read on each use, never kept. */
    annotations(): AnnotationView[];
    /** Reloads the sample's annotations. Cancels a load in flight, also a first one without data,
     *  and works when no component observes the query. */
    reload(): void;
    /** True while a load of the sample's query is in flight. */
    isLoading(): boolean;
    /** Calls `listener` after each successful load; `annotations()` returns its data by then. Returns the unsubscribe function. */
    onLoaded(listener: () => void): () => void;
}
```

---

## PR 2: Stroke rules

### Task 2.1: Types and `applyStroke`

**Files:**
- Create: `lightly_studio_view/src/lib/services/maskEditStore/types.ts`, `applyStroke.ts`, `index.ts`
- Test: `lightly_studio_view/src/lib/services/maskEditStore/applyStroke.test.ts`

**Interfaces:**
- Produces: the types above, and

```ts
export interface ApplyStrokeParams {
    stroke: MaskStroke;
    target: { id: string; isNew: boolean };
    /** Current mask of each segmentation annotation of the sample; the target too unless it is new. */
    masks: ReadonlyMap<string, PixelMask>;
    lockedIds: ReadonlySet<string>;
    trimsOthers: boolean;
}
export type StrokeResult =
    | { kind: 'none' }
    | { kind: 'invalid' }
    /** The new mask of each changed annotation; null deletes it. */
    | { kind: 'changed'; after: Map<string, PixelMask | null> };
export function applyStroke(params: ApplyStrokeParams): StrokeResult;
```

- [ ] **Step 1: Write the failing tests**

Use 4×1 masks written as strings (`maskFromBits('0110')`). One `it` per rule:

```ts
it('sets the stroke in the target and clears it in unlocked others', () => {
    const result = applyStroke(params({ stroke: brush('0110'), target: 'a',
        masks: { a: '1000', b: '0011', c: '0100' }, locked: ['c'] }));
    expect(bits(result)).toEqual({ a: '1010', b: '0001' }); // the locked pixel of c is dropped
});
it('reports a new annotation that locks cover entirely as invalid', ...);  // stroke '0100', new target, c locked '0100' → { kind: 'invalid' }
it('changes nothing when locks cover the stroke on an existing annotation', ...); // → { kind: 'none' }
it('changes nothing for a brush or SLIC add on a locked target', ...);
it('changes nothing when the target already has the pixels and no other does', ...);
it('erases a locked target with the eraser', ...);             // eraser '0100' on locked a '0110' → a '0010'
it('changes nothing for a SLIC remove on a locked target', ...);
it('deletes the target when the eraser empties it', ...);      // after.get('a') === null
it('reports a SLIC remove that empties the target as invalid', ...);
it('keeps an annotation that the trim empties, with an empty mask', ...); // b '0100' under stroke '0110' → b '0000', not null
it('trims nothing when trimsOthers is false', ...);
it('never changes annotations that are not in masks', ...);   // boxes and polygons are never passed in
```

- [ ] **Step 2: Run them to see them fail**

Run: `npx vitest run src/lib/services/maskEditStore/applyStroke.test.ts`
Expected: FAIL, `applyStroke` is not defined.

- [ ] **Step 3: Implement `applyStroke` in `applyStroke.ts`**

Rules from spec §2: add drops pixels any locked annotation holds, sets the rest in the target, clears them in other unlocked annotations when `trimsOthers`. Remove clears the stroke in the target; the eraser ignores locks, SLIC doesn't. Empty after remove: eraser → `null`, SLIC → `invalid`. An empty add: new target → `invalid`, existing → `none`. Leave out unchanged masks; `none` when nothing changed. Never mutate the inputs. Export the types and `applyStroke` from `index.ts`.

- [ ] **Step 4: Run the tests to see them pass**

Same command. Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add lightly_studio_view/src/lib/services/maskEditStore
git commit -m "feat: add the stroke rules for mask edits"
```

---

## PR 3: Save order and request queue

### Task 3.1: Safe order

**Files:**
- Create: `lightly_studio_view/src/lib/services/maskEditStore/orderMaskChanges.ts`
- Test: `.../maskEditStore/orderMaskChanges.test.ts`

**Interfaces:**
- Produces:

```ts
export interface MaskChange { id: string; before: PixelMask | null; after: PixelMask | null } // before null: created; after null: deleted
export function orderMaskChanges(changes: MaskChange[]): MaskChange[];
```

- [ ] **Step 1: Write the failing tests**

```ts
it('puts annotations that gain pixels first, then those that only lose, then deletes', () => {
    const ordered = orderMaskChanges([
        change('gone', '0100', null), change('trimmed', '0110', '0010'), change('target', '1000', '1100')
    ]);
    expect(ordered.map((c) => c.id)).toEqual(['target', 'trimmed', 'gone']);
});
it('counts a created annotation as gaining pixels', ...);            // before null → first
it('orders the undo of a stroke: trimmed restored before the target loses', ...);
it('counts an annotation that gains and loses as gaining', ...);
it('keeps the input order within a group', ...);
```

- [ ] **Step 2: Run them to see them fail** — `npx vitest run src/lib/services/maskEditStore/orderMaskChanges.test.ts`, FAIL.
- [ ] **Step 3: Implement `orderMaskChanges`** — stable partition into gainers, losers, deletes.
- [ ] **Step 4: Run the tests to see them pass.**
- [ ] **Step 5: Commit** — `feat: order mask changes so a partial save loses no pixels`

### Task 3.2: Request queue

**Files:**
- Create: `lightly_studio_view/src/lib/services/maskEditStore/createRequestQueue.ts`
- Test: `.../maskEditStore/createRequestQueue.test.ts`

**Interfaces:**
- Produces:

```ts
export interface RequestQueue<T> {
    push(items: T[]): void;
    /** Removes the items not sent yet and returns them. */
    dropPending(): T[];
    isEmpty(): boolean; // no item in flight or queued
}
export function createRequestQueue<T>(params: {
    send: (item: T) => Promise<void>;
    onFailure: (item: T, error: unknown) => void; // must not throw
    onEmpty: () => void; // must not throw
}): RequestQueue<T>;
```

- [ ] **Step 1: Write the failing tests**

```ts
it('sends one item at a time, in order', async () => { /* push [1,2]; only 1 sent; resolve; 2 sent */ });
it('sends items pushed while one is in flight after it', ...);
it('calls onFailure with the failed item and keeps going with what is left', ...); // onFailure that calls dropPending → nothing else sent
it('calls onEmpty once after the last item settles', ...);
it('is not empty while an item is in flight', ...);
```

- [ ] **Step 2: Run them to see them fail.**
- [ ] **Step 3: Implement `createRequestQueue`** — `push` starts sending at once when idle; `onEmpty` runs after a settle leaves nothing in flight or queued, also after a failure.
- [ ] **Step 4: Run the tests to see them pass.**
- [ ] **Step 5: Commit** — `feat: add a request queue for mask edits`

---

## PR 4: The store, strokes on existing annotations

### Task 4.1: Strokes on existing annotations

**Files:**
- Create: `lightly_studio_view/src/lib/services/maskEditStore/createMaskEditStore.ts`, `.../maskEditStore/tests/helpers.ts`
- Test: `.../maskEditStore/createMaskEditStore.test.ts`

**Interfaces:**
- Consumes: `applyStroke`, `orderMaskChanges`, `createRequestQueue` (the last two are internal: import them by relative path, not through `index.ts`); `encodeBinaryMaskToRLE`, `decodeRLEToBinaryMask`, `computeBoundingBoxFromMask` from `$lib/components/SampleAnnotation/utils`.
- Produces:

```ts
/** Opaque; from `beginStroke`. */
export type StrokeStart = number;
/** A stroke that has ended but waits for its class. The store is busy until it closes. */
export interface OpenStroke {
    /** Ends the wait: the tool cancelled or unmounted. Safe to call twice. */
    close(): void;
    readonly isClosed: boolean;
}
interface StrokeInputBase {
    stroke: MaskStroke;
    /** What `beginStroke` returned at pointer down. */
    start: StrokeStart;
    /** The open stroke this hands over, if any. `stroke` closes it; when it is already closed,
     *  `stroke` sends nothing and returns `none`. */
    open?: OpenStroke;
    lockedIds: ReadonlySet<string>;
    trimsOthers: boolean;
}
export type StrokeInput = StrokeInputBase &
    (
        | { targetId: string }
        /** No annotation is selected, so the stroke creates one or joins a create. */
        | { targetId: null; newAnnotation: { labelName: string; annotationSource: string | null } }
    );
export type StrokeOutcome =
    | { kind: 'applied'; annotationId: string } // a placeholder ID for a create
    | { kind: 'deleted'; annotationId: string }
    | { kind: 'none' } | { kind: 'invalid' } | { kind: 'refused' };
export interface MaskEditStore {
    edits: Readable<MaskEdits>;
    /** True while a stroke is open or a request is queued or in flight. */
    isBusy: Readable<boolean>;
    /** Resolves once the store is idle: no open stroke and an empty request queue, also counting
     *  strokes and requests added while it waits; at once when it is idle. */
    whenIdle(): Promise<void>;
    /** The pixel mask in `edits`, else the cached mask from `cache.annotations()` decoded; null when deleted or absent. */
    currentMask(annotationId: string): PixelMask | null;
    /** Called by a tool at pointer down. */
    beginStroke(): StrokeStart;
    /** Called by a tool at pointer up when the hand-over waits for the class list or the picker. */
    openStroke(): OpenStroke;
    stroke(input: StrokeInput): StrokeOutcome;
    /** Stops listening to the cache and refuses strokes, undo and card requests. Queued requests still go out. */
    destroy(): void;
}
export function createMaskEditStore(params: {
    size: { width: number; height: number };
    parentSampleId: string;
    api: MaskEditApi;
    cache: AnnotationsCache;
    onCreated: (placeholderId: string, annotation: CreateAnnotationResponse) => void;
}): MaskEditStore;
```

Test helpers (`maskEditStore/tests/helpers.ts`; a `tests/` folder, as in `StudioSamplingWizard/tests/setupTests.ts`, so the size guardrail skips them): `SIZE = { width: 4, height: 1 }`; `maskFromBits(bits)`, which `applyStroke.test.ts` and `orderMaskChanges.test.ts` import from here in place of their own copies; `segmentation(id, bits, labelName = 'cat')` builds an `AnnotationView` with the RLE; `createFakeApi()` records each call as `{ kind, id, bits, options, resolve, reject }` (bits decoded from the RLE) and has `respond()` / `fail(error)` for the oldest open call; `createFakeCache()` counts `reloads`, has `emitLoaded()`, a settable `annotations` list for `annotations()` and a settable `loading` for `isLoading()`; `createTestStore(cached = [])` wires them, sets `cache.annotations = cached` and emits the first load, so the store accepts strokes (Task 7.1); `brush(targetId, bits)`, `eraser(...)`, `slic(...)` build a `StrokeInput` with a fresh `beginStroke()` (no locks, `trimsOthers: true`); `flushPromises()` awaits pending promises.

- [ ] **Step 1: Write the failing tests**

```ts
it('applies a stroke at once and sends the whole mask', () => {
    const { store, api } = createTestStore([segmentation('a', '1000')]);
    expect(store.stroke(brush('a', '0100'))).toEqual({ kind: 'applied', annotationId: 'a' });
    expect(store.currentMask('a')).toEqual(maskFromBits('1100'));
    expect(api.calls).toMatchObject([{ kind: 'update', id: 'a', bits: '1100', options: { fromHistory: true } }]);
});
it('sends the target before the trimmed annotations', async () => {
    const { store, api } = createTestStore([segmentation('a', '1000'), segmentation('b', '0011')]);
    store.stroke(brush('a', '0110'));
    expect(api.calls).toMatchObject([{ kind: 'update', id: 'a', bits: '1110' }]);
    await api.respond();
    expect(api.calls[1]).toMatchObject({ kind: 'update', id: 'b', bits: '0001' });
});
it('builds the second of two quick strokes on the first, despite a late reload', async () => {
    // stroke '0100' on a '1000'; cache.annotations stays the old list, cache.emitLoaded();
    // stroke '0010' → the second update sends '1110'
});
it('keeps the current mask when a reload that started before a save lands after it', ...);
it('sends nothing and shows "Invalid segmentation mask" for a first stroke over a locked annotation', ...);
it('erases a locked annotation with the eraser; a SLIC remove on it does nothing', ...);
it('marks an annotation that the eraser empties as deleted and sends the delete', ...); // outcome 'deleted', edits kind 'deleted', currentMask null, api remove
it('never trims a box or polygon annotation', ...); // cached box with segmentation_details absent, polygon type → untouched
it('trims a mask that is hidden in the view', ...); // hiding is a view concern: any cached mask is trimmed
it('is busy while a request is queued or in flight', ...);
it('resolves whenIdle once the queue is empty', ...);
it('is busy while a stroke is open, and whenIdle waits for it and its requests', ...); // open = openStroke(); stroke({ ..., open }) → respond → idle
it('is idle once an open stroke closes without a hand-over', ...); // open.close() → whenIdle resolves
it('sends nothing for a stroke whose open stroke is closed', ...); // close(); stroke({ ..., open }) → { kind: 'none' }, no request
it('does nothing for a stroke on a target without a current mask', ...); // target marked deleted by queueRequests, or not in the cache → { kind: 'none' }, no request, no undo entry
```

- [ ] **Step 2: Run them to see them fail** — `npx vitest run src/lib/services/maskEditStore/createMaskEditStore.test.ts`.
- [ ] **Step 3: Implement `createMaskEditStore`** for strokes with a target. `stroke` is synchronous: build `masks` for `applyStroke` from `currentMask` of every annotation in `cache.annotations()` of type `segmentation_mask` plus every `edits` entry not in the cache, minus deleted ones (`applyStroke` returns `none` for a target that isn't new and isn't in `masks`); write the results into `edits`; encode each changed mask once; push one request per change in `orderMaskChanges` order. Memoize decoded cached masks in a `WeakMap` keyed by the RLE array. Never keep a copy of `cache.annotations()`: read it on each use, so the store can't see a load's event before its data. `openStroke` returns a handle and counts it as open; `close` and `stroke({ open })` drop it from the count once. `isBusy` and `whenIdle` are true or wait while the count is above zero or the queue isn't empty. `stroke` with a closed `open` returns `none` before it reads anything; so does a stroke whose target has no current mask (spec §2). On `invalid`, `toast.error('Invalid segmentation mask')`. Every request passes `{ fromHistory: true }` (see Global Constraints). The store keeps its own `createAnnotationIdMap()` for placeholders and resolves every ID, when a request is sent and in undo, as `annotationIds.resolve(ownIds.resolve(id))`, so it also follows IDs that other undo entries changed, such as the undo of a card delete.
- [ ] **Step 4: Run the tests to see them pass.**
- [ ] **Step 5: Commit** — `feat: apply mask strokes in the mask edit store`

---

## PR 5: The store, creates and joins

### Task 5.1: Creates and joins

**Files:**
- Modify: `.../maskEditStore/createMaskEditStore.ts`
- Test: `.../maskEditStore/createMaskEditStore.creates.test.ts`

**Interfaces:**
- Consumes: `StrokeInput.newAnnotation`, `api.create`, `params.onCreated`, `annotationIds` from `$lib/services/annotationIdMap`.

- [ ] **Step 1: Write the failing tests**

```ts
it('gives a new annotation a placeholder and queues its create', () => {
    // targetId null, newAnnotation { labelName: 'cat', annotationSource: null }
    // → outcome applied with a placeholder id; edits has it with origin kind 'new'; api create call
});
it('trims other annotations after the create', ...);
it('joins a second stroke in the same class to the pending create', async () => {
    const { store, api, onCreated } = createTestStore();
    const first = store.stroke(newStroke('1000', 'cat'));
    const second = store.stroke(newStroke('0100', 'cat'));
    expect(second).toEqual(first);
    expect(api.calls).toHaveLength(1);
    await api.respond({ sample_id: 'real' });
    expect(api.calls[1]).toMatchObject({ kind: 'update', id: 'real', bits: '1100' });
    expect(onCreated).toHaveBeenCalledWith(first.annotationId, expect.objectContaining({ sample_id: 'real' }));
});
it('joins a stroke that started before the create returned and ended after it', async () => {
    // start = beginStroke(); first stroke's create responds; stroke(newStroke('0100', 'cat', start))
    // → no second create; an update of 'real' with '1100'
});
it('creates a second annotation for a stroke that started after the create returned', ...);
it('creates a second annotation for a stroke in another class or source', ...);
it('creates a new annotation after an erase deleted the selected one', ...);
it('does not join a create whose annotation was deleted', ...); // stroke starts; create returns; queueRequests deletes 'real'; stroke ends → a second create
it('keys the edit by the real ID once the create returns', ...); // edits has 'real', currentMask('real') is the mask
it('does not call onCreated for a create that returns after destroy or after its undo', ...); // the ID is still replaced, so the queued delete takes the real ID
it('follows an ID that another undo entry replaced', ...); // annotationIds.replace('b', 'b2'); stroke trims b → update of 'b2'
```

- [ ] **Step 2: Run them to see them fail.**
- [ ] **Step 3: Implement** — keep the newest create per `labelName` + `annotationSource`, with `returnedAt`: the counter value when its response arrived, unset while it is queued or sent. `beginStroke` returns the counter; each create response advances it. A stroke without a target joins that create when `returnedAt` is unset or greater than the stroke's `start`; it passes the create's ID to `applyStroke` with `isNew: false`, since its mask is in `edits`. A create leaves the map when it fails or when the store marks its annotation deleted: an undo, an erase or a card delete. On success: replace the ID in the store's map, rekey `edits` and `annotationIds.replace(placeholder, real)`, always; then call `onCreated` only when the store isn't destroyed and the edit isn't `deleted` (an undo before the create returned), so a late create never moves the selection.
- [ ] **Step 4: Run the tests to see them pass.**
- [ ] **Step 5: Commit** — `feat: create and join new annotations in the mask edit store`

---

## PR 6a: Store modules

### Task 6.0: Move the cached masks and the requests out of the store

A refactor with no behaviour change, so PR 6b holds only undo and redo. The store passed the 400-line file limit when undo was added; the moved code is PR 5's.

**Files:**
- Create: `.../maskEditStore/createCachedMasks.ts`: reads and decodes the segmentation masks in the cache (`mask(id)`, `editable()`).
- Create: `.../maskEditStore/maskRequests.ts`: the `MaskRequest` type and `toStrokeRequest`.
- Modify: `.../maskEditStore/createMaskEditStore.ts`: uses both.

- [ ] **Step 1: Move the code.** The existing store tests pass unchanged.
- [ ] **Step 2: Commit** — `refactor: move the cached masks and the requests out of the mask edit store`

---

## PR 6b: Undo and redo

### Task 6.1: Undo and redo

**Files:**
- Modify: `.../maskEditStore/createMaskEditStore.ts`, `.../maskEditStore/maskRequests.ts` (requests of an undo or a redo), `.../maskEditStore/createCachedMasks.ts` (stored encodings; hides the IDs an undo re-created) and `lightly_studio_view/src/lib/hooks/index.ts` (exports `useReversibleActions`).
- Create: `.../maskEditStore/strokeHistoryEntry.ts` (entry and restore order) and `.../maskEditStore/createStrokeHistory.ts` (undo entries and their requests), so the store stays under 400 lines.
- Test: `.../maskEditStore/createMaskEditStore.undo.test.ts`

**Interfaces:**
- Consumes: `useReversibleActions()` (`addReversibleAction`, `invalidateRedo`).
- Produces: one `ReversibleAction` per stroke that changed something, added in `stroke`, `groupId: 'mask-edit'`, description `Edit annotation` / `Create annotation` (target is new) / `Delete annotation` (the eraser deleted it). Only the delete entry has `redo`.

- [ ] **Step 1: Write the failing tests**

```ts
it('adds the undo entry when the stroke ends, before its save', ...);
it('clears redo when it accepts a stroke', ...); // a redoable erase-delete entry is gone right after the next stroke
it('undoes a stroke right after it, before its save', async () => {
    // stroke '0100' on a '1000'; get(reversibleActions)[0].execute() without responding first
    // → currentMask a is '1000' at once; after the stroke's update, an update with '1000'
});
it('gives the pixel back to both annotations a stroke trimmed', ...); // restores before clearing the target
it('deletes the created annotation on undo, after the trims are restored', ...);
it('deletes a created annotation on undo before its create is sent', ...); // the delete waits behind the create and goes out with the real ID
it('deletes a created annotation on undo while its create is in flight', ...);
it('keeps the kind of a queued undo request when a later stroke deletes the annotation', ...); // stroke on a; undo; eraser empties a → update, update, delete; no create
it('re-creates an annotation the eraser deleted, and redo deletes it again', ...); // ids follow the new ID
it('hides the cached mask of an annotation that an undo re-created', ...); // the cache keeps the old ID until a load → a later stroke must not trim it
it('orders an undo safely when the target has no known mask', ...); // the target's ID now maps to a re-created annotation the store and cache don't have → trimmed first
it('updates a trimmed annotation that the cache no longer has, and fails when it is gone', ...); // no create
it('ignores locks on undo', ...);
it('resolves the undo callback when its requests finish', ...);
```

- [ ] **Step 2: Run them to see them fail** — `npx vitest run src/lib/services/maskEditStore/createMaskEditStore.undo.test.ts`.
- [ ] **Step 3: Implement** — `stroke` calls `invalidateRedo()` and adds the entry. The entry holds, for each changed annotation, its encoded mask before the stroke (`null` if created), its `AnnotationOrigin` (`existing` with the cached `AnnotationView`, or the `new` origin), and the stroke's change in the order `orderMaskChanges` gave it. Undo and redo go through one internal `restore(changes)`. It updates `edits` at once and queues requests in the reverse role of the stroke: what the stroke trimmed first, then what it gained, then what it created is deleted (an erase-delete is re-created first). The order never reads `currentMask`, so an annotation whose mask the store doesn't know yet, such as one a card undo re-created, can't flip it. The kind of each request is fixed when it is queued, from `currentMask(id)` at that moment: target `null` → delete; no current mask and this entry's stroke deleted the annotation (an erase) → `api.create(origin, ...)`; else `api.update`, which fails when the annotation is gone. A later stroke never changes a queued request. Only the ID is resolved when the request is sent: requests go out in order, so a create still queued or in flight has returned by then and a delete behind it takes its real ID. If that create fails, the failure drops the delete with the other pending requests (Task 7.2). A rejected request takes the failure path (Task 7.2), whatever the error: no re-create. Requests remember whether an undo or redo sent them. The callback returns a promise of its requests.
- [ ] **Step 4: Run the tests to see them pass.**
- [ ] **Step 5: Commit** — `feat: undo mask strokes through the mask edit store`

---

## PR 7a: First load, and back to the cache

### Task 7.1: First load, and back to the cache

**Files:**
- Modify: `.../maskEditStore/createMaskEditStore.ts`, `.../maskEditStore/createStrokeHistory.ts` (`acceptsUndo`), `.../maskEditStore/tests/helpers.ts` (`createUnloadedTestStore`)
- Create (own `refactor:` commit, after the feature): `.../maskEditStore/createLoadState.ts`: the first load, the awaiting load and the refused-stroke reload. The store is near the 400-line limit, and Task 7.2 adds the failure state there.
- Test: `.../maskEditStore/createMaskEditStore.cache.test.ts`; in `createMaskEditStore.test.ts`, remove the stale-reload test (the store's reload cancels older loads, so its scenario can't happen) and the destroy test (moved to the cache tests, which also check that undo rejects)

- [ ] **Step 1: Write the failing tests**

```ts
it('reloads when it is created and refuses strokes until that load succeeds', ...); // stroke → { kind: 'refused' }, nothing sent; emitLoaded → strokes go through
it('keeps refusing strokes when the first load fails, and reloads on a refused stroke', ...); // no reload while one is in flight
it('reloads once when the request queue becomes empty', ...);          // cache.reloads === 1 after the first load
it('drops edits after the first successful load once the queue is empty', ...); // emitLoaded → edits empty
it('shows the loaded masks in the step that drops edits', ...); // cache.annotations = saved list; emitLoaded → currentMask is the saved mask, never the old one
it('also drops them after a load that another caller started', ...);    // same event, the fake cannot tell callers apart
it('keeps edits when no load succeeds', ...);
it('keeps edits when a stroke is queued before the load, and reloads again', ...);
it('ignores loads while requests are queued', ...);
it('refuses strokes after destroy and still sends what is queued', ...);
it('orders an undo by what its stroke did, also once the edits were dropped', ...); // emitLoaded after the save, then undo → trimmed first
```

- [ ] **Step 2: Run them to see them fail.**
- [ ] **Step 3: Implement** — On creation: set `loaded = false` and call `cache.reload()`; it cancels the loads that started earlier, so the first `onLoaded` after it has data from after the last store's saves. No wait for an earlier store: the navigation waited until it was idle (Task 9.2). `destroy` sets `destroyed`, which refuses strokes and undo. Until the first `onLoaded`, `stroke` returns `refused` and undo rejects (spec §1). A refused stroke calls `cache.reload()` unless `cache.isLoading()`, so a failed load doesn't block strokes for good; Task 7.2 reuses this after a failure. `onEmpty`: set `awaitingLoad`, call `cache.reload()`. A new stroke or undo clears `awaitingLoad`. In the `onLoaded` listener: set `loaded`; if `awaitingLoad` and the queue is empty, clear `edits`. `cache.annotations()` already returns the load's data then, so `currentMask` moves from the edits to the loaded masks in one step. Correctness relies on `reload` cancelling earlier fetches (Task 8.2), so the first load reported after creation started after it.
- [ ] **Step 4: Run the tests to see them pass.**
- [ ] **Step 5: Commit** — `feat: load first and drop mask edits once the cache has caught up`, then `refactor: move the load state of the mask edit store into its own module`

---

## PR 7b: Errors, card requests, randomized test

### Task 7.2: Errors and card requests

**Files:**
- Create: `.../maskEditStore/cardRequests.ts` (`CardRequest`, the deleted marks of card deletes). Modify `types.ts`: a deleted edit's `origin` may be null; new `StrokeEdit`, `.../maskEditStore/strokeEdits.ts` (`toOrderedEdits` and `StrokeTarget`, moved from the store)
- Modify: `.../maskEditStore/createMaskEditStore.ts`, `.../maskEditStore/createLoadState.ts` (failure state), `.../maskEditStore/maskRequests.ts` (card requests; `caller` replaces `historyStep`; `strokeEntryId`), `.../maskEditStore/createStrokeHistory.ts` (`addEntry` returns the entry ID; `removeEntries`), `.../maskEditStore/pendingCreates.ts` (`clear`, `isPlaceholderId`), `.../maskEditStore/index.ts`, `lightly_studio_view/src/lib/hooks/useReversibleActions.ts`
- Test: `.../maskEditStore/createMaskEditStore.errors.test.ts`, `.../maskEditStore/createMaskEditStore.cards.test.ts` (the card request tests, so each file stays under 400 lines), `lightly_studio_view/src/lib/hooks/useReversibleActions.test.ts`. Adapt two earlier tests to the failure path: `creates again after a create failed` loads before the second stroke, and `updates a trimmed annotation that the cache no longer has, and fails when it is gone` no longer sends the dropped update.

**Interfaces:**
- Produces: `removeReversibleActions(ids: string[]): void` in `useReversibleActions` (removes from the undo and the redo stack), and on the store:

```ts
export interface CardRequest<T> {
    send: () => Promise<T>;
    /** The annotation this request deletes, of any type. The store marks it deleted in `edits` at once. */
    deletes?: string;
}
/** Card actions: queues the requests behind those already queued, in one synchronous step, and
 *  returns one promise per request, which resolves or rejects with its `send`. A rejection takes
 *  the failure path without the store's toast; a request that the failure drops rejects too.
 *  Accepted before the first load; all reject at once after a failure until its reload, and when
 *  the store is destroyed. */
queueRequests<T extends unknown[]>(requests: { [K in keyof T]: CardRequest<T[K]> }): { [K in keyof T]: Promise<T[K]> };
```

- [ ] **Step 1: Write the failing tests**

```ts
// useReversibleActions.test.ts
it('removes the given entries from both stacks', ...);

// createMaskEditStore.errors.test.ts (the card request tests are in createMaskEditStore.cards.test.ts)
it('on a failure drops what is not sent, reloads and shows one toast', ...);
it('drops the undo entries of the strokes after the failed one and keeps older ones', ...);
it('keeps the entry of the failed stroke', ...);
it('undo after the reload restores every mask from before a stroke whose trim failed after its target was saved', ...);
it('undo removes the pixels of a request that the server committed but the browser saw fail', ...);
it('undo of a create that failed restores only the trimmed annotations', ...); // placeholder has no real ID → no delete
it('keeps the entry of an undo whose request fails, and shows no store toast', ...); // execute rejects
it('refuses strokes and undo between a failure and its reload', ...); // stroke → { kind: 'refused' }, undo rejects and its entry stays, nothing sent
it('reloads on a refused stroke after the recovery reload failed', ...);
it('reloads on a refused undo after the recovery reload failed', ...);
it('takes the failure path when an update finds no annotation, from a stroke or an undo, without a re-create', ...); // the server answers 400
it('shows the message of AnnotationClassNotAvailableError and never sends the trims', ...);
it('sends a card delete after the requests queued before it', ...); // stroke trims b; queueRequests([{ send, deletes: 'b' }]) → update b, then send
it('marks a card delete of an annotation that the store does not know yet', ...); // a load brings it while the delete is queued → currentMask null, no update
it('still drops the edits after an empty card action', ...); // queueRequests([]) queues nothing and keeps awaitingLoad
it('neither trims nor updates an annotation with a queued card delete', ...); // deletes 'b'; brush over b → no request for b; currentMask('b') null
it('keeps one mask per annotation when a stroke is undone after a card delete and its undo', ...); // brush a; card deletes 'a'; its undo re-creates it as 'a2'; undo the brush → edits has 'a' deleted and 'a2'; a stroke that trims a2 sends one update
it('queues the requests of a move in one step and drops the delete when the copy fails', ...); // [create, delete]; fail the create → the delete's promise rejects, never sent
it('takes the failure path without its toast when a card delete fails', ...); // its promise rejects; later requests dropped; reload
it('rejects a card delete queued behind a failing update', ...); // stroke; queueRequests([{ deletes: 'b' }]); fail the update → the card's promise rejects
it('refuses card requests and card undo between a failure and its reload', ...);
it('reloads on a refused card request after the recovery reload failed', ...);
it('drops the mark of a card delete on the load that ends a failure', ...); // the delete is queued before the failing stroke // promises reject at once, nothing sent
it('accepts card requests before the first load', ...);
it('drops edits on the load that ends a failure', ...); // unconditionally: nothing was queued meanwhile
it('keeps the deleted mark until the cache has caught up', ...); // a load that lands while the delete is queued keeps it
it('rejects card requests at once after destroy', ...);
it('resolves whenIdle after a failure', ...); // navigation never waits on a failure
it('updates instead of re-creating after an erase whose delete failed', ...); // reload has the annotation → update
```

- [ ] **Step 2: Run them to see them fail.**
- [ ] **Step 3: Implement** — Each request carries `caller` (the promise of the undo, redo or card action that queued it, else null) and `strokeEntryId` (the undo entry of the stroke that queued it, else null); `addEntry` runs before the stroke's requests are queued, so it can return the ID. `onFailure`: `dropPending()`; reject with the failure's error the promise of the failed request and of every dropped request that carries one; `removeReversibleActions` for the entries of strokes with a dropped request, except the failed request's stroke; clear pending creates; set `failed`; toast (`getCreateLabelErrorMessage(error, ...)`) unless the failed request has a `caller`. The queue is then empty, so `onEmpty` follows at once and makes the one reload. A remove whose ID is still a placeholder when it is sent sends nothing: its create failed. `failed` blocks `stroke` (`refused`), every undo and redo (reject) and `queueRequests` (reject) until the next load; each refusal reloads unless a load is in flight or the store is destroyed, so a failed reload doesn't block editing for good. The next load clears `failed` and `edits` together, unconditionally: nothing was queued meanwhile. `queueRequests` is not blocked by the first load. In one step it sets the edit of each `deletes` to `{ kind: 'deleted', origin: null }` (a card delete's mark needs no origin, since the store may not know the annotation yet; `StrokeEdit` keeps the origin required for stroke edits), clears `awaitingLoad` like a stroke (an empty list queues nothing and keeps it), and pushes one request per item that calls its `send` and is marked as a card request (no store toast on failure, like undo requests). It adds no undo entry: the card adds its own. The usual `onEmpty` reload then drops the marks once the cache has caught up, as for strokes.
- [ ] **Step 4: Run the tests to see them pass.**
- [ ] **Step 5: Commit** — `feat: keep undo usable after a failed mask save`

### Task 7.3: Randomized store test

Checks the spec's Invariants (§1) on many orders of events. Test files only, so the PR size doesn't change.

**Files:**
- Modify: `.../maskEditStore/tests/helpers.ts` (`segmentation` takes its width from the bits; `bitsFromRle` takes a width)
- Create: `.../maskEditStore/tests/fakeServer.ts` (a fake server that keeps the masks the fake APIs saved, and a cache with one load in flight that `reload` cancels)
- Create: `.../maskEditStore/tests/random.ts`, `runState.ts`, `randomStrokes.ts`, `randomSteps.ts`, `randomRun.ts` (the run, split to keep each file under 400 lines)
- Test: `.../maskEditStore/createMaskEditStore.random.test.ts`

- [ ] **Step 1: Write the test**

A small seeded generator (Mulberry32, no new dependency). Seeds 1 to 1000 run in about two seconds; a failing seed is logged with its trace, and `MASK_EDIT_SEED=<seed>` replays it. Each seed runs 30 to 50 random steps on a store with 4×1 or 8×1 masks and two or three annotations on the fake server:

- strokes: brush, eraser and SLIC on a random, maskless or no target, with random pixels (now and then a remove covers the whole target), locks and trimming; a stroke that begins in one step and ends in a later one; an open stroke that is handed over, closed, or handed over after `close`;
- undo and redo of the newest entry, one at a time, as `useEditModeControls` runs them;
- card requests: a delete, or a move (create and delete in one call); a move only after the store's first load (Known limits);
- the fake server: answer or fail the oldest open call; a failed call commits or not; a call on a missing annotation fails;
- the fake cache: another caller starts a load; the load in flight lands with the data from its start (an older list) or the newest data, or fails. `reload` cancels the load in flight, as the cache contract says;
- navigate: `destroy` once the store is idle, clear the undo history, a new store on the same server and cache; unmount: `destroy` while requests are queued, the tools close their open strokes, and the new store waits until the closed one is idle (one store at a time);
- a stroke, card request, undo or redo on a closed store.

Whenever no call is open, and at the end after the tools close their open strokes and the server answers every call:

```ts
expect(run.lostPixels()).toEqual([]);           // since the last check
if (run.isRuleOneApplicable()) expect(edited).toEqual(run.serverMasksOf(Object.keys(edited))); // rule 1 on the edits
```

At the end also:

```ts
expect(run.unsettled()).toEqual([]);             // every undo, redo, card and whenIdle promise settled
await expect(run.store().whenIdle()).resolves.toBeUndefined();
expect(run.callsQueuedAfterDestroy()).toEqual([]); // one store: a closed store sends only what it queued before
expect(run.violations).toEqual([]);              // a closed store refuses strokes, undo and redo; a hand-over after close returns none
run.emitServerLoad();
if (run.isRuleOneApplicable()) expect(run.currentMasks()).toEqual(run.serverMasks());
```

- Rule 1 is skipped from a failure of the current store until the next load, which ends the failure. Before the final load it compares only the edits: the cache can still lack the saves of the previous store or a move's copy.
- `lostPixels` lists each pixel that some annotation on the fake server held since the last check, that no remove covered, and that no annotation holds. The removes: an eraser or SLIC remove; a card delete (the current mask, and before the first load also the stored mask); an undo, for the stroke's pixels that the store shows in no annotation once the undo has written its edits; a redo, for the stroke's pixels and the whole of its target (the ID that the create or a re-create gave it), if the redo deletes it. A move removes nothing. Every remove is sent once no call is open, so each check starts a new history.
- Known limits: a failed call commits at once or never, so it never commits after the reload (§6 Limit). A lost create response leaves a second copy, which adds pixels and breaks no check.

- [ ] **Step 2: Run it** — `npx vitest run src/lib/services/maskEditStore/createMaskEditStore.random.test.ts`. 100,000 seeds passed; no store bug found. Each of these breaks fails a seed under 1000: reversed safe order, no first-load guard, edits dropped on any load, a closed store that accepts strokes, a failure that keeps the queue, a dropped request whose promise doesn't reject, undo in stroke order, a create that doesn't rename its edit, kept entries after a failure, an unmarked card delete, a redo that drops a trimmed annotation, a closed store that accepts undo. Only a missing join of creates passes: it is no invariant, and plain tests cover it. The run found a hook bug, fixed with `fix: keep the redo invalidation when an undo or a redo fails`.
- [ ] **Step 3: Commit** — `test: check the mask edit store on random orders of events`

---

## PR 8: Adapters

### Task 8.1: Server API hook

**Files:**
- Create: `lightly_studio_view/src/lib/hooks/useMaskEditApi/useMaskEditApi.ts`; export from `hooks/index.ts`
- Modify: `hooks/useCreateLabel/useCreateLabel.ts` (`mutateAsync`, optional `collectionId` per call), `hooks/useCreateAnnotation/useCreateAnnotation.ts` (optional `collectionId` in `CreateAnnotationOptions`)
- Test: `lightly_studio_view/src/lib/hooks/useMaskEditApi/useMaskEditApi.test.ts`, `hooks/useCreateLabel/useCreateLabel.test.ts`, `hooks/useCreateAnnotation/useCreateAnnotation.test.ts`

**Interfaces:**
- Consumes: `useCreateAnnotation`, `useUpdateAnnotationsMutation` (`collectionId` per call already), `useDeleteAnnotation` (same), `useCreateLabel`, `createLabelIdLookup` from `$lib/services`, `useQueryClient().fetchQuery` with `readAnnotationLabelsOptions` and `readAnnotationCollectionsOptions`, `buildAnnotationRestoreInput`.
- Produces: `useMaskEditApi(): (scope: { collectionId: string; datasetId: string }) => MaskEditApi`. Call the hook during component init; call the returned function once per store with the store's sample's IDs.

- [ ] **Step 1: Write the failing tests** (mock the hooks, as `useDeleteAnnotationWithUndo` tests do)

```ts
// useCreateLabel.test.ts
it('settles after the component that called it unmounts', ...); // mutateAsync, no per-call callbacks
it('creates the class in the collection it is given', ...);

// useCreateAnnotation.test.ts
it('creates in the collection given in the options', ...);

// useMaskEditApi.test.ts
it('creates a new annotation in the class with that name', ...);  // annotation_type 'segmentation_mask', x/y/width/height from boundingBox, annotation_collection_name
it('creates a missing class first', ...);
it('rejects with AnnotationClassNotAvailableError when it may not create the class', ...);
it('waits for the class list before it looks for the class', ...);
it('creates a new class once for two overlapping creates in it', ...);
it('finds a class that an earlier hook instance created', ...); // cached list without it; fetchQuery returns the server's list
it('re-creates an existing annotation in its class and source', ...); // buildAnnotationRestoreInput with the new mask
it('updates with the mask and bounding box', ...);   // [{ annotation_id, collection_id, segmentation_mask, bounding_box }], options passed on
it('deletes with the options', ...);
it('sends every request to the collection of its scope, also when the route changed', ...);
```

- [ ] **Step 2: Run them to see them fail.**
- [ ] **Step 3: Implement `useMaskEditApi`** — class resolution through `createLabelIdLookup`, as boxes and polygons do, so overlapping creates share one class creation. Keep one lookup per dataset and collection in a map inside the hook, so it outlives each store: `getLabels` is `fetchQuery` for that collection's class list, `createLabel` calls `useCreateLabel`'s `createLabel` with it, `getDatasetId` returns the scope's. `fetchQuery`, not `ensureQueryData`: nothing refreshes the cached class list after a class is created, and the lookup is lost when the panel remounts, so the cache can lack a class that exists. One class list request per create is cheap. The re-create of an existing annotation reads the sources with `fetchQuery` too: a cached list without the annotation's source makes `buildAnnotationRestoreInput` re-create it in the default source. Every call passes the scope's `collectionId`; class list and sources come from the query client for that collection, not from a component's query. `useCreateLabel` keeps its `canCreateLabel` check and awaits `mutation.mutateAsync`.
- [ ] **Step 4: Run the tests to see them pass.**
- [ ] **Step 5: Commit** — `feat: add the server API of the mask edit store`

### Task 8.2: Query cache adapter

**Files:**
- Create: `lightly_studio_view/src/lib/services/maskEditStore/createQueryAnnotationsCache.ts`
- Test: `.../maskEditStore/createQueryAnnotationsCache.test.ts` (real `QueryClient`)

**Interfaces:**
- Produces: `createQueryAnnotationsCache<TQueryFnData, TError, TQueryKey extends QueryKey>(queryClient: QueryClient, query: Pick<FetchQueryOptions<TQueryFnData, TError, TQueryFnData, TQueryKey>, 'queryKey' | 'queryFn'>, selectAnnotations: (data: TQueryFnData) => AnnotationView[]): AnnotationsCache`, with the generated options of the sample's query, such as `readImageOptions(...)`, and how to read the annotations from its data. Keep the generics: a plain `FetchQueryOptions` rejects the typed key of the generated options (TS2322).

- [ ] **Step 1: Write the failing tests**

```ts
it('reads the annotations of its query from the cache', ...); // setQueryData → annotations() returns them; [] without data
it('has the loaded data when it reports a load', ...); // listener reads annotations() → the new list
it('reloads a query that no component observes', ...);  // reload → queryFn called again
it('cancels a load in flight, so only the newer one reports', ...); // slow fetch with data, reload, resolve both → listener called once, data from the reload
it('cancels also a first load without data', ...);
it('reports only successful loads of its own query', ...); // error and other keys → no call
it('is loading while a load of its query is in flight', ...);
it('accepts the options of the three sample queries', ...); // readImageOptions, getFrameByIdOptions, getAnnotationWithPayloadOptions; make static-checks type-checks it
```

- [ ] **Step 2: Run them to see them fail.**
- [ ] **Step 3: Implement** — `reload`: `await queryClient.cancelQueries({ queryKey, exact: true })`, then `queryClient.fetchQuery({ ...query, staleTime: 0 })`, ignoring its rejection. `cancelQueries` cancels whether or not the query has data (`refetchQueries` only does when it has data). `annotations`: `selectAnnotations` of `queryClient.getQueryData(queryKey)`, else `[]`. `isLoading`: `queryClient.isFetching({ queryKey, exact: true }) > 0`. `onLoaded`: `queryClient.getQueryCache().subscribe` for `updated` events with `action.type === 'success'` and not `manual`, on `hashKey(queryKey)`.
- [ ] **Step 4: Run the tests to see them pass.**
- [ ] **Step 5: Commit** — `feat: connect the mask edit store to the query cache`

---

## PR 9: Panel wiring

### Task 9.1: Context and panel

**Files:**
- Create: `lightly_studio_view/src/lib/contexts/maskEditStore.ts`
- Modify: `lightly_studio_view/src/lib/components/SampleDetails/SampleDetailsPanel.svelte`, `SampleDetails/ImageDetails.svelte`, `routes/datasets/[dataset_id]/[collection_type]/[collection_id]/frames/[sample_id]/+page.svelte`, `components/AnnotationDetails/AnnotationDetails.svelte`, `SampleDetailsImageContainer/SampleDetailsImageContainer.svelte`
- Test: `lightly_studio_view/src/lib/components/SampleDetails/SampleDetailsPanel.test.ts`

**Interfaces:**
- Produces: `setMaskEditStoreContext(current: Readable<MaskEditStore>): void`; `useMaskEditStore(): Readable<MaskEditStore> | undefined` (undefined outside a panel). New panel prop `annotationsCache: AnnotationsCache`; each caller builds it in a `$derived` with `createQueryAnnotationsCache(queryClient, <its query options>, <select>)` that depends only on the query's ID, so the panel needs no query type and gets a new cache exactly when the query changes.

- [ ] **Step 1: Write the failing tests**

```ts
it('shares the store of the shown sample by context', ...);
it('makes a new store when the cache changes and destroys the old one', ...);
it('makes a new store for another annotation of the same image on the annotation details page', ...); // new annotationsCache, same parent sample
it('keeps the store when the sample\'s annotations reload', ...); // new sample object, same cache → same store
it('binds each store to the collection and dataset of its sample', ...);
it('selects the created annotation when its create returns', ...); // annotationId, lastCreatedAnnotationId, annotationType 'segmentation_mask', annotationLabel
```

- [ ] **Step 2: Run them to see them fail** — `npx vitest run src/lib/components/SampleDetails/SampleDetailsPanel.test.ts`.
- [ ] **Step 3: Implement** — the panel calls `useMaskEditApi` at init and keeps the store in a `writable`. An `$effect` that tracks only `annotationsCache` destroys the old store and creates one for `{ size: sample, parentSampleId: sample.sample_id, api: forScope({ collectionId, datasetId }), cache: annotationsCache }`. Read the other inputs inside `untrack`: the effect must not re-run when a reload gives a new `sample` object, or it would replace a store whose requests are still in flight. The store reads the annotations from the cache itself; the panel never hands them over. The old store is idle by then: the navigation waited for it (Task 9.2). `onDestroy` destroys the last store. `onCreated` does what `createNewMask` does today, including `refetchRootCollection` when the sample had no annotations. Caller queries, each with the select that gives the annotations the caller passes in `sample` today: `readImageOptions({ path: { sample_id } })`, `getFrameByIdOptions({ path: { sample_id } })`, and in `AnnotationDetails` `getAnnotationWithPayloadOptions({ path: { sample_id: annotation.sample_id } })`, whose select returns `[annotation]`. In the image container: `$effect(() => handlePendingChange({ operation: 'mask-edits', isPending: $isBusy }))` with the store's `isBusy`, so the Finish and SLIC buttons wait.
- [ ] **Step 4: Run the tests to see them pass.**
- [ ] **Step 5: Commit** — `feat: share the mask edit store from the sample details panel`

### Task 9.2: Navigation waits for the store

**Files:**
- Create: `lightly_studio_view/src/lib/components/SampleDetails/useWaitForMaskEdits/useWaitForMaskEdits.svelte.ts`
- Modify: `SampleDetails/SampleDetailsPanel.svelte`
- Test: `.../useWaitForMaskEdits/useWaitForMaskEdits.test.ts` (mock `$app/navigation`)

**Interfaces:**
- Consumes: `onNavigate` from `$app/navigation`; the store's `isBusy` and `whenIdle`.
- Produces: `useWaitForMaskEdits(getStore: () => MaskEditStore | undefined): void`. The panel calls it at init.

- [ ] **Step 1: Write the failing tests**

```ts
it('returns nothing to wait for when the store is not busy', ...);
it('returns a promise that resolves once the store is idle', ...);
it('waits also for a stroke made during the wait', ...);                 // whenIdle covers requests queued while it waits
it('waits for a stroke that waits for its class', ...);                  // isBusy from an open stroke alone
it('stops waiting when the tool closes its open stroke', ...);           // open.close() → the promise resolves
it('resolves after a failed request', ...);                              // whenIdle resolves on failure (Task 7.2)
it('shows the busy cursor only while a navigation waits longer than 150 ms', ...); // fake timers; removed when it resolves
```

- [ ] **Step 2: Run them to see them fail** — `npx vitest run src/lib/components/SampleDetails/useWaitForMaskEdits/useWaitForMaskEdits.test.ts`.
- [ ] **Step 3: Implement** — register `onNavigate`: when the store is busy, return `store.whenIdle()`. SvelteKit awaits `onNavigate` callbacks after the route loaded and before it swaps the page, so nothing is cancelled or replayed: browser back and `goto` options such as `invalidateAll` work unchanged. SvelteKit doesn't call it for full-page navigations, so closing the tab never waits. The address bar shows the new URL during the wait. While it waits, a 150 ms timer sets `cursor: progress` on `document.body`; the timer and the cursor are cleared when it resolves, also on unmount. This covers the stepping arrows and keys, Escape, links, breadcrumbs and the switch to the annotation details page, since all of them navigate.
- [ ] **Step 4: Run the tests to see them pass.** Then check by hand, with a slow save (throttle the network): browser back, the stepping arrows with `invalidateAll`, and two quick steps during one save, which must end on the second sample.
- [ ] **Step 5: Commit** — `fix: wait for mask saves before leaving a sample`

### Task 9.3: Card deletes and moves through the store

**Files:**
- Create: `lightly_studio_view/src/lib/services/maskEditStore/sendCardRequests.ts`
- Modify: `lightly_studio_view/src/lib/hooks/useDeleteAnnotationWithUndo/useDeleteAnnotationWithUndo.svelte.ts`, `components/SampleDetails/AnnotationCard/useMoveAnnotationByCopy.svelte.ts`, `components/AnnotationDetails/AnnotationDetailsPanel/AnnotationDetailsPanel.svelte`
- Test: `.../maskEditStore/sendCardRequests.test.ts` and the matching `*.test.ts` files

**Interfaces:**
- Produces:

```ts
/** Sends the requests of one card action through the store's queue, in one step. Without a store
 *  (point cloud workspace) it sends them directly, one after the other, and a failure rejects the
 *  requests after it without sending them, as the queue does. */
export function sendCardRequests<T extends unknown[]>(
    store: MaskEditStore | undefined,
    requests: { [K in keyof T]: CardRequest<T[K]> }
): { [K in keyof T]: Promise<T[K]> };
```

- `addAnnotationDeleteToUndoStack` and `addAnnotationMoveToUndoStack` stay as they are: they already take `createAnnotation` and `deleteAnnotation` as parameters.

- [ ] **Step 1: Write the failing tests**

```ts
// sendCardRequests.test.ts
it('queues all requests in the store in one call', ...);
it('sends directly and in order without a store, and rejects the rest after a failure', ...);

// useDeleteAnnotationWithUndo.test.ts
it('sends a card delete through the mask edit store', ...); // one request with deletes: id; undo entry and toast as today
it('sends the create of its undo and the delete of its redo through the store', ...);
it('deletes directly without a mask edit store', ...); // point cloud workspace
it('sends the delete with the ID that an undo queued before it re-created', ...); // annotationIds.replace before send → delete of the new ID
it('shows only its own toast when the delete fails', ...);

// useMoveAnnotationByCopy.test.ts
it('queues the copy and the delete of the original in one step', ...); // both requests in one queueRequests call
it('keeps the original when the copy fails', ...); // the delete's promise rejects; "Could not move the annotation" only; isMoving false
it('sends the creates and deletes of its undo and redo through the store', ...);
it('moves directly without a mask edit store', ...);

// AnnotationDetailsPanel.test.ts
it('sends the delete through the mask edit store', ...);
```

- [ ] **Step 2: Run them to see them fail.**
- [ ] **Step 3: Implement** — `sendCardRequests` calls `store.queueRequests(requests)` when there is a store. Without one, it chains the `send` calls and lets a rejection reject every later promise. Each hook reads `useMaskEditStore()` at init and takes `get(store)` once when an action starts, so all requests of that action and of its undo entry go to that store. A later navigation closes it, so the store refuses an undo step that comes after it (spec Known limits).
  - Each `send` looks up its ID with `annotationIds.resolve(id)` when it runs, not when it is queued (spec rule 2): an undo queued before it can re-create the annotation under a new ID.
  - Card delete: `sendCardRequests(store, [{ send: () => deleteAnnotation(annotationIds.resolve(id), ...), deletes: id }])`.
  - Move: one call with `[{ send: () => createAnnotation(copyInput) }, { send: () => deleteAnnotation(...), deletes: id }]`, so a navigation can't come between them and nothing reads the store after an `await`. Await the copy; on a failure, show `Could not move the annotation. Please try again.` and catch the delete's promise, which rejects too. Then await the delete, with today's toast when it fails.
  - Undo and redo: pass `createAnnotation: (input, options) => one(store, () => createAnnotation(input, options))` and `deleteAnnotation: (id, type, options) => one(store, () => deleteAnnotation(annotationIds.resolve(id), type, undefined, options), id)` to the undo helpers, where `one` sends a single request through `sendCardRequests` and returns its promise.

  The rest of each flow (undo entry, toasts, refetch, `isMoving`, navigation after a delete on the annotation details page) stays as it is. The copy is built from the card's annotation, which shows the current mask after PR 12. Class changes stay untouched.
- [ ] **Step 4: Run the tests to see them pass.**
- [ ] **Step 5: Commit** — `fix: send card deletes and moves through the mask edit store`

---

## PR 10: Brush and SLIC through the store

### Task 10.1: Stroke canvas

**Files:**
- Modify: `lightly_studio_view/src/lib/hooks/useSegmentationMaskPreview/useSegmentationMaskPreview.ts`, `brushDrawer.ts`
- Test: `.../useSegmentationMaskPreview/useSegmentationMaskPreview.test.ts`

**Interfaces:**
- Produces: `toStrokeMaskFromCanvas(width: number, height: number): Uint8Array | null` on the preview hook. `drawMaskToCanvas` clears the stroke canvas. `drawBrushDot` / `drawBrushLine` paint the stroke canvas with `source-over` whatever `compositeOperation` the preview uses.

- [ ] **Step 1: Write the failing tests** (`mockPixelCanvas`)

```ts
it('holds only the painted pixels on the stroke canvas', ...);   // base mask drawn, dot painted → stroke mask has the dot only
it('paints the stroke canvas also when the preview erases', ...); // compositeOperation 'destination-out'
it('clears the stroke canvas when a mask is drawn', ...);
```

- [ ] **Step 2–4:** fail, implement, pass.
- [ ] **Step 5: Commit** — `feat: keep the stroke apart from the mask in the brush preview`

### Task 10.2: Commit a stroke from a tool

**Files:**
- Create: `lightly_studio_view/src/lib/components/SampleDetails/useCommitMaskStroke/useCommitMaskStroke.ts`
- Test: `.../useCommitMaskStroke/useCommitMaskStroke.test.ts`

**Interfaces:**
- Consumes: `useMaskEditStore`, `useAnnotationLabelContext`, `isAnnotationSourceBlocked`, `resolveStickyClass`, `useStickyClass`, `useAnnotationLabels`.
- Produces:

```ts
/** From `begin`: the store current at pointer down, and its stroke start. */
export interface StrokeHandle { store: MaskEditStore; start: StrokeStart }
export function useCommitMaskStroke(params: {
    getCollectionId: () => string;
    requestLabel: () => Promise<{ label: string } | null>;
}): {
    /** Call at pointer down: keeps the current store and calls its `beginStroke`. */
    begin(): StrokeHandle;
    /** Hands the stroke to the store of `handle`, also after the sample changed; a destroyed store refuses it. Synchronous for a selected annotation. Otherwise it opens a stroke on that store while it waits for the class, and closes it when it hands over, the user cancels, or the tool unmounts. Null when the user cancels, a guard stops it, or the tool unmounted. */
    commit(stroke: MaskStroke, handle: StrokeHandle, targetId: string | null): StrokeOutcome | null | Promise<StrokeOutcome | null>;
    currentMask(annotationId: string | null): PixelMask | null;
};
```

- [ ] **Step 1: Write the failing tests**

```ts
it('hands the stroke to the store at once for a selected annotation', ...); // locks from context, trimsOthers = !isOnAnnotationDetailsView
it('uses the sticky class for a new annotation', ...);
it('asks for a class when there is no sticky class, and stops on cancel', ...);
it('stops before the store when the annotation source guard blocks', ...);
it('shows "Could not load annotation classes. Please try again." when the list fails to load', ...);
it('reads the current mask of a created annotation that is not in the cache yet', ...); // Review Focus 1
it('keeps the store busy while the class list loads or the picker is open', ...); // Review Focus 6: an open stroke until the hand-over
it('closes the open stroke when the user cancels or a guard stops it', ...);
it('closes its open strokes when the tool unmounts, and sends nothing when the class arrives later', ...); // picker promise never settles → store idle; resolve after unmount → no stroke
it('hands a stroke to the store of pointer down, also after the sample changed', ...); // a destroyed store refuses it; the new store gets nothing
```

- [ ] **Step 2–4:** fail, implement (class steps as `resolveLabels` today, without the class-exists check, which moved into the create request), pass. For a stroke without a selected annotation, `commit` calls `handle.store.openStroke()` before it awaits the class, keeps the handle in a set, and passes it as `open` to `stroke`; a `finally` closes it and removes it from the set. `onDestroy` closes every handle in the set, so a picker or class list that never settles can't keep the store busy; a hand-over after that finds the handle closed, and the store sends nothing. So a navigation waits until the stroke reaches the store or the user cancels, and never longer than the tool lives.
- [ ] **Step 5: Commit** — `feat: hand mask strokes to the mask edit store`

### Task 10.3: Brush

**Files:**
- Modify: `lightly_studio_view/src/lib/components/SampleDetails/SampleSegmentationMaskRect/SampleSegmentationMaskRect.svelte`, `SampleSlicRect/SampleSlicRect.svelte` and `SampleDetailsImageContainer/SampleDetailsImageContainer.svelte` (drop the brush's pending prop)
- Test: `lightly_studio_view/src/lib/components/SampleDetails/SampleSegmentationMaskRect.test.ts`

- [ ] **Step 1: Write the failing tests** (mock `useCommitMaskStroke`; keep the STU-257 scenarios)

```ts
it('draws the current mask from the store on pointer down', ...);
it('hands only the stroke pixels to the store on pointer up', ...); // { tool: 'brush', mode: 'add', pixels }, the handle from pointer down
it('starts the next stroke while the last one saves', ...);
it('keeps a stroke without a selection when a create selects its annotation mid-stroke', ...); // hands targetId null and its handle; the store joins it
it('sends nothing when it unmounts mid-stroke', ...);
```

- [ ] **Step 2–4:** fail, implement, pass. Remove the `baseMask` decode, `updateAnnotation`, `brushApi`, `useAnnotation` and `useDeleteAnnotation` from the component; keep the selection sync with its #3899 check that a reload doesn't cancel a stroke on the selected annotation, the locks check at pointer down, the cursor and analytics. The selection sync doesn't cancel a stroke that started without a selection when the selection moves to `lastCreatedAnnotationId`; that stroke still hands `targetId: null`. Remove the brush's own pending state (`usePendingOperations`, the `onFinishBrushPendingChange` prop, also in `SampleSlicRect` and the image container): the store's `mask-edits` busy state covers pointer up to hand-over and the saves (spec §7).
- [ ] **Step 5: Commit** — `fix: save brush strokes through the mask edit store`

### Task 10.4: SLIC, and removal of the old brush path

**Files:**
- Modify: `SampleSlicRect/createSlicMaskEditor.ts`, `createSlicStroke.ts`, `useSlicInteraction.svelte.ts`, `hooks/index.ts`
- Delete: `hooks/useSegmentationMaskBrush.ts` (+ test), `utils/segmentationOverlap/` (+ tests), `services/restoreOverriddenSegmentationAnnotationsForUndo.ts` (+ test)
- Test: `createSlicMaskEditor.test.ts`, `createSlicStroke.test.ts`, `SampleSlicRect.test.ts`

**Interfaces:**
- `createSlicMaskEditor({ segmentation, width, height, getMask: () => PixelMask | null })`: reads the mask at `beginStroke`; `commitStroke()` returns the pixels of the touched superpixels (a comment says so, since the `SuperpixelMaskEditor` type is kept).
- `createSlicStroke.commit(): { pixels: PixelMask; mode: 'add' | 'remove' } | null`, the mode from `beginStroke`'s preview (`'erase'` → `'remove'`).

- [ ] **Step 1: Write the failing tests**

```ts
it('picks add or remove from the current mask at the first superpixel', ...); // getMask changes between strokes
it('commits only the touched superpixel pixels', ...);
it('returns the stroke mode with the pixels', ...);
it('starts a stroke while the last one saves', ...); // no isPersisting block
it('hands { tool: "slic", mode, pixels } and the handle of the stroke to the store', ...);
it('keeps the target of a stroke without a selection when a create selects its annotation mid-stroke', ...);
```

- [ ] **Step 2–4:** fail, implement, pass. The editor is recreated only when the segmentation or the size changes. The target is the selection at pointer down, as for the brush. Then delete the old files and run `make static-checks` to confirm nothing imports them.
- [ ] **Step 5: Commit** — `fix: save SLIC strokes through the mask edit store`

---

## PR 11: Eraser through the store

### Task 11.1: Eraser, removal of the old eraser path, changelog

**Files:**
- Modify: `SampleDetails/SampleEraserRect/SampleEraserRect.svelte`, `CHANGELOG.md`
- Delete: `hooks/useSegmentationMaskEraser.ts` (+ test)
- Test: `SampleEraserRect/SampleEraserRect.test.ts`

- [ ] **Step 1: Write the failing tests** (keep the STU-257 scenarios)

```ts
it('draws the current mask from the store on pointer down', ...);
it('hands { tool: "eraser", mode: "remove", pixels } to the store', ...);
it('erases a created annotation that is not in the cache yet', ...); // no "No segmentation mask to erase" toast
it('deselects and shows "Annotation deleted successfully" when the stroke deletes the annotation', ...);
it('goes to the next annotation on the annotation details page', ...);
it('sends nothing when it unmounts mid-stroke', ...);
```

- [ ] **Step 2–4:** fail, implement, pass. The undo entry and the delete now come from the store; remove `deleteAnn`, `addAnnotationDeleteToUndoStack`, `useCreateAnnotation`, `useAnnotation` from the component, and its own pending state with the `onFinishErasePendingChange` prop, as for the brush (Task 10.3).
- [ ] **Step 5: Changelog** — load `changelog`; one `Fixed` line: segmentation mask edits no longer lose pixels when drawing quickly or switching between brush, eraser and SLIC.
- [ ] **Step 6: Commit** — `fix: save eraser strokes through the mask edit store`

---

## PR 12: The view draws the current masks

### Task 12.1: `applyMaskEdits` in the panel

**Files:**
- Create: `lightly_studio_view/src/lib/components/SampleDetails/applyMaskEdits/applyMaskEdits.ts`, `SampleDetails/PendingMasks/PendingMasks.svelte`
- Modify: `SampleDetailsPanel.svelte`, `SampleDetailsImageContainer.svelte`
- Test: `.../applyMaskEdits/applyMaskEdits.test.ts`, `SampleDetails/PendingMasks/PendingMasks.test.ts`, `SampleDetails/SampleDetailsPanel.test.ts`, `SampleDetailsImageContainer/SampleDetailsImageContainer.helpers.test.ts`

**Interfaces:**
- Produces:

```ts
/** Cached annotations with the store's masks; deleted ones left out. Never adds an annotation. */
export function applyMaskEdits(annotations: AnnotationView[], edits: MaskEdits): AnnotationView[];
export interface PendingMask { id: string; labelName: string; rle: number[] }
/** The masks of annotations the store created that the cache doesn't have yet. */
export function listPendingMasks(annotations: AnnotationView[], edits: MaskEdits): PendingMask[];
```

- [ ] **Step 1: Write the failing tests**

```ts
it('shows the edited mask and its bounding box instead of the cached one', ...);
it('hides an annotation the store deleted', ...);
it('lists an annotation the store created until the cache has it', ...);
it('returns the same objects when there are no edits', ...); // keeps reuseUnchangedAnnotations working
// SampleDetailsImageContainer.helpers.test.ts
it('reuses an edited annotation when the reload returns the same mask', ...); // applyMaskEdits output, then the server's equal annotation → same object, no redraw
// SampleDetailsPanel.test.ts
it('hands the edited annotations to the image view and the cards', ...);
it('moves an annotation with its current mask', ...); // a stroke still queued is in the copy
it('deletes by key with the current mask in its undo entry', ...); // stroke on the selected annotation still saving; Delete; undo re-creates it with the stroke
// PendingMasks.test.ts
it('draws each pending mask in the color of its class', ...);
it('hides the pending mask being drawn, and all of them when annotations are hidden', ...); // annotationLabelContext.isDrawing + annotationId; $isHidden
```

- [ ] **Step 2–4:** fail, implement, pass. The panel applies `applyMaskEdits` to `sample.annotations` once and hands the result to the image container and the side panel, so the image view, the cards and a move read the current masks. The keyboard delete in `handleDeleteKeyDown` finds the annotation in the same list, not in `sample.annotations`, so its undo entry holds the current mask. The container applies `applyEditedPolygons` on top, as today, and lists the pending masks from its list and the store's `edits`. Write the edited mask where `getBoundingBox` and `SampleDetailsAnnotation` read it. `PendingMasks` draws each pending mask with `SampleAnnotationSegmentationRLE` in its class color, as `SampleDetailsAnnotation` picks it; it can't be selected and isn't in the side panel. It follows the rules of the cached masks: it hides the annotation being drawn (`annotationLabelContext.isDrawing` and `annotationId`, as the container's loop does), so a tool's preview isn't drawn on top of it, and it hides all masks while `$isHidden`.
- [ ] **Step 5: Commit** — `fix: show mask strokes before their save`

---

## Spec coverage

| Spec | Tasks |
|---|---|
| §1 store, current mask, one store per sample, first load | 4.1, 7.1, 8.2, 9.1, 12.1 |
| §1 invariants | 7.2, 7.3, 9.3, 10.2 |
| §2 stroke rules, safe order, outcomes, open strokes | 2.1, 3.1, 4.1, 10.2, 11.1 |
| §3 creates and joins | 5.1, 8.1, 9.1 |
| §4 undo and redo | 6.1 |
| §5 back to the cache, card deletes and moves with their undo and redo | 7.1, 7.2, 8.2, 9.3, 12.1 |
| §6 errors, reload on a refused stroke, card requests during the reload | 7.1, 7.2, 7.3, 8.2 |
| §7 busy | 4.1, 9.1 |
| §8 navigation | 4.1, 7.1, 7.2, 9.2, 10.2 |
| Tools hand only the stroke; unmount sends nothing | 10.1–10.4, 11.1 |
