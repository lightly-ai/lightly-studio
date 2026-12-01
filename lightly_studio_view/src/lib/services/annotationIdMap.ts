export interface AnnotationIdMap {
    /** Returns the current ID of the annotation that had this ID. */
    resolve(annotationId: string): string;
    /** Records that the annotation with `previousId` now has `currentId`. */
    replace(previousId: string, currentId: string): void;
    /** Forgets every replacement. */
    reset(): void;
}

/**
 * Keeps history entries valid when an undo or a redo re-creates an annotation with a new ID:
 * the undo of a delete, the redo of a create, and both directions of a move.
 */
export function createAnnotationIdMap(): AnnotationIdMap {
    const currentIds = new Map<string, string>();

    function resolve(annotationId: string): string {
        let currentId = annotationId;
        let nextId = currentIds.get(currentId);
        while (nextId !== undefined) {
            currentId = nextId;
            nextId = currentIds.get(currentId);
        }
        return currentId;
    }

    return {
        resolve,
        replace(previousId, currentId) {
            if (previousId === currentId) return;
            currentIds.set(previousId, currentId);
        },
        reset() {
            currentIds.clear();
        }
    };
}

/** The one map shared by every undo and redo entry. */
export const annotationIds: AnnotationIdMap = createAnnotationIdMap();
