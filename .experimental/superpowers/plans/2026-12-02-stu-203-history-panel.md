# Sample History Panel Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A Details / History switch in the sample details side panel that lists the sample's change log, expands a row into old and new values, and draws the old shape on the image on hover.

**Architecture:** Pure functions turn `ChangeActionView[]` into display rows (verb, title, day group, field diffs, ghost shape) and carry all the logic and unit tests. Thin Svelte components render those rows. A small Svelte context carries the hovered ghost from the side panel to the image SVG, which is in image pixel coordinates.

**Tech Stack:** SvelteKit, Svelte 5 runes, TanStack Query v6 (thunk params), Tailwind, lucide icons, vitest + @testing-library/svelte.

**Spec:** `.experimental/superpowers/specs/2026-12-02-sample-history-panel-design.md`

## Global Constraints

- Load `frontend-guide` and `clean-code` before editing `lightly_studio_view/**`. Components under 100 lines; one folder per component or hook; icons from `@lucide/svelte/icons/<name>`.
- Run `nvm use` in `lightly_studio_view` before `npm`/`make`.
- Images and frames only (`SampleDetailsPanel`). No video page changes.
- Row style: `rounded-sm bg-card px-4 py-2 hover:bg-accent/50`, muted text `text-muted-foreground text-xs`.
- Empty state copy, exact: "No changes yet. Edits to annotations and captions show here."
- Verbs, exact: `create` → "added", `delete` → "deleted", `annotation.update_geometry` → "moved" (box) or "reshaped" (polygon, mask), `annotation.update_label` → "class", `annotation.update_temporal_span` → "time span", `annotation.update_track` → "track", `annotation.interpolate` → "interpolated", `caption.update` → "edited".
- Source badges for `sdk`, `api`, `operator`, `system`, shown as "SDK", "API", "Plugin", "System". `ui` shows the actor email with an initials avatar.
- Day groups: "Today", "Yesterday", else `MMM d` ("Nov 28").
- Non-goals: revert, filters, pagination, tags and metadata history.

## Review Focus

1. Action with an unknown `action_type` (backend adds one later): row still renders with the raw type as the verb, no crash. Test in Task 1.
2. `actor_email` null on a `ui` action (no auth): line 2 shows "Unknown user". Test in Task 1.
3. Record whose class was deleted (`before_label_name` and `after_label_name` null): title falls back to "annotation". Test in Task 1.
4. Snapshot fields missing (`before` null on create, `after` null on delete, box fields absent on a classification): `buildGhost` returns null, diff skips absent fields. Test in Task 1.
5. Caption text over 40 characters: title is cut to 40 with "…". Test in Task 1.

---

### Task 1: Change log view model

**Files:**
- Create: `lightly_studio_view/src/lib/components/SampleHistory/sampleHistoryRows.ts`
- Test: `lightly_studio_view/src/lib/components/SampleHistory/sampleHistoryRows.test.ts`

**Interfaces:**
- Consumes: `ChangeActionView`, `ChangeRecordView` from `$lib/api/lightly_studio_local`.
- Produces:

```ts
export type FieldDiff = { field: string; before: string; after: string };
export type HistoryGhost =
    | { kind: 'box'; x: number; y: number; width: number; height: number; isCreate: boolean }
    | { kind: 'polygon'; polygons: Array<Array<[number, number]>>; isCreate: boolean };
export type HistoryRow = {
    actionId: string;
    createdAt: Date;
    title: string;          // "toilet", "bowl → sink", "3 annotations", caption excerpt
    labelName: string | null; // for the swatch; null for captions and multi-record rows
    verb: string;
    subtitle: string | null;  // class names of a multi-record row, else null
    actor: { kind: 'user'; email: string; initials: string } | { kind: 'source'; label: string };
    diffs: FieldDiff[];       // empty for multi-record rows
    shapeChanged: boolean;    // polygon or mask geometry update
    records: Array<{ title: string; verb: string }>; // listed when a multi-record row expands
    ghost: HistoryGhost | null;
};
export function toHistoryRows(actions: ChangeActionView[]): HistoryRow[];
export function groupByDay(rows: HistoryRow[], now: Date): Array<{ day: string; rows: HistoryRow[] }>;
export function formatRelativeTime(date: Date, now: Date): string; // "now", "2 min", "1 h", "3 d"
```

- [ ] **Step 1: Write the failing tests**

Build actions with a local `makeAction(overrides)` / `makeRecord(overrides)` helper. Cases, one `it` each:

