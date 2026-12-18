# STU-376: One store for mask edits

Replaces STU-370 and STU-261. Follows STU-257, where a user lost the pixels of a class while
drawing.

## Why

PR #3899 fixed the two triggers found in STU-257. Both came from flaws in the design, and the next
trigger will lose data again unless we fix the flaws.

In this doc an **annotation** is a segmentation annotation, and its **mask** is its pixels. A mask
takes one of two forms:

- **RLE:** run lengths, as the server and the query cache keep it.
- **Pixel mask:** one byte per pixel, decoded from the RLE. Tools and trimming work on it.

A mask exists in three copies. The rest of this doc writes these terms in italics:

- **Stored mask:** the RLE in the database. Each save overwrites it whole.
- **Cached mask:** the RLE in the query cache, which one TanStack query fills with the sample's
  annotations. After a save, the code invalidates the query, and a reload replaces the cached
  mask. Window focus and reconnect also reload it.
- **Tool copy:** the _cached mask_, decoded by the brush into a pixel mask. It is decoded again on
  each reload and lost when the tool unmounts. The eraser and SLIC keep their own.

Today a brush stroke works like this:

1. On pointer down, the brush draws its _tool copy_ on a canvas and paints the stroke on top.
2. On pointer up, it saves the other annotations with the overlap cut out of their masks, then the
   whole canvas as the new mask. The canvas also becomes the new _tool copy_.
3. After the save, it adds an undo entry with the _cached masks_, and reloads.

The three copies match only when nothing is in flight. Three gaps let them drift apart:

- **Save to reload.** The _stored mask_ has the stroke; the _cached mask_ doesn't. A _tool copy_ or
  undo entry taken in this gap is stale.
- **Reload sent to reload arrived.** A reload sent before a save returns a _cached mask_ without
  it, and when it arrives it still replaces the _tool copy_.
- **Stroke to stroke.** The next stroke starts at once, so the saves and creates of quick strokes
  overlap.

Races through these gaps:

1. **Each tool has its own _tool copy_** (save to reload), and nothing checks that it is current.
   For example: the user draws stroke 1, then switches to the eraser before the reload arrives.
   The eraser's _tool copy_ lacks stroke 1, and its first stroke saves it whole over the _stored
   mask_, so stroke 1 is lost (STU-370).
2. **Saves and reloads arrive in any order** (all three). Each stroke saves on its own, so an add
   and a later erase can reach the server in reverse order. A late reload can also replace a newer
   _tool copy_: stroke 1's reload arrives after stroke 2 ends but before it is saved; stroke 3
   starts from stroke 1's mask, and its save drops stroke 2 (STU-261).
3. **A quick second stroke creates a second annotation** (stroke to stroke), because the first
   stroke's create hasn't returned and nothing is selected yet (STU-261).
4. **Undo stores the _cached masks_** (save to reload). If the cache was stale, undoing
   stroke 2 also removes stroke 1. The entry is added after the save, so quick strokes can add
   their entries out of order.

Failures part-way, whatever the timing:

5. **The other annotations are trimmed before the stroke is saved.** If the save fails, the
   trimmed pixels are in no annotation.
6. **Undo has the same order.** It restores the target before the trimmed annotations, so a failure
   part-way loses pixels. Also, the brush and the eraser add the undo entry even when the save
   failed.

## Goals

- One place in the browser owns the masks that mask edits build on. Tools only make strokes.
- A stroke can't change pixels it doesn't cover, whatever the order of saves, reloads,
  unmounts and navigation in this tab.
- A quick second stroke edits the annotation the first one created.
- A failed save leaves an overlap, never a lost pixel.
- Undo puts back exactly what the stroke changed.

**Scope:** strokes from brush, eraser and SLIC, their undo, and the order of card deletes and
moves, with their undo and redo. Frontend only.

## Non-goals

- **Several tabs or users.** Each still overwrites whole masks, as today. See Follow-ups.
- **Atomic saves.** The server commits each annotation on its own, even within one request, and
  DuckDB can't do better. The save order below keeps a partial save safe instead.
- **The shared `isDrawing` flag** (STU-371). #3899 fixed its known triggers; a stroke controller
  can replace it later.
- **Class changes** keep bypassing the store and don't wait for it. Card deletes and moves, and
  their undo and redo, go through its request queue (section 5).
