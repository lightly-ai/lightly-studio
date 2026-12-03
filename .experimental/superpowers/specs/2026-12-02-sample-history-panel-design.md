# Sample History panel (STU-203 prototype UI)

Short design. Backend: `2026-11-30-sample-change-log-design.md` and
`plans/2026-12-02-stu-203-record-change-log.md` (done, uncommitted).

## Why

A reviewer opens a sample and wants to know who changed which annotation, what it was before,
and when. The prototype exists so the team can see and react to it; it is not the final UI.

## Approaches

Mocked in the brainstorm companion (`.superpowers/brainstorm/…/history-studio-v1.html`,
`history-b-variants.html`):

- A. Header icon opens a drawer over the page. Rejected: covers the image, so a change is
  numbers instead of a shape.
- B1. Header icon swaps the side panel. Rejected: a fifth header icon is easy to miss.
- **B2. Details / History tabs at the top of the side panel. Picked.** Visible on every sample,
  one way in, header unchanged, about 34px of panel height.
- B3. Icon and tabs. Rejected: two controls for one thing.

## Design

**Where.** `SampleDetailsSidePanel` gets a Details / History switch at the top. Details is
today's content. Images and frames (both use `SampleDetailsPanel`). Not video. The History tab
shows the number of actions. Key `H` toggles between the tabs (skipped while typing in a field).
The selected tab survives prev/next navigation.

**Data.** `getSampleChangeLog` (`GET /api/samples/{sample_id}/change-log`) through a TanStack
Query hook. Refetch when the tab opens and after an annotation or caption edit on this sample.
No pagination in the prototype.

**List.** Grouped by day ("Today", "Yesterday", "Nov 28"). Each action is one row in the
annotation-card style (`bg-card`, `rounded-sm`):

- Line 1: class swatch and class name, a verb badge, relative time on the right.
  - One record: `toilet` `moved`; `bowl → sink` `class`; `person` `added`; `person`
    `deleted`; caption: first 40 characters of the text, `edited`.
  - Several records (import, bulk edit, plugin): `3 annotations` `added`, the class names on
    line 2, the records listed when expanded.
- Line 2: the actor email with an initials avatar, or "You" for the local user of a server
  without login. Non-UI sources (`sdk`, `api`, `operator`,
  `system`) show a source badge instead of the avatar.

Verb from `action_type` and `op`: `create` added, `delete` deleted, `update_geometry` moved
(box) or reshaped (polygon, mask), `update_label` class, `update_temporal_span` time span,
`update_track` track, `interpolate` interpolated, `caption.update` edited.

**Merge (backend).** `GET /api/samples/{sample_id}/change-log` returns entries, not raw actions
(`merge_change_log.py`). The edits of one annotation or caption merge when one person made them
from one source and each follows the previous one within 30 minutes; edits of other objects in
between do not stop the merge. An entry is the net change from the first `before` to the last
`after`: added (first edit a create), deleted (last edit a delete), edited, or no net change
(added then deleted, or ended as it started). A delete ends the entry; an action that changes
several entities is its own entry and ends the open entries of those entities. Objects match by
id only, so undo of a delete (new id) shows as deleted plus added. The raw actions stay stored;
each entry lists its `action_ids` for a later revert.

**Expand.** Click a row to show what changed. A moved or reshaped box or polygon shows a crop of
the image around it, the old shape dashed and the new one solid (picked over x/y numbers, plain
words, a summary line, or pinning the old box). Class name, time span and caption text show old
struck-through red, new green. Masks show "shape changed". Rows with nothing to compare show
"No field changes."

**Hover.** Hovering a row draws the `before` geometry dashed on the image for boxes and
polygons (create: the `after` box, in the primary color). Masks get no ghost in the prototype.

**Empty.** "No changes yet. Edits to annotations and captions show here."

## Non-goals

Revert, filters, pagination, video page, tags and metadata history.

## Left to the builder

Where the ghost overlay plugs into the image annotation layer, whether `SidePanelTabs` fits or
a small Shadcn tabs switch is simpler, and the query hook name.