```ts
it('maps a box geometry update to "moved" with x/y/width/height diffs', () => {
    // record op 'update', before {x:10,y:20,width:30,height:40,annotation_type:'object_detection'},
    // after {x:12,y:20,width:30,height:44,...}, before_label_name 'toilet'
    expect(row.verb).toBe('moved');
    expect(row.title).toBe('toilet');
    expect(row.diffs).toEqual([
        { field: 'x', before: '10', after: '12' },
        { field: 'height', before: '40', after: '44' }
    ]);
});
it('maps a polygon geometry update to "reshaped" with shapeChanged and no number diffs', ...);
it('maps a segmentation mask geometry update to "reshaped" with ghost null', ...);
it('maps a label update to "class" with title "bowl → sink" and a class diff', ...);
it('maps create and delete to "added" and "deleted"', ...);
it('maps a caption update to "edited", title cut to 40 chars plus "…", text diff', ...);
it('maps a temporal span update to "time span" with start_time_s and end_time_s diffs', ...);
it('uses the raw action_type as verb when the type is unknown', ...);
it('turns a 3-record create into title "3 annotations", verb "added", subtitle "person, car"', ...);
it('shows "Unknown user" when a ui action has no actor_email', ...);
it('shows the source label "SDK" for source sdk and "Plugin" for operator', ...);
it('falls back to title "annotation" when both label names are null', ...);
it('builds a dashed box ghost from before on update and a primary box from after on create', ...);
it('returns ghost null for a delete with before null and for a classification', ...);
// groupByDay with now = 2026-12-02T12:00Z:
it('groups rows into "Today", "Yesterday" and "Nov 28", newest first', ...);
// formatRelativeTime:
it('formats 30 s as "now", 2 min as "2 min", 90 min as "1 h", 3 days as "3 d"', ...);
```

Initials: first two letters of the email local part, uppercased ("anna.keller@x" → "AN"). A delete ghost uses `before` with `isCreate: false` (shows where it was).

- [ ] **Step 2: Run and see them fail**

Run: `cd lightly_studio_view && npx vitest run src/lib/components/SampleHistory/sampleHistoryRows.test.ts`
Expected: FAIL, module not found.

- [ ] **Step 3: Implement `sampleHistoryRows.ts`**

Box vs polygon vs mask comes from `annotation_type` in the snapshot (`object_detection`, `polygon`, `segmentation_mask`, `instance_segmentation`). Diff fields per action type: geometry → `x`, `y`, `width`, `height` (only for `object_detection`); label → field "class" from the label names; span → `start_time_s`, `end_time_s`; caption → `text`. Only fields whose values differ go in.

- [ ] **Step 4: Run and see them pass** (same command, all PASS)

- [ ] **Step 5: Commit**

```bash
git add lightly_studio_view/src/lib/components/SampleHistory/sampleHistoryRows*
git commit -m "feat: map change log actions to history rows"
```

### Task 2: Query hook, ghost context and tab state

**Files:**
- Create: `lightly_studio_view/src/lib/hooks/useSampleChangeLog/useSampleChangeLog.ts` (+ `.test.ts`), export from `lib/hooks/index.ts`
- Create: `lightly_studio_view/src/lib/contexts/SampleHistoryGhost.svelte.ts`
- Modify: `lightly_studio_view/src/lib/hooks/useGlobalStorage.ts` (add the tab store next to `isSampleDetailsSidePanelCollapsed`, line 65)

**Interfaces:**
- Produces:

```ts
export const useSampleChangeLog = (params: () => { sampleId: string }) => ({ query });
// query = createQuery(() => getSampleChangeLogOptions({ path: { sample_id: params().sampleId } }))

// SampleHistoryGhost.svelte.ts
export type SampleHistoryGhostContext = { ghost: HistoryGhost | null; labelName: string | null };
export function createSampleHistoryGhostContext(): SampleHistoryGhostContext;
export function useSampleHistoryGhostContext(): SampleHistoryGhostContext | undefined; // undefined outside SampleDetailsPanel

// useGlobalStorage return gains:
sampleDetailsSidePanelTab: Writable<'details' | 'history'>; // useSessionStorage key 'lightlyStudio_sampleDetailsSidePanelTab', default 'details'
```

- [ ] **Step 1: Write the failing hook test** following `lib/hooks/useImage` tests: mock `getSampleChangeLog`, assert it is called with `{ path: { sample_id: 's1' } }` and the query returns the mocked list.
- [ ] **Step 2: Run, expect FAIL.** `npx vitest run src/lib/hooks/useSampleChangeLog`
- [ ] **Step 3: Implement the hook, the context (plain `$state` object via `setContext`/`getContext`, key `'sample-history-ghost'`) and the store.**
- [ ] **Step 4: Run, expect PASS.**
- [ ] **Step 5: Commit** `feat: add the sample change log hook and history ghost context`

### Task 3: History list components

**Files:**
- Create: `lightly_studio_view/src/lib/components/SampleHistory/SampleHistoryPanel/SampleHistoryPanel.svelte` (+ `.test.ts`)
- Create: `lightly_studio_view/src/lib/components/SampleHistory/SampleHistoryRow/SampleHistoryRow.svelte` (+ `.test.ts`)

