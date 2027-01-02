import { isEqual } from 'lodash-es';
import { onDestroy } from 'svelte';
import { fromStore } from 'svelte/store';
import { usePolygonSelection } from '#lib/hooks/index.ts';
import {
    ANNOTATION_LEVEL,
    clickPolygonPart,
    clickPolygonVertex,
    resolvePolygonSelection,
    type PolygonParts,
    type PolygonSelection
} from '#lib/utils/index.ts';

interface UsePolygonEditSelectionParams {
    getAnnotationId: () => string;
    getParts: () => PolygonParts;
}

interface UsePolygonEditSelectionReturn {
    readonly selection: PolygonSelection;
    /** Sets the selection that follows an edit. */
    select: (selection: PolygonSelection) => void;
    selectPart: (partIndex: number) => void;
    selectVertex: (partIndex: number, vertexIndex: number) => void;
}

/** The shown selection of the edited polygon. Call it during component init; destroy clears it. */
export function usePolygonEditSelection({
    getAnnotationId,
    getParts
}: UsePolygonEditSelectionParams): UsePolygonEditSelectionReturn {
    const { selection: storedSelection, set, clear } = usePolygonSelection();
    const stored = fromStore(storedSelection);

    const storedForAnnotation = $derived(
        stored.current?.annotationId === getAnnotationId()
            ? stored.current.selection
            : ANNOTATION_LEVEL
    );
    const selection = $derived(resolvePolygonSelection(storedForAnnotation, getParts()));

    // The card's Esc steps up from the stored selection, so it must match the shown one.
    $effect(() => {
        if (!isEqual(selection, storedForAnnotation)) {
            set(getAnnotationId(), selection);
        }
    });
    // A mouse click outlives the layer: d3-drag ends it on the window after the unmount.
    let isDestroyed = false;
    onDestroy(() => {
        isDestroyed = true;
        clear();
    });

    return {
        get selection() {
            return selection;
        },
        select: (next) => {
            if (isDestroyed) return;
            set(getAnnotationId(), next);
        },
        selectPart: (partIndex) => {
            if (isDestroyed) return;
            set(getAnnotationId(), clickPolygonPart(selection, partIndex, getParts().length));
        },
        selectVertex: (partIndex, vertexIndex) => {
            if (isDestroyed) return;
            set(getAnnotationId(), clickPolygonVertex(selection, partIndex, vertexIndex));
        }
    };
}
