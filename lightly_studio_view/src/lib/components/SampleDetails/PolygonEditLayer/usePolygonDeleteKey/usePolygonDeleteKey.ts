import type { AnnotationView } from '#lib/api/lightly_studio_local/index.ts';
import {
    useAnnotationLabelContext,
    useDeleteAnnotationWithUndo,
    type SavePolygon
} from '#lib/hooks/index.ts';
import { isDeleteKey, type PolygonParts, type PolygonSelection } from '#lib/utils/index.ts';
import { getPolygonDeleteEdit } from '../getPolygonDeleteEdit';

interface UsePolygonDeleteKeyParams {
    /** The displayed annotation, so the undo of its delete restores the shown parts. */
    getAnnotation: () => AnnotationView;
    getCollectionId: () => string;
    getParts: () => PolygonParts;
    getSelection: () => PolygonSelection;
    save: SavePolygon;
    refetch: () => void;
    select: (selection: PolygonSelection) => void;
}

interface UsePolygonDeleteKeyReturn {
    /** Delete or Backspace deletes the selection. Returns whether the key was used. On the
     * details page, a delete that would remove the annotation is left to the page. */
    handleKeyDown: (event: KeyboardEvent) => boolean;
}

/** Call it during component init. */
export function usePolygonDeleteKey({
    getAnnotation,
    getCollectionId,
    getParts,
    getSelection,
    save,
    refetch,
    select
}: UsePolygonDeleteKeyParams): UsePolygonDeleteKeyReturn {
    const { context: labelContext, setAnnotationId } = useAnnotationLabelContext();
    const { deleteWithUndo } = useDeleteAnnotationWithUndo(getCollectionId);

    const deleteAnnotation = async () => {
        const annotation = getAnnotation();
        const isDeleted = await deleteWithUndo(annotation, refetch);
        if (isDeleted && labelContext.annotationId === annotation.sample_id) setAnnotationId(null);
    };

    const handleKeyDown = (event: KeyboardEvent): boolean => {
        if (!isDeleteKey(event)) return false;
        // The drag saves its parts on mouse up, which would undo the delete.
        if (labelContext.isMovingAnnotation) return true;
        const parts = getParts();
        const deleteEdit = getPolygonDeleteEdit(parts, getSelection());
        if (deleteEdit === null) {
            // The details page confirms before it deletes the annotation.
            if (labelContext.isOnAnnotationDetailsView) return false;
            void deleteAnnotation();
            return true;
        }
        const { next, edit } = deleteEdit;
        void save({ annotationId: getAnnotation().sample_id, previous: parts, next, edit });
        select(deleteEdit.selection);
        return true;
    };

    return { handleKeyDown };
}
