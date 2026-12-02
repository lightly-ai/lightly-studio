# STU-239: Draw and edit polygons

## Why

The GUI shows polygons (STU-271), but read-only. Users need to fix imported or model-made
polygons and to draw new ones, equally.

## Scope

Draw and edit polygons in the detail view of images and video frames.

Out of scope: editing in grids, AI-assisted polygons, holes, polygon–mask conversion. The backend
already accepts the full `polygons` list on update; the only backend change is the shortcut.

## Interaction

**Draw** with a new "Polygon tool" (shortcut `p`):

- Click to place vertices, or hold and drag to trace: a vertex every 12 screen pixels.
- Close with a click on the first vertex or Enter, once there are at least 3 vertices. A trace
  that leaves the first vertex and ends back on it also closes. Backspace removes the last
  vertex, Esc cancels.
- When a click would close the polygon, the first vertex turns from filled to white, the preview
  edge snaps to it, and the cursor becomes a pointer.
- Closing creates the annotation. Its class comes as for boxes: the sticky class, or else a class
  picked at the polygon.
- The new polygon stays selected with its edit handles, as a new box does, so it can be edited
  without switching tools. With the Polygon tool, a click on the selected polygon edits it and a
  click elsewhere starts a new one. While drawing or holding Shift, every click goes to drawing.
- Shift + draw on a selected polygon adds a part to it, with the polygon's class and source.
  Switching to the Polygon tool keeps a selected polygon, as the superpixel brush keeps a mask.
  While Shift is held, before the first click too, the cursor is "+", the selected polygon stays
  highlighted while the others fade, and the new part is drawn in the polygon's class color.
- The unfinished polygon survives panning with Space. Switching tools cancels it. Frame
  navigation is blocked while drawing.

**Select** with the selection tool, from coarse to fine. Esc goes up one level before it closes
the annotation card or deselects.

1. Click a polygon: selects the annotation and shows vertex handles. Its fill turns off, as for
   boxes; the fill area still takes clicks and drags.
2. Click again on one of its parts: selects that part, and the other parts get their fill back.
   A click on the selected part selects the whole polygon again. A polygon with one part has no
   part level.
3. Click a vertex: selects that vertex.

A selected polygon has the annotation card, as boxes and masks have: class, delete, and close.
The card hides while a drag runs.

**Edit:**

- Drag a vertex to move it.
- Hovering an edge shows a split point under the cursor, projected onto the edge. Drag it to
  insert a vertex. Showing it only on hover keeps dense polygons readable.
- Drag the fill to move the selected part, or the whole polygon if the annotation is selected.
- Delete or Backspace removes the most specific selection:
  - a vertex, or the whole part if it is a triangle;
  - a part, or the annotation if it is the last part;
  - the annotation, as today.

  Part deletion needs its own selection level: removing a 40-vertex part vertex by vertex is too
  slow. Part selection over a modifier key, because the highlight shows what will move or be
  deleted.
- Each finished drag or delete saves the full polygon and adds one undo step.
- **Image bounds** *(my call)*: what the user drags or moves stays inside the image, as boxes do.
  - Untouched vertices are never clamped, so editing an imported polygon that extends past the
    image edge doesn't move the rest of it.
  - A moved part or polygon is clamped only if its box fits inside the image. A larger imported
    one moves freely, since no position would keep it inside.

## Approach

**SVG with `d3-drag`, like the box editing (picked).** Works on images and video frames, since
both use the same detail view, and adds no dependency.

Rejected: Konva or Paper.js. They bring hit testing and handles, but add a second canvas over the
SVG view, with its own coordinates and zoom, and a large bundle.

## Design

- **Geometry:** pure, unit-tested functions for each edit. They keep at least 3 vertices per part,
  as the backend requires.
- **Edit layer:** SVG handles on the selected polygon, at constant screen size at every zoom.
- **Draw tool:** a new toolbar status `'polygon'`.
- **Shortcut:** a new settings column and migration, as for the superpixel brush.
- **Names:** "polygon" and "part" in the GUI (glossary).

## Prototype (STU-239)

A throwaway spike on its own branch: drawing, vertex editing, part selection and Delete. No
tests, polish or migration. STU-240 builds the rest of this doc, updated with what the spike
teaches.

## Left to the builder

Names and the PR split. The prototype settled the trace distance, handle sizes and the fill
behavior; adjust them only with a reason.