- **New redo.** Today a stroke can't be redone, except an erase that deletes the annotation. That
  stays.
- **Boxes, polygons and cuboids.**
- **A change in what the user sees,** apart from the fixed bugs.

## Anti-goals

- **Waiting between strokes.** The next stroke starts while the last one saves.
- **Losing exclusive masks.** Painting over another annotation still removes those pixels from its
  mask.

## Constraints

- The backend stays as it is: `PUT /annotations` overwrites whole masks; create and delete are
  separate requests.
- The undo stack is global and awaits async callbacks. The panel clears it after each
  navigation, but a navigation that unmounts the panel first leaves it as it is. So the panel
  drops the undo entries bound to the store (groups `mask-edit`, `annotation-delete`,
  `annotation-move` and `annotation-duplicate`) when it destroys the store. A duplicate that
  returns after that adds no undo entry: a navigation doesn't wait for its create.

## Approaches

- **A. A store that owns the masks and queues the requests.** It applies each stroke to its own copy
  of the masks at once and sends the results in order. Fixes flaws 1–6 for one tab, with no backend
  change.
- **B. A queue that only orders requests.** Smaller, but tools still build on the cache, so
  stroke 3 in the example above still starts from a stale mask. Flaw 1 stays.
- **C. The server applies strokes** (the previous version of this design). Safe across tabs, but
  it needs a new endpoint, undo from flipped pixels and locking on DuckDB. The browser still needs
  a store like A to show the right mask.

**Picked: A.** It removes the bugs we have seen. C's extra safety is for several tabs, a non-goal;
the Follow-ups list a much smaller backend guard for that case.

## Design

### 1. The mask edit store

One mask edit store per sample query, created by the sample details panel and shared by context,
so mounting and unmounting tools doesn't touch it. The rest of this doc calls it the store. The
panel makes a new store when the query changes: another sample, or another annotation on the
annotation details page, whose query is per annotation.

The query is the store's only input from the server. The store reads the _cached masks_ straight
from the query cache whenever it needs them, and learns about loads from the same query. So when
a load arrives, the store already sees its data.

The store keeps:

- **`masks`:** the newest pixel mask of each annotation it has edited, with every stroke applied,
  saved or not, and which annotations it deleted.
- **The request queue:** the requests not yet finished, in order, the one in flight first. Each
  request is one server call on one annotation: a create, an update or a delete. A create or an
  update carries the annotation's whole mask as RLE, because the server only overwrites whole masks.
  The store sends one request at a time and removes it when its response arrives.
- **Open strokes:** strokes that have ended but that the tool hasn't handed over yet, because
  they wait for the class list or the class picker (section 3). Each belongs to its tool (section
  2).

`masks` outlives the requests: it stays until the cache has caught up (section 5).

The store is **idle** when it has no open stroke and its request queue is empty.

The **current mask** of an annotation is its pixel mask in `masks`, or its _cached mask_ decoded
if `masks` doesn't have it. Tools, trimming, locks, the image view and the annotation cards all
read the current mask, never the cache directly; a move copies it. So a stroke shows at once, and
a stale reload can't bring an old mask back.

A navigation waits until the store is idle before it shows the next page (section 8), so only one
store exists at a time, and no ended stroke is left behind. A new store reloads the sample and refuses strokes until that
reload succeeds. A load that started before this reload doesn't count. So it never builds on a
cache older than the last store's saves. A closed store refuses strokes, undo and card requests,
and still sends what it has queued.

**Rules.** The rest of the design follows three rules. A change that needs an exception to one of
them is a reason to rethink the change.

1. **`masks` is what the server will hold once the request queue is empty,** if no request
   failed. After a failure, the reload replaces it (section 6).
2. **A request is fixed when it is queued.** Only its ID is looked up when it is sent: the real
   ID of a placeholder, or the new ID of an annotation an undo re-created.
3. **One failure path.** Anything the server does that the store didn't predict goes through
   section 6: no retried request, no re-create, no repair.

**Invariants.** The design must keep these. The store tests check them (Testing).

- **Liveness:** every wait settles: `whenIdle`, open strokes, and the promises of queued
  requests, also after a failure, a closed store or an unmount.
