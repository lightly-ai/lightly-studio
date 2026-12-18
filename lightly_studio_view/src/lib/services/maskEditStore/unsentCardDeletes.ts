/** The annotations of card deletes that are queued but not sent yet. */
export interface UnsentCardDeletes {
    add(annotationIds: string[]): void;
    /** Call it when the delete is sent. Returns the ID that it deletes. */
    markSent(annotationId: string): string;
    /** True when an unsent delete deletes this annotation, also under the new ID that an undo
     *  queued before the delete gave it. */
    deletes(annotationId: string): boolean;
    /** The IDs that the unsent deletes delete now. */
    currentIds(): string[];
    clear(): void;
}

/**
 * Follows the ID of each annotation until its card delete is sent. Requests go out in order, so
 * until then only requests queued before the delete can re-create the annotation under a new ID.
 */
export function createUnsentCardDeletes(resolveId: (id: string) => string): UnsentCardDeletes {
    /** The number of unsent deletes of each ID: a delete, its undo and its redo can be queued. */
    const counts = new Map<string, number>();

    function currentIds(): string[] {
        return [...counts.keys()].map(resolveId);
    }

    return {
        add(ids) {
            for (const id of ids) counts.set(id, (counts.get(id) ?? 0) + 1);
        },
        markSent(annotationId) {
            const count = counts.get(annotationId) ?? 0;
            if (count > 1) counts.set(annotationId, count - 1);
            else counts.delete(annotationId);
            return resolveId(annotationId);
        },
        deletes: (annotationId) => currentIds().includes(annotationId),
        currentIds,
        clear() {
            counts.clear();
        }
    };
}
