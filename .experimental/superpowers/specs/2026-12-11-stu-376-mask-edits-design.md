# STU-376: Mask edits that can't lose pixels

Replaces STU-370, STU-371 and STU-261. Follows STU-257, where a customer lost the pixels of a
class while drawing.

## Why

PR #3899 fixed the two triggers found in STU-257. Both came from flaws in the design, and the next
trigger will lose data again unless we fix the flaws.

Today a brush stroke works like this:

1. The brush layer copies the selected mask from the query cache into its own state.
2. On pointer down it draws that copy on an off-screen canvas and paints the stroke on top.
3. On pointer up it reads the whole canvas back and sends it as the new mask. The server
   overwrites the stored mask.

The flaws:

1. **The browser decides the whole mask; the server only overwrites.** Brush, eraser, SLIC,
   overlap removal and undo all send whole masks built from the browser's copy. A wrong copy
   replaces good data (STU-370).
2. **Each tool owns a copy of the mask.** The copy lives as long as the tool component, and
   nothing checks that it agrees with the server.
3. **No single owner of "a stroke is in progress".** Seven places set the shared `isDrawing` flag,
   which hides the stored mask and gates the brush save (STU-371).
4. **Saves and reloads arrive in any order.** A late reload can replace newer local state. Example:
   stroke 1's reload arrives after stroke 2 ends but before it is saved; stroke 3 starts from
   stroke 1's mask, and its save drops stroke 2 (STU-261).
5. **One gesture is several requests.** Trimming other masks and saving the stroke are separate
   requests, so a failed save leaves the trim. Even one `PUT /annotations` commits once per mask.

## Goals

Fix the structure that causes this kind of bug, not the bugs one by one, so new triggers can't
lose data or hide masks:

- No stroke, reload, unmount, mouse event or timing can change pixels that the stroke did not
  touch. This holds by design, not by testing each case.
- The stored mask is visible whenever no stroke is in progress.
- One place owns the edit state of a sample's masks. Tools only make strokes.

**Scope:** strokes from brush, eraser and SLIC, and their undo and redo. The design makes mask
editing safer; it doesn't fix every pre-existing issue around it. Those stay as they are today and
are listed below for later.

## Non-goals

- **Boxes, polygons and cuboids.** They also save whole shapes; a follow-up can reuse this pattern.
- **Other actions on a mask:** move to another source, delete, class change. They read the mask
  from the query cache and don't wait for strokes being saved. A move during a save can copy the
  mask without the stroke and delete the original. This happens today too; a follow-up can make
  them wait for the store's `busy`.
- **Atomic requests.** Annotation writes commit on their own, on PostgreSQL too, and DuckDB can't
  delete a mask in the transaction that wrote it. So a request commits several times, and a failure
  can leave part of it saved (section 1). Atomic requests wait for the move away from DuckDB.
- **Live editing by several users.** Their edits no longer overwrite each other's pixels, but
  neither sees the other's strokes until a reload.
- **Undo across page reloads.** That builds on the sample change log (STU-343 onward).
- **A new storage format.** Masks stay full-image row-wise RLE.
- **Recovering a lost response or a partial save.** If a request saves all or part of its edit
  and then fails, the reload after the error shows what was saved, but the stroke has no undo entry.

## Anti-goals

- **The server draws strokes.** The brush footprint and the SLIC superpixels live in the browser;
  the server would need a copy of both. The browser rasterizes; the server only sets and clears
  pixels.
- **Waiting between strokes.** The next stroke can start while the last one saves.
- **Losing exclusive masks.** Painting over another mask still removes those pixels from it.

## Approach

- **A. The server applies the stroke.** Fixes flaw 1, and flaw 5 in part: one gesture becomes one
  request, but not one transaction. The browser keeps its copies and races, so the screen can
  still be wrong.
- **B. One mask store in the browser,** owning the stroke state and a save queue. Fixes flaws 2–4.
  The server still overwrites, so data is only as safe as the store's code.
- **C. Both.** The server is the only truth. The browser shows the loaded mask plus the strokes
  not yet seen in a reload.

**Picked: C.** It is the only one that removes the class of bug. The halves fix different things:

- A keeps the data safe on its own. A stale copy in the browser can then only show a wrong mask
  for a moment, never store one.
- B makes the screen right and stops duplicate creates.

So A ships first; B follows (see Rollout).

## Design

Tools turn a stroke into pixels. One store per sample queues them as edits and shows the result at
once. The server applies each edit in one request and reports which pixels flipped. Undo
inverts those flips.

### 1. Server: one request applies a mask edit

A new endpoint, for example `POST /collections/{collection_id}/annotations/mask_edits`. Pixels are
full-image row-wise RLE; a stroke is sparse, so they are short. Every request carries
`parent_sample_id` and `locked_annotation_ids` (locks are browser state today).

A request is one of two kinds:

- **A stroke,** from brush, eraser or SLIC.
  - Target: `annotation_id`, or `create` with the class ID and annotation source.
  - `add`: drops pixels that a locked mask holds and sets the rest in the target. With
    `trim_others`, it also clears them in the sample's other unlocked masks.
  - `remove`: clears the pixels in the target.
- **A list of changes,** from undo and redo. Each change sets and clears pixels in one mask, or
  re-creates a deleted mask with its class and pixels. Changes don't trim and don't drop pixels
  that another mask holds; they only skip masks that are locked themselves. Dropping pixels here
  would stop undo from returning a pixel two masks shared (section 4).

Both kinds:

- **`delete_if_empty`** deletes the target if it ends up empty. The check and the delete happen in
  the same request, while no other edit on the sample runs, so a stroke queued after an erase can't
  be deleted with the mask.
- **Not atomic.** A request commits several times, on both databases (see Non-goals). The order
  keeps a partial save from losing pixels: first every mask that gets pixels set, then every mask
  that gets pixels cleared, then the delete. A failure part-way leaves an overlap, not a lost
  pixel. For a stroke this means the target first, then the trimmed masks; for undo, the mask that
  gets a pixel back before the mask that gives it up. The reverse order could clear pixels before
  another mask gets them, as today.
- **Boxes are computed by the server** for every changed mask. The browser stops sending them.
- **The response** lists, per changed mask, the pixels that actually flipped (`added`, `removed`),
  whether it was `deleted`, and the ID of a created mask. Undo needs exactly the flipped pixels. A
  mask that was already empty is deleted with no flips, so `deleted` can't be read from them. The
  browser doesn't need the new masks: it already shows the edit, and the next reload brings them.
- **A `create` that ends up empty is rejected,** for example when locked masks hold every pixel of
  the stroke. No annotation is created, and the error rule applies (section 2).

Decisions:

- **A missing class is created by the browser first, as today.** The queued `create` waits for it
  *(my call: keeps the request small; a class left over after a failed create is harmless)*.
- **`trim_others` is false on the annotation details page.** That page shows one mask and never
  trims today *(my call: no change in behavior)*.
- **The eraser and SLIC erase send `delete_if_empty`.** The eraser deletes an erased mask today.
  SLIC erase is a change: today an empty result shows "Invalid segmentation mask" and saves
  nothing. The browser predicts the delete (section 2), but the server still decides: another tab
  may have added pixels. On the annotation details page they don't send it; see section 2.
- **A mask that trimming empties is kept, with a zero-size box at (0, 0).** Today the old box stays
  by accident *(my call: deleting it would need a delete and a re-create inside the stroke's undo
  entry)*.
- **Edits on one sample run one at a time,** on PostgreSQL and on DuckDB, for the whole request
  across its commits. DuckDB doesn't do this on its own: a second write to the same row fails at
  once with a conflict. Only mask edits take this lock; other annotation writes don't *(my call:
  card actions racing a stroke are a non-goal, and a conflict with one fails the stroke by the
  error rule)*.
- **Speed.** Pixel work uses numpy and must stay well under today's save time for a 2000x1700
  image with 20 masks. The builder measures it.
- **Change log.** Once STU-345 lands, the request records one action per edit.
- **`PUT /annotations` keeps `segmentation_mask`** for the SDK and other callers. The GUI stops
  using it for masks.

### 2. Browser: one mask store per sample