- **Single writer:** in a workspace with a store, every delete that a mask tool or a card sends
  from this tab goes through the store's queue, also from undo and redo. A create may skip it,
  since a new annotation can't make a queued request fail. A move still queues its create with
  its delete, so both go out in one step. Class changes stay outside, and so do the tools of
  other annotation types, which never touch a mask. The undo of saved previews is an exception
  (Known limits). A workspace without a store, such as the point cloud workspace, has no masks
  to protect.
- **No lost pixels:** a failure at any point leaves overlaps, never gaps.
- **One store:** no work started on one store reaches another.

### 2. A stroke

Tools hand the store only the stroke: the pixels it covers and whether it adds or removes. The
stroke itself is never sent: the store turns it into whole masks. The brush and the eraser paint
the stroke on an empty canvas instead of on top of the mask. SLIC hands the pixels of the
superpixels it touched.

A stroke goes to the store that was current when it started. From pointer up until the tool hands
it over, the stroke is open, so the store is busy and a navigation waits for it (section 8). This
covers a stroke that waits for the class list, and a browser back while the class picker is open:
the old page stays until the user picks a class or cancels. A navigation by key during a drag
doesn't wait, since the stroke isn't open yet: the stroke ends on a closed store and sends
nothing, as when a tool unmounts mid-stroke, and as today.

An open stroke belongs to its tool, since the class picker does too. It closes when the tool hands
it over or cancels, or when the tool unmounts. So an unmount while the picker is open or the class
list loads can't keep the store busy for good. A hand-over that finishes after its stroke closed
sends nothing, like an unmount mid-stroke.

When a stroke ends, the store, in one synchronous step:

1. Computes the new masks from the current masks, with today's rules:
   - **Add** (brush, SLIC): drop the pixels a locked annotation holds, set the rest in the target
     and clear them in the other unlocked annotations. The annotation details page never trims.
   - **Remove** (eraser, SLIC): clear the pixels in the target. The eraser ignores locks; SLIC
     respects them. SLIC picks add or remove from the target's current mask under the first
     superpixel.
2. Writes the results into `masks`, so the next stroke and the screen see them at once.
3. Queues one request for each annotation it changed, with its whole mask encoded to RLE at this
   moment. They go in the **safe order**: annotations that gain pixels, then annotations that only
   lose pixels, then deletes. A failure part-way leaves an overlap, not a lost pixel. For a stroke
   this means the target before the trimmed annotations; today the order is reversed. A request
   is fixed when it is queued; a later stroke or undo never changes it. Only its ID is looked up
   when it is sent (rule 2).
4. Adds the undo entry (section 4).

Outcomes stay as today, with one small change:

