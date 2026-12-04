# STU-239: Draw and edit polygons

## Why

The GUI shows polygons (STU-271), but read-only. Users need both to fix imported or model-made
polygons and to draw new ones.

## Scope

Draw and edit polygons in the detail view of images and video frames. The annotation details page
stays read-only for polygons *(my call)*.

Out of scope: editing in grids, AI-assisted polygons, holes, polygon–mask conversion. The backend
already accepts the full `polygons` list on update; its only change is the shortcut setting.

## Draw

A new "Polygon tool", shortcut `p`.

- Click to place vertices, or hold and drag to trace: a vertex every 12 screen pixels.
- Close with Enter or a click on the first vertex, once there are at least 3 vertices. A trace
  that leaves the first vertex and ends back on it also closes.
- When a click would close the polygon, the first vertex turns from filled to white, the preview
  edge snaps to it, and the cursor becomes a pointer.
- Backspace removes the last vertex, Esc cancels.
- Closing creates the annotation. Its class comes as for boxes: the sticky class, or else a class
  picked at the polygon.
- The unfinished polygon survives panning with Space. Switching tools cancels it. Frame
  navigation is blocked while drawing.

**Add a part:** Shift + draw on a selected polygon adds a part, with the polygon's class and
source.

- Switching to the Polygon tool keeps a selected polygon, as the superpixel brush keeps a mask.
- While Shift is held, before the first click too: the cursor is "+", the selected polygon stays
  highlighted while the others fade, and the new part is drawn in the polygon's class color.
- If the polygon is deleted while its part is drawn, for example by undo, closing drops the part
  with an error *(my call)*.

## Select

From coarse to fine. Esc goes up one level before it closes the annotation card or deselects.

1. **Annotation:** click a polygon. It shows vertex handles, and its fill turns off as for boxes.
   The fill area still takes clicks and drags.
2. **Part:** click one of its parts again. The other parts get a faint fill (15 %). A click on the
   selected part selects the whole polygon again. A polygon with one part has no part level.
3. **Vertex:** click a vertex.

Panning with Space keeps the selection. Deselecting the polygon drops the part or vertex selection.

A part is a selection level, not a modifier key, so the highlight shows what will move or be
deleted. It also makes deleting a part fast: removing a 40-vertex part vertex by vertex is too slow.

A selected polygon has the annotation card, as boxes and masks have: class, delete, and close. The
card hides while a drag runs. The class label stays on the polygon while it is selected.

**Selection tool and Polygon tool alike:** a polygon just drawn stays selected with its handles,
as a new box does, so it can be edited without switching tools. With the Polygon tool, a click on
the selected polygon edits it and a click elsewhere starts a new one. While drawing or holding
Shift, every click goes to drawing.

## Edit

- Drag a vertex to move it.
- Hovering an edge shows a split point under the cursor, projected onto the edge. Drag it to insert
  a vertex. Showing it only on hover keeps dense polygons readable.
- Drag the fill to move the selected part, or the whole polygon if the annotation is selected.
- Delete or Backspace removes the selection:
  - a vertex, or its part if the part is a triangle;
  - a part, or the annotation if it is the last part;
  - the annotation, as today.
- Each finished drag or delete saves the full polygon and adds one undo step, which redo can apply
  again. Creating a polygon and adding a part are one undo step each, too.
- Saves work as for boxes *(my call)*: each edit is sent at once, without a queue or a lock. An
  edit during a running save or undo can race, as it can for boxes and masks today. If users hit
  it, we fix it for all annotation types together.
- After an edit *(my call)*: an inserted vertex is selected. Deleting a vertex selects its part if
  the part remains, else the whole polygon. Deleting a part selects the whole polygon. If the
  annotation was deleted, nothing is selected.

**Image bounds** *(my call)*: what the user drags stays inside the image, as for boxes.

- Untouched vertices are never clamped, so editing an imported polygon that extends past the image
  edge doesn't move the rest of it.
- A moved part or polygon is clamped only if its box fits inside the image. A larger imported one
  moves freely, since no position would keep it inside.

## Approach

**SVG with `d3-drag`, like the box editing (picked).** Works on images and video frames, since
both use the same detail view, and adds no dependency.

Rejected: Konva or Paper.js. They bring hit testing and handles, but add a second canvas over the
SVG view, with its own coordinates and zoom, and a large bundle.

- **Geometry:** pure, unit-tested functions for each edit. They keep at least 3 vertices per part,
  as the backend requires.
- **Edit layer:** SVG handles on the selected polygon, at constant screen size at every zoom.
- **Draw tool:** a new toolbar status `'polygon'`.
- **Shortcut:** a new settings column and migration, as for the superpixel brush.
- **Names:** "polygon" and "part" in the GUI (glossary).
- **Analytics:** drawing fires `annotation_draw_started` with `tool: 'polygon'`, as for boxes.
  Each saved edit fires a new `polygon_edited` event. Create and delete keep their events. Adding
  a part fires only `polygon_edited`.

## Prototype and next steps

STU-239 is a throwaway spike on branch `michal-stu-239-polygon-editing-prototype`, without tests,
redo or migration. It settled the interaction above, including the trace distance, handle sizes
and fill behavior; change them only with a reason. Its code structure is not a reference: a
review found state, save-order and keyboard bugs in it. STU-240 builds this doc properly, in five
stacked PRs: shortcut setting, geometry and saving, editing, drawing, adding a part.