The sample details panel creates the store and shares it by context, so mounting and unmounting
tools doesn't touch it. Images, video frames and the annotation details page all use this panel.
The store belongs to the parent sample, the image or video frame. The panel stays mounted when the
user moves to the next sample, so the store starts empty for the new sample and ignores responses
for the old one.

The store keeps only `edits`: in order, the edits not yet seen in a reload, whether queued, sent or
confirmed. The masks stay in the query cache, as today.

- **Display.** The shown mask is the loaded mask with `edits` applied in order. An edit not yet
  confirmed applies by the server's rules; a confirmed edit applies as the pixels that actually
  flipped. The image view draws the result while the store has a stroke or edits for the mask, and
  the stored mask otherwise.
- **Sending.** Edits go one at a time, in order.
- **Reloads.** A reload replaces the loaded masks, and `edits` are applied on top again. For a
  confirmed edit this is right whether the reload is older or newer: flipped pixels only set or
  clear, so each pixel ends with the value of the last edit that touched it, and replaying an edit
  the reload already contains changes nothing. An edit not yet confirmed can show a pixel the
  server won't store, for example when a lock changed since; its response corrects the screen.
- **Emptied masks.** When an erase with `delete_if_empty` leaves the shown mask empty, the store
  treats the mask as deleted at once and deselects it, so the next stroke creates a new mask
  instead of targeting the deleted one. If the server keeps the mask because another tab added
  pixels, the next reload shows it. A queued edit on a mask the server deleted fails, and the error
  rule below applies.
- **Emptied masks on the annotation details page.** The page shows one mask, so there is nothing
  to deselect. An erase that would leave it empty is not sent. The page opens its delete
  confirmation instead, as it does when a polygon delete would remove the annotation
  (`usePolygonDeleteKey.ts`). Confirm deletes the annotation and goes to the next one, as today.
  Cancel discards the stroke. Erases on this page never send `delete_if_empty`: if another tab
  removed pixels meanwhile, the server keeps an empty mask.
- **Dropping confirmed edits.** The store can't see when a page's reload started, and masks have
  no version. So when the queue is empty, the store runs its own refetch; when it resolves and no
  edit was confirmed meanwhile, the confirmed edits leave `edits`. Keeping one too long is
  harmless, so the rule needn't be exact.
- **New masks.** The first stroke without a selected mask creates a local placeholder and queues a
  `create`. Later strokes on it are sent with the real ID. A quick second stroke no longer creates
  a second annotation (STU-261). If locked masks hold every pixel of the first stroke, nothing is
  created or sent, and the toast "Invalid segmentation mask" shows, as today. The server rejects
  such a `create` only when another tab changed the masks meanwhile.
- **Errors.** A failed request drops that edit and every queued edit on the same mask, reloads the
  sample and shows one error toast *(my call: later edits may depend on the failed one, such as
  strokes on a mask whose create failed)*.

### 3. Strokes: one controller

The store has one stroke controller for brush, eraser and SLIC, with two states: `idle` and
`drawing`. Saving belongs to the queue and doesn't block the next stroke.

- `begin` accepts only the primary button. Today a right-click starts a stroke, and the context
  menu can swallow its release.
- `end` without `begin` does nothing.
- If the tool layer unmounts mid-stroke, the stroke is cancelled *(my call)*.
- Tools paint only the stroke. `end` turns it into pixels and queues the edit. SLIC sends the
  pixels of the superpixels it touched; its erase mode becomes `remove`.
- The preview shows the store's mask with the stroke on top, or cut out for erasing.
- Nothing hides a mask based on `isDrawing`. The flag stays for boxes and polygons only. Navigation,
  panning and the Finish button also read the store's `busy`: a stroke in progress or edits not
  yet confirmed. Card actions don't, yet (see Non-goals).

### 4. Undo and redo

Each stroke is one undo entry, added when the stroke ends, so Ctrl+Z right after a stroke undoes
it *(my call)*. Undo never changes the queue: it queues its request after the stroke's edit and
uses the edit's flipped pixels once known.

- **Undo** inverts the flips as one list of changes: in each mask, clear what the stroke added and
  set what it removed.
