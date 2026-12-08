import { get, readonly, writable, type Readable } from 'svelte/store';

interface PendingShape<TShape> {
    token: number;
    shape: TShape;
    /** The created annotation, null while the creation runs. */
    annotationId: string | null;
}

interface UsePendingShapesReturn<TShape> {
    shapes: Readable<PendingShape<TShape>[]>;
    start: (drawn: TShape) => number;
    created: (token: number, annotationId: string) => void;
    sync: (annotationIds: string[]) => void;
    clear: (token: number) => void;
    clearAll: () => void;
    isNewest: (token: number) => boolean;
}

/**
 * Keeps just-drawn shapes on screen while their annotations are created and the sample is
 * refetched. Without it a shape disappears between the end of the drag and the refetched data.
 * With a sticky class the next shape can be drawn before the last one is saved, so each shape has
 * its own entry, addressed by the token that `start` returns.
 */
export function usePendingShapes<TShape>(): UsePendingShapesReturn<TShape> {
    const shapes = writable<PendingShape<TShape>[]>([]);
    let newestToken = 0;

    // For removals only: the same length means nothing was removed, so subscribers stay quiet.
    const setShapes = (next: PendingShape<TShape>[]) => {
        if (next.length !== get(shapes).length) shapes.set(next);
    };

    /** Shows `drawn` until its annotation is in the sample data. Returns the token of the shape.
     *  The shape is kept as given, so pass a copy of a shape that changes later. */
    const start = (drawn: TShape): number => {
        const token = ++newestToken;
        shapes.update((list) => [...list, { token, shape: drawn, annotationId: null }]);
        return token;
    };

    /** Records the annotation created for the shape, so `sync` knows what to wait for. */
    const created = (token: number, annotationId: string) => {
        shapes.update((list) =>
            list.map((pending) =>
                pending.token === token ? { ...pending, annotationId } : pending
            )
        );
    };

    /** Hides the shapes whose created annotation is in `annotationIds`. */
    const sync = (annotationIds: string[]) => {
        const ids = new Set(annotationIds);
        setShapes(
            get(shapes).filter((pending) => !pending.annotationId || !ids.has(pending.annotationId))
        );
    };

    /** Hides the shape, for example when its creation fails. */
    const clear = (token: number) =>
        setShapes(get(shapes).filter((pending) => pending.token !== token));

    /** Hides every shape, for example when the view moves to another sample. A shape started before
     *  is no longer the newest, so its creation does not select it on the next sample. */
    const clearAll = () => {
        newestToken++;
        setShapes([]);
    };

    /** Whether no shape was started after this one. */
    const isNewest = (token: number) => token === newestToken;

    return { shapes: readonly(shapes), start, created, sync, clear, clearAll, isNewest };
}
