import { readonly, writable, type Readable } from 'svelte/store';
import { stepUpPolygonSelection, type PolygonSelection } from '$lib/utils';

interface AnnotationPolygonSelection {
    annotationId: string;
    selection: PolygonSelection;
}

// Module level: the edit layer writes it and the annotation card reads it on Esc.
const current = writable<AnnotationPolygonSelection | null>(null);
let value: AnnotationPolygonSelection | null = null;
current.subscribe((next) => (value = next));

interface UsePolygonSelectionReturn {
    /** The sub-selection of `annotationId`; any other ID is at the annotation level. */
    selection: Readable<AnnotationPolygonSelection | null>;
    set: (annotationId: string, selection: PolygonSelection) => void;
    /** false when `annotationId` is already at the annotation level. */
    stepUp: (annotationId: string) => boolean;
    clear: () => void;
}

/** The selected part or vertex of the polygon that is being edited. */
export function usePolygonSelection(): UsePolygonSelectionReturn {
    return {
        selection: readonly(current),
        set: (annotationId, selection) => current.set({ annotationId, selection }),
        stepUp: (annotationId) => {
            if (value === null || value.annotationId !== annotationId) return false;
            const next = stepUpPolygonSelection(value.selection);
            if (next === null) return false;
            current.set({ annotationId, selection: next });
            return true;
        },
        clear: () => current.set(null)
    };
}
