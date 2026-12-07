import { get, readonly, writable } from 'svelte/store';
import type { PolygonPoint } from '$lib/utils';

export interface PolygonDraft {
    sampleId: string;
    vertices: PolygonPoint[];
    /** The annotation that gets the drawn polygon as a new part, null for a new annotation. */
    addPartTo: string | null;
}

// Module level, so the container and the edit layer can read the draft. The draw layer owns its
// lifetime: it cancels the draft when it unmounts.
const draft = writable<PolygonDraft | null>(null);

export function usePolygonDraft() {
    const start = (point: PolygonPoint, sampleId: string, addPartTo: string | null) =>
        draft.set({ sampleId, vertices: [point], addPartTo });

    const addVertex = (point: PolygonPoint) =>
        draft.update((current) =>
            current ? { ...current, vertices: [...current.vertices, point] } : current
        );

    const cancel = () => draft.set(null);

    /** Removing the only vertex cancels the draft. */
    const removeLastVertex = () =>
        draft.update((current) =>
            current && current.vertices.length > 1
                ? { ...current, vertices: current.vertices.slice(0, -1) }
                : null
        );

    /** Returns the draft and clears it. */
    const take = (): PolygonDraft | null => {
        const taken = get(draft);
        cancel();
        return taken;
    };

    return { draft: readonly(draft), start, addVertex, removeLastVertex, cancel, take };
}