**Interfaces:**
- Consumes: `toHistoryRows`, `groupByDay`, `formatRelativeTime`, `HistoryRow` (Task 1); `useSampleHistoryGhostContext` (Task 2).
- Produces:
  - `SampleHistoryPanel` props `{ actions: ChangeActionView[]; isLoading: boolean }`. Renders day headers and rows, or the empty copy, or a `Spinner`.
  - `SampleHistoryRow` props `{ row: HistoryRow; now: Date }`. Line 1: swatch (`getColorByLabel(labelName, 1).color` border, hidden when `labelName` null), title, verb badge, relative time. Line 2: avatar + email, or source badge; subtitle under it for multi-record rows. Click toggles expanded (diffs with old `line-through text-red-400`, new `text-green-400`; "shape changed" when `shapeChanged`; the `records` list for multi-record rows). `mouseenter` sets the ghost context to `{ ghost: row.ghost, labelName: row.labelName }`, `mouseleave` clears it. `data-testid="sample-history-row"`.

- [ ] **Step 1: Write failing component tests**
  - Panel: empty `actions` shows the exact empty copy; two actions on different days show both day headers.
  - Row: renders title, verb and time; click shows `10` struck and `12` new; second click hides them; `mouseenter` sets the context ghost, `mouseleave` sets it to null (render inside a wrapper that calls `createSampleHistoryGhostContext`).
- [ ] **Step 2: Run, expect FAIL.** `npx vitest run src/lib/components/SampleHistory`
- [ ] **Step 3: Implement both components.**
- [ ] **Step 4: Run, expect PASS.**
- [ ] **Step 5: Commit** `feat: add the sample history list`

### Task 4: Tabs in the side panel and the ghost on the image

**Files:**
- Create: `lightly_studio_view/src/lib/components/SampleHistory/SampleHistoryGhost/SampleHistoryGhost.svelte`
- Modify: `lightly_studio_view/src/lib/components/SampleDetails/SampleDetailsSidePanel/SampleDetailsSidePanel.svelte` (tabs around today's content)
- Modify: `lightly_studio_view/src/lib/components/SampleDetails/SampleDetailsPanel.svelte` (call `createSampleHistoryGhostContext()` next to `createAnnotationLabelContext`)
- Modify: `lightly_studio_view/src/lib/components/SampleDetails/SampleDetailsImageContainer/SampleDetailsImageContainer.svelte` (render `<SampleHistoryGhost />` right after the annotation layer `<g>`, line ~370)
- Test: `SampleDetailsSidePanel` test file (create if absent)

**Interfaces:**
- Consumes: everything above.
- Tabs: the existing Shadcn `lib/components/ui/tabs` (not `SidePanelTabs`, which is built for the grid side panel). Triggers "Details" and "History" plus a count pill with `query.data.length` when > 0. Value bound to `$sampleDetailsSidePanelTab`.
- `H` toggles the tab on `keydown` on `window`, skipped when `isTextInputTarget(event.target)` (from `$lib/utils`) or a modifier is held.
- Refetch: `$effect` that reads `sample.annotations`, `sample.captions` and the tab value, and calls `query.refetch()` while the tab is History.
- Ghost: reads the context; nothing when `ghost` null. Box → `<rect>`, polygon → `<path d={polygonsToSvgPath(polygons)}>` (from `SampleAnnotation/utils`). `fill="none"`, `vector-effect="non-scaling-stroke"`, `stroke-width="2"`, `pointer-events="none"`. Update/delete: class color, `stroke-dasharray="6,4"`. Create: `hsl(var(--primary))`, solid.

- [ ] **Step 1: Write failing tests**
  - Side panel shows "Details" active by default and the tags segment; clicking "History" shows the history list; pressing `h` toggles back; `h` inside an input does nothing.
  - Ghost: with a box ghost in context it renders one `rect` with `stroke-dasharray`; with `isCreate` it renders no dasharray; with null it renders nothing.
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement.** Keep `SampleDetailsSidePanel` under 100 lines by moving today's segment stack into `SampleDetailsSidePanelDetails.svelte` in the same folder.
- [ ] **Step 4: Run, expect PASS**, then `make static-checks` and `make test` in `lightly_studio_view`.
- [ ] **Step 5: Commit** `feat: add the History tab to the sample details panel`

### Task 5: Check it in the browser

- [ ] Start a backend from this branch (port 8001, a COCO DB) and the vite dev server pointing at it.
- [ ] Open an image, move a box, change a class, edit a caption. History shows three rows under "Today" with the right verbs, the count pill reads 3, hovering the moved row draws the old box dashed, `H` toggles, the tab survives next/prev.
- [ ] Screenshot for the team.
