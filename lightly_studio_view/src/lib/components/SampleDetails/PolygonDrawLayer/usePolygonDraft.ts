import { readonly, writable, type Readable } from 'svelte/store';
import type { PolygonPoint } from '#lib/utils/index.ts';

export interface PolygonDraft {
    sampleId: string;
    vertices: PolygonPoint[];
    /** The annotation that gets the drawn polygon as a new part, null for a new annotation. */
    addPartTo: string | null;
}

// Module level, so the container and the edit layer can read the draft. The draw layer owns its
// lifetime: it cancels the draft and resets Shift when it unmounts.
const draft = writable<PolygonDraft | null>(null);
const isShiftHeld = writable(false);

interface UsePolygonDraftReturn {
    draft: Readable<PolygonDraft | null>;
    isShiftHeld: Readable<boolean>;
    setShiftHeld: (value: boolean) => void;
    start: (point: PolygonPoint, sampleId: string, addPartTo: string | null) => void;
    addVertex: (point: PolygonPoint) => void;
    removeLastVertex: () => void;
    cancel: () => void;
}

export function usePolygonDraft(): UsePolygonDraftReturn {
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

    return {
        draft: readonly(draft),
        isShiftHeld: readonly(isShiftHeld),
        setShiftHeld: (value) => isShiftHeld.set(value),
        start,
        addVertex,
        removeLastVertex,
        cancel
    };
}