- A brush or SLIC stroke on a locked annotation does nothing.
- A first stroke that locked annotations cover entirely shows "Invalid segmentation mask" and
  queues nothing. The same stroke on an existing annotation also queues nothing; today it saves
  the unchanged mask *(my call: the change can't be seen)*.
- An eraser stroke that empties the mask deletes the annotation: the store marks it deleted,
  deselects it and queues the delete. On the annotation details page it then goes to the next
  annotation. Like every outcome, its toast "Annotation deleted successfully" comes at once, not
  after the save; if the delete fails, the error toast follows and the reload brings the
  annotation back.
- A SLIC remove that empties the mask shows "Invalid segmentation mask" and queues nothing.
- A stroke on a selected annotation with no current mask does nothing. This happens when a card
  delete hid it and the selection hasn't cleared yet, or a move's copy is selected before the
  reload. Its update would fail behind the delete and drop the strokes after it.

### 3. Creates

A stroke without a selected annotation creates one:

1. The tool checks the annotation source guard and gets the class name: the sticky class, or the
   class picker when there is none. The picker is modal, so no other stroke starts meanwhile.
2. The store gives the new annotation a placeholder ID, puts the stroke's pixels under it in
   `masks`, and queues the create.
3. When its turn comes, the create request waits for the class list, creates a missing class and
   then creates the annotation, as today. A missing class that can't be created fails the request
   (section 6); the trims are queued after the create, so they are dropped with it.
4. When the create returns, the selection moves to the real ID, as today, unless the store has
   closed or the create was undone.

While a create is queued or sent and its annotation isn't deleted, a stroke without a selected
annotation in the same class joins it instead of creating a second one *(my call: the user can't have meant a new annotation that
quickly)*. Its update is queued after the create and sent with the real ID.

### 4. Undo

Each stroke is one undo entry, added when the stroke ends, so Ctrl+Z right after a stroke undoes
it *(my call; today the entry appears only after the save)*. The entry holds the mask of
every annotation the stroke changed, as it was just before.

- **Undo** puts those masks back. It goes through the store like a stroke: it updates `masks` at
  once and queues requests in the safe order. So the trimmed annotations are restored before the
  target is cleared, or before a created annotation is deleted. The callback waits for its requests.
- Undo is last in, first out, so the masks are exactly as the stroke left them. Restoring them is
  exact, overlaps included.
- Undo orders its requests by what the stroke did, not by the current masks: the annotations the
  stroke trimmed are restored first, then the target, then a created annotation is deleted. Since
  the masks are as the stroke left them, this is the safe order, also when the store or the cache
  doesn't know an annotation's mask yet, such as one a card undo re-created.
- Undo re-creates an annotation only when the entry's own stroke deleted it (an erase) and it
  has no current mask. After a failed erase, the reload brings the annotation back, so undo
  updates it instead. Entries follow new IDs, placeholders included.
- Any other annotation that is gone, for example one deleted in another tab, makes the undo's
  update fail (section 6). Today undo re-creates a trimmed annotation that is gone.
- An undo or a redo that would change an annotation that a card of this tab deletes sends
  nothing and fails, so the entry stays. The store knows the request would fail (section 5).
- **Redo** of an erase that deleted the annotation deletes it again, as today.
- Undo ignores locks, as today.

### 5. Back to the cache

The store drops `masks` once the cache has caught up with this tab's edits:

1. When the request queue becomes empty, the store reloads the sample's annotations. This reload
   cancels any reload still in flight, so older data can't land after it.
2. The first reload that succeeds after that moment drops `masks`, whoever started it: it must
   have started after the request queue became empty. The store reads the cache directly, so the
   loaded _cached masks_ take over in the same step; no stroke can see the old ones in between.
3. If a stroke is queued meanwhile, nothing is dropped; start again at 1.

If no reload succeeds, `masks` stays. That only keeps showing this tab's edits, which match the
server.

Card deletes and moves go through the store's request queue, whatever the annotation type. A
card action queues all its requests in one synchronous step, so a navigation can't come between
them:

- A card delete is one request. A move is two: the copy's create, from the current mask, and the
  original's delete. If the copy fails, section 6 drops the delete, so the original stays.
- The store marks each annotation a card deletes as deleted in `masks` at once, so neither the
  screen nor the next stroke shows it, and no later request trims it. Until the delete is sent,
  the mark follows the new ID that an undo queued before it gives the annotation.
- The requests go out after those queued before them, so none of those finds the annotation gone.
- The card keeps its undo entry and its toasts. A failed card request takes section 6's path, but
  only the card shows a toast.
- The undo and redo of a card delete or a move send their creates and deletes through the queue
  too.

So this tab never sends a request on an annotation it deleted. A class change keeps the ID and
the pixels, so it leaves the store alone. Without a store, as in the point cloud workspace, card
actions send their requests directly, as today.

### 6. Errors

A failed request, one on a missing annotation included:

- drops every request not yet sent, and rejects the promise of each dropped request that carries
  one, from an undo or a card,
- drops the undo entries of the strokes after the failed one,
- reloads the sample,
- shows one error toast.

The store never re-creates an annotation that someone deleted.

**Undo entries stay valid.** The store sends one request at a time, so the strokes before the failed one
are saved in full, and no stroke after it reached the server. The browser can't know how much of
the failed stroke was saved: a request can commit on the server and still fail in the browser.
Its undo entry holds whole masks, so undo brings back the masks from before it, whatever part was
saved. So each entry left matches the server, and Ctrl+Z removes a stroke saved in part, overlap
included.

- The failed stroke always keeps its entry. If nothing was saved, its undo only sends masks the
  server already has.
- A create that committed but returned no ID can't be undone: undo restores only the trimmed
  annotations, and the new annotation shows up after the reload.
- If the failed request came from an undo, its entry stays on the undo stack: the stack keeps an
  entry when its callback rejects, so the store's undo callback rejects when one of its requests
  fails. The undo may be done in part, and the entries below it need it undone.

Until the reload succeeds, the store refuses new strokes and undo, and keeps `masks`.
Dropping them at once would let a stroke build on the stale cache and overwrite edits that were
already saved. A refused stroke starts another reload when none is in flight, so a failed reload
doesn't block editing for good. The same holds for the first reload of a new store (section 1).

Card requests, and the undo and redo of card actions, are refused meanwhile too. After a failure
`masks` can show a trim the server never got, so a card delete, or a move that copies the current
mask, could remove the only stored copy of a pixel. So nothing is queued until the reload, and
the reload that ends the wait always drops `masks`. Before a new store's first load nothing is
trimmed yet, so card requests are accepted then: refusing them would block card actions on every
annotation type, and keep blocking them while that load fails (Known limits).

**Limit:** a request can also commit after the browser saw it fail, for example when a proxy times
out while the server still works. If it commits after the reload, it overwrites the edits made
since. Likewise, if an undo's create commits but its response is lost, a second undo of that
entry can leave a second copy. The store can't detect either. The stale-save guard in Follow-ups
catches the late update; the duplicate needs the create key in Follow-ups.

### 7. Busy

The store is busy while it isn't idle: a stroke is open or its request queue isn't empty. It
reports this through the same pending changes as the brush today, and the Finish button and the
SLIC button wait for it. The tools no longer report pending changes of their own: an open stroke
already covers the time from pointer up to the hand-over. A stroke in progress needs no busy
state: the tool captures the pointer, so neither button can be clicked.

### 8. Navigation

Today navigation doesn't wait for saves: they finish after the user has left the sample. If the
user comes back before they finish, the next stroke starts from a mask without them and
overwrites them.

Now a navigation inside the app waits until the store is idle before it shows the next page. The panel waits in SvelteKit's `onNavigate`, which SvelteKit awaits before it swaps the page,
so no navigation is cancelled and sent again: browser back and navigation options work as usual.
The old sample stays on screen while it waits; a stroke made then is saved before the page
changes. If the user navigates again meanwhile, the newest navigation decides the page they end
on. Closing the tab or going to another site doesn't wait. The user waits only for the open
strokes and the requests not yet finished: on a local server, about 60 ms after a stroke and
0.4 s after a burst of five. A wait longer than 150 ms shows a busy cursor; a shorter one shows
nothing, so the cursor doesn't flicker after each stroke.

## Rollout

1. The store as a module with unit tests, not used yet.
2. Brush and SLIC go through the store: strokes, creates, save order, undo, navigation, card
   deletes and moves. Closes
   STU-261 and most of STU-370.
3. The eraser goes through the store. Closes STU-370.
4. The image view and the annotation cards show the current mask. Remove the old save and undo
   paths.

Left to the builder: module and type names, how the canvases are reused, how the image view reads
the store, and exact PR boundaries.

## Known limits

Left out on purpose:

- **Class changes** bypass the store. They keep the ID and the pixels, so no stroke depends on
  them.
- **A navigation by key during a drag** drops the stroke, as today (section 2).
- **Several tabs or users** (Non-goals).
- **A request that commits after the browser saw it fail** (section 6).
- **The undo or redo of a move** queues its create, waits for it, then queues its delete, as the
  undo helpers do today. If the user leaves the sample in between, the closed store refuses the
  delete: both annotations stay, an overlap. A stroke on the annotation that the undo or redo
  removes, made while it waits, is removed with it, as the undo asked. If the delete fails, the
  overlap also stays when an edit made meanwhile cleared redo: an edit made while a redo runs
  clears redo, also the redo's own entry when it fails.
- **A move right after returning to a sample** can copy a mask older than the last visit's saves,
  until the new store's first load. The window is one reload, shorter than opening the move menu.
- **The undo entry of a card delete or move** appears when its requests succeed, as today. A
  Ctrl+Z before that undoes the action before it, or fails when that action changed the deleted
  annotation.
- **An annotation a card action creates** is new to the store until the reload: a move's copy,
  or the annotation that the undo of a card delete or move re-creates. A stroke in that time
  doesn't trim it, so they can overlap, as today.
- **The undo of saved assisted-labeling previews** deletes outside the store. A stroke made
  before the next reload can trim a deleted mask and take section 6's path.

## Follow-ups

- **A guard on the server against stale saves.** The browser sends a hash of the mask it expects
  to replace; the server rejects the save if the _stored mask_ differs. A stale save from another
  tab, or from a bug we haven't found, then fails loudly instead of losing pixels. A small backend
  change, with no pixel logic on the server.
- **A key for creates.** The browser sends a key with each create, and the server returns the
  existing annotation for a key it has seen. A create whose response was lost then can't leave a
  second copy.
- **Fewer requests.** Send all updates of one stroke in one `PUT /annotations`, which applies them
  in list order, and merge a queued update with the next update of the same annotation. Both
  shorten the wait on a slow network; merging needs care in the failure path and undo.
- **A stroke controller** that replaces the shared `isDrawing` flag (STU-371).
- **Class changes** through the store.

## Testing

**Store,** as unit tests without components:

- Order and reloads:
  - Two quick strokes with a late reload between them: the second builds on the first.
  - A reload that started before a save lands after it: the current mask stays.
  - `masks` is dropped after the first successful reload once the request queue is empty, also one
    another caller started. A failed reload, or a stroke queued meanwhile, keeps it.
  - When `masks` is dropped, the current masks are the loaded ones in the same step.
  - The panel makes a new store when the query changes, also for another annotation of the same
    image on the annotation details page, and keeps it when the query only reloads.
  - A new store refuses strokes until its first reload succeeds; a load that started before
    that reload doesn't count.
  - A stroke that ends after its store closed sends nothing.
- Strokes:
  - Save order: the target before the trimmed annotations; for its undo, the trimmed annotations
    first.
  - A first stroke entirely over a locked annotation sends nothing.
  - The eraser erases a locked annotation; a SLIC remove on a locked annotation does nothing.
  - An erase that deletes an annotation, then a brush stroke: the stroke creates a new one.
- Creates:
  - A second stroke during a pending create joins it; its update is sent with the real ID.
  - A missing class that can't be created: the create fails and its trims are never sent.
- Undo:
  - Undo right after a stroke, before its save.
  - Undo of a first stroke before its create returns deletes the annotation after the create,
    and the create doesn't select it.
  - Undo of a stroke that trimmed two overlapping annotations gives the pixel back to both.
  - Undo of a stroke whose target a card delete and its undo re-created, before any reload: the
    trimmed annotation is restored before the target loses the pixel.
  - Undo of an erase whose delete failed updates the annotation; it doesn't create a copy.
  - Undo of a stroke that trimmed an annotation deleted elsewhere: the failure path, no re-create.
- Errors:
  - A failed request: the request queue empties, the sample reloads, one toast. The entries of
    the strokes after it are dropped; older entries stay.
  - A stroke whose trim fails after its target was saved: undo after the reload restores every
    mask from before the stroke.
  - A request that the server commits but the browser sees fail: its stroke keeps its entry, and
    undo of it removes the saved pixels.
  - A failed undo request, sent through the store: the entry stays on the undo stack.
  - The undo of a stroke between a failure and its reload is refused.
  - An update on a missing annotation, from a stroke or an undo: the failure path, no re-create.
  - A stroke between a failure and its reload is refused, and starts a reload when the last one
    failed.
  - A failed card delete takes the failure path, with the card's toast only.
  - A card delete queued behind a failing update: its promise rejects.
  - A card request, or the undo of a card action, between a failure and its reload is refused;
    before a new store's first load it is accepted.
  - The load that ends a failure drops `masks`, also when a card request came before it.
- Card actions:
  - The annotation is hidden at once, a later stroke doesn't trim it, and the delete goes out
    after the requests queued before it, so none of them fails.
  - A move right after a stroke copies the mask with that stroke; its create and delete are
    queued in one step. If the copy fails, the delete is dropped and the original stays.
  - The undo and redo of a card delete or a move send through the queue; without a store they
    send directly.
- Navigation waits until the store is idle, also browser back and a navigation with options; a
  stroke made during the wait is saved before the page changes, and so is a stroke that waits for
  its class.
- Open strokes: a tool that unmounts while its stroke waits for its class ends the wait, and a
  hand-over that finishes after that sends nothing.

**Tools:** brush, eraser and SLIC hand only the stroke; an unmount mid-stroke sends nothing.

**Panel:** the keyboard delete reads the annotation with this tab's edits, as the cards do.

The STU-257 regression tests from PR #3899 still pass.