- **Redo** applies the same flips again.
- **Each undo and redo response** replaces the flips stored in the entry. A lock can make an undo
  partial, and the next step must reverse what actually changed.
- **Undo of a create** clears the created pixels with `delete_if_empty` and sets the trimmed pixels
  back, in one request. Pixels another tab added to the mask meanwhile stay.
- **Undo of an erase that deleted the mask** re-creates it with the removed pixels. The response's
  `deleted` says so; the class, source and track come from the cached mask, as in today's undo of
  a delete.
- **A failed edit** takes its undo entry, and those of the edits dropped with it, off the stack.
- **Locks** are those in place when the undo runs *(my call: a locked mask never changes)*.
- **Re-created masks get new IDs.** Undo and redo entries follow them, as today's undo does.

Undo is last in, first out, so inverting the flips returns exactly the masks before the stroke,
overlaps included. A model of these rules confirmed this over 20,000 random sessions with
overlapping masks.

The rule doesn't look at other masks, so it can't keep masks exclusive against another tab: if
another tab paints over a trimmed pixel before the undo, the trimmed mask gets it back and the two
overlap. That is an overlap, not a lost pixel, and editing by several users is a non-goal.

## Rollout

1. The backend request.
2. Brush, eraser and SLIC send strokes as edits, still with today's display. Undo and redo move to
   flips in the same step: today's undo sends the browser's old copy of the whole mask, and the
   browser no longer knows what the server trimmed. A minimal queue sends edits one at a time, in
   order: today the brush starts each save on its own, so an add and a later erase can reach the
   server in reverse order, and undo needs the stroke's flips. The eraser deselects a mask it
   empties, judging from its own copy as today; on the annotation details page it opens the delete
   confirmation instead. This closes STU-370.
3. The stroke controller. This closes STU-371.
4. The mask store: replay, placeholder creates, emptied masks from the store. This closes STU-261.
5. Removing the old paths.

Later, outside this design: atomic requests once DuckDB is gone, and card actions that wait for
`busy`.

Left to the builder: endpoint path and model names, how the preview canvases are reused, and the
exact PR boundaries.

## Testing

- **Backend:**
  - Strokes: add, remove, trimming, create; locked masks untouched.
  - Changes: set a pixel another mask holds; skip a locked mask; re-create a deleted mask.
  - The response lists exactly the flipped pixels and `deleted`; boxes are recomputed.
  - `delete_if_empty` deletes only an empty target, also one that was empty before; a mask trimmed
    to empty keeps a zero-size box.
  - A failure while trimming keeps the target's new pixels; a failure in an undo keeps the pixel
    it gives back.
  - A `create` that ends up empty creates nothing.
  - Two concurrent requests, on PostgreSQL and on DuckDB, both keep their pixels.
- **Undo and redo,** against the backend:
  - Undo of a trim where the target already held the pixel gives it back to the trimmed mask.
  - Undo of a stroke on C that trimmed an overlap of A and B gives the pixel back to both.
  - Redo after the target already held the pixel trims the other mask again.
  - Undo of an erase that deleted the mask re-creates it.
- **Store,** as unit tests without components:
  - A reload older than a confirmed edit; a reload mid-stroke; two quick strokes with a late
    reload between them.
  - A stroke during a pending create.
  - A first stroke entirely over a locked mask: nothing is sent.
  - A failed request, and its undo entries leave the stack.
  - Undo right after a stroke, before its response; undo of a stroke after a later stroke on the
    same mask.
  - An erase that empties a mask, followed at once by a brush stroke: the stroke creates a new
    mask.
  - A reload after an add that a lock limited, with the lock released since: the screen shows the
    flipped pixels, not the original stroke.
  - A confirmed edit stays until the store's own refetch resolves.
  - A response that arrives after the user moved to the next sample changes nothing.
  - SLIC erase that empties a mask deletes it.
  - On the annotation details page, an erase that would empty the mask sends nothing and opens the
    delete confirmation; cancel leaves the mask unchanged.
- **Controller:** pointer up without pointer down; right-click; unmount mid-stroke; the stored mask
  is visible after each.
- The STU-257 regression tests from PR #3899 still pass.
