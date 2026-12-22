import { get, readonly, writable, type Readable } from 'svelte/store';
import { stepUpPolygonSelection, type PolygonSelection } from '#lib/utils/index.ts';

interface AnnotationPolygonSelection {
    annotationId: string;
    selection: PolygonSelection;
}

// Module level: the edit layer writes it and the annotation card reads it on Esc.
const current = writable<AnnotationPolygonSelection | null>(null);

interface UsePolygonSelectionReturn {
    /** The sub-selection of `annotationId`; any other ID is at the annotation level. */
    selection: Readable<AnnotationPolygonSelection | null>;
    set: (annotationId: string, selection: PolygonSelection) => void;
    /** false when `annotationId` is already at the annotation level. */
    canStepUp: (annotationId: string) => boolean;
    /** Does nothing when `canStepUp` is false. */
    stepUp: (annotationId: string) => void;
    clear: () => void;
}

/** The selected part or vertex of the polygon that is being edited. */
export function usePolygonSelection(): UsePolygonSelectionReturn {
    return {
        selection: readonly(current),
        set: (annotationId, selection) => current.set({ annotationId, selection }),
        canStepUp: (annotationId) => getSteppedUp(annotationId) !== null,
        stepUp: (annotationId) => {
            const next = getSteppedUp(annotationId);
            if (next === null) return;
            current.set({ annotationId, selection: next });
        },
        clear: () => current.set(null)
    };
}

const getSteppedUp = (annotationId: string): PolygonSelection | null => {
    const value = get(current);
    if (value === null || value.annotationId !== annotationId) return null;
    return stepUpPolygonSelection(value.selection);
};
