# Edit polygons on the annotation details page (STU-296)

## Why

A user who opens one polygon annotation on the details page to check it should fix its shape
there, not go back to the sample. Applies to images and video frames.

## Scope

- **In:** in Edit mode with the Selection tool, edit the shown polygon as in the sample view:
  move, insert and delete vertices, move and delete parts, undo each edit.
- **In:** on the details page, in Edit mode, Delete and Backspace delete the shown annotation
  through the panel's delete confirmation. Every annotation type.
- **Out:** adding parts. The Polygon tool stays hidden on this page, because a tool that adds
  parts here but draws new annotations in the sample view would confuse users. Follow-up if
  users ask for it.
- **Must not:** create an annotation on this page, or edit a polygon differently from the
  sample view.

## Approach

Reuse what the details page shares with the sample view. The page already uses
`SampleDetailsImageContainer` with its polygon edit layer, save and undo, and already selects its
annotation with the Selection tool active. A separate editor for the page would duplicate that
and drift.

The delete key comes first, polygon editing builds on it. Some polygon deletes remove the whole
annotation: the whole polygon selected, its only part, or a vertex of a triangle that is the only
part. In the sample view they delete with undo. On the details page that does not fit: undo
would restore the annotation while the user is already on the next one, and the page's only
delete today is the panel button with its confirmation. Once the Delete key opens that same
confirmation, these polygon deletes have a place to go, and the page has one delete behavior.

## Delete key on the details page

- In Edit mode, with any tool, Delete or Backspace opens the panel's delete confirmation. The
  sample view limits the key to some tools to know which annotation to delete; this page has
  one, and no tool here uses the key. Confirm runs the
  button's flow: delete, success toast, go to the next annotation (or the list). No undo, as
  the confirmation says. Cancel changes nothing.
- Outside Edit mode the key does nothing.
- A collapsed side panel opens first, so the confirmation has its anchor.
- The sample view keeps its delete with undo.

## Polygon editing on the details page

- **Enable editing.** `getEditablePolygon` no longer refuses on the details page. Edit mode,
  the Selection tool and an unlocked annotation are still required.
- **Deletes.** A delete that keeps the annotation is a polygon edit with undo, as in the sample
  view. A delete that would remove it (`getPolygonDeleteEdit` returns null) is not used by the
  edit layer on the details page, so it reaches the delete key's confirmation.
- **Escape steps up** from a vertex or part to the whole polygon. In the sample view the
  annotation card does this, but the card is not shown on this page, so here the edit layer
  does it. At the whole-polygon level, Escape falls through to the page's handler; the
  annotation is never deselected. A held Escape steps up once, here and in the sample view.

## Tests

- Delete key: on the details page in Edit mode, Delete and Backspace open the confirmation,
  also with the side panel collapsed; outside Edit mode they do nothing; confirm deletes and
  navigates; cancel keeps the annotation. The sample view still deletes with undo.
- Polygon editing: allowed on the details page. Deleting a vertex or part saves an edit; a
  delete that would remove the annotation opens the confirmation. Escape steps up.

## Left to the builder

- How the key handler asks the panel to open its confirmation.
- How the edit layer knows it is on the details page; the label context has
  `isOnAnnotationDetailsView`.

## Known limitation (pre-existing, not fixed here)

A polygon edit's undo entry is added after the save request returns. If the user goes to the
next annotation before that, the entry lands in the next page's history. The sample view has
the same gap.
