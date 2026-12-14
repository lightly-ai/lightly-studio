# STU-376: One queue for mask edits

Replaces STU-370 and STU-261. Follows STU-257, where a customer lost the pixels of a
class while drawing.

## Why

PR #3899 fixed the two triggers found in STU-257. Both came from flaws in the design, and the next
trigger will lose data again unless we fix the flaws.

Today a brush stroke works like this:

1. The brush layer copies the selected mask from the query cache into its own `baseMask`.
2. On pointer down it draws that copy on an off-screen canvas and paints the stroke on top.
3. On pointer up it sends the other masks with the overlap cut out, then the whole canvas as the
   new mask. The server overwrites the stored masks.

The flaws:

1. **Each tool owns a copy of the mask.** Brush, eraser and SLIC each keep one, taken from the
   query cache. Nothing checks that the copy is current. A stale copy, saved whole, overwrites good
   data (STU-370).
2. **Saves and reloads arrive in any order.** Each stroke saves on its own, so an add and a later
   erase can reach the server in reverse order. A late reload can replace newer local state.
   Example: stroke 1's reload arrives after stroke 2 ends but before it is saved; stroke 3 starts
   from stroke 1's mask, and its save drops stroke 2 (STU-261).
3. **A quick second stroke creates a second mask.** The first stroke's create hasn't returned, so
   nothing is selected yet (STU-261).
4. **The other masks are trimmed before the stroke is saved.** If the save fails, the trimmed
   pixels are gone from every mask.

## Goals

- One place in the browser owns the masks that a sample's mask edits build on. Tools only make
  strokes.
- A stroke can't change pixels it doesn't cover, whatever the order of saves, reloads and
  unmounts in this tab.
- A quick second stroke edits the mask the first one created.
- A failed save leaves an overlap, never a lost pixel.

**Scope:** strokes from brush, eraser and SLIC, and their undo. Frontend only.

## Non-goals

- **Several tabs or users.** Each still overwrites whole masks, as today. See Follow-ups.
- **Atomic saves.** A request that saves several masks commits once per mask, and DuckDB can't do
  better. The save order below keeps a partial save safe instead.
- **The shared `isDrawing` flag** (STU-371). Seven places set it. #3899 fixed its known triggers;
  a separate stroke controller can remove it later.
- **Card actions:** delete, class change, move to another source. They don't go through the queue
  and don't wait for it, as today. They only tell the queue to forget the mask (section 5).
- **Navigation that waits for saves.** Today it waits only for a stroke in progress, and saves
  finish in the background. That stays.
- **Redo of mask strokes.** Brush, eraser and create entries can't be redone today. That stays.
- **Boxes, polygons and cuboids.**
- **A change in what the user sees,** apart from the fixed bugs.

## Anti-goals

- **Waiting between strokes.** The next stroke starts while the last one saves.
- **Losing exclusive masks.** Painting over another mask still removes those pixels from it.

## Constraints

- The backend stays as it is: `PUT /annotations` overwrites whole masks, create and delete are
  separate requests.
- Masks are full-image row-wise RLE.
- The undo stack is global and awaits async callbacks (`useReversibleActions`).
- The sample details panel stays mounted when the user moves to the next sample. Images, video
  frames and the annotation details page all use it.

## Approaches

- **A. A queue that owns the masks.** It applies each stroke to its own copy of the masks at
  once and sends the results in order. Fixes flaws 1–4 for one tab, with no backend change.
- **B. A queue that only orders requests.** Smaller, but tools still build on the cache. Stroke 3
  in the example above still starts from a stale mask, so flaw 1 stays.
- **C. The server applies strokes** (the previous version of this design). Safe across tabs, but
  it needs a new endpoint, undo from flipped pixels and locking on DuckDB. The browser still needs
  a store like A to show the right mask.

**Picked: A.** It removes the bugs we have seen. C's extra safety is for several tabs, a non-goal.
The Follow-ups list a much smaller backend guard for that case.

## Design

### 1. The mask queue

One queue per sample. The sample details panel creates it and shares it by context, so mounting
and unmounting tools doesn't touch it. When the panel moves to another sample, it starts a new
queue; requests of the old one still finish, but their results change nothing on screen.

The queue keeps:

- **`masks`:** its own copy of each mask it has edited, decoded, plus which masks it deleted. For
  any other mask, the current mask is the one in the query cache.
- **The requests** not yet sent, in order.

The current mask of an annotation is `masks` if it is there, and the query cache otherwise. Tools,
trimming, locks and the image view all read the current mask, never the cache directly.

### 2. A stroke

Tools hand the queue only the stroke: the pixels it covers and whether it adds or removes. The
brush and the eraser paint the stroke on an empty canvas instead of on top of the mask. SLIC hands
the pixels of the superpixels it touched.

When a stroke ends, the queue, in one synchronous step:

1. Computes the new masks from the current masks, with today's rules:
   - Add (brush, SLIC): drop the pixels a locked mask holds; set the rest in the target; clear
     them in the sample's other unlocked masks, except on the annotation details page, which
     never trims.
   - Remove (eraser): clear the pixels in the target. The eraser ignores locks, as today.
2. Writes the results into `masks`, so the next stroke and the screen see them at once.
3. Queues the requests with the whole new masks: first the target, then the trimmed masks. A
   failure in between leaves an overlap, not a lost pixel. Today the order is reversed.
4. Adds the undo entry (section 4).

The queue sends one request at a time, in order. The screen and the next stroke never wait for it.

Same outcomes as today, with one small change:

- A brush or SLIC stroke on a locked mask does nothing.
- A first stroke whose pixels locked masks hold entirely shows "Invalid segmentation mask" and
  queues nothing. The same stroke on an existing mask queues nothing either; today it saves the
  unchanged mask *(my call: the change can't be seen)*.
- An erase that empties the mask deletes it. The queue marks the mask deleted, deselects it and
  queues the delete. On the annotation details page it then goes to the next annotation, as today.
- A SLIC result that leaves the mask empty shows "Invalid segmentation mask", as today.

### 3. Creates

A stroke without a selected mask creates one. The tool first checks the annotation source guard
and gets the class name: the sticky class, or the class picker when there is none, as today. The
picker is modal, so no other stroke can start meanwhile. Then the stroke enters the queue in the
synchronous step above.

The queue gives the new mask a placeholder ID at once and queues the create; the stroke's pixels
go into `masks` under the placeholder. The selection stays empty until the create returns, then
moves to the real ID, as today.

The create request, when its turn comes, waits for the class list, creates a missing class and
then creates the mask, as today. A class that is missing and can't be created fails the request
(section 6). The trims are queued after the create, so they are dropped with it.

While a create is queued or sent, a stroke without a selected mask in the same class (by name)
joins it instead of creating a second mask *(my call: the user can't have meant a new mask that
quickly)*. Its update is queued after the create and sent with the real ID.

### 4. Undo

Each stroke is one undo entry, added when the stroke ends, so Ctrl+Z right after a stroke undoes
it *(my call; today the entry appears only after the save)*. The entry holds the current masks of
every mask the stroke changed, from just before it.

- **Undo** puts the masks back to before. It goes through the queue like a stroke: it updates
  `masks` at once and queues whole-mask requests. The callback waits for its requests, so the
  global undo stack works as today.
- Undo is last in, first out, so the masks are exactly the state after the stroke when the undo
  runs. Restoring "before" is exact, overlaps included.
- Undo of a create deletes the mask and restores the trimmed masks. Undo of an erase that deleted
  the mask re-creates it. A trimmed mask that is gone is re-created, as today
  (`restoreOverriddenSegmentationAnnotationsForUndo`).
- New and re-created masks get new IDs. Entries follow them through `annotationIds`, placeholders
  included.
- Undo ignores locks, as today.

### 5. Back to the cache

The queue drops `masks` once the cache has caught up with this tab's edits:

1. When the queue becomes empty, it reloads the sample's annotations. This reload must cancel any
   reload still in flight, so older data can't land after it.
2. The first reload of the sample that succeeds after that moment drops `masks`, whoever started
   it. Any such reload started after the queue became empty.
3. If a stroke is queued meanwhile, nothing is dropped; start again at 1 when the queue is empty.

If no reload succeeds, `masks` stays. That only keeps showing this tab's edits, which match the
server.

Card actions (delete, move, class change) tell the queue to forget the mask, so `masks` can't keep
showing a mask they removed or replaced. A queued request on that mask then fails (section 6).

### 6. Errors

A failed request drops every request still queued, clears `masks`, reloads the sample, clears the
undo stack and shows one error toast *(my call: later requests may depend on the failed one, and
finding exactly which undo entries to drop isn't worth it for a rare case)*. A 404 on a mask is a
failure like any other: the queue never re-creates a mask that someone deleted.

A request of an old sample's queue that fails only shows the toast. By then the panel shows another
sample, and the undo stack belongs to it.

### 7. Busy

The queue is busy while it has requests or a stroke in progress. It reports this through the
pending changes that the brush reports today, so the Finish button and the SLIC button wait for
it, as today. Navigation waits only for a stroke in progress, as today.

### 8. The screen

The image view draws the current mask (section 1), so a stroke shows at once and a stale reload
can't bring an old mask back. A deleted mask disappears at once.

## Rollout

1. The queue as a module with unit tests, not used yet.
2. Brush and SLIC go through the queue: strokes, creates, trim order, undo. Closes
   STU-261 and most of STU-370.
3. The eraser goes through the queue. Closes STU-370.
4. The image view draws the current mask. Remove the old save and undo paths.

Left to the builder: module and type names, how the canvases are reused, how the image view reads
the queue, and exact PR boundaries.

## Follow-ups

- **A guard on the server against stale saves.** The browser sends a hash of the mask it expects
  to replace; the server rejects the save if the stored mask differs. A stale save from another
  tab, or from a bug we haven't found, then fails loudly instead of losing pixels. Small backend
  change, no pixel logic on the server.
- **A stroke controller** that replaces the shared `isDrawing` flag (STU-371).
- **Card actions** that wait for the queue.

## Testing

- **Queue,** as unit tests without components:
  - Two quick strokes with a late reload between them: the second builds on the first.
  - A reload that started before a save lands after it: the current mask stays.
  - The queue drops `masks` after the first reload that succeeds once it is empty, also one that
    another caller started; a failed reload keeps them; a stroke queued meanwhile keeps them.
  - A card delete makes the queue forget the mask; a queued update on it then fails.
  - The target is saved before the trimmed masks.
  - A failed request: the queue empties, the sample reloads, one toast, no undo entries left.
  - A 404 on a stroke's update: the failure path, no re-create.
  - A missing class that can't be created: the create fails, its trims are never sent.
  - The eraser erases a locked mask, as today.
  - A second stroke during a pending create joins it; the update is sent with the real ID.
  - A first stroke entirely over a locked mask sends nothing.
  - An erase that empties a mask, then a brush stroke: the stroke creates a new mask.
  - Undo right after a stroke, before its save; undo of a stroke that trimmed two overlapping
    masks gives the pixel back to both.
  - A response after the user moved to the next sample changes nothing on screen.
- **Tools:** brush, eraser and SLIC hand only the stroke; unmount mid-stroke sends nothing.
- The STU-257 regression tests from PR #3899 still pass.
